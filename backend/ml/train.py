"""Train candidates and replay routing policies on labeled validation questions."""

import hashlib
import json
import random
from collections import Counter, defaultdict
from contextlib import closing
from statistics import mean, median

import joblib
import numpy as np
from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from backend.app.config import MODELS
from benchmarks.label import SCORING_VERSION, complexity, open_results, score_outcome
from .dataset import DATA, SEED, question_text, read_questions
from .features import EMBEDDING_MODEL, EMBEDDING_REVISION, PromptFeatures, cached_encode, encode, load_encoder, text_stats
from .router import ARTIFACT_VERSION, LABELS, choose, dependencies, load_router


def labeled_data(questions):
    allowed = {item.id: item for item in questions if item.split in {"train", "validation"}}
    outcomes = defaultdict(dict)
    with closing(open_results()) as connection:
        fingerprint, body = connection.execute("SELECT fingerprint,body FROM config").fetchone()
        generation_config = json.loads(body)
        current_sha = hashlib.sha256((DATA / "questions.jsonl").read_bytes()).hexdigest()
        if generation_config["dataset_sha256"] != current_sha:
            raise ValueError("Inference records belong to a different question manifest")
        for identifier, model, body in connection.execute("SELECT id,model,body FROM outcomes WHERE status='success'"):
            if identifier in allowed:
                record = json.loads(body)
                if record["fingerprint"] != fingerprint:
                    raise ValueError("Inconsistent generation fingerprint")
                record.update(score_outcome(allowed[identifier], record))
                outcomes[identifier][model] = record
    splits = {"train": [], "validation": []}
    for item in questions:
        if item.id not in allowed:
            continue
        rows = outcomes[item.id]
        label = complexity({model: row["correct"] for model, row in rows.items()})
        if label is not None:
            splits[item.split].append((item, label, rows))
    return splits, generation_config


def scores(expected, predicted):
    report = classification_report(expected, predicted, labels=list(LABELS), output_dict=True, zero_division=0)
    return report | {
        "accuracy": accuracy_score(expected, predicted),
        "confusion_matrix": confusion_matrix(expected, predicted, labels=list(LABELS)).tolist(),
    }


def replay(rows, selections, large_accuracy=None, large_latency=None):
    accuracy = mean(outcomes[model]["correct"] for (_, _, outcomes), model in zip(rows, selections, strict=True))
    latency = mean(outcomes[model]["latency_ms"] for (_, _, outcomes), model in zip(rows, selections, strict=True))
    return dict(answer_accuracy=accuracy, mean_recorded_model_latency_ms=latency,
                selection_counts={model: selections.count(model) for model in MODELS},
                quality_retention=accuracy / large_accuracy if large_accuracy else None,
                latency_reduction=1 - latency / large_latency if large_latency else None)


def rule_model(prompt):
    _, words, _, digits, symbols, _, _, reasoning, code = text_stats(prompt)
    if code or symbols >= 5 or (digits >= 6 and words >= 30):
        return MODELS[2]
    if words >= 45 or reasoning or digits >= 3:
        return MODELS[1]
    return MODELS[0]


def calibrate_if_sufficient(model, x_validation, labels, train_labels):
    # Use an independent slice of the project validation split for calibration.
    if len(labels) < 100 or any(labels.count(label) < 12 for label in train_labels):
        return model, np.arange(len(labels)), False
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.frozen import FrozenEstimator
    from sklearn.model_selection import train_test_split

    if set(labels) != set(train_labels):
        return model, np.arange(len(labels)), False
    fit, evaluate = train_test_split(np.arange(len(labels)), test_size=0.60, random_state=SEED, stratify=labels)
    calibrated = CalibratedClassifierCV(FrozenEstimator(model), method="sigmoid")
    encoded = np.asarray([train_labels.index(label) for label in labels])
    calibrated.fit(x_validation[fit], encoded[fit])
    return calibrated, evaluate, True


def train():
    questions = read_questions()
    splits, generation_config = labeled_data(questions)
    training, validation = splits["train"], splits["validation"]
    if len(training) < 30 or len(validation) < 20:
        raise ValueError("Training needs at least 30 and validation at least 20 complete three-model outcomes")
    labels = [label for label in LABELS if any(row[1] == label for row in training)]
    if len(labels) < 2:
        raise ValueError("Training needs at least two observed classes")
    labeled_rows = [
        dict(id=item.id, split=item.split, dataset=item.dataset, label=label,
             correctness={model: outcome["correct"] for model, outcome in outcomes.items()})
        for rows in (training, validation) for item, label, outcomes in rows
    ]
    train_text, val_text = ([question_text(row[0]) for row in rows] for rows in (training, validation))
    expected = [row[1] for row in validation]
    train_y = np.asarray([labels.index(row[1]) for row in training])
    encoder = load_encoder()
    features = PromptFeatures().fit(train_text)
    train_vectors = cached_encode(encoder, train_text, DATA / "embeddings")
    val_vectors = cached_encode(encoder, val_text, DATA / "embeddings")
    x_train, x_val = features.transform(train_text, train_vectors), features.transform(val_text, val_vectors)
    candidates = {
        "Logistic Regression": LogisticRegression(max_iter=700, random_state=SEED, class_weight="balanced"),
        "Random Forest": RandomForestClassifier(n_estimators=140, min_samples_leaf=2, random_state=SEED,
                                                 class_weight="balanced", n_jobs=2),
        "XGBoost": XGBClassifier(n_estimators=110, max_depth=3, learning_rate=0.08,
                                tree_method="hist", random_state=SEED, n_jobs=2),
    }
    report = {}
    candidates_fitted = {}
    cross_validation = {}
    if min(Counter(train_y).values()) >= 6:
        folds = StratifiedKFold(n_splits=3, shuffle=True, random_state=SEED)
        cross_validation = {name: [] for name in candidates}
        for fit, evaluate in folds.split(train_text, train_y):
            fit_text, eval_text = ([train_text[i] for i in part] for part in (fit, evaluate))
            fold_features = PromptFeatures().fit(fit_text)
            fold_train = fold_features.transform(fit_text, train_vectors[fit])
            fold_eval = fold_features.transform(eval_text, train_vectors[evaluate])
            for name, base in candidates.items():
                weights = {"sample_weight": compute_sample_weight("balanced", train_y[fit])} if name == "XGBoost" else {}
                predicted = clone(base).fit(fold_train, train_y[fit], **weights).predict(fold_eval)
                cross_validation[name].append(f1_score(train_y[evaluate], predicted, average="macro", zero_division=0))
    for name, model in candidates.items():
        weights = {"sample_weight": compute_sample_weight("balanced", train_y)} if name == "XGBoost" else {}
        model.fit(x_train, train_y, **weights)
        model, evaluation, calibrated = calibrate_if_sufficient(model, x_val, expected, labels)
        predictions = [labels[index] for index in model.predict(x_val[evaluation])]
        report[name] = scores([expected[i] for i in evaluation], predictions)
        candidates_fitted[name] = model

    train_latencies = {model: median(row[2][model]["latency_ms"] for row in training) for model in MODELS}
    resource_order = sorted(MODELS, key=train_latencies.get)
    validation = [validation[i] for i in evaluation]
    expected = [expected[i] for i in evaluation]
    val_text = [val_text[i] for i in evaluation]
    x_val = x_val[evaluation]
    count = len(validation)
    baselines = {f"fixed_{model}": [model] * count for model in MODELS}
    rng = random.Random(SEED)
    baselines["random"] = [rng.choice(MODELS) for _ in range(count)]
    baselines["rule"] = [rule_model(text) for text in val_text]
    baselines["oracle"] = [next((model for model in MODELS if outcomes[model]["correct"]), MODELS[-1])
                           for _, _, outcomes in validation]
    large = replay(validation, baselines[f"fixed_{MODELS[-1]}"])
    base = large["answer_accuracy"], large["mean_recorded_model_latency_ms"]
    policies = {name: replay(validation, choices, *base) for name, choices in baselines.items()}

    predictors = {}
    correct_probs = {}
    correctness_report = {}
    if len(training) >= 100 and count >= 30 and all(
        min(Counter(row[2][model]["correct"] for row in training).get(answer, 0) for answer in (False, True)) >= 15
        for model in MODELS
    ):
        for model in MODELS:
            y = [row[2][model]["correct"] for row in training]
            estimator = LogisticRegression(max_iter=700, random_state=SEED).fit(x_train, y)
            predictors[model] = estimator
            correct_probs[model] = estimator.predict_proba(x_val)[:, 1]
            actual = [row[2][model]["correct"] for row in validation]
            correctness_report[model] = dict(brier=brier_score_loss(actual, correct_probs[model]),
                                             prior_brier=brier_score_loss(actual, [mean(y)] * len(actual)))

    selected_policies = {}
    for name, model in candidates_fitted.items():
        probabilities = model.predict_proba(x_val)
        fitted = []
        for floor in (0.0, 0.35, 0.50, 0.65):
            for threshold in (0.45, 0.55, 0.65, 0.75) if predictors else (None,):
                policy = dict(confidence_floor=floor, correctness_threshold=threshold, resource_order=resource_order)
                choices = []
                for index, row in enumerate(probabilities):
                    best = int(row.argmax())
                    probs = {key: float(value[index]) for key, value in correct_probs.items()} if predictors else None
                    choices.append(choose(labels[int(model.classes_[best])], row[best], probs, policy)[0])
                result = replay(validation, choices, *base)
                fitted.append((policy, result))
        # Keep within five percentage points of fixed 7B where possible, then prefer lower latency.
        selected_policies[name] = min(fitted, key=lambda pair: (
            max(0, base[0] - 0.05 - pair[1]["answer_accuracy"]),
            pair[1]["mean_recorded_model_latency_ms"], -pair[1]["answer_accuracy"],
        ))
    winner = max(candidates, key=lambda name: (report[name]["macro avg"]["f1-score"],
                 selected_policies[name][1]["answer_accuracy"],
                 -selected_policies[name][1]["mean_recorded_model_latency_ms"]))
    policy, policy_result = selected_policies[winner]
    policies["ml"] = policy_result
    majority = labels[int(np.bincount(train_y).argmax())]
    info = dict(
        artifact_version=ARTIFACT_VERSION, algorithm=winner, training_samples=len(training),
        validation_samples=count, label_mapping=labels, dependencies=dependencies(),
        embedding_model=EMBEDDING_MODEL, embedding_revision=EMBEDDING_REVISION,
        calibration="sigmoid with separate validation partition" if calibrated else "none",
        policy=policy, training_seed=SEED, generation_config=generation_config, scoring_version=SCORING_VERSION,
        candidate_parameters={name: {key: value for key, value in model.get_params().items()
                              if value is not None and (not isinstance(value, float) or np.isfinite(value))}
                              for name, model in candidates.items()},
        training_class_distribution=dict(Counter(row[1] for row in training)),
        validation_class_distribution=dict(Counter(expected)), train_median_recorded_latency_ms=train_latencies,
        labeled_source_distribution={
            split: dict(Counter(item.dataset for item, _, _ in rows)) for split, rows in splits.items()
        },
        training_cv_macro_f1=cross_validation,
        model_specific_correctness_validation=correctness_report,
        dataset_manifest=json.loads((DATA / "manifest.json").read_text(encoding="utf-8")),
        validation_metrics={"classifier": report, "routing_replay": policies,
                            "majority": scores(expected, [majority] * count)},
    )
    artifact_dir = DATA / "artifacts"
    artifact_dir.mkdir(exist_ok=True)
    temporary = artifact_dir / "router.tmp"
    joblib.dump((candidates_fitted[winner], features, predictors), temporary, compress=3)
    digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
    info["artifact_sha256"] = digest
    temporary.replace(artifact_dir / f"router-{digest}.joblib")
    temp_metadata = artifact_dir / "metadata.tmp"
    temp_metadata.write_text(json.dumps(info, indent=2), encoding="utf-8")
    reloaded = load_router(artifact_dir, metadata_name=temp_metadata.name)
    expected_probs = candidates_fitted[winner].predict_proba(x_val)
    np.testing.assert_allclose(reloaded.model.predict_proba(x_val), expected_probs)
    sample_text = val_text[:3]
    served = reloaded.features.transform(sample_text, encode(reloaded.encoder, sample_text))
    np.testing.assert_allclose(reloaded.model.predict_proba(served), expected_probs[:3], rtol=1e-4, atol=1e-5)
    labels_path = DATA / "labels.tmp"
    labels_path.write_text("".join(json.dumps(row) + "\n" for row in labeled_rows), encoding="utf-8")
    labels_path.replace(DATA / "labels.jsonl")
    temp_metadata.replace(artifact_dir / "router.json")
    print(json.dumps({"algorithm": winner, "train": len(training), "validation": count,
                      "training_classes": info["training_class_distribution"],
                      "validation_classes": info["validation_class_distribution"],
                      "macro_f1": {key: val["macro avg"]["f1-score"] for key, val in report.items()},
                      "policies": policies}, indent=2), flush=True)


if __name__ == "__main__":
    train()
