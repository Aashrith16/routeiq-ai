"""Day 9 verification uses fixture providers only."""
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.arena import Arena, ComparisonInput
from backend.app.config import MODELS, Settings
from backend.app.database import Database
from backend.app.experiments import paired_results, recorded_experiments
from backend.app.inference import ProviderError
from backend.app.main import create_app
from backend.app.schemas import Telemetry

GPU = dict(temperature_c=50, throttled=False, total_mib=8188, used_mib=0,
           free_mib=7956, utilization_pct=0)
PATH = "/api/v1/comparisons"


class ArenaTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = Settings(database=self.root/"arena.sqlite3", router_artifacts=self.root/"missing",
                                 api_key="fixture-only")
        self.calls = []
        self.provider = SimpleNamespace(installed=lambda:set(MODELS), request=lambda *a,**k:{"models":[]},
                                        close=lambda:None, chat=self.chat)
        mock = patch("backend.app.resources.sample_gpu", return_value=GPU)
        self.sample = mock.start()
        self.addCleanup(mock.stop)

    def chat(self, model, prompt, **options):
        self.calls.append((model,prompt,options))
        return "=2+2", Telemetry(responding_model=model, done_reason="stop", output_tokens=4,
                                 input_tokens=8,total_tokens=12, load_ms=20)

    def client(self, **changes):
        return TestClient(create_app(self.settings.model_copy(update=changes), lambda _:self.provider),
                          base_url="http://127.0.0.1:8789")

    def create(self, client, **changes):
        return client.post(PATH,json={"models":list(MODELS[:2]),"prompt":"shared","reference":"=2+2",
                                      "max_output_tokens":8,"temperature":0.4} | changes)

    def test_sequential_shared_configuration_persists_and_exports(self):
        with self.client() as client:
            draft = self.create(client).json()
            url = PATH + "/" + draft["id"]
            self.assertEqual(client.post(url + "/start").status_code,202)
            saved = client.get(url).json()
            self.assertEqual(saved["status"],"completed")
            self.assertEqual(self.calls, [(model,"shared",{"output_limit":8,"temperature":.4}) for model in MODELS[:2]])
            self.assertTrue(all(result["scoring"]["matched"] for result in saved["results"]))
            self.assertTrue(all(result["metrics"]["cache_status"] == "bypass" for result in saved["results"]))
            self.assertEqual(client.get(url + "/export?format=json").json(),saved)
            rows = list(csv.DictReader(io.StringIO(client.get(url + "/export?format=csv").text)))
            self.assertEqual(rows[0]["response"],"'=2+2")
            self.assertEqual(rows[0]["load_ms"],"20.0")
            self.assertEqual(len(client.get("/api/v1/metrics/requests").json()),2)
            self.assertEqual(client.post(url + "/start").status_code,409)

    def test_input_origin_and_cancel_before_start(self):
        with self.client() as client:
            self.assertEqual(self.create(client,models=[MODELS[0]]*2).status_code,400)
            self.assertEqual(self.create(client,models=[MODELS[0],"bad"]).status_code,400)
            self.assertEqual(self.create(client,max_output_tokens=257).status_code,422)
            self.assertEqual(self.create(client,prompt="x"*2300).status_code,422)
            url = PATH + "/" + self.create(client).json()["id"]
            self.assertEqual(client.get(url,headers={"Host":"untrusted.example"}).status_code,403)
            self.assertEqual(client.post(url+"/start",headers={"Origin":"https://untrusted.example"}).status_code,403)
            self.assertEqual(client.post(url+"/cancel").json()["status"],"cancelled")
            self.assertEqual(client.post(url+"/start").status_code,409)
            self.assertEqual(self.calls,[])

    def test_pause_blocks_all_dispatch_survives_app_restart(self):
        for _ in range(2):
            with self.client(inference_paused=True) as client:
                url = PATH + "/" + self.create(client).json()["id"]
                self.assertEqual(client.post(url+"/start").status_code,503)
                self.assertEqual(client.get("/api/v1/resources").json()["state"],"paused")
                payload = {"model":MODELS[0],"prompt":"no"}
                for endpoint in ("/api/v1/chat","/api/v1/chat/stream"):
                    self.assertEqual(client.post(endpoint,json=payload).status_code,503)
                self.assertEqual(client.post("/v1/chat/completions",headers={"Authorization":"Bearer fixture-only"},
                    json={"model":MODELS[0],"messages":[{"role":"user","content":"blocked"}]}).status_code,503)
        self.assertEqual(self.calls,[])

    def test_mid_session_thermal_stop_preserves_first_model(self):
        # First model checks before and after. Next model sees the unsafe sample before dispatch.
        self.sample.side_effect = [GPU, GPU, GPU | {"throttled":True}]
        with self.client() as client:
            url = PATH + "/" + self.create(client,models=list(MODELS)).json()["id"]
            client.post(url+"/start")
            result = client.get(url).json()
            self.assertEqual(result["status"],"partial")
            self.assertEqual([row["status"] for row in result["results"]],["completed","deferred","skipped"])
            self.assertEqual([call[0] for call in self.calls],[MODELS[0]])

    def test_limits_and_telemetry_unavailable(self):
        for sample in (RuntimeError("offline"), GPU | {"free_mib":500}):
            self.sample.side_effect = sample if isinstance(sample,Exception) else None
            if isinstance(sample,dict):
                self.sample.return_value = sample
            with self.client() as client:
                url = PATH + "/" + self.create(client).json()["id"]
                client.post(url+"/start")
                self.assertEqual(client.get(url).json()["status"],"deferred")
        self.assertEqual(self.calls,[])

    def test_timeout_never_falls_back_and_quarantines_upstream(self):
        def timeout(model, prompt, **options):
            self.calls.append(model)
            raise ProviderError("ollama_timeout","fixture timeout",504)
        self.provider.chat = timeout
        with self.client() as client:
            url = PATH + "/" + self.create(client).json()["id"]
            client.post(url+"/start")
            rows = client.get(url).json()["results"]
            self.assertEqual([row["status"] for row in rows],["unknown_upstream","skipped"])
            self.assertIsNone(rows[0]["metrics"]["output_tokens"])
            second = PATH + "/" + self.create(client).json()["id"]
            self.assertEqual(client.post(second+"/start").status_code,503)
            self.assertEqual(self.calls,[MODELS[0]])

    def test_cancelling_active_attempt_holds_shared_gate(self):
        entered, release = Event(), Event()
        def wait(model,prompt,**options):
            entered.set()
            release.wait(5)
            return self.chat(model,prompt,**options)
        self.provider.chat = wait
        with self.client() as client:
            url = PATH + "/" + self.create(client).json()["id"]
            worker = Thread(target=lambda:client.post(url+"/start"))
            worker.start()
            try:
                self.assertTrue(entered.wait(5))
                second = PATH + "/" + self.create(client).json()["id"]
                self.assertEqual(client.post(second+"/start").status_code,429)
                body = {"model":"auto","strategy":"resource_aware","prompt":"other"}
                self.assertEqual(client.post("/api/v1/chat",json=body).status_code,429)
                self.assertTrue(client.post(url+"/cancel").json()["cancel_requested"])
            finally:
                release.set()
                worker.join(5)
            result = client.get(url).json()
            self.assertEqual(result["status"],"cancelled")
            self.assertEqual([row["status"] for row in result["results"]],["cancelled","skipped"])
            self.assertIsNone(result["results"][0]["response"])

    def test_restart_marks_interrupted_and_pairing_does_not_invent_text(self):
        db = Database(self.settings.database)
        db.initialize()
        arena = Arena(db)
        arena.initialize()
        draft = arena.create(ComparisonInput(models=list(MODELS[:2]),prompt="test"),2048)
        arena.claim(draft["id"])
        draft["results"][0]["status"]="running"
        arena.save(draft,"running")
        self.assertTrue(Arena(db).initialize())
        self.assertEqual(arena.get(draft["id"])["results"][0]["status"],"unknown_upstream")
        day = self.root/"day5"
        day.mkdir()
        (day/"manifest.json").write_text(json.dumps({"fingerprint":"f"}))
        rows = [dict(id="one",dataset="MMLU",model=model,fingerprint="f",outcome="correct",correct=True)
                for model in MODELS]
        rows.append(rows[0] | {"id":"unpaired"})
        (day/"raw-results.jsonl").write_text("\n".join(map(json.dumps,rows)))
        result = paired_results(self.root)
        self.assertEqual(len(result),1)
        self.assertIsNone(result[0]["results"][0]["response"])
        self.assertNotEqual(recorded_experiments(self.root)["aggregates"][0]["evaluation_status"],"complete")

    def test_length_limited_results_are_incomplete_and_unscored(self):
        def limited(model, prompt, **options):
            self.calls.append(model)
            return "partial", Telemetry(responding_model=model, done_reason="length", output_tokens=8)
        self.provider.chat = limited
        with self.client() as client:
            url = PATH + "/" + self.create(client).json()["id"]
            client.post(url+"/start")
            result = client.get(url).json()
            self.assertEqual(result["status"], "partial")
            self.assertEqual([row["status"] for row in result["results"]], ["incomplete","incomplete"])
            self.assertTrue(all(row["scoring"] is None for row in result["results"]))
