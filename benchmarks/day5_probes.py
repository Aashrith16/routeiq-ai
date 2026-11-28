"""Run predeclared live gateway, residency, cache and format probes."""
import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import OllamaProvider
from backend.app.main import create_app
from benchmarks.day5 import GENERATION, OUTPUT, THERMAL, Monitor, digest, json_read, publish

LIVE = (
    ("Multiply 17 by 6. Reply with only the integer.", 102),
    ("A box held 37 pencils and 12 were removed. Reply only with the number left.", 25),
)
CACHE = (
    ("TCP", r"transmission control protocol|connection.oriented|reliable"),
    ("mitosis", r"divi[ds]|daughter cells"),
    ("photosynthesis", r"light|sunlight"),
    ("binary search", r"sorted"),
)
FORMATS = (
    ('Create an object with top-level key status and value "ok".', ["status"], {"status": "ok"}),
    ('Represent 14 + 23 as the numeric value of top-level key total.', ["total"], {"total": 37}),
    ('Return the English word for the color of a clear daytime sky under key color.', ["color"], {"color": "blue"}),
)


def cache_summary(rows):
    hits = [r for r in rows if r["cache_status"] in ("exact_hit", "semantic_hit")]
    equivalent = [r for r in rows if r["expected_reuse"]]
    unsafe = [r for r in rows if not r["expected_reuse"]]
    return dict(samples=len(rows), exact_hits=sum(r["cache_status"] == "exact_hit" for r in hits),
                semantic_hits=sum(r["cache_status"] == "semantic_hit" for r in hits),
                equivalent_misses=sum(r not in hits for r in equivalent),
                correct_reuses=sum(r["classification"] == "correct_reuse" for r in hits),
                false_reuses=sum(r["classification"] == "false_reuse" for r in hits),
                unsafe_rejections=sum(r not in hits for r in unsafe),
                unsafe_probes=len(unsafe), eligible_equivalents=len(equivalent),
                newly_consumed_tokens=sum(r["observed_tokens"] for r in rows if r["observed_tokens"] is not None),
                model_calls=sum(r["attempts"] for r in rows),
                median_hit_client_ms=median(r["client_ms"] for r in hits) if hits else None)


def cascade_summary(rows):
    return {mode: dict(samples=len(group), initial_success=sum(r["initial_success"] for r in group),
                       final_success=sum(r["http"] == 200 for r in group),
                       factual_success=sum(r["correct"] is True for r in group),
                       escalated=sum(r["attempts"] > 1 for r in group),
                       attempts=sum(r["attempts"] for r in group),
                       exhausted=sum(r["http"] != 200 and r["attempts"] == len(MODELS) for r in group),
                       observed_tokens=sum(r["observed_tokens"] for r in group if r["observed_tokens"] is not None),
                       mean_gateway_ms=mean(r["gateway_ms"] for r in group if r["gateway_ms"] is not None)
                       if any(r["gateway_ms"] is not None for r in group) else None)
            for mode in sorted({r["mode"] for r in rows})
            if (group := [r for r in rows if r["mode"] == mode])}


def run(stage):
    import re
    path = OUTPUT / f"{stage}-probes.jsonl"
    if path.exists():
        raise RuntimeError("Retain this probe run. Move it aside before starting a new isolated run.")
    manifest = json_read(OUTPUT / "manifest.json")
    config = manifest["configuration"]
    if digest(Path("backend/app/main.py")) != config["revisions"]["backend/app/main.py"]:
        raise RuntimeError("Gateway source differs from frozen configuration")
    settings = Settings(
        **GENERATION, **config["cache"], max_tokens=128, gpu_guard=True, database=OUTPUT / f"{stage}-probes.sqlite3")
    if settings.database.exists():
        raise RuntimeError("Use a fresh isolated gateway database")
    provider = OllamaProvider(settings)
    guard = Monitor(**(THERMAL | {"limit": 70, "cool_to": 66, "batch": 4, "pause": 12}))
    summary_path = OUTPUT / "probe-summary.json"
    summary = json_read(summary_path) if summary_path.exists() else {}
    rows = []
    publish(OUTPUT / f"{stage}-probe-manifest.json", dict(
        script_sha256=digest(Path(__file__)), reference_fingerprint=manifest["fingerprint"],
        settings=settings.model_dump(include={"max_tokens", "context_size", "temperature", "cache_similarity",
                                               "cache_ttl", "gpu_guard"}),
        plan={"cache": CACHE, "cascade": FORMATS, "live": LIVE}[stage],
        start_below_c=70, cool_to_c=66, stop_c=85, sampling_interval_s=1,
    ))

    def resident():
        return {item["name"] for item in provider.request("GET", "/api/ps")["models"]}

    try:
        if resident():
            raise RuntimeError("Ollama must be idle before starting probes")
        with path.open("x", encoding="utf-8") as log, TestClient(create_app(settings)) as client:
            def call(group, prompt, options, **metadata):
                guard.before_request()
                before = sorted(resident())
                with guard.observe() as thermal:
                    start = perf_counter()
                    result = client.post("/api/v1/chat", json={"prompt": prompt, "fallback": False} | options)
                    client_ms = (perf_counter() - start) * 1000
                body = result.json()
                request_id = body.get("request_id") or body.get("error", {}).get("request_id")
                trace = client.get(f"/api/v1/metrics/requests/{request_id}").json() if request_id else {}
                record = trace.get("request", body)
                attempts = trace.get("attempts", [])
                if not attempts and body.get("attempt_count", 0):
                    raise RuntimeError("Missing expected attempt telemetry")
                row = dict(group=group, prompt=prompt, request=options, http=result.status_code,
                           response=body.get("response"), provider_error=body.get("error"), request_id=request_id,
                           resident_before=before, client_ms=client_ms, gateway_ms=record.get("latency_ms"),
                           thermal=thermal, attempt_records=attempts, attempts=len(attempts),
                           observed_tokens=record.get("live_total_tokens"), initial_success=bool(
                               attempts and attempts[0]["status"] == "success"),
                           cache_status=record.get("cache_status"), **metadata)
                for key in ("selected_model", "responding_model", "routing_duration_ms", "load_ms",
                            "prompt_eval_ms", "generation_ms", "embedding_duration_ms", "cache_lookup_ms"):
                    row[key] = record.get(key)
                if "expected_value" in row:
                    try:
                        row["correct"] = json.loads(row["response"]) == row["expected_value"]
                    except (TypeError, ValueError):
                        row["correct"] = False
                if "expected_reuse" in row:
                    hit = row["cache_status"] in {"exact_hit", "semantic_hit"}
                    appropriate = row["expected_reuse"] and bool(re.search(row["rubric"], row["response"] or "", re.I))
                    row["classification"] = ("correct_reuse" if appropriate else "false_reuse") if hit else "no_reuse"
                log.write(json.dumps(row) + "\n")
                log.flush()
                rows.append(row)
                print(group, metadata.get("mode"), result.status_code, round(client_ms, 1), flush=True)
                guard.check(thermal)
                if (row["provider_error"] or {}).get("code") == "gpu_safety_stop":
                    raise RuntimeError("Gateway stopped for cooling")
                return row

            if stage == "live":
                for model in MODELS:
                    for prompt, answer in LIVE:
                        for active in resident():
                            provider.request("POST", "/api/generate", json={"model": active, "keep_alive": 0})
                        if resident():
                            raise RuntimeError("Cannot verify cold model residency")
                        for condition in ("cold", "warm"):
                            row = call("residency", prompt, {"model": model}, condition=condition,
                                       expected_value=answer, mode=model)
                            if (model in row["resident_before"]) != (condition == "warm"):
                                raise RuntimeError("Unexpected model residency")
                for prompt, answer in LIVE:
                    call("live", prompt, {"model": "auto"}, expected_value=answer, mode="Experimental ML")
            if stage == "cascade":
                for prompt, fields, expected in FORMATS:
                    for mode, model in (("off", MODELS[0]), ("on", MODELS[0]), ("stronger", MODELS[-1])):
                        call("cascade", prompt, {"model": model, "cascade": mode == "on",
                             "expected_format": "json_object", "required_fields": fields}, expected_value=expected, mode=mode)
            if stage == "cache":
                for topic, rubric in CACHE:
                    seed = f"What is {topic}?"
                    call("cache_seed", seed, {"model": MODELS[0], "cache": "semantic"})
                    workload = (
                        (seed, True), (f"Define {topic}.", True), (f"Explain what {topic} is.", True),
                        (f"What is not {topic}?", False), (f"What is {topic} in 2019?", False),
                        (f"What is {topic} at 50 ms?", False), (f"What is {topic}_v2?", False),
                        (f"What is {topic}? Answer in JSON.", False),
                        (f"How is {topic} different from UDP?", False), (f"What is {topic} at 5 km?", False),
                    )
                    for prompt, expected in workload:
                        call("cache", prompt, {"model": MODELS[0], "cache": "semantic"},
                             expected_reuse=expected, rubric=rubric)
                    call("cache_off", seed, {"model": MODELS[0]})
    finally:
        provider.close()
        if rows:
            if stage == "cache":
                summary["Cache correctness"] = cache_summary([r for r in rows if r["group"] == "cache"])
            if stage == "cascade":
                summary["Cascading"] = cascade_summary([r for r in rows if r["group"] == "cascade"])
            if stage == "live":
                for title, group in (("Live routing", ("live",)), ("Cold and warm residency", ("residency",))):
                    summary[title] = [
                        {key: r[key] for key in ("mode", "client_ms", "gateway_ms", "condition",
                                                 "routing_duration_ms", "load_ms", "generation_ms",
                                                 "prompt_eval_ms", "responding_model", "observed_tokens", "correct") if key in r}
                        for r in rows if r["group"] in group
                    ]
            publish(OUTPUT / "probe-summary.json", summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["cache", "cascade", "live"])
    run(parser.parse_args().stage)

