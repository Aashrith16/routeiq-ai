"""Fetch a small public sample and run a sequential local inference pilot."""

import argparse
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from statistics import mean
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import uuid4

SOURCES = (
    ("cais/mmlu", "abstract_algebra", 2),
    ("cais/mmlu", "us_foreign_policy", 2),
    ("cais/mmlu", "high_school_computer_science", 2),
    ("openai/gsm8k", "main", 6),
)
LETTERS = "ABCD"
NUMBER = r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"


def extract_answer(dataset, response):
    if dataset == "cais/mmlu":
        text = response.replace("**", "").strip()
        direct = re.fullmatch(r"(?:option\s+)?\(?([A-D])\)?[.)]?", text, re.I)
        if direct:
            return direct[1].upper()
        explicit = re.findall(
            r"(?im)^\s*(?:(?:the\s+)?(?:correct\s+|final\s+)?(?:answer|option)\s*(?:is\s*:?|:)\s*)"
            r"(?:option\s+)?\(?([A-D])\)?(?:[.):]\s+[^\n]+|[.)]?)\s*$", text,
        )
        options = re.findall(r"(?m)^\s*([A-D])[.)]\s+\S", text)
        labels = {letter.upper() for letter in (explicit or options)}
        return next(iter(labels)) if len(labels) == 1 else None
    text = response.replace("**", "").strip()
    def normalize(value):
        return str(Decimal(value.replace(",", "")).normalize())

    if "####" in text:
        marked = re.search(rf"####\s*\$?({NUMBER})\.?\s*$", text)
        return normalize(marked[1]) if marked and text.count("####") == 1 else None
    final = text.splitlines()[-1].strip() if text else ""
    boxed = re.findall(rf"\\boxed\{{\s*\$?({NUMBER})\s*\}}", final)
    if len(boxed) == 1:
        return normalize(boxed[0])
    marked = re.fullmatch(rf"(?:final answer\s*:\s*)?\$?({NUMBER})\.?\s*", final, re.I)
    if marked and (final == text or final.lower().startswith("final answer")):
        return normalize(marked[1])
    conclusion = re.match(r"^(?:so|therefore|thus|hence),\s+|^(?:the\s+)?(?:final\s+)?answer\s+is\s+", final, re.I)
    if conclusion:
        numbers = re.findall(NUMBER, final)
        terminal = re.search(rf"(?<![\w.])({NUMBER})(?:\s+[A-Za-z]{{1,20}}){{0,4}}[.!]\s*$", final)
        if len(numbers) == 1 and terminal:
            return normalize(terminal[1])
    return None


def fetch_sample():
    sample = []
    for dataset, config, count in SOURCES:
        params = urlencode(dict(dataset=dataset, config=config, split="test", offset=0, length=count))
        with urlopen(f"https://datasets-server.huggingface.co/rows?{params}", timeout=45) as response:
            rows = json.load(response)["rows"]
        if [item["row_idx"] for item in rows] != list(range(count)):
            raise ValueError(f"Unexpected rows for {dataset}/{config}")
        for item in rows:
            row = item["row"]
            question = row["question"]
            if dataset == "cais/mmlu":
                options = "\n".join(f"{key}. {choice}" for key, choice in zip(LETTERS, row["choices"], strict=True))
                prompt = f"Choose the correct option. Reply with just A, B, C, or D.\n\n{question}\n{options}"
                expected = LETTERS[row["answer"]]
            else:
                prompt = f"Solve the problem. End your response with a line in the format #### <number>.\n\n{question}"
                expected = extract_answer(dataset, row["answer"])
                if expected is None:
                    raise ValueError("GSM8K source answer is missing its numeric marker")
            sample.append(dict(dataset=dataset, config=config, split="test", row_index=item["row_idx"],
                               original=row, prompt=prompt, expected=expected))
    return sample


def run(sample_path, output):
    from backend.app.config import MODELS, Settings
    from backend.app.inference import OllamaProvider, ProviderError

    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    settings = Settings.from_env().model_copy(update={"context_size": 2048, "max_tokens": 256, "temperature": 0.0})
    provider = OllamaProvider(settings)
    output.parent.mkdir(parents=True, exist_ok=True)
    elapsed = 0.0
    failed = False
    try:
        missing = set(MODELS) - provider.installed()
        if missing:
            raise RuntimeError(f"Models missing: {sorted(missing)}")
        with output.open("x", encoding="utf-8") as stream:
            def save(row):
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
                stream.flush()

            save({"phase": "settings", "sample": str(sample_path), "context_size": settings.context_size,
                  "max_tokens": settings.max_tokens, "temperature": settings.temperature, "timeout": settings.timeout})
            for model in MODELS:
                for item in [None, *sample]:
                    started = perf_counter()
                    row = {
                        "request_id": uuid4().hex,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "requested_model": model,
                        "phase": "warmup" if item is None else "scored",
                    }
                    if item is not None:
                        row.update({key: item[key] for key in ("dataset", "config", "split", "row_index", "expected")})
                    prompt = item["prompt"] if item else "Reply with the word ready."
                    try:
                        content, telemetry = provider.chat(model, prompt)
                        row.update(telemetry.model_dump(), status="success", response=content)
                        if item is not None:
                            answer = extract_answer(item["dataset"], content)
                            row.update(extracted=answer, correct=answer == item["expected"])
                    except ProviderError as exc:
                        row.update(status="failure", error_code=exc.code, error_message=str(exc))
                        failed = True
                    row["latency_ms"] = (perf_counter() - started) * 1000
                    elapsed += row["latency_ms"]
                    save(row)
                print(f"Saved {model} warmup and {len(sample)} scored attempts", flush=True)
            save({"phase": "complete", "total_attempt_latency_ms": elapsed})
    finally:
        provider.close()
    summarize(output)
    return int(failed)


def summarize(output):
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    for model in dict.fromkeys(row["requested_model"] for row in rows if "requested_model" in row):
        model_rows = [row for row in rows if row.get("requested_model") == model]
        warmup = [row for row in model_rows if row["phase"] == "warmup"]
        scored = [row for row in model_rows if row["phase"] == "scored"]
        successes = [row for row in scored if row["status"] == "success"]
        print(f"{model} | warmup load ms {[row.get('load_ms') for row in warmup]}")
        for dataset in dict.fromkeys(row["dataset"] for row in scored):
            task = [row for row in scored if row["dataset"] == dataset]
            evaluated = [row for row in task if row["status"] == "success"]
            print(f"  {dataset}: {sum(row['correct'] for row in evaluated)}/{len(evaluated)} evaluated correctly, "
                  f"{len(task) - len(evaluated)} errors")
        if successes:
            latency = mean(row["latency_ms"] for row in successes)
            load = [row["load_ms"] for row in successes if row.get("load_ms") is not None]
            speeds = [row["tokens_per_second"] for row in successes if row.get("tokens_per_second") is not None]
            print(f"  mean scored wall latency {latency:.1f} ms; ~{latency / 60:.1f} min per 1,000 at this mix")
            if load:
                print(f"  mean scored load {mean(load):.1f} ms")
            if speeds:
                print(f"  mean scored generation throughput {mean(speeds):.1f} tokens/s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=Path("data/pilot-sample.json"))
    parser.add_argument("--output", type=Path, default=Path("data/pilot-results.jsonl"))
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--fetch", action="store_true")
    action.add_argument("--summarize", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        sample = fetch_sample()
        args.sample.parent.mkdir(parents=True, exist_ok=True)
        with args.sample.open("x", encoding="utf-8") as stream:
            json.dump(sample, stream, ensure_ascii=False, indent=2)
        print(f"Saved {len(sample)} original test rows to {args.sample}")
        return 0
    if args.summarize:
        summarize(args.output)
        return 0
    return run(args.sample, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
