"""Day 7 tests use simulated hardware and synthetic provider responses."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import OllamaProvider
from backend.app.main import create_app
from backend.app.resources import ResourceMonitor, choose_model, eligibility
from backend.app.schemas import Telemetry

GPU = dict(temperature_c=55, throttled=False, total_mib=8192, used_mib=192,
           free_mib=8000, utilization_pct=0)


class ResourceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.settings = Settings(database=root / "gateway.sqlite3", router_artifacts=root / "missing")
        self.calls = []
        self.provider = SimpleNamespace(request=lambda *a, **k: {"models": []}, close=lambda: None,
            installed=lambda: set(MODELS), catalog=lambda: dict.fromkeys(MODELS, "model-digest"), chat=self.chat)

    def chat(self, model, prompt, **options):
        limit = options.get("output_limit")
        self.calls.append((model, limit))
        tokens = min(4, limit) if limit is not None else 4
        return "test response", Telemetry(responding_model=model, output_tokens=tokens, done_reason="stop")

    def request(self, client, limit=12, **options):
        return client.post("/api/v1/chat", json={"model": "auto", "strategy": "resource_aware",
            "prompt": "What is DNS?", "inference": {"mode": "economy", "max_output_tokens":limit}} | options)

    def test_thermal_thresholds_hysteresis_and_latch(self):
        monitor = ResourceMonitor()
        samples = [GPU | {"temperature_c": temp} for temp in (69,70,80,79,70,69,85,55)]
        with patch("backend.app.resources.sample_gpu", side_effect=samples):
            states = [monitor.read(self.provider, fresh=True)["state"] for _ in samples]
        self.assertEqual(states, ["normal","watch","cooling","cooling","cooling","normal","stopped","stopped"])
        with patch("backend.app.resources.sample_gpu", return_value=GPU | {"throttled":True}):
            self.assertEqual(ResourceMonitor().read(self.provider)["state"], "stopped")

    def test_timeout_and_stale_are_ineligible(self):
        with patch("backend.app.resources.sample_gpu", side_effect=subprocess.TimeoutExpired("nvidia-smi", 3)):
            snapshot = ResourceMonitor().read(self.provider)
        self.assertEqual(snapshot["state"], "unavailable")
        self.assertIsNone(snapshot["temperature_c"])
        self.assertFalse(any(row["eligible"] for row in eligibility(snapshot, MODELS, 2048).values()))
        with patch("backend.app.resources.monotonic", side_effect=[10,19]), patch(
                "backend.app.resources.sample_gpu", return_value=GPU):
            self.assertEqual(ResourceMonitor().read(self.provider)["state"], "stale")

    def test_residency_memory_and_ranking(self):
        snapshot = GPU | {"state": "normal", "resident": []}
        decisions = eligibility(snapshot, MODELS, 2048)
        self.assertEqual([choose_model(decisions, MODELS[1], mode, False)
                          for mode in ("economy","balanced","quality")], list(MODELS))
        snapshot.update(free_mib=1000, resident=[{"model": MODELS[1], "vram_bytes": 100, "size_bytes": 100}])
        decisions = eligibility(snapshot, MODELS, 2048)
        self.assertEqual(choose_model(decisions, MODELS[2], "quality", False), MODELS[1])
        self.assertEqual(decisions[MODELS[2]]["reason"], "insufficient_vram")

    @patch("backend.app.resources.sample_gpu", return_value=GPU)
    def test_budget_cache_scope_and_trace(self, _sample):
        with TestClient(create_app(self.settings, lambda _: self.provider)) as client:
            for limit, expected in ((12,"miss"), (12,"exact_hit"), (16,"miss")):
                result = self.request(client, limit, cache="exact")
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["cache_status"], expected)
            self.assertEqual(self.calls, [(MODELS[0],12),(MODELS[0],16)])
            self.assertEqual(self.request(client, "12").status_code, 422)
            self.assertEqual(self.request(client, 257).json()["error"]["code"], "context_budget_exceeded")
            self.assertEqual(self.request(client, prompt="x"*2200).status_code, 422)
            result = self.request(client, 4, expected_format="integer", cascade=True)
            self.assertEqual(result.json()["error"]["code"], "output_budget_exhausted")
            trace = client.get("/api/v1/metrics/requests/" + result.json()["error"]["request_id"]).json()
            self.assertEqual(trace["request"]["resource"]["remaining_budget"], 0)
            self.assertEqual(len(trace["attempts"]), 1)
            self.assertNotIn("test response", str(trace))

    @patch("backend.app.resources.sample_gpu", side_effect=[GPU, GPU | {"temperature_c": 85}])
    def test_dispatch_recheck_overrides_quality(self, _sample):
        with TestClient(create_app(self.settings, lambda _: self.provider)) as client:
            result = self.request(client, inference={"mode": "quality", "max_output_tokens": 8})
            self.assertEqual(result.status_code, 503)
            self.assertEqual(self.calls, [])

    @patch("backend.app.resources.sample_gpu", return_value=GPU)
    def test_busy_request_defers_without_queueing(self, _sample):
        entered, release = Event(), Event()

        def slow(*args, **kwargs):
            entered.set()
            release.wait(5)
            return self.chat(*args, **kwargs)

        self.provider.chat = slow
        with TestClient(create_app(self.settings, lambda _: self.provider)) as client:
            worker = Thread(target=lambda: self.request(client))
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(self.request(client).status_code, 429)
            finally:
                release.set()
                worker.join(5)

    def test_native_ollama_receives_per_request_token_limit(self):
        provider = OllamaProvider(self.settings)
        self.addCleanup(provider.close)
        with patch.object(provider, "request", return_value={
            "model": MODELS[0], "message": {"content": "OK"}, "eval_count": 1,
        }) as native:
            provider.chat(MODELS[0], "test", output_limit=7)
        self.assertEqual(native.call_args.kwargs["json"]["options"]["num_predict"], 7)
        self.assertEqual(provider.settings.max_tokens, 256)
