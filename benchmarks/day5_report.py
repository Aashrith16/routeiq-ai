"""Summarize measured outcomes without treating missing work as incorrect answers."""
import json
import random
from collections import Counter
from statistics import mean, median, quantiles

from backend.app.config import DAY2_ARTIFACTS, DAY3_ARTIFACTS, MODELS
from backend.ml.dataset import question_text
from backend.ml.features import load_encoder
from backend.ml.router import LABELS, load_router
from backend.ml.train import rule_model, scores
from benchmarks.day5 import OUTPUT, SEED, publish
from benchmarks.label import complexity


def distribution(values):
    return dict(mean=mean(values), median=median(values),
                p95=quantiles(values, n=100, method="inclusive")[94] if len(values) > 1 else values[0]) if values else {}


def summarize(rows, reliable):
    statuses = Counter(row["outcome"] for row in rows)
    measured = [row["total_tokens"] for row in rows if row.get("total_tokens") is not None]
    latencies = distribution([row["latency_ms"] for row in rows if row["provider_status"] == "success"])
    return dict(
        samples=len(rows), statuses=statuses, latency_ms=latencies.get("mean"), latency_distribution_ms=latencies,
        strict_success=statuses["correct"] / len(rows) if rows else None,
        accuracy=mean(row["correct"] for row in reliable) if reliable else None,
        reliable_samples=len(reliable), selections=Counter(row["model"] for row in rows),
        observed_tokens=sum(measured) if measured else None, token_samples=len(measured),
        mean_tokens=mean(measured) if measured else None,
    )


def bootstrap(deltas):
    if len(deltas) < 10:
        return None
    rng = random.Random(SEED)
    estimates = sorted(mean(rng.choices(deltas, k=len(deltas))) for _ in range(5000))
    return [estimates[125], estimates[4874]]


def report(db, held, manifest):
    rows = [json.loads(body) for (body,) in db.execute("SELECT body FROM outcomes ORDER BY id,model")]
    outcomes = {(row["id"], row["model"]): row for row in rows}
    paired = [item for item in held if all((item.id, model) in outcomes for model in MODELS)]
    reliable = [item for item in paired if all(
        outcomes[item.id, model]["correct"] is not None for model in MODELS)]
    classifications, comparisons, differences = [], [], []
    if paired:
        encoder = load_encoder()
        routers = [load_router(path, encoder=encoder) for path in (DAY2_ARTIFACTS, DAY3_ARTIFACTS)]
        decisions = {item.id: [router.decide(question_text(item)) for router in routers] for item in paired}
        rng = random.Random(SEED)
        random_picks = {item.id: rng.choice(MODELS) for item in held}
        policies = {f"Fixed {model.split(':')[1].upper()}": lambda item, model=model: model for model in MODELS}
        policies.update({
            "Seeded random": lambda item: random_picks[item.id],
            "Rule-based": lambda item: rule_model(question_text(item)),
            "Day 2 router": lambda item: decisions[item.id][0][0],
            "Experimental ML": lambda item: decisions[item.id][1][0],
            "Offline oracle": lambda item: next(
                (model for model in MODELS if outcomes[item.id, model]["correct"] is True), MODELS[-1]),
        })
        for name, chooser in policies.items():
            comparisons.append(dict(name=name, **summarize(
                [outcomes[item.id, chooser(item)] for item in paired],
                [outcomes[item.id, chooser(item)] for item in reliable])))
        if reliable:
            expected = [complexity({model: outcomes[item.id, model]["correct"] for model in MODELS})
                        for item in reliable]
            metrics = scores(expected, [decisions[item.id][1][1] for item in reliable])
            classifications.append(dict(name="Day 3 Random Forest", samples=len(reliable),
                                        confusion=metrics["confusion_matrix"], accuracy=metrics["accuracy"],
                                        macro_f1=metrics["macro avg"]["f1-score"],
                                        weighted_f1=metrics["weighted avg"]["f1-score"], details=metrics))
        for model in MODELS:
            accuracy = [int(outcomes[item.id, policies["Experimental ML"](item)]["correct"])
                        - int(outcomes[item.id, model]["correct"]) for item in reliable]
            latency = [outcomes[item.id, policies["Experimental ML"](item)]["latency_ms"]
                       - outcomes[item.id, model]["latency_ms"] for item in paired
                       if all(outcomes[item.id, name]["provider_status"] == "success"
                              for name in (model, policies["Experimental ML"](item)))]
            differences.append(dict(baseline=model, accuracy_n=len(accuracy), latency_n=len(latency),
                                    accuracy_delta=mean(accuracy) if accuracy else None, accuracy_ci=bootstrap(accuracy),
                                    latency_delta_ms=mean(latency) if latency else None, latency_ci_ms=bootstrap(latency)))
    with (OUTPUT / "raw-results.jsonl").open("w", encoding="utf-8") as stream:
        stream.writelines(json.dumps(row) + "\n" for row in rows)
    samples = [reading for row in rows for reading in row["thermal"]]
    publish(OUTPUT / "thermal-summary.json", dict(observations=len(samples),
            peak_c=max((reading.get("temperature_c", 0) for reading in samples), default=None),
            throttled=sum(reading.get("throttled", False) for reading in samples),
            monitoring_errors=sum("monitor_error" in reading for reading in samples)))
    publish(OUTPUT / "classifier-results.json", dict(labels=list(LABELS), classifiers=classifications))
    probes = OUTPUT / "probe-summary.json"
    summaries = json.loads(probes.read_text(encoding="utf-8")) if probes.exists() else {}
    limitations = [
        "Strict success counts truncated, unparseable and provider failures as unsuccessful on the same paired cohort.",
        "Accuracy uses only questions reliably scored on all three models. Offline model-call latency excludes gateway processing.",
        "Oracle uses observed answers and is a theoretical reference. Unresolved labels require three reliably incorrect answers.",
        "The classifier trained on 78 reliably labeled questions with no Unresolved examples. Confidence is uncalibrated.",
    ]
    for name in ("Live routing", "Cache correctness", "Cascading", "Cold and warm residency"):
        if not summaries.get(name):
            limitations.append(f"{name} probes are pending.")
    if len(paired) < len(held):
        limitations.append("Early balanced tranches are descriptive. They do not establish full-cohort performance.")
    cache = summaries.get("Cache correctness")
    if cache:
        hits = cache["exact_hits"] + cache["semantic_hits"]
        cache["avoided_model_calls"] = hits
        for key, numerator, denominator in (
            ("exact_hit_pct", cache["exact_hits"], cache["samples"]),
            ("semantic_hit_pct", cache["semantic_hits"], cache["samples"]),
            ("correct_reuse_pct_of_hits", cache["correct_reuses"], hits),
            ("false_reuse_pct_of_hits", cache["false_reuses"], hits),
            ("unsafe_rejection_pct", cache["unsafe_rejections"], cache["unsafe_probes"]),
        ):
            cache[key] = 100 * numerator / denominator if denominator else None
        detail = OUTPUT / "cache-probes.jsonl"
        if detail.exists():
            probes = [json.loads(line) for line in detail.read_text(encoding="utf-8").splitlines()]
            repeated = [r for r in probes if r["group"] == "cache_off"]
            matched = [r for r in probes if r["group"] == "cache" and
                       any(r["prompt"] == off["prompt"] for off in repeated)]
            if matched:
                cache["matched_repeats_per_arm"] = len(matched)
                for name, cohort in (("enabled", matched), ("disabled", repeated)):
                    cache[f"repeats_{name}_calls"] = sum(r["attempts"] for r in cohort)
                    cache[f"repeats_{name}_mean_client_ms"] = mean(r["client_ms"] for r in cohort)
                    cache[f"repeats_{name}_observed_tokens"] = sum(r["observed_tokens"] for r in cohort if r["observed_tokens"] is not None)
            for name in ("cache_lookup_ms", "embedding_duration_ms"):
                measured = [r[name] for r in probes if r["group"] == "cache" and r.get(name) is not None]
                cache[f"{name}_samples"] = len(measured)
                cache[f"median_{name}"] = median(measured) if measured else None
    artifact = dict(schema=1, fingerprint=manifest["fingerprint"],
                    complete=len(rows) == len(held) * len(MODELS),
                    scheduled_generations=len(held) * len(MODELS), completed_generations=len(rows),
                    samples=len(paired), reliable_samples=len(reliable), labels=[label.title() for label in LABELS],
                    paired_sources=Counter(item.dataset for item in paired),
                    fixed_coverage={model: summarize([row for row in rows if row["model"] == model], [])
                                    for model in MODELS},
                    rows=comparisons, classifiers=classifications, differences=differences,
                    limitations=limitations, probes=summaries)
    publish(OUTPUT / "routing-results.json", artifact)
    print(json.dumps({key: artifact[key] for key in
                      ("complete", "completed_generations", "samples", "reliable_samples", "differences")}, indent=2))
