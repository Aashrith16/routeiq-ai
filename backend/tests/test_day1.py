import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import OllamaProvider, parse_telemetry
from backend.app.main import create_app
from benchmarks.pilot import extract_answer


class TelemetryTests(unittest.TestCase):
    def test_conversion(self):
        telemetry = parse_telemetry({
            "model": MODELS[0], "prompt_eval_count": 9, "eval_count": 8,
            "eval_duration": 250_000_000, "total_duration": 400_000_000,
            "load_duration": 100_000_000, "prompt_eval_duration": 50_000_000,
        })
        self.assertEqual(telemetry.total_tokens, 17)
        self.assertEqual(telemetry.tokens_per_second, 32)
        self.assertEqual(
            (telemetry.ollama_total_ms, telemetry.load_ms, telemetry.prompt_eval_ms, telemetry.generation_ms),
            (400, 100, 50, 250),
        )

    def test_missing_and_zero_values(self):
        telemetry = parse_telemetry({"eval_count": 0, "eval_duration": 0})
        self.assertEqual(telemetry.output_tokens, 0)
        self.assertIsNone(telemetry.total_tokens)
        self.assertIsNone(telemetry.tokens_per_second)
        self.assertIsNone(telemetry.load_ms)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        self.settings = Settings(database=root / "test.sqlite3", router_artifacts=root / "no-artifacts")
        self.installed = list(MODELS)
        self.tags_error = None
        self.chat_error = None

    def respond(self, request):
        if request.url.path == "/api/tags":
            if self.tags_error:
                raise self.tags_error("test error", request=request)
            return httpx.Response(200, json={"models": [{"name": name} for name in self.installed]})
        if self.chat_error:
            raise self.chat_error("test error", request=request)
        return httpx.Response(200, json={
            "model": MODELS[0], "message": {"content": "Test response"},
            "prompt_eval_count": 4, "eval_count": 2, "eval_duration": 50_000_000,
        })

    def client(self):
        def factory(settings):
            provider = OllamaProvider(settings)
            provider.close()
            provider.client = httpx.Client(base_url=settings.ollama_url, transport=httpx.MockTransport(self.respond))
            return provider
        return TestClient(create_app(self.settings, factory))

    def test_health_models_and_openapi(self):
        with self.client() as client:
            self.assertEqual(client.get("/health").json()["router"], "untrained")
            self.assertEqual(len(client.get("/api/v1/models").json()["models"]), 3)
            self.assertEqual(client.get("/docs").status_code, 200)
            self.assertIn("/api/v1/chat", client.get("/openapi.json").json()["paths"])

    def test_validation_hides_input(self):
        with self.client() as client:
            response = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": " ", "secret": "private"})
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["error"]["code"], "invalid_request")
            self.assertNotIn("private", response.text)
            self.assertEqual(client.get("/api/v1/metrics/requests?limit=0").status_code, 422)

    def test_unsupported_and_unavailable(self):
        self.installed.remove(MODELS[0])
        with self.client() as client:
            unsupported = client.post("/api/v1/chat", json={"model": "unknown", "prompt": "test"})
            self.assertEqual(unsupported.status_code, 400)
            self.assertEqual(unsupported.json()["error"]["code"], "unsupported_model")
            response = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "test"})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["error"]["code"], "model_unavailable")
            self.assertEqual(client.get("/api/v1/metrics/summary").json()["attempts"], 0)

    def test_connection_error_and_timeout(self):
        with self.client() as client:
            self.tags_error = httpx.ConnectError
            health = client.get("/health")
            self.assertEqual(health.status_code, 503)
            self.assertEqual(health.json()["error"]["code"], "ollama_unreachable")
            self.tags_error = None
            self.chat_error = httpx.ReadTimeout
            response = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "test"})
            self.assertEqual(response.status_code, 504)
            self.assertEqual(response.json()["error"]["code"], "ollama_timeout")
            summary = client.get("/api/v1/metrics/summary").json()
            self.assertEqual(summary["attempts"], 1)
            self.assertEqual(summary["failures"], 1)
            self.assertIsNone(summary["total_tokens"])

    def test_success_persists_across_restart_without_prompt(self):
        prompt = "Keep this private"
        with self.client() as client:
            response = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": prompt})
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(body["response"], "Test response")
            self.assertEqual(body["total_tokens"], 6)
            self.assertEqual(body["request_id"], response.headers["X-Request-ID"])
            server_ms = float(response.headers["Server-Timing"].split("=", 1)[1])
            self.assertGreaterEqual(server_ms, body["latency_ms"])
        with self.client() as client:
            records = client.get("/api/v1/metrics/requests").json()
            self.assertEqual(records[0]["request_id"], body["request_id"])
            self.assertEqual(client.get("/api/v1/metrics/summary").json()["total_tokens"], 6)
        with closing(sqlite3.connect(self.settings.database)) as connection:
            self.assertNotIn(prompt, "\n".join(connection.iterdump()))


class BenchmarkTests(unittest.TestCase):
    def test_mmlu(self):
        self.assertEqual(extract_answer("cais/mmlu", "Answer: B."), "B")
        self.assertIsNone(extract_answer("cais/mmlu", "A or B"))

    def test_gsm8k(self):
        self.assertEqual(extract_answer("openai/gsm8k", "Working\n#### -1,234.50"), "-1234.5")
        self.assertEqual(extract_answer("openai/gsm8k", "12"), extract_answer("openai/gsm8k", "#### 12.0"))
        self.assertIsNone(extract_answer("openai/gsm8k", "Working with 123; answer uncertain."))
