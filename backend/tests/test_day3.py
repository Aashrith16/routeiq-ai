import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import ProviderError
from backend.app.main import create_app
from backend.app.schemas import Telemetry
from backend.ml.refine import assess
from backend.ml.router import choose
from benchmarks.thermal import ThermalGuard


class OptimizationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.settings = Settings(database=root / "api.sqlite3", router_artifacts=root / "untrained",
                                 cache_admin_token="test-token", cache_max_entries=2)
        self.available = dict.fromkeys(MODELS, "test-digest")
        self.calls = []
        self.outputs = {}

    def chat(self, model, prompt):
        self.calls.append(model)
        value = self.outputs.get(model, "A public definition.")
        if isinstance(value, ProviderError):
            raise value
        return value, Telemetry(responding_model=model, input_tokens=4, output_tokens=6, total_tokens=10,
                                done_reason="stop")

    def client(self, host="127.0.0.1"):
        provider = SimpleNamespace(chat=self.chat, catalog=lambda: self.available.copy(),
                                   installed=lambda: set(self.available), close=lambda: None)
        return TestClient(create_app(self.settings, lambda _: provider), client=(host, 12345))

    def query(self, client, **options):
        return client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "What is DNS?"} | options)

    def test_exact_and_history_accounting(self):
        with self.client() as client:
            first = self.query(client, cache="exact").json()
            hit = self.query(client, cache="exact").json()
            history = client.get("/api/v1/metrics/requests").json()[0]
            self.assertEqual(first["cache_status"], "miss")
            self.assertEqual(hit["cache_status"], "exact_hit")
            for result in (hit, history):
                self.assertEqual(result["cached_original_tokens"], 10)
                self.assertEqual(result["live_total_tokens"], 0)
                self.assertEqual(result["total_tokens"], 0)
                self.assertEqual(result["attempt_count"], 0)
                self.assertEqual(result["responding_model"], MODELS[0])
            self.assertEqual(client.get("/api/v1/cache/stats").json()["exact_hits"], 1)
            self.assertEqual(len(self.calls), 1)

    def test_default_and_unsafe_prompts_are_bypassed(self):
        with self.client() as client:
            self.assertEqual(self.query(client).json()["cache_status"], "bypass")
            for prompt in ("What is DNS with 2 servers?", "What is not DNS?", "What is DNS? As JSON.",
                           "What is DNS in 2026?", "What is DNS_CACHE?", "What is DNS on my laptop?"):
                with self.subTest(prompt=prompt):
                    self.assertEqual(self.query(client, cache="semantic", prompt=prompt).json()["cache_status"], "bypass")
            self.assertEqual(client.get("/api/v1/cache/stats").json()["entries"], 0)

    def test_semantic_index_rebuild_persistence_and_scope(self):
        encoder = object()
        router = SimpleNamespace(encoder=encoder)
        vec = np.ones((1, 384), dtype=np.float32)
        with (patch("backend.app.main.load_router", return_value=router),
              patch("backend.ml.features.encode", side_effect=lambda *_: vec.copy())):
            with self.client() as client:
                self.assertEqual(self.query(client, cache="semantic").json()["cache_status"], "miss")
            with self.client() as client:
                hit = self.query(client, cache="semantic", prompt="Explain what DNS is.").json()
                self.assertEqual(hit["cache_status"], "semantic_hit")
                self.assertGreater(hit["cache_similarity"], .99)
                self.assertEqual(hit["attempt_count"], 0)
                self.assertEqual(self.query(client, cache="semantic", prompt="What is RAM?").json()["cache_status"], "miss")
                self.available[MODELS[0]] = "different-digest"
                self.assertEqual(self.query(client, cache="semantic").json()["cache_status"], "miss")
                self.assertEqual(client.get("/api/v1/cache/stats").json()["entries"], 2)
                self.assertEqual(client.delete("/api/v1/cache", headers={"Authorization": "Bearer test-token"}).json(),
                                 {"deleted": 2})
                self.assertEqual(self.query(client, cache="semantic", prompt="Explain what DNS is.").json()["cache_status"], "miss")

    def test_expiry_and_local_authorization(self):
        with self.client() as client:
            self.query(client, cache="exact")
            self.assertEqual(client.delete("/api/v1/cache").status_code, 403)
            with patch("backend.app.cache.time", return_value=10**11):
                self.assertEqual(client.get("/api/v1/cache/stats").json()["entries"], 0)
                self.assertEqual(self.query(client, cache="exact").json()["cache_status"], "miss")
        with self.client("192.0.2.1") as client:
            self.assertEqual(client.delete("/api/v1/cache", headers={"Authorization":"Bearer test-token"}).status_code, 403)

    def test_bounded_cascade_persists_all_attempts(self):
        self.outputs = dict(zip(MODELS, ("plain text", '{"missing":"key"}', '{"status":"ok"}')))
        with self.client() as client:
            response = self.query(client, cascade=True, expected_format="json_object", required_fields=["status"])
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(json.loads(body["response"]), {"status": "ok"})
            self.assertEqual(body["selected_model"], MODELS[0])
            self.assertEqual(body["responding_model"], MODELS[-1])
            self.assertEqual(body["live_total_tokens"], 30)
            self.assertEqual(body["attempt_count"], 3)
            self.assertEqual(len(body["escalation_reasons"]), 2)
            self.assertEqual(body["fallback_reasons"], [])
        with closing(sqlite3.connect(self.settings.database)) as db:
            self.assertEqual(db.execute("SELECT status,total_tokens FROM inference_attempts ORDER BY attempt_id").fetchall(),
                             [("failure", 10), ("failure", 10), ("success", 10)])

    def test_exhaustion_and_open_text_needs_explicit_validation(self):
        with self.client() as client:
            self.assertEqual(self.query(client, cascade=True).status_code, 422)
            result = self.query(client, cascade=True, expected_format="integer")
            self.assertEqual(result.status_code, 502)
            failure = client.get("/api/v1/metrics/requests").json()[0]
            self.assertEqual(failure["attempt_count"], 3)
            self.assertEqual(client.get("/api/v1/metrics/summary").json()["total_tokens"], 30)

    def test_operational_fallback_and_named_baseline(self):
        self.outputs[MODELS[1]] = ProviderError("ollama_timeout", "Timed out", 504)
        with self.client() as client:
            response = self.query(client, model="auto", strategy="fixed_3b")
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(body["routing_strategy"], "fixed_3b")
            self.assertEqual(body["selected_model"], MODELS[1])
            self.assertIn("ollama_timeout", body["fallback_reasons"][0])
            self.assertFalse(body["live_token_totals_complete"])
            self.assertEqual(body["attempt_count"], 2)
            self.assertEqual(body["escalation_reasons"], [])
            self.available.clear()
            self.assertEqual(self.query(client, fallback=True).status_code, 503)

    def test_thermal_guard_fails_closed(self):
        with (patch("benchmarks.thermal.gpu_state", return_value=(72, True)),
              patch("benchmarks.thermal.monotonic", side_effect=[0, 2])):
            with self.assertRaisesRegex(RuntimeError, "Cooling insufficient"):
                ThermalGuard(max_wait=1).before_request()

    def test_ambiguous_outputs_are_not_supervision(self):
        item = SimpleNamespace(dataset="openai/gsm8k", answer="#### 1")
        self.assertEqual(assess(item, "success", {"response":"I am uncertain"}), ("unparseable", None))
        self.assertEqual(assess(item, "success", {"response":"#### 1", "truncated":True}), ("truncated", None))
        self.assertEqual(assess(item, "failure", {}), ("provider_failure", None))
        self.assertEqual(assess(item, "success", {"response":"#### 2"}), ("incorrect", False))
        self.assertEqual(assess(item, "success", {"response":"#### 1"}), ("correct", True))

    def test_refined_policy_can_use_middle_default(self):
        policy = {"fallback": MODELS[1], "confidence_floor": .6}
        self.assertEqual(choose("easy", .4, None, policy)[0], MODELS[1])
        self.assertEqual(choose("easy", .9, None, policy)[0], MODELS[0])
