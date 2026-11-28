"""Expose a fixed catalog of public benchmark summaries without prompt data."""

import json
from statistics import mean
from typing import Literal

from pydantic import BaseModel, Field

from .config import ROOT


class Comparison(BaseModel):
    name: str
    accuracy: float | None = None
    latency_ms: float | None = None
    samples: int
    selections: dict[str, int] = Field(default_factory=dict)
    strict_success: float | None = None
    reliable_samples: int | None = None
    observed_tokens: int | None = None
    load_ms: float | None = None
    condition: str | None = None


class ClassifierReport(BaseModel):
    name: str
    accuracy: float
    macro_f1: float
    weighted_f1: float
    confusion: list[list[int]]


class ProbeTiming(BaseModel):
    mode: str
    condition: str | None = None
    client_ms: float
    gateway_ms: float | None = None
    load_ms: float | None = None
    routing_duration_ms: float | None = None
    observed_tokens: int | None = None
    correct: bool | None = None


class Day5Coverage(BaseModel):
    schema_version: Literal[1] = Field(alias="schema", serialization_alias="schema_version")
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    complete: bool
    scheduled_generations: int = Field(gt=0)
    completed_generations: int = Field(ge=0)
    samples: int = Field(ge=0)
    reliable_samples: int = Field(ge=0)
    rows: list[Comparison]
    classifiers: list[ClassifierReport]
    labels: list[str]
    limitations: list[str]


class ProbeSummary(BaseModel):
    cache: dict[str, float | None] = Field(default_factory=dict, validation_alias="Cache correctness")
    cascading: dict[str, dict[str, float | None]] = Field(default_factory=dict, validation_alias="Cascading")
    live: list[ProbeTiming] = Field(default_factory=list, validation_alias="Live routing")
    residency: list[ProbeTiming] = Field(default_factory=list, validation_alias="Cold and warm residency")


class BenchmarkReport(BaseModel):
    id: str
    name: str
    kind: Literal["pilot", "validation", "live_probe", "held_out"]
    methodology: str
    latency_label: str
    samples: int | None = None
    evaluation_status: Literal["partial", "complete"] | None = None
    scheduled_generations: int | None = None
    completed_generations: int | None = None
    reliable_samples: int | None = None
    limitations: list[str] = Field(default_factory=list)
    probes: ProbeSummary | None = None
    rows: list[Comparison] = Field(default_factory=list)
    classifiers: list[ClassifierReport] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)


def json_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def pilot(path):
    rows = [row for row in json_lines(path) if row.get("phase") == "scored"]
    models = sorted({row["requested_model"] for row in rows})
    comparisons = []
    for model in models:
        group = [row for row in rows if row["requested_model"] == model and row["status"] == "success"]
        if group:
            comparisons.append(Comparison(name=model, accuracy=mean(row["correct"] for row in group),
                                          latency_ms=mean(row["latency_ms"] for row in group), samples=len(group),
                                          selections={model: len(group)}, condition="Warm scored requests"))
    return BenchmarkReport(id="day1", name="Day 1 pilot", kind="pilot",
                           methodology="MMLU and GSM8K scored generations. Warmup requests are excluded.",
                           latency_label="Mean recorded model latency",
                           samples=len({(row["dataset"], row["config"], row["row_index"]) for row in rows}),
                           rows=comparisons)


def validation(path, day):
    artifact = json.loads(path.read_text(encoding="utf-8"))
    size = artifact["validation_samples"]
    metrics = artifact["validation_metrics"]
    values = list(metrics["classifier"].items())
    winner = metrics.get("winner", artifact["algorithm"])
    if "majority" in metrics:
        values.append(("Majority baseline", metrics["majority"]))
    values.sort(key=lambda item: item[0] != winner)
    return BenchmarkReport(
        id=f"day{day}", name=f"Day {day} {'audited ' if day == 3 else ''}validation", kind="validation",
        methodology="Offline policy replay on the same validation questions within this run. "
                    "Classification accuracy and answer accuracy measure different outcomes."
                    + (" Ambiguous and truncated outcomes were excluded from supervision." if day == 3 else ""),
        latency_label="Mean recorded model latency", samples=size,
        rows=[Comparison(name=name, accuracy=value["answer_accuracy"], samples=size,
                         latency_ms=value["mean_recorded_model_latency_ms"], selections=value["selection_counts"])
              for name, value in metrics["routing_replay"].items()],
        labels=["Easy", "Medium", "Hard", "Unresolved"],
        classifiers=[ClassifierReport(name=name, accuracy=value["accuracy"], macro_f1=value["macro avg"]["f1-score"],
                                      weighted_f1=value["weighted avg"]["f1-score"], confusion=value["confusion_matrix"])
                     for name, value in values],
    )


def live(data):
    files = (data / "day3" / "live.jsonl", data / "day3" / "recheck.jsonl")
    rows = []
    for path in files:
        if not path.is_file():
            continue
        for row in json_lines(path):
            if row.get("client_wall_ms") is None:
                continue
            body = row.get("response", {})
            load = body.get("load_ms")
            condition = ("Cold 7B" if row["case"] == "isolated_7b_cold" else
                         "Warm 7B" if row["case"] == "isolated_7b_warm" else
                         "Model load observed" if load is not None and load >= 100 else
                         "Resident model" if load is not None else
                         "Cache hit" if body.get("cache_status") in {"exact_hit", "semantic_hit"} else
                         f"HTTP {row['status']}")
            model = body.get("responding_model")
            rows.append(Comparison(name=row["case"], samples=1, latency_ms=row["client_wall_ms"], load_ms=load,
                                   condition=condition, selections={model: 1} if model else {}))
    return BenchmarkReport(id="live", name="Live development probes", kind="live_probe",
                           methodology="Individual Day 3 gateway checks with client-observed wall time. "
                                       "Cooling, model loading and response length can affect these timings.",
                           latency_label="Client wall latency", samples=len(rows), rows=rows)


def held_out(data):
    path = data / "day5" / "routing-results.json"
    if not path.is_file():
        return BenchmarkReport(id="held-out", name="Final held-out evaluation", kind="held_out",
                               methodology="Results are pending. The held-out cohort is reserved for Day 5.",
                               latency_label="Latency")
    artifact = json.loads(path.read_text(encoding="utf-8"))
    coverage = Day5Coverage.model_validate(artifact)
    if (coverage.completed_generations > coverage.scheduled_generations
            or coverage.reliable_samples > coverage.samples
            or coverage.complete != (coverage.completed_generations == coverage.scheduled_generations)):
        raise ValueError("Inconsistent Day 5 coverage")
    return BenchmarkReport(
        id="held-out", name="Day 5 held-out evaluation", kind="held_out",
        methodology="Offline replay on questions generated by all three models within this run.",
        latency_label="Mean recorded model-call latency",
        evaluation_status="complete" if coverage.complete else "partial",
        **coverage.model_dump(include={"scheduled_generations", "completed_generations", "samples",
                                       "reliable_samples", "rows", "classifiers", "labels", "limitations"}),
        probes=ProbeSummary.model_validate(artifact.get("probes", {})),
    )


def benchmark_reports(data=ROOT / "data"):
    results = []
    path = data / "pilot-results.jsonl"
    if path.is_file():
        results.append(pilot(path))
    for day in (2, 3):
        path = data / f"day{day}" / "artifacts" / "router.json"
        if path.is_file():
            results.append(validation(path, day))
    live_report = live(data)
    if live_report.rows:
        results.append(live_report)
    results.append(held_out(data))
    return results
