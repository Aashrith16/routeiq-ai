import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import ProviderError
from backend.app.main import create_app
from backend.app.reports import benchmark_reports
from backend.app.schemas import Telemetry


class FrontendAPI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = Settings(database=self.root / "requests.sqlite3", router_artifacts=self.root / "missing")

    def client(self):
        def generate(model, _):
            if model == MODELS[0]:
                raise ProviderError("invalid_response", "Invalid response", 502)
            return "verified result", Telemetry(responding_model=model, input_tokens=4, output_tokens=2)
        provider = SimpleNamespace(installed=lambda: set(MODELS), chat=generate, close=lambda: None)
        return TestClient(create_app(self.settings, lambda _: provider))

    def test_trace_order_and_privacy(self):
        with self.client() as client:
            chat = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "private prompt", "fallback": True})
            self.assertEqual(chat.status_code, 200)
            identifier = chat.json()["request_id"]
            details = client.get(f"/api/v1/metrics/requests/{identifier}")
            self.assertEqual(details.status_code, 200)
            body = details.json()
            self.assertEqual(body["request"]["request_id"], identifier)
            self.assertEqual([attempt["model"] for attempt in body["attempts"]], list(MODELS[:2]))
            self.assertEqual([attempt["status"] for attempt in body["attempts"]], ["failure", "success"])
            self.assertNotIn("private prompt", details.text)
            self.assertNotIn("verified result", details.text)
            self.assertEqual(client.get("/api/v1/metrics/requests/absent").status_code, 404)

    def test_health_and_cache_configuration(self):
        with self.client() as client:
            health = client.get("/health").json()
            self.assertEqual(health["sqlite"], "connected")
            self.assertEqual(health["version"], "0.4.0")
            cache = client.get("/api/v1/cache/stats").json()
            self.assertEqual(cache["similarity_threshold"], self.settings.cache_similarity)
            self.assertEqual(cache["ttl_seconds"], self.settings.cache_ttl)
            self.assertTrue(cache["exact_ready"])
            self.assertFalse(cache["semantic_ready"])

    def test_reports_aggregate_without_exposing_rows(self):
        path = self.root / "pilot-results.jsonl"
        rows = [
            dict(phase="warmup", requested_model=MODELS[0], latency_ms=5000, response="private"),
            dict(phase="scored", requested_model=MODELS[0], status="success", dataset="cais/mmlu",
                 config="all", row_index=1, latency_ms=42, correct=True, response="private"),
        ]
        path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        reports = benchmark_reports(self.root)
        self.assertEqual([report.id for report in reports], ["day1", "held-out"])
        self.assertEqual(reports[0].rows[0].latency_ms, 42)
        self.assertEqual(reports[0].rows[0].accuracy, 1)
        self.assertEqual(reports[1].rows, [])
        with self.client() as client, patch("backend.app.main.benchmark_reports", return_value=reports):
            reply = client.get("/api/v1/benchmarks")
            self.assertEqual(reply.status_code, 200)
            self.assertNotIn("private", reply.text)
