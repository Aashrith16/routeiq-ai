"""Freeze, run and resume the Day 5 held-out generation workload."""
import argparse
import hashlib
import json
import os
import platform
import random
import sqlite3
from time import sleep, monotonic
from collections import Counter
from contextlib import closing, contextmanager
from importlib.metadata import version
from pathlib import Path
from threading import Event, Thread
from time import perf_counter

from backend.app.config import DAY2_ARTIFACTS, DAY3_ARTIFACTS, MODELS, Settings
from backend.app.inference import OllamaProvider, ProviderError
from backend.ml.dataset import DATA, PLAN, normalized, prompt_for, read_questions
from backend.ml.refine import assess
from benchmarks.label import config_for
from benchmarks.pilot import extract_answer
from benchmarks.thermal import ThermalGuard, gpu_state

OUTPUT = Path("data/day5")
SEED = 42
BUDGETS = {"cais/mmlu": 32, "openai/gsm8k": 512}
GENERATION = dict(context_size=2048, temperature=0.0, timeout=120)
THERMAL = dict(limit=80, cool_to=69, interval=3, batch=8, pause=12)


def json_read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def publish(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen(provider):
    _, encoded = config_for(provider)
    configuration = json.loads(encoded)
    configuration.update(GENERATION, budgets=BUDGETS, keep_alive="90s", seed=SEED)
    config = Settings()
    configuration.update(
        schema=1, base_checkpoint="0cd7145", split_manifest=digest(DATA / "manifest.json"),
        pilot_sha256=digest(Path("data/pilot-sample.json")), scorer="Day 3 audited v3",
        router_replay_input="question_text without task instruction or answer",
        sample_order="stratified seeded interleave; model-major blocks of eight",
        bootstrap_seed=SEED, thermal=THERMAL | {"stop": 85, "active_sampling_seconds": 1},
        software={name: version(name) for name in ("litellm", "fastapi", "scikit-learn", "torch", "sentence-transformers", "faiss-cpu")},
        python=platform.python_version(), platform=platform.platform(),
        cache=config.model_dump(include={"cache_similarity", "cache_ttl", "cache_max_entries", "cache_max_response_bytes"}),
        revisions={str(path): digest(Path("benchmarks/frozen/day5.py" if path == "benchmarks/day5.py" else path)) for path in (
            "backend/ml/dataset.py", "backend/ml/features.py", "backend/ml/router.py", "backend/ml/train.py",
            "backend/ml/refine.py", "benchmarks/pilot.py", "benchmarks/thermal.py", "backend/app/cache.py",
            "backend/app/generation.py", "backend/app/main.py", "backend/app/inference.py", "benchmarks/day5.py",
        )},
    )
    configuration["artifacts"] = []
    for directory in (DAY2_ARTIFACTS, DAY3_ARTIFACTS):
        metadata = json_read(directory / "router.json")
        artifact = metadata["artifact_sha256"]
        if digest(directory / f"router-{artifact}.joblib") != artifact:
            raise ValueError("Router artifact differs from metadata")
        configuration["artifacts"].append(dict(
            metadata_sha256=digest(directory / "router.json"), artifact_sha256=artifact,
            **{key: metadata[key] for key in ("artifact_version", "policy", "label_mapping", "embedding_revision")},
        ))
    encoded = json.dumps(configuration, sort_keys=True).encode()
    return dict(fingerprint=hashlib.sha256(encoded).hexdigest(), configuration=configuration)


def verify_cohort(questions, source, pilot):
    observed = Counter((item.dataset, item.config, item.original_split, item.split) for item in questions)
    expected = {(dataset, config, original, split): count for dataset, config, original, _, split, count in PLAN}
    recorded = {(row["dataset"], row["config"], row["original_split"], row["split"]): row["count"]
                for row in source["counts"]}
    if observed != expected or recorded != expected or any(
        item.revision != source["revisions"][item.dataset] for item in questions
    ):
        raise ValueError("Cohort provenance or counts differ from manifest")
    sources = {(item.dataset, item.config, item.original_split, item.row_index) for item in questions}
    pilot_texts = {normalized(item["original"]["question"]) for item in pilot}
    if len(sources) != len(questions) or any(normalized(item.question) in pilot_texts for item in questions):
        raise ValueError("Source row duplicated or Day 1 pilot overlaps")
    rng = random.Random(SEED)
    groups = []
    for dataset in BUDGETS:
        group = sorted((q for q in questions if q.split == "test" and q.dataset == dataset), key=lambda q: q.id)
        rng.shuffle(group)
        groups.append(group)
    return [item for pair in zip(*groups, strict=True) for item in pair]


def open_database(path, fingerprint):
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE IF NOT EXISTS config (fingerprint TEXT PRIMARY KEY)")
        db.execute("""CREATE TABLE IF NOT EXISTS outcomes (
            id TEXT NOT NULL, model TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (id, model))""")
        existing = db.execute("SELECT fingerprint FROM config").fetchall()
        if existing and existing != [(fingerprint,)]:
            raise ValueError("Database fingerprint differs from frozen configuration")
        with db:
            db.execute("INSERT OR IGNORE INTO config VALUES (?)", (fingerprint,))
    except Exception:
        db.close()
        raise
    return db


class Monitor(ThermalGuard):
    def before_request(self):
        if self.completed and self.completed % self.batch == 0:
            sleep(self.pause)
        deadline = monotonic() + self.max_wait
        target = self.limit - 1
        while True:
            temperature, throttled = gpu_state()
            self.check([dict(temperature_c=temperature, throttled=throttled)])
            if temperature <= target:
                self.completed += 1
                return
            target = self.cool_to
            if monotonic() >= deadline:
                raise RuntimeError(f"Cooling timeout at {temperature} C; target is {target} C")
            print(f"Cooling at {temperature} C; target is {target} C", flush=True)
            sleep(min(self.interval, max(0, deadline - monotonic())))

    @contextmanager
    def observe(self):
        readings, stop = [], Event()

        def sample():
            try:
                temperature, throttled = gpu_state()
                self.peak = max(self.peak, temperature)
                readings.append(dict(temperature_c=temperature, throttled=throttled))
            except RuntimeError as exc:
                readings.append(dict(monitor_error=str(exc)))

        def watch():
            while not stop.wait(1):
                sample()

        sample()
        self.check(readings)
        worker = Thread(target=watch, daemon=True)
        worker.start()
        try:
            yield readings
        finally:
            stop.set()
            worker.join()
            sample()

    @staticmethod
    def check(readings):
        for reading in readings:
            if reading.get("monitor_error"):
                raise RuntimeError(f"Thermal monitoring failed: {reading['monitor_error']}")
            temperature = reading["temperature_c"]
            reasons = []
            if reading["throttled"]:
                reasons.append("active GPU thermal slowdown (SW or HW)")
            if temperature >= 85:
                reasons.append("85 C stop threshold reached")
            if reasons:
                raise RuntimeError(f"Thermal stop at {temperature} C: {'; '.join(reasons)}")


def pending_pairs(held, completed, model=None, target=150):
    cohort = held[:target]
    models = (model,) if model else MODELS
    for offset in range(0, len(cohort), 8):
        for selection in models:
            for item in cohort[offset:offset + 8]:
                if (item.id, selection) not in completed:
                    yield item, selection


def run(db, held, provider, manifest, max_calls, model=None, target=150, cooling=THERMAL):
    from itertools import islice

    fingerprint = manifest["fingerprint"]
    guard = Monitor(**cooling)
    completed = set(db.execute("SELECT id,model FROM outcomes"))
    active_model = None
    for count, (item, model) in enumerate(islice(pending_pairs(held, completed, model, target), max_calls), 1):
        if active_model and active_model != model:
            provider.request("POST", "/api/generate", json={"model": active_model, "keep_alive": 0})
        active_model = model
        guard.before_request()
        provider.settings = provider.settings.model_copy(update={"max_tokens": BUDGETS[item.dataset]})
        with guard.observe() as thermal:
            start = perf_counter()
            try:
                response, telemetry = provider.chat(model, prompt_for(item), keep_alive="90s", seed=SEED)
                row = dict(response=response, provider_status="success", **telemetry.model_dump())
            except ProviderError as exc:
                row = dict(provider_status="failure", error_code=exc.code)
            latency = (perf_counter() - start) * 1000
        status, correct = assess(item, row["provider_status"], row)
        row.update(id=item.id, model=model, dataset=item.dataset, fingerprint=fingerprint,
                   expected=extract_answer(item.dataset, item.answer), outcome=status, correct=correct,
                   parsed=extract_answer(item.dataset, row.get("response", "")),
                   truncated=row.get("done_reason") == "length", latency_ms=latency, thermal=thermal)
        with db:
            db.execute("INSERT INTO outcomes VALUES (?,?,?)", (item.id, model, json.dumps(row)))
        print(f"{len(completed)+count}/450 {model} {item.dataset} {status} {latency:.0f} ms", flush=True)
        guard.check(thermal)
        if row["provider_status"] == "failure":
            raise RuntimeError("Provider failure recorded. Confirm provider readiness before continuing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze", "run", "report"])
    parser.add_argument("--max-calls", type=int, default=1)
    parser.add_argument("--model", choices=MODELS)
    parser.add_argument("--target-paired", type=int, choices=(50, 150), default=50)
    parser.add_argument("--cooling-interval", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--batch-pause", type=int, default=20)
    args = parser.parse_args()
    if min(args.max_calls, args.cooling_interval, args.batch_size, args.batch_pause) < 1:
        parser.error("--max-calls must be positive")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    provider = OllamaProvider(Settings(**GENERATION))
    try:
        manifest = frozen(provider)
        path = OUTPUT / "manifest.json"
        if args.action == "freeze" and not path.exists():
            publish(path, manifest)
        if not path.exists() or manifest != json_read(path):
            raise ValueError("Frozen configuration missing or changed")
        if args.action == "freeze":
            print(manifest["fingerprint"])
            return
        source = json_read(DATA / "manifest.json")
        if manifest["configuration"]["dataset_sha256"] != source["sha256"]:
            raise ValueError("Dataset content differs from manifest")
        held = verify_cohort(read_questions(), source, json_read(Path("data/pilot-sample.json")))
        if args.action == "report":
            from benchmarks.day5_report import report
            with closing(open_database(OUTPUT / "evaluation.sqlite3", manifest["fingerprint"])) as db:
                report(db, held, manifest)
            return
        lock = OUTPUT / "inference.lock"
        with lock.open("x", encoding="ascii") as stream:
            stream.write(str(os.getpid()))
        try:
            if provider.request("GET", "/api/ps").get("models"):
                raise RuntimeError("Wait for Ollama to become idle before running a new benchmark tranche")
            with closing(open_database(OUTPUT / "evaluation.sqlite3", manifest["fingerprint"])) as db:
                cooling = THERMAL | dict(interval=args.cooling_interval, batch=args.batch_size, pause=args.batch_pause)
                completed = set(db.execute("SELECT id,model FROM outcomes"))
                prefix = held[:args.target_paired]
                paired = sum(all((item.id, model) in completed for model in MODELS) for item in prefix)
                print(f"{len(completed)}/450 saved; {paired}/{len(prefix)} paired in frozen prefix; "
                      f"selected model: {args.model or 'all'}", flush=True)
                run(db, held, provider, manifest, args.max_calls, args.model, args.target_paired, cooling)
        finally:
            lock.unlink()
    finally:
        provider.close()


if __name__ == "__main__":
    main()
