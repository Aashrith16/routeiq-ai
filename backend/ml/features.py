"""Prompt-only feature construction shared by training and serving."""

import hashlib
import re

import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
EMBEDDING_DIMENSIONS = 384


def text_stats(text):
    words = re.findall(r"\b\w+\b", text)
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if part.strip()]
    reasoning = re.findall(r"\b(?:explain|why|derive|prove|solve|compare|calculate|reason|therefore)\b", text, re.I)
    code = re.findall(r"```|\b(?:function|class|return|debug|compile|algorithm|python|sql|javascript)\b", text, re.I)
    return (
        len(text), len(words), len(sentences), sum(char.isdigit() for char in text),
        sum(char in "+-*/×÷=<>^%±∑√" for char in text), text.count("?"),
        sum(map(len, words)) / max(len(words), 1), len(reasoning), len(code),
    )


def load_encoder(local_only=True):
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(2)
    encoder = SentenceTransformer(
        EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device="cpu", local_files_only=local_only,
        trust_remote_code=False, model_kwargs={"use_safetensors": True},
    )
    if encoder.get_embedding_dimension() != EMBEDDING_DIMENSIONS:
        raise ValueError("Unexpected embedding dimension")
    return encoder


def encode(encoder, texts):
    return encoder.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False)


def cached_encode(encoder, texts, directory):
    directory.mkdir(parents=True, exist_ok=True)
    keys = [hashlib.sha256((EMBEDDING_REVISION + "\0" + text).encode()).hexdigest() for text in texts]
    missing = {key: text for key, text in zip(keys, texts) if not (directory / f"{key}.npy").exists()}
    if missing:
        for key, vector in zip(missing, encode(encoder, list(missing.values())), strict=True):
            temporary = directory / f"{key}.tmp"
            with temporary.open("wb") as file:
                np.save(file, vector, allow_pickle=False)
            temporary.replace(directory / f"{key}.npy")
    result = np.stack([np.load(directory / f"{key}.npy", allow_pickle=False) for key in keys])
    if result.shape != (len(texts), EMBEDDING_DIMENSIONS):
        raise ValueError("Invalid cached embedding shape")
    return result


class PromptFeatures:
    def __init__(self, subset="combined"):
        self.subset = subset
        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), max_features=2000, min_df=2, sublinear_tf=True)
        self.scaler = StandardScaler()

    def fit(self, texts):
        if self.subset in {"tfidf", "combined"}:
            self.tfidf.fit(texts)
        self.scaler.fit([text_stats(text) for text in texts])
        return self

    def transform(self, texts, vectors):
        stats = self.scaler.transform([text_stats(text) for text in texts])
        subset = getattr(self, "subset", "combined")
        parts = [csr_matrix(stats)]
        if subset in {"tfidf", "combined"}:
            parts.append(self.tfidf.transform(texts))
        if subset in {"embeddings", "combined"}:
            parts.append(csr_matrix(vectors))
        return hstack(parts, format="csr")


if __name__ == "__main__":
    model = load_encoder(local_only=False)
    print(encode(model, ["RouteIQ embedding verification"]).shape)
