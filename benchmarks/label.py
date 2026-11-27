"""Resume model-major benchmark generation with one SQLite record per attempt."""

import argparse
import hashlib
import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from time import perf_counter, sleep

from backend.app.config import MODELS, Settings
from backend.app.inference import OllamaProvider, ProviderError
from backend.ml.dataset import DATA, GSM, SEED, prompt_for, read_questions
from benchmarks.pilot import extract_answer
from benchmarks.thermal import ThermalGuard

BUDGETS = {"cais/mmlu": 32, GSM: 512}
LABELS = ("easy", "medium", "hard", "unresolved")
SCORING_VERSION = 2


def score_outcome(item, row):
    parsed = extract_answer(item.dataset, row["response"])
    gold = extract_answer(item.dataset, item.answer)
    return dict(parsed=parsed, correct=parsed is not None and parsed == gold,
                parse_failure=parsed is None, scoring_version=SCORING_VERSION)


def complexity(outcomes):
    if set(outcomes) != set(MODELS) or any(type(value) is not bool for value in outcomes.values()):
        return None
    return next((label for model, label in zip(MODELS, LABELS) if outcomes[model]), LABELS[-1])


def selected_questions(questions, stage, train_limit=None, validation_limit=None):
    train = [item for item in questions if item.split == "train"]
    validation = [item for item in questions if item.split == "validation"]
    if stage == "dev":
        return [item for item in train if item.dataset == GSM][:25] + [item for item in train if item.dataset != GSM][:25]
    if stage == "initial":
        # Preserve the development rows in the first training tranche.
        dev = selected_questions(questions, "dev")
        dev_ids = {item.id for item in dev}
        return (dev + [item for item in train if item.id not in dev_ids])[:train_limit or 100] + validation[:validation_limit or 50]
    return train + validation


def open_results():
    connection = sqlite3.connect(DATA / "inference.sqlite3")
    connection.execute("PRAGMA journal_mode=WAL")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS config(fingerprint TEXT PRIMARY KEY, body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outcomes(
            id TEXT NOT NULL, model TEXT NOT NULL, attempt INTEGER NOT NULL,
            status TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(id, model, attempt)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_scored_outcome
          ON outcomes(id, model) WHERE status = 'success';
    """)
    return connection


def config_for(provider):
    tags = provider.request("GET", "/api/tags")["models"]
    digests = {item["name"]: item.get("digest") for item in tags if item["name"] in MODELS}
    if set(digests) != set(MODELS) or not all(digests.values()):
        raise RuntimeError("Ollama did not report all three model digests")
    config = {
        "dataset_sha256": hashlib.sha256((DATA / "questions.jsonl").read_bytes()).hexdigest(),
        "model_digests": digests, "ollama_version": provider.request("GET", "/api/version").get("version"),
        "context_size": 2048, "budgets": BUDGETS, "temperature": 0,
        "seed": SEED, "keep_alive": "5m", "prompt_scoring_version": 1,
    }
    encoded = json.dumps(config, sort_keys=True)
    return hashlib.sha256(encoded.encode()).hexdigest(), encoded


def summarize(connection, questions):
    allowed = {item.id: item for item in questions}
    counters = Counter()
    outcomes = {}
    for identifier, model, status, body in connection.execute("SELECT id,model,status,body FROM outcomes"):
        if identifier not in allowed:
            continue
        row = json.loads(body)
        counters[status] += 1
        if status == "success":
            row.update(score_outcome(allowed[identifier], row))
            counters["parse_failures"] += row["parse_failure"]
            counters["truncated"] += row["truncated"]
            outcomes.setdefault(identifier, {})[model] = row["correct"]
    classes = Counter(f"{allowed[key].split}/{label}" for key, values in outcomes.items() if (label := complexity(values)))
    print(json.dumps({"attempts": counters, "classes": classes}, sort_keys=True), flush=True)


def run(stage, train_limit=None, validation_limit=None, guard=None):
    questions = selected_questions(read_questions(), stage, train_limit, validation_limit)
    lock = DATA / "inference.lock"
    settings = Settings.from_env().model_copy(update={"context_size": 2048, "temperature": 0.0})
    with lock.open("x") as stream:
        stream.write(str(os.getpid()))
    provider = None
    try:
        provider = OllamaProvider(settings)
        fingerprint, config = config_for(provider)
        with closing(open_results()) as connection:
            existing = connection.execute("SELECT fingerprint FROM config").fetchall()
            if existing and existing != [(fingerprint,)]:
                raise RuntimeError("Incompatible generation configuration. Use a fresh inference database.")
            with connection:
                connection.execute("INSERT OR IGNORE INTO config VALUES (?,?)", (fingerprint, config))
            for model in MODELS:
                for number, item in enumerate(questions, 1):
                    previous = connection.execute(
                        "SELECT COUNT(*), MAX(status='success') FROM outcomes WHERE id=? AND model=?",
                        (item.id, model),
                    ).fetchone()
                    if previous[1]:
                        continue
                    provider.settings = settings.model_copy(update={"max_tokens": BUDGETS[item.dataset]})
                    for attempt in range(previous[0] + 1, previous[0] + 3):
                        if guard is not None:
                            guard.before_request()
                        row = dict(timestamp=datetime.now(timezone.utc).isoformat(), fingerprint=fingerprint,
                                   output_limit=BUDGETS[item.dataset])
                        started = perf_counter()
                        try:
                            response, telemetry = provider.chat(model, prompt_for(item), keep_alive="5m", seed=SEED)
                            elapsed = (perf_counter() - started) * 1000
                            row.update(telemetry.model_dump(), status="success", response=response,
                                       latency_ms=elapsed, truncated=telemetry.done_reason == "length")
                            row.update(score_outcome(item, row))
                        except ProviderError as exc:
                            row.update(status="failure", error_code=exc.code, error_message=str(exc),
                                       latency_ms=(perf_counter() - started) * 1000)
                        with connection:
                            connection.execute("INSERT INTO outcomes VALUES (?,?,?,?,?)",
                                               (item.id, model, attempt, row["status"], json.dumps(row)))
                        if row["status"] == "success":
                            break
                        print(f"{model} / {item.id} attempt {attempt}: {row['error_code']}", flush=True)
                        if row["error_code"] not in {"ollama_unreachable", "ollama_timeout", "ollama_error"}:
                            raise RuntimeError(f"Labeling stopped on provider error {row['error_code']}")
                        sleep(1)
                    if number % 10 == 0 or number == len(questions):
                        print(f"{model}: {number}/{len(questions)}", flush=True)
            summarize(connection, questions)
    finally:
        if guard is not None:
            print(f"Peak sampled GPU temperature: {guard.peak} C", flush=True)
        try:
            if provider is not None:
                provider.close()
        finally:
            lock.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("dev", "initial", "expand", "status", "rescore"))
    parser.add_argument("--train-limit", type=int)
    parser.add_argument("--validation-limit", type=int)
    parser.add_argument("--thermal-limit", type=int, default=80)
    parser.add_argument("--cool-to", type=int, default=72)
    parser.add_argument("--cooling-interval", type=int, default=5)
    parser.add_argument("--max-cooling-wait", type=int, default=45)
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--batch-pause", type=int, default=12)
    args = parser.parse_args()
    if any(value is not None and value < 1 for value in (args.train_limit, args.validation_limit)):
        parser.error("Limits must be positive")
    if args.stage != "initial" and (args.train_limit is not None or args.validation_limit is not None):
        parser.error("Limits are only accepted for the initial stage")
    if args.stage in {"status", "rescore"}:
        with closing(open_results()) as connection:
            questions = read_questions()
            if args.stage == "rescore":
                by_id = {item.id: item for item in questions}
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    rows = connection.execute("SELECT id,model,attempt,body FROM outcomes WHERE status='success'").fetchall()
                    for identifier, model, attempt, body in rows:
                        row = json.loads(body)
                        row.update(score_outcome(by_id[identifier], row))
                        connection.execute("UPDATE outcomes SET body=? WHERE id=? AND model=? AND attempt=?",
                                           (json.dumps(row), identifier, model, attempt))
            summarize(connection, questions)
    else:
        try:
            guard = ThermalGuard(args.thermal_limit, args.cool_to, args.cooling_interval,
                                 args.max_cooling_wait, args.batch_size, args.batch_pause)
            run(args.stage, args.train_limit, args.validation_limit, guard)
        except KeyboardInterrupt:
            print("Interrupted. Committed rows can be resumed.", flush=True)
            return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
