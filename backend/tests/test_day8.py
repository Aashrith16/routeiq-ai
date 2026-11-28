import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.app.config import MODELS, Settings
from backend.app.inference import OllamaProvider, ProviderError
from backend.app.main import create_app
from backend.app.resources import ResourceMonitor
from backend.app.schemas import Telemetry
from backend.app.streaming import Stream, sse

GPU = dict(temperature_c=50, throttled=False, total_mib=8188, used_mib=0,
           free_mib=7956, utilization_pct=0)


class Day8Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.settings = Settings(database=root / "gateway.sqlite3", router_artifacts=root / "missing",
                                 api_key="integration-test-only", request_max_bytes=2048)
        self.options = []
        self.provider = SimpleNamespace(installed=lambda: set(MODELS), close=lambda: None,
            request=lambda *a, **k: {"models":[]}, chat=self.chat, stream_chat=self.streaming,
            catalog=lambda: dict.fromkeys(MODELS,"fixture-digest"))
        self.headers = {"Authorization":"Bearer integration-test-only"}
        self.gpu = patch("backend.app.resources.sample_gpu", return_value=GPU)
        self.gpu.start()
        self.addCleanup(self.gpu.stop)

    def chat(self, model, prompt, **options):
        self.options.append((model, options))
        return "fixture", Telemetry(responding_model=model, done_reason="stop",
                                     input_tokens=7, output_tokens=2, total_tokens=9)

    def streaming(self, model, prompt, stream, **options):
        stream.content("")
        stream.content("caf\u00e9\nsecond line")
        stream.metrics["upstream_termination"] = "provider_done"
        return self.chat(model, prompt, **options)

    def client(self):
        return TestClient(create_app(self.settings, lambda _: self.provider))

    def compatible(self, client, **overrides):
        payload = {"model": "routeiq-economy", "messages": [
            {"role":"system","content":"Answer tersely"}, {"role":"assistant","content":"Previous answer"},
            {"role":"user","content":"a question"}], "max_completion_tokens":8}
        return client.post("/v1/chat/completions", headers=self.headers, json=payload | overrides)

    def test_native_unicode_stream_delivery_and_trace(self):
        with self.client() as client:
            response = client.post("/api/v1/chat/stream", json={"model":MODELS[0],"prompt":"test"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("text/event-stream", response.headers["content-type"])
            self.assertIn(sse({"content":"caf\u00e9\nsecond line","model":MODELS[0]}, "content"), response.text)
            result = json.loads(response.text.split("event: done\ndata: ")[1])
            self.assertGreaterEqual(result["delivery"]["ttft_ms"], result["delivery"]["dispatch_ms"])
            self.assertFalse(result["delivery"]["partial"])
            trace = client.get("/api/v1/metrics/requests/" + result["request_id"]).json()
            self.assertEqual(trace["request"]["delivery"]["upstream_termination"], "provider_done")
            self.assertEqual(len(trace["attempts"]), 1)

    def test_partial_failure_persisted_no_retry_or_cache(self):
        def fail(model, prompt, stream, **options):
            stream.content("partial")
            raise ProviderError("stream_interrupted", "fixture interrupted", 502)
        self.provider.stream_chat = fail
        with self.client() as client:
            response = client.post("/api/v1/chat/stream", json={"model":MODELS[0],"prompt":"What is DNS?","cache":"exact"})
            self.assertIn("event: content", response.text)
            self.assertIn("event: error", response.text)
            self.assertNotIn("event: done", response.text)
            trace = client.get("/api/v1/metrics/requests/" + response.headers["x-request-id"]).json()
            self.assertTrue(trace["request"]["delivery"]["partial"])
            self.assertEqual(trace["request"]["status"], "failure")
            self.assertIsNone(trace["request"]["live_output_tokens"])
            self.assertEqual(client.get("/api/v1/cache/stats").json()["entries"], 0)

    def test_cache_event_has_no_generated_ttft(self):
        with self.client() as client:
            body = {"model":MODELS[0],"prompt":"What is DNS?","cache":"exact","fallback":False}
            client.post("/api/v1/chat",json=body)
            response = client.post("/api/v1/chat/stream",json=body)
            self.assertIn("event: cached", response.text)
            self.assertNotIn("event: content",response.text)
            done = json.loads(response.text.split("event: done\ndata: ")[1])
            self.assertIsNone(done["delivery"]["ttft_ms"])
            self.assertEqual(len(self.options), 1)

    def test_auth_validation_and_ordered_roles(self):
        with self.client() as client:
            self.assertEqual(client.get("/v1/models").status_code,401)
            self.assertEqual(client.get("/v1/models",headers={"Authorization":"Bearer wrong"}).status_code,401)
            models = client.get("/v1/models",headers=self.headers).json()["data"]
            self.assertIn("routeiq-quality", {item["id"] for item in models})
            result = self.compatible(client, temperature=0.0).json()
            self.assertEqual(result["usage"]["completion_tokens"],2)
            self.assertEqual(result["choices"][0]["finish_reason"],"stop")
            model, options = self.options[-1]
            self.assertEqual(model,MODELS[0])
            self.assertEqual([m["role"] for m in options["messages"]],["system","assistant","user"])
            self.assertEqual(options["output_limit"],8)
            self.assertEqual(options["temperature"],0.0)
            self.assertEqual(self.compatible(client, max_tokens=9).status_code,400)
            self.assertEqual(self.compatible(client, tools=[]).status_code,400)
            self.assertEqual(self.compatible(client, messages=[{"role":"user","content":"x"*3000}]).status_code,413)
            self.assertEqual(client.post("/api/v1/chat/stream",json={
                "model":MODELS[0],"prompt":"test","expected_format":"integer","cascade":True}).status_code,422)

    def test_openai_chunks_finish_usage_and_terminal_error(self):
        with self.client() as client:
            response = self.compatible(client, stream=True, stream_options={"include_usage":True})
            chunks = [json.loads(line[6:]) for line in response.text.splitlines()
                      if line.startswith("data: ") and line != "data: [DONE]"]
            self.assertEqual(chunks[0]["choices"][0]["delta"]["role"],"assistant")
            self.assertEqual(chunks[-2]["choices"][0]["finish_reason"],"stop")
            self.assertEqual(chunks[-1]["choices"],[])
            self.assertEqual(chunks[-1]["usage"]["total_tokens"],9)
            self.assertTrue(response.text.endswith("data: [DONE]\n\n"))
            self.provider.stream_chat = lambda *args, **kwargs: (_ for _ in ()).throw(
                ProviderError("ollama_error","fixture failure",502))
            failed = self.compatible(client, stream=True)
            self.assertIn('"code": "ollama_error"',failed.text)
            self.assertNotIn("[DONE]",failed.text)

    def test_transport_streams_before_final_and_quarantines_cancel(self):
        observed = []
        class NativeBody(httpx.SyncByteStream):
            def __iter__(self):
                yield b'{"message":{"content":"first"}}\n'
                self_test.assertEqual(observed, ["first"])
                yield b'{"done":true,"done_reason":"length","eval_count":1}\n'
        self_test = self
        provider = OllamaProvider(self.settings)
        provider.client.close()
        requests = []
        def handler(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, stream=NativeBody())
        provider.client = httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(handler))
        self.addCleanup(provider.close)
        resources = ResourceMonitor()
        stream = Stream(0, resources)
        stream.content = observed.append
        response, metrics = provider.stream_chat(MODELS[0], "test", stream, output_limit=9)
        self.assertEqual((response, metrics.done_reason), ("first","length"))
        self.assertEqual(requests[0]["options"]["num_predict"], 9)
        self.assertTrue(requests[0]["stream"])
        stream = Stream(0,resources)
        stream.content = lambda _: stream.cancelled.set()
        with self.assertRaisesRegex(ProviderError, "cancelled"):
            provider.stream_chat(MODELS[0], "test", stream)
        self.assertTrue(resources.monitor_fault)
        self.assertEqual(stream.metrics["upstream_termination"], "unconfirmed")

    def test_thermal_stop_blocks_additional_content(self):
        resources = ResourceMonitor()
        stream = Stream(0,resources)
        stream.content("first")
        resources.stopped = True
        with self.assertRaisesRegex(ProviderError, "GPU monitoring"):
            stream.content("unsafe next chunk")
        self.assertEqual(stream.events.qsize(),1)

    def test_official_sdk_over_local_http_with_simulated_provider(self):
        import socket
        from threading import Thread
        from time import monotonic, sleep

        import openai
        import uvicorn

        server = uvicorn.Server(uvicorn.Config(
            create_app(self.settings, lambda _: self.provider), log_level="error", access_log=False))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            worker = Thread(target=server.run, kwargs={"sockets":[listener]}, daemon=True)
            worker.start()
            try:
                deadline = monotonic() + 10
                while not server.started and monotonic() < deadline:
                    sleep(.025)
                self.assertTrue(server.started)
                with openai.OpenAI(base_url=f"http://127.0.0.1:{port}/v1",
                                   api_key="integration-test-only", max_retries=0, timeout=10) as sdk:
                    self.assertIn(MODELS[0], {item.id for item in sdk.models.list().data})
                    options = dict(model=MODELS[0], messages=[dict(role="user", content="fixture")],
                                   max_completion_tokens=8)
                    answer = sdk.chat.completions.create(**options)
                    self.assertEqual(answer.usage.completion_tokens, 2)
                    with sdk.chat.completions.create(**options, stream=True,
                                                    stream_options={"include_usage":True}) as stream:
                        chunks = list(stream)
                    self.assertEqual(chunks[0].choices[0].delta.role, "assistant")
                    self.assertEqual(chunks[-2].choices[0].finish_reason, "stop")
                    self.assertEqual(chunks[-1].usage.total_tokens, 9)
            finally:
                server.should_exit = True
                worker.join(10)
