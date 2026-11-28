"""Release regressions use simulated providers and never dispatch to Ollama."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import ProviderError
from backend.app.main import create_app

GPU = dict(temperature_c=50, throttled=False, total_mib=8188, used_mib=0,
           free_mib=7956, utilization_pct=0)


class ReleaseRegressions(unittest.TestCase):
    def client(self, provider):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        settings = Settings(database=root/"gateway.sqlite3", router_artifacts=root/"missing",
                            request_max_bytes=1024)
        return TestClient(create_app(settings, lambda _: provider), base_url="http://127.0.0.1:8000")

    def test_legacy_request_body_is_bounded_before_provider_access(self):
        def forbidden():
            self.fail("Oversized body reached the provider")
        provider = SimpleNamespace(installed=forbidden, close=lambda:None)
        with self.client(provider) as client:
            response = client.post("/api/v1/chat", json={"model":MODELS[0],"prompt":"x"*1200})
            self.assertEqual(response.status_code,413)
            self.assertEqual(response.json()["error"]["code"],"request_too_large")
            schema = client.get("/openapi.json").json()
            self.assertIn("requestBody", schema["paths"]["/api/v1/chat"]["post"])

    @patch("backend.app.resources.sample_gpu", return_value=GPU)
    def test_provider_timeout_quarantines_until_operator_recovery(self, _sample):
        calls = []
        def timeout(model, prompt, **options):
            calls.append(model)
            raise ProviderError("ollama_timeout","Fixture timeout",504)
        provider = SimpleNamespace(installed=lambda:set(MODELS), close=lambda:None, chat=timeout,
                                   request=lambda *a,**k:{"models":[]})
        with self.client(provider) as client:
            result = client.post("/api/v1/chat",json={"model":"auto","strategy":"resource_aware",
                "prompt":"example","fallback":False,"inference":{"mode":"economy","max_output_tokens":8}})
            self.assertEqual(result.status_code,504)
            self.assertEqual(client.get("/api/v1/resources").json()["state"],"unavailable")
            manual = client.post("/api/v1/chat",json={"model":MODELS[0],"prompt":"example"})
            self.assertEqual(manual.status_code,503)
            self.assertEqual(calls,[MODELS[0]])

    def test_arena_accepts_documented_local_vite_origin(self):
        provider = SimpleNamespace(close=lambda:None)
        payload = {"models":list(MODELS[:2]),"prompt":"local draft"}
        with self.client(provider) as client:
            self.assertEqual(client.post("/api/v1/comparisons",json=payload,
                headers={"Origin":"http://127.0.0.1:5173"}).status_code,201)
            self.assertEqual(client.post("/api/v1/comparisons",json=payload,
                headers={"Origin":"https://untrusted.example"}).status_code,403)
