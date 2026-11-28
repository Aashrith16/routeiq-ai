import json
import sqlite3
import socket
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.app.config import MODELS
from backend.app.reports import benchmark_reports
from backend.ml.dataset import PLAN
from backend.ml.refine import assess
from benchmarks.day5 import Monitor, open_database, pending_pairs, verify_cohort
from benchmarks.thermal import gpu_state
from benchmarks.day5_probes import cache_summary, cascade_summary
from benchmarks.day5_report import bootstrap, distribution, summarize


class Day5Tests(unittest.TestCase):
    def test_cohort_checks_provenance_and_pilot_overlap(self):
        questions, counts, revisions = [], [], {}
        for dataset, config, original, _, split, count in PLAN:
            revisions[dataset] = "frozen"
            counts.append(dict(dataset=dataset, config=config, original_split=original, split=split, count=count))
            start = 1000 if split == "validation" else 0
            questions.extend(SimpleNamespace(id=f"{dataset}/{split}/{i}", dataset=dataset, config=config,
                original_split=original, split=split, row_index=start+i, revision="frozen",
                question=f"Question {dataset} {split} {i}") for i in range(count))
        manifest = dict(counts=counts, revisions=revisions)
        self.assertEqual(len(verify_cohort(questions, manifest, [])), 150)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            verify_cohort(questions, manifest, [{"original": {"question": questions[0].question}}])

    def test_resume_and_reject_configuration_mixing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "outcomes.sqlite3"
            with closing(open_database(path, "initial")) as db, db:
                db.execute("INSERT INTO outcomes VALUES (?,?,?)", ("question", MODELS[0], "{}"))
            with closing(open_database(path, "initial")) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM outcomes").fetchone(), (1,))
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("INSERT INTO outcomes VALUES (?,?,?)", ("question", MODELS[0], "{}"))
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                open_database(path, "different")

    def test_scoring_distinguishes_missing_outcomes(self):
        item = SimpleNamespace(dataset="openai/gsm8k", answer="#### 30")
        self.assertEqual(assess(item, "success", {"response": "#### 30"}), ("correct", True))
        self.assertEqual(assess(item, "success", {"response": "#### 33"}), ("incorrect", False))
        self.assertEqual(assess(item, "success", {"response": "unknown"}), ("unparseable", None))
        self.assertEqual(assess(item, "success", {"response": "#### 30", "done_reason": "length"}), ("truncated", None))
        self.assertEqual(assess(item, "failure", {}), ("provider_failure", None))

    def test_denominators_and_latency(self):
        correct = dict(outcome="correct", correct=True, provider_status="success", latency_ms=10,
                       total_tokens=4, model=MODELS[0])
        failed = dict(outcome="provider_failure", correct=None, provider_status="failure", latency_ms=999, model=MODELS[0])
        report = summarize([correct, failed], [correct])
        self.assertEqual((report["strict_success"], report["accuracy"], report["reliable_samples"]), (.5, 1, 1))
        self.assertEqual((report["observed_tokens"], report["token_samples"], report["latency_ms"]), (4, 1, 10))
        self.assertEqual(distribution([10, 20])["p95"], 19.5)
        self.assertEqual(bootstrap([2] * 10), [2, 2])

    def test_cache_and_cascade_metrics(self):
        cache = cache_summary([
            dict(cache_status="semantic_hit", classification="false_reuse", expected_reuse=False,
                 observed_tokens=0, attempts=0, client_ms=5),
            dict(cache_status="exact_hit", classification="correct_reuse", expected_reuse=True,
                 observed_tokens=0, attempts=0, client_ms=3),
            dict(cache_status="miss", classification="no_reuse", expected_reuse=True,
                 observed_tokens=12, attempts=1, client_ms=100),
        ])
        self.assertEqual((cache["correct_reuses"], cache["false_reuses"], cache["equivalent_misses"]), (1, 1, 1))
        cascade = cascade_summary([dict(mode="on", initial_success=False, http=200, correct=True,
                                       attempts=2, observed_tokens=23, gateway_ms=120)])
        self.assertEqual((cascade["on"]["escalated"], cascade["on"]["attempts"], cascade["on"]["observed_tokens"]), (1, 2, 23))

    def test_public_report_is_partial_and_redacts_raw_fields(self):
        from fastapi.testclient import TestClient
        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = root / "day5"
            path.mkdir()
            (path / "routing-results.json").write_text(json.dumps(dict(
                schema=1, fingerprint="0"*64, complete=False, scheduled_generations=450, completed_generations=3,
                samples=1, reliable_samples=1, rows=[dict(name="Fixed 3B", samples=1, response="private")],
                classifiers=[], labels=[], limitations=[], raw_answer="private",
                probes={"Live routing": [{"mode": "test", "client_ms": 3, "prompt": "private"}]},
            )), encoding="utf-8")
            app = create_app(Settings(database=root / "isolated.sqlite3", router_artifacts=root))
            with patch("backend.app.main.benchmark_reports", lambda: benchmark_reports(root)), TestClient(app) as client:
                response = client.get("/api/v1/benchmarks")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()[-1]["evaluation_status"], "partial")
            self.assertNotIn("private", response.text)


    def test_real_unreachable_ollama_is_a_persisted_structured_failure(self):
        from fastapi.testclient import TestClient
        from backend.app.config import Settings
        from backend.app.main import create_app

        with tempfile.TemporaryDirectory() as temp, socket.socket() as endpoint:
            root = Path(temp)
            endpoint.bind(("127.0.0.1", 0))
            port = endpoint.getsockname()[1]
            settings = Settings(database=root / "reliability.sqlite3", router_artifacts=root,
                                ollama_url=f"http://127.0.0.1:{port}", timeout=2)
            app = create_app(settings)
            with TestClient(app) as client:
                response = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "Integration probe"})
                error = response.json()["error"]
                self.assertIn((response.status_code, error["code"]),
                              {(503, "ollama_unreachable"), (504, "ollama_timeout")})
            with TestClient(create_app(settings)) as client:
                persisted = client.get(f"/api/v1/metrics/requests/{error['request_id']}").json()
                self.assertEqual(persisted["request"]["status"], "failure")
                self.assertEqual(persisted["attempts"], [])
                self.assertNotIn("Integration probe", str(persisted))

    def test_thermal_flags_exclude_idle_power_and_cumulative_counters(self):
        output = """Idle : Active
SW Power Cap : Active
HW Thermal Slowdown : Not Active
SW Thermal Slowdown : Not Active
SW Thermal Slowdown : 5000 us
GPU Current Temp : 55 C"""
        with patch("benchmarks.thermal.subprocess.run", return_value=SimpleNamespace(stdout=output)):
            self.assertEqual(gpu_state(), (55, False))
        with patch("benchmarks.thermal.subprocess.run", return_value=SimpleNamespace(
            stdout=output.replace("SW Thermal Slowdown : Not Active", "SW Thermal Slowdown : Active")
        )):
            self.assertEqual(gpu_state(), (55, True))
        with self.assertRaisesRegex(RuntimeError, "52 C: active GPU thermal slowdown"):
            Monitor.check([dict(temperature_c=52, throttled=True)])
        with self.assertRaisesRegex(RuntimeError, "85 C stop threshold"):
            Monitor.check([dict(temperature_c=85, throttled=False)])

    def test_model_specific_schedule_resumes_frozen_prefix(self):
        held = [SimpleNamespace(id=str(i)) for i in range(150)]
        model = MODELS[-1]
        completed = {(str(i), model) for i in range(5)}
        picks = list(pending_pairs(held, completed, model, 50))
        self.assertEqual([(item.id, selection) for item, selection in picks],
                         [(str(i), model) for i in range(5, 50)])
        completed.add((picks[0][0].id, model))
        self.assertEqual(next(pending_pairs(held, completed, model, 50))[0].id, "6")
