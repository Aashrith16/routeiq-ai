"""Run small, thermally guarded Day 3 cache and gateway measurements."""

import argparse
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

import httpx

from backend.app.cache import public_intent
from benchmarks.thermal import ThermalGuard

CALIBRATION = (
    ("What is SQLite?", "Explain what SQLite is.", True),
    ("What is DNS?", "Give me a definition of DNS.", True),
    ("Define HTTPS.", "What is the meaning of HTTPS?", True),
    ("What is HTTP?", "What is HTTPS?", False),
    ("What is DNS?", "What is not DNS?", False),
    ("What is SQLite?", "What is SQLite 3?", False),
    ("What is SQLite?", "What is SQLite? Respond in JSON.", False),
)


def calibrate():
    from backend.ml.features import encode, load_encoder

    encoder = load_encoder()
    result = []
    for left, right, equivalent in CALIBRATION:
        vectors = encode(encoder, [left, right])
        intent = public_intent(left)
        compatible = intent is not None and intent == public_intent(right)
        result.append(dict(left=left, right=right, equivalent=equivalent,
                           compatible=compatible, cosine=float(vectors[0] @ vectors[1])))
    print(json.dumps(result, indent=2))
    return result


def run(base, output):
    guard = ThermalGuard(batch=8, pause=10)
    with httpx.Client(base_url=base, timeout=150, trust_env=False) as client, output.open("x", encoding="utf-8") as stream:
        def write(row):
            stream.write(json.dumps(row, ensure_ascii=True) + "\n")
            stream.flush()

        def chat(label, prompt, **options):
            guard.before_request()
            payload = {"model": "auto", "prompt": prompt} | options
            started = perf_counter()
            response = client.post("/api/v1/chat", json=payload)
            body = response.json()
            row = dict(case=label, status=response.status_code, client_wall_ms=(perf_counter() - started) * 1000,
                       request=payload, response=body, server_timing=response.headers.get("Server-Timing"))
            write(row)
            print(label, response.status_code, body.get("selected_model"), body.get("cache_status"),
                  body.get("attempt_count"), round(row["client_wall_ms"], 1), flush=True)
            if body.get("error", {}).get("code") == "gpu_safety_stop":
                raise RuntimeError("Gateway stopped for GPU cooling. Check the GPU before resuming.")
            return row

        write({"case": "startup", "health": client.get("/health").json(),
               "router": client.get("/api/v1/router/info").json()["status"]})
        workload = "What is binary search? Give a one-sentence definition."
        for label, options in (
            ("fixed_3b", {"model": "qwen2.5:3b"}),
            ("fixed_7b", {"model": "qwen2.5:7b"}),
            ("day2_reference", {"strategy": "day2_reference"}),
            ("refined", {}),
        ):
            chat(f"{label}_first", workload, **options)
            chat(f"{label}_repeat", workload, **options)

        seed = "What is RAM?"
        chat("cache_seed", seed, cache="semantic")
        chat("cache_exact", seed, cache="semantic")
        chat("cache_paraphrase", "Explain what RAM is.", cache="semantic")
        chat("cache_number", "What is RAM with 8 GB?", cache="semantic")
        chat("cache_negation", "What is not RAM?", cache="semantic")
        chat("cache_format", "What is RAM? Answer in JSON.", cache="semantic")
        chat("cache_unit", "What is RAM measured in MB?", cache="semantic")
        chat("cache_identifier", "What is RAM_CACHE?", cache="semantic")
        chat("cache_date", "What is RAM in 2026?", cache="semantic")

        arithmetic = "A desk has 5 drawers holding 4 pens each. How many pens are there?"
        chat("refined_integer", arithmetic, expected_format="integer")
        chat("refined_cascade", arithmetic, expected_format="integer", cascade=True)
        prompt = 'Return a JSON object representing the status of a successful request, with value "ok".'
        for cascade in (False, True):
            chat(f"manual_1_5_cascade_{cascade}", prompt, model="qwen2.5:1.5b",
                 expected_format="json_object", required_fields=["status"], cascade=cascade)

        write(dict(case="complete", stats=client.get("/api/v1/cache/stats").json(),
                   model_metrics=client.get("/api/v1/metrics/models").json(), peak_sampled_temp=guard.peak))


def summarize(output):
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        case = row["case"]
        if "response" not in row:
            continue
        body = row["response"]
        print(case, row["status"], body.get("responding_model"), body.get("cache_status"),
              body.get("cache_similarity"), body.get("attempt_count"), body.get("load_ms"),
              round(row["client_wall_ms"], 1), body.get("live_total_tokens"))
    cached = [row for row in rows if row.get("response", {}).get("cache_status") in {"exact_hit", "semantic_hit"}]
    if cached:
        print(f"Mean cache-hit client wall latency: {mean(row['client_wall_ms'] for row in cached):.1f} ms")
    cache_cases = [row for row in rows if row["case"].startswith("cache_")]
    negatives = [row for row in cache_cases if row["case"] not in {"cache_seed", "cache_exact", "cache_paraphrase"}]
    false_reuses = sum(row in cached for row in negatives)
    stored = [row["response"].get("response") for row in cache_cases
              if row.get("response", {}).get("cache_status") == "miss"
              and row["response"].get("done_reason") == "stop"]
    if cache_cases:
        matching = sum(row["response"].get("response") in stored for row in cached)
        print(f"Cache hits {len(cached)}/{len(cache_cases)}, false reuse {false_reuses}/{len(negatives)}, "
              f"matching completed seed responses {matching}/{len(cached)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("calibrate", "live", "summarize"))
    parser.add_argument("--base", default="http://127.0.0.1:8768")
    parser.add_argument("--output", type=Path, default=Path("data/day3/live.jsonl"))
    args = parser.parse_args()
    if args.action == "calibrate":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        rows = calibrate()
        args.output.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    elif args.action == "live":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        run(args.base, args.output)
    else:
        summarize(args.output)


if __name__ == "__main__":
    main()
