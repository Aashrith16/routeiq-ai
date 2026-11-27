"""Fit and compare Day 3 routers using only reliably scorable benchmark returns."""

import hashlib
import json
from collections import Counter, defaultdict
from contextlib import closing
from statistics import median

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from backend.app.config import MODELS
from benchmarks.label import complexity, open_results
from benchmarks.pilot import extract_answer
from .dataset import DATA, SEED, question_text, read_questions
from .features import EMBEDDING_REVISION, PromptFeatures, cached_encode, load_encoder
from .router import ARTIFACT_VERSION, LABELS, choose, dependencies, load_router
from .train import calibrate_if_sufficient, replay, rule_model, scores

OUTPUT = DATA.parent / "day3"
SCORER_VERSION = 3


def assess(item, status, row):
    if status != "success":
        return "provider_failure", None
    if row.get("truncated") or row.get("done_reason") == "length":
        return "truncated", None
    parsed = extract_answer(item.dataset, row["response"])
    if parsed is None:
        return "unparseable", None
    correct = parsed == extract_answer(item.dataset, item.answer)
    return ("correct" if correct else "incorrect"), correct


def audited_data():
    items = {item.id: item for item in read_questions({"train", "validation"})}
    outcomes = defaultdict(dict)
    audit = Counter()
    with closing(open_results()) as db:
        fingerprint, raw_config = db.execute("SELECT fingerprint,body FROM config").fetchone()
        config = json.loads(raw_config)
        if config["dataset_sha256"] != hashlib.sha256((DATA / "questions.jsonl").read_bytes()).hexdigest():
            raise ValueError("Question manifest does not match saved outcomes")
        for identifier, model, status, raw in db.execute("SELECT id,model,status,body FROM outcomes"):
            if identifier not in items:
                continue
            row = json.loads(raw)
            if row["fingerprint"] != fingerprint:
                raise ValueError("Incompatible saved outcome")
            item = items[identifier]
            result, correct = assess(item, status, row)
            audit[f"{item.split}/{result}"] += 1
            if status == "success":
                outcomes[identifier][model] = row | {"correct": correct, "audit_status": result}
    reliable = {"train": [], "validation": []}
    for identifier, item in items.items():
        rows = outcomes[identifier]
        label = complexity({model: row["correct"] for model, row in rows.items()})
        if label is not None:
            reliable[item.split].append((item, label, rows))
    return reliable, dict(audit), config, outcomes, items


def options(seed):
    return {
        "Logistic Regression": LogisticRegression(C=.5, class_weight="balanced", max_iter=700, random_state=seed),
        "Random Forest": RandomForestClassifier(n_estimators=100, min_samples_leaf=3, class_weight="balanced",
                                                 n_jobs=2, random_state=seed),
        "XGBoost": XGBClassifier(n_estimators=80, max_depth=2, learning_rate=.08, n_jobs=2,
                                tree_method="hist", random_state=seed),
    }


def replay_policy(rows, model, features, labels, probabilities, policy, baseline):
    predictions = model.predict_proba(features)
    selected = []
    for i, row in enumerate(predictions):
        best = int(row.argmax())
        answerability = {model: float(values[i]) for model, values in probabilities.items()} if probabilities else None
        selected.append(choose(labels[int(model.classes_[best])], row[best], answerability, policy)[0])
    return replay(rows, selected, *baseline)


def policy_rank(trial, baseline_accuracy):
    _, result = trial
    return (max(0, baseline_accuracy - .05 - result["answer_accuracy"]),
            result["mean_recorded_model_latency_ms"], -result["answer_accuracy"])


def train():
    splits, audit, config, outcomes, questions = audited_data()
    training, validation = splits["train"], splits["validation"]
    if len(training) < 30 or len(validation) < 20:
        raise RuntimeError(f"Insufficient reliable rows: train={len(training)}, validation={len(validation)}")
    labels = [label for label in LABELS if any(row[1] == label for row in training)]
    if len(labels) < 2:
        raise RuntimeError("Fewer than two reliable training classes")
    train_y = np.asarray([labels.index(row[1]) for row in training])
    expected = [row[1] for row in validation]
    train_text, val_text = ([question_text(row[0]) for row in rows] for rows in (training, validation))
    encoder = load_encoder()
    vectors = [cached_encode(encoder, texts, DATA / "embeddings") for texts in (train_text, val_text)]
    latency = {model: median(outcomes[model]["latency_ms"] for _, _, outcomes in training) for model in MODELS}
    resource_order = sorted(MODELS, key=latency.get)
    # Per-model estimators use all scorable training outcomes for that model, even when another model could not be scored.
    training_items = [item for item in questions.values() if item.split == "train" and item.id in outcomes]
    training_items_by_model = {
        model: [item for item in training_items if model in outcomes[item.id] and outcomes[item.id][model]["correct"] is not None]
        for model in MODELS
    }
    model_targets = {model: [outcomes[item.id][model]["correct"] for item in items]
                     for model, items in training_items_by_model.items()}
    allow_correctness = all(min(Counter(y).get(value, 0) for value in (False, True)) >= 15
                            for y in model_targets.values())
    report, fitted = {}, {}
    for subset in ("stats", "tfidf", "embeddings", "combined"):
        features = PromptFeatures(subset).fit(train_text)
        x_train, x_val = [features.transform(text, vector) for text, vector in zip((train_text, val_text), vectors)]
        predictors, probabilities, brier = {}, {}, {}
        if allow_correctness:
            for model, items in training_items_by_model.items():
                text = [question_text(item) for item in items]
                matrix = features.transform(text, cached_encode(encoder, text, DATA / "embeddings"))
                predictors[model] = LogisticRegression(max_iter=700, random_state=SEED).fit(matrix, model_targets[model])
                probabilities[model] = predictors[model].predict_proba(x_val)[:, 1]
        for name, model in options(SEED).items():
            weights = {"sample_weight": compute_sample_weight("balanced", train_y)} if name == "XGBoost" else {}
            model.fit(x_train, train_y, **weights)
            model, indices, calibrated = calibrate_if_sufficient(model, x_val, expected, labels)
            rows = [validation[i] for i in indices]
            val = x_val[indices]
            desired = [expected[i] for i in indices]
            candidate_probs = {model: values[indices] for model, values in probabilities.items()}
            for member, values in candidate_probs.items():
                brier[member] = brier_score_loss([row[2][member]["correct"] for row in rows], values)
            baseline7 = replay(rows, [MODELS[-1]] * len(rows))
            baseline = baseline7["answer_accuracy"], baseline7["mean_recorded_model_latency_ms"]
            key = f"{subset}/{name}"
            trials = []
            for fallback in MODELS[1:]:
                for floor in (0.0, .35, .50, .65):
                    for threshold in (.45, .55, .65, .75) if predictors else (None,):
                        policy = dict(fallback=fallback, confidence_floor=floor, correctness_threshold=threshold,
                                      resource_order=resource_order)
                        result = replay_policy(rows, model, val, labels, candidate_probs, policy, baseline)
                        trials.append((policy, result))
            policy, result = min(trials, key=lambda trial: policy_rank(trial, baseline[0]))
            alternatives = {}
            for fallback in MODELS[1:]:
                candidate, comparison = min((trial for trial in trials if trial[0]["fallback"] == fallback),
                                            key=lambda trial: policy_rank(trial, baseline[0]))
                alternatives[fallback] = {"policy": candidate, "replay": comparison}
            report[key] = scores(desired, [labels[i] for i in model.predict(val)]) | {
                "routing": result, "fallback_alternatives": alternatives,
            }
            fitted[key] = (model, features, dict(predictors), policy, indices, calibrated, dict(brier))
    winner = max(report, key=lambda key: (report[key]["macro avg"]["f1-score"],
                                         report[key]["routing"]["answer_accuracy"],
                                         -report[key]["routing"]["mean_recorded_model_latency_ms"]))
    model, features, predictors, policy, indices, calibrated, brier = fitted[winner]
    rows = [validation[i] for i in indices]
    texts = [val_text[i] for i in indices]
    base = replay(rows, [MODELS[-1]] * len(rows))
    baseline = base["answer_accuracy"], base["mean_recorded_model_latency_ms"]
    policies = {name: replay(rows, [name] * len(rows), *baseline) for name in MODELS}
    policies["rule"] = replay(rows, [rule_model(text) for text in texts], *baseline)
    reference = load_router(DATA / "artifacts", encoder=encoder)
    old_validation = [
        questions[entry["id"]]
        for line in (DATA / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if (entry := json.loads(line))["split"] == "validation"
    ]
    old_text = [question_text(item) for item in old_validation]
    old_x = reference.features.transform(old_text, cached_encode(encoder, old_text, DATA / "embeddings"))
    diagnosis = Counter()
    for row in reference.model.predict_proba(old_x):
        best = int(row.argmax())
        label = reference.info["label_mapping"][int(reference.model.classes_[best])]
        if label == "unresolved":
            diagnosis["predicted_unresolved"] += 1
        elif row[best] < reference.info["policy"]["confidence_floor"]:
            diagnosis["below_confidence_floor"] += 1
        else:
            diagnosis["class_selection"] += 1
    reference_x = reference.features.transform(texts, vectors[1][indices])
    reference_probs = {name: estimator.predict_proba(reference_x)[:, 1] for name, estimator in reference.predictors.items()}
    policies["day2_reference"] = replay_policy(rows, reference.model, reference_x, reference.info["label_mapping"],
                                              reference_probs, reference.info["policy"], baseline)
    policies["refined_ml"] = report[winner]["routing"]
    actual = [row[1] for row in rows]
    reference_scores = scores(actual, [reference.info["label_mapping"][i] for i in reference.model.predict(reference_x)])
    majority_label = Counter(row[1] for row in training).most_common(1)[0][0]
    artifact_dir = OUTPUT / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    tmp = artifact_dir / "router.tmp"
    joblib.dump((model, features, predictors), tmp, compress=3)
    digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
    tmp.replace(artifact_dir / f"router-{digest}.joblib")
    info = dict(
        artifact_version=ARTIFACT_VERSION, model_version="day3-v1", artifact_sha256=digest,
        algorithm=winner.split("/", 1)[1], feature_subset=winner.split("/", 1)[0], training_samples=len(training),
        validation_samples=len(rows), label_mapping=labels, dependencies=dependencies(),
        embedding_revision=EMBEDDING_REVISION, policy=policy, scorer_version=SCORER_VERSION, seed=SEED,
        calibration="sigmoid with separate validation partition" if calibrated else "none",
        correctness_estimator_validation_brier=brier, correctness_estimator_calibration="none" if predictors else "unavailable",
        correctness_training_support={name: dict(Counter(y)) for name, y in model_targets.items()},
        generation_config=config, label_audit=audit,
        day2_fallback_diagnosis=dict(diagnosis),
        training_class_distribution=dict(Counter(row[1] for row in training)),
        validation_class_distribution=dict(Counter(row[1] for row in rows)),
        validation_metrics={"classifier": report, "routing_replay": policies, "winner": winner,
                            "day2_classifier": reference_scores, "majority": scores(actual, [majority_label] * len(actual))},
    )
    temp_meta = artifact_dir / "metadata.tmp"
    temp_meta.write_text(json.dumps(info, indent=2), encoding="utf-8")
    reloaded = load_router(artifact_dir, temp_meta.name, encoder=encoder)
    sample = features.transform(texts[:3], vectors[1][indices[:3]])
    np.testing.assert_allclose(reloaded.model.predict_proba(sample), model.predict_proba(sample))
    temp_meta.replace(artifact_dir / "router.json")
    print(json.dumps({key: info[key] for key in ("training_samples", "validation_samples", "label_audit",
                                                 "training_class_distribution", "validation_class_distribution",
                                                 "policy", "correctness_training_support")}, indent=2))
    print(json.dumps({"classifier": {k: [v["accuracy"], v["macro avg"]["f1-score"]] for k, v in report.items()},
                      "winner": winner, "routing": policies}, indent=2))


if __name__ == "__main__":
    train()
