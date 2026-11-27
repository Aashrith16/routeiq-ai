"""Load the trusted local router and choose a single model before generation."""

import hashlib
import json
from importlib.metadata import version

from backend.app.config import MODELS

LABELS = ("easy", "medium", "hard", "unresolved")
ARTIFACT_VERSION = 1
DEPENDENCIES = (
    "numpy", "scipy", "scikit-learn", "xgboost", "sentence-transformers",
    "transformers", "tokenizers", "torch", "joblib",
)


def dependencies():
    return {package: version(package) for package in DEPENDENCIES}


def choose(label, confidence, correctness, policy):
    fallback = policy.get("fallback", MODELS[-1])
    if label == "unresolved" or confidence < policy["confidence_floor"]:
        return fallback, f"{fallback} policy default for unresolved or low-confidence prediction"
    if correctness is not None:
        for model in policy["resource_order"]:
            if correctness[model] >= policy["correctness_threshold"]:
                return model, "Lowest measured latency among models meeting the fitted score threshold"
        return fallback, f"{fallback} policy default because no correctness score met the threshold"
    return MODELS[LABELS.index(label)], "Smallest model associated with the predicted answerability class"


class Router:
    def __init__(self, model, features, encoder, predictors, info):
        self.model = model
        self.features = features
        self.encoder = encoder
        self.predictors = predictors
        self.info = info

    def decide(self, prompt):
        from .features import encode

        subset = getattr(self.features, "subset", "combined")
        vectors = encode(self.encoder, [prompt]) if subset in {"combined", "embeddings"} else None
        features = self.features.transform([prompt], vectors)
        scores = self.model.predict_proba(features)[0]
        best = int(scores.argmax())
        label = self.info["label_mapping"][int(self.model.classes_[best])]
        confidence = float(scores[best])
        correctness = {name: float(model.predict_proba(features)[0, 1])
                       for name, model in self.predictors.items()} if self.predictors else None
        selected, explanation = choose(label, confidence, correctness, self.info["policy"])
        return selected, label, confidence, explanation


def load_router(directory, metadata_name="router.json", encoder=None):
    metadata = directory / metadata_name
    if not metadata.is_file():
        return None
    info = json.loads(metadata.read_text(encoding="utf-8"))
    if info["artifact_version"] != ARTIFACT_VERSION or info["dependencies"] != dependencies():
        raise ValueError("Incompatible router artifact version or dependencies")
    digest = info["artifact_sha256"]
    if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
        raise ValueError("Invalid router artifact digest")
    artifact = directory / f"router-{digest}.joblib"
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != digest:
        raise ValueError("Router artifact failed the integrity check")

    import joblib

    from .features import EMBEDDING_REVISION, load_encoder

    if info["embedding_revision"] != EMBEDDING_REVISION:
        raise ValueError("Incompatible encoder revision")
    model, features, predictors = joblib.load(artifact)
    router = Router(model, features, encoder if encoder is not None else load_encoder(), predictors, info)
    router.decide("Router readiness verification.")
    return router
