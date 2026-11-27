import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import joblib
import numpy as np
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sklearn.linear_model import LogisticRegression

from backend.app.config import MODELS, Settings
from backend.app.main import create_app
from backend.app.schemas import Telemetry
from backend.ml.dataset import MMLU, Question, prompt_for, question_text, validate_unique
from backend.ml.features import EMBEDDING_REVISION, PromptFeatures, text_stats
from backend.ml.router import choose, load_router
from benchmarks.label import complexity, selected_questions
from benchmarks.pilot import extract_answer


def sample(**updates):
    fields = dict(id="row-a", dataset=MMLU, config="all", revision="a" * 40,
                  original_split="dev", split="train", row_index=0,
                  question="Compare these values: 1+2?", options=["1", "2", "3", "4"],
                  subject="mathematics", answer="C")
    return Question.model_validate(fields | updates)


class DatasetAndFeatureTests(unittest.TestCase):
    def test_invalid_schema(self):
        for updates in ({"answer": "Z"}, {"options": ["1"]}, {"split": "test"}, {"revision": "main"}):
            with self.subTest(updates=updates), self.assertRaises(ValidationError):
                sample(**updates)

    def test_duplicate_across_splits(self):
        duplicate = sample(id="row-b", original_split="test", split="test",
                           question="  COMPARE these values  1+2? ")
        with self.assertRaisesRegex(ValueError, "Duplicate question"):
            validate_unique([sample(), duplicate])

    def test_labeling_and_holdout(self):
        self.assertEqual(complexity(dict(zip(MODELS, [True, False, False]))), "easy")
        self.assertEqual(complexity(dict(zip(MODELS, [False, True, False]))), "medium")
        self.assertEqual(complexity(dict(zip(MODELS, [False, False, True]))), "hard")
        self.assertEqual(complexity(dict(zip(MODELS, [False, False, False]))), "unresolved")
        self.assertIsNone(complexity(dict(zip(MODELS, [False, None, True]))))
        self.assertEqual(len(selected_questions([sample(), sample(original_split="test", split="test")], "expand")), 1)

    def test_answer_parsing(self):
        self.assertEqual(extract_answer(MMLU, "Final Answer: (D)."), "D")
        self.assertEqual(extract_answer(MMLU, "A. individualism."), "A")
        self.assertIsNone(extract_answer(MMLU, "A. first\nB. second"))
        self.assertEqual(extract_answer("openai/gsm8k", "steps\n**Final answer: $1,200.00**"), "1.2E+3")
        self.assertEqual(extract_answer("openai/gsm8k", "Therefore, they made $864. #### 864"), "864")
        self.assertIsNone(extract_answer("openai/gsm8k", "#### 8 #### 888"))
        self.assertIsNone(extract_answer("openai/gsm8k", "17 apples were sold in the first week."))

    def test_prompt_only_and_feature_consistency(self):
        left, right = sample(answer="A"), sample(answer="D", subject="different")
        self.assertEqual(prompt_for(left), prompt_for(right))
        self.assertEqual(question_text(left), question_text(right))
        text = question_text(left)
        stats = text_stats(text)
        self.assertEqual(stats[5], 1)
        self.assertGreater(stats[7], 0)
        data = [text, "Compare a second question."]
        vectors = np.zeros((2, 384), dtype=np.float32)
        pipeline = PromptFeatures().fit(data)
        np.testing.assert_allclose(pipeline.transform(data, vectors)[0].toarray(),
                                   pipeline.transform([text], vectors[:1]).toarray())
        self.assertNotIn("validationonlyword", pipeline.tfidf.vocabulary_)
        pipeline.transform(["validationonlyword"], vectors[:1])
        self.assertNotIn("validationonlyword", pipeline.tfidf.vocabulary_)

    def test_low_confidence_and_model_correctness_policy(self):
        policy = dict(confidence_floor=.4, correctness_threshold=.6, resource_order=list(MODELS))
        self.assertEqual(choose("easy", .3, None, policy)[0], MODELS[-1])
        self.assertEqual(choose("hard", .8, dict(zip(MODELS, [.7, .1, .8])), policy)[0], MODELS[0])
        self.assertEqual(choose("unresolved", .8, None, policy)[0], MODELS[-1])


class ApiRouterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.settings = Settings(database=root / "test.sqlite3", router_artifacts=root / "artifacts")
        self.provider = SimpleNamespace(installed=lambda: set(MODELS), close=lambda: None,
                                        chat=lambda model, _: ("test output", Telemetry(responding_model=model)))

    def client(self):
        return TestClient(create_app(self.settings, lambda _: self.provider))

    def test_untrained_and_manual(self):
        self.assertIsNone(load_router(self.settings.router_artifacts))
        with self.client() as client:
            self.assertEqual(client.get("/api/v1/router/info").json()["status"], "untrained")
            auto = client.post("/api/v1/chat", json={"model": "auto", "prompt": "Test"})
            self.assertEqual(auto.status_code, 503)
            self.assertEqual(auto.json()["error"]["code"], "router_unavailable")
            manual = client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "Test"}).json()
            self.assertEqual(manual["routing_strategy"], "manual")
            self.assertEqual(manual["selected_model"], MODELS[0])
            self.assertIsNone(manual["router_confidence"])

    def test_invalid_artifact_preserves_manual_inference(self):
        self.settings.router_artifacts.mkdir()
        (self.settings.router_artifacts / "router.json").write_text('{"artifact_version":-1}', encoding="utf-8")
        with self.assertRaises(ValueError):
            load_router(self.settings.router_artifacts)
        with self.client() as client:
            self.assertEqual(client.get("/health").json()["router"], "invalid")
            self.assertEqual(client.post("/api/v1/chat", json={"model": MODELS[0], "prompt": "Test"}).status_code, 200)
            self.assertEqual(client.post("/api/v1/chat", json={"model": "auto", "prompt": "Test"}).status_code, 503)

    def test_digest_is_checked_before_deserialization(self):
        self.settings.router_artifacts.mkdir()
        path = self.settings.router_artifacts
        digest = "a" * 64
        (path / "router.json").write_text(json.dumps(dict(artifact_version=1, dependencies={}, artifact_sha256=digest)))
        (path / f"router-{digest}.joblib").write_bytes(b"untrusted fixture")
        with patch("backend.ml.router.dependencies", return_value={}), patch("joblib.load") as deserialize:
            with self.assertRaisesRegex(ValueError, "integrity"):
                load_router(path)
        deserialize.assert_not_called()

    def test_valid_artifact_reloads_and_predicts(self):
        path = self.settings.router_artifacts
        path.mkdir()
        vectors = np.zeros((4, 384), dtype=np.float32)
        texts = ["Simple prompt.", "Simple question.", "Explain proofs.", "Explain derivations."]
        features = PromptFeatures().fit(texts)
        estimator = LogisticRegression().fit(features.transform(texts, vectors), [0, 0, 1, 1])
        artifact = path / "temporary.joblib"
        joblib.dump((estimator, features, {}), artifact)
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        artifact.rename(path / f"router-{digest}.joblib")
        info = dict(artifact_version=1, dependencies={}, artifact_sha256=digest,
                    embedding_revision=EMBEDDING_REVISION, label_mapping=["easy", "medium"],
                    policy={"confidence_floor": 0})
        (path / "router.json").write_text(json.dumps(info), encoding="utf-8")
        with (patch("backend.ml.router.dependencies", return_value={}),
              patch("backend.ml.features.load_encoder", return_value=object()),
              patch("backend.ml.features.encode", return_value=vectors[:1])):
            router = load_router(path)
            model, label, confidence, _ = router.decide(texts[0])
        self.assertEqual((model, label), (MODELS[0], "easy"))
        self.assertAlmostEqual(confidence, estimator.predict_proba(features.transform(texts[:1], vectors[:1]))[0, 0])

    def test_auto_metadata_and_existing_database_migration(self):
        with closing(sqlite3.connect(self.settings.database)) as db, db:
            db.execute("""
                CREATE TABLE requests(request_id TEXT PRIMARY KEY, requested_model TEXT NOT NULL,
                    timestamp TEXT NOT NULL, latency_ms REAL NOT NULL, status TEXT NOT NULL,
                    error_code TEXT, error_message TEXT)
            """)
            db.execute("INSERT INTO requests VALUES ('old', ?, '2020-01-01', 4, 'success', NULL, NULL)", (MODELS[0],))

        router = SimpleNamespace(info={"algorithm": "fixture", "label_mapping": ["medium"]},
                                 decide=lambda _: (MODELS[1], "medium", .75, "fixture result"))
        with patch("backend.app.main.load_router", return_value=router), self.client() as client:
            result = client.post("/api/v1/chat", json={"model": "auto", "prompt": "Test"}).json()
            self.assertEqual(client.get("/health").json()["router"], "ready")
            self.assertEqual(result["requested_model"], "auto")
            self.assertEqual(result["selected_model"], MODELS[1])
            self.assertEqual(result["responding_model"], MODELS[1])
            self.assertEqual(result["predicted_complexity"], "medium")
            self.assertEqual(result["router_confidence"], .75)
            self.assertGreaterEqual(result["routing_duration_ms"], 0)
        with self.client() as client:
            rows = client.get("/api/v1/metrics/requests").json()
            self.assertEqual([row["request_id"] for row in rows], [result["request_id"], "old"])
            self.assertEqual(rows[0]["selected_model"], MODELS[1])
        with closing(sqlite3.connect(self.settings.database)) as db:
            self.assertEqual(db.execute("SELECT model FROM inference_attempts").fetchone(), (MODELS[1],))
