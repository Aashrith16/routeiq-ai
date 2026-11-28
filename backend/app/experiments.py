"""Allowlisted historical experiments without live generation or inferred pairings."""
import json
import sqlite3
from collections import defaultdict
from contextlib import closing

from .config import MODELS, ROOT
from .reports import benchmark_reports


def paired_results(data):
    source = data / "day5" / "raw-results.jsonl"
    manifest = data / "day5" / "manifest.json"
    if not source.is_file() or not manifest.is_file():
        return []
    fingerprint = json.loads(manifest.read_text(encoding="utf-8"))["fingerprint"]
    groups = defaultdict(dict)
    duplicates = set()
    for line in source.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if row["fingerprint"] != fingerprint or row["model"] not in MODELS:
            continue
        key = (row["id"], row["dataset"])
        if row["model"] in groups[key]:
            duplicates.add(key)
        groups[key][row["model"]] = row
    return [dict(question_id=question, dataset=dataset, fingerprint=fingerprint, results=[
        dict(model=model, status=rows[model]["outcome"], response=rows[model].get("response"),
             metrics={key: rows[model].get(key) for key in (
                 "latency_ms", "load_ms", "generation_ms", "input_tokens", "output_tokens", "done_reason")},
             scoring={"method": "frozen_day5_scorer", "matched": rows[model].get("correct")})
        for model in MODELS])
        for (question, dataset), rows in sorted(groups.items()) if
        (question, dataset) not in duplicates and set(rows) == set(MODELS)]


def observed_probe(path, interface):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("""SELECT request_id, timestamp, requested_model, latency_ms, status, routing_json
                             FROM requests ORDER BY timestamp LIMIT 100""").fetchall()
    results = []
    verified_path = path.parent / "live-verification.json"
    verified = {}
    if interface == "day7" and verified_path.is_file():
        document = json.loads(verified_path.read_text(encoding="utf-8"))
        verified = (document.get("live") or {}).get("body") or {}
    for request_id, timestamp, model, latency, status, encoded in rows:
        metadata = json.loads(encoded or "{}")
        if interface == "day7" and metadata.get("routing_strategy") != "resource_aware":
            continue
        if interface == "day8" and (metadata.get("delivery") or {}).get("interface") != "compatible":
            continue
        results.append(dict(timestamp=timestamp, model=metadata.get("selected_model") or model, status=status,
                            response=verified.get("response") if verified.get("request_id") == request_id else None,
                            metrics=dict(latency_ms=latency, output_tokens=metadata.get("live_output_tokens"),
                                                       cache_status=metadata.get("cache_status"))))
    return results


def recorded_experiments(data=ROOT / "data"):
    reports = [report.model_dump() for report in benchmark_reports(data) if report.id in
               {"day1", "day2", "day3", "held-out"}]
    return {"aggregates": reports, "held_out_pairs": paired_results(data),
            "probes": [dict(id=day, name=name, split="Local integration probe",
                            rows=observed_probe(data / day / "gateway.sqlite3", day))
                       for day, name in (("day7", "Day 7 guarded request"), ("day8", "Day 8 SDK attempt"))]}
