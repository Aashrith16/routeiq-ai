"""Opt-in response reuse for a bounded catalog of public definitions."""

import hashlib
import json
import re
from contextlib import closing
from time import perf_counter, time

TOPICS = ("sqlite", "dns", "https", "ram", "photosynthesis", "binary search", "http", "tcp", "mitosis")
TOPIC_PATTERN = "|".join(TOPICS)
CONCEPT = re.compile(
    rf"(?:what is (?:the meaning of )?|define |explain (?:what )?|give (?:me )?a definition of )"
    rf"(?P<topic>{TOPIC_PATTERN})(?: is)?[?.]?", re.I,
)


def public_intent(prompt):
    match = CONCEPT.fullmatch(prompt)
    return match["topic"].casefold() if match else None


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def faiss_module():
    try:
        import faiss
    except (ImportError, OSError):
        return None
    return faiss


class ResponseCache:
    def __init__(self, database, settings):
        self.database, self.settings = database, settings

    def lookup(self, prompt, scope, intent, mode, encoder):
        """Return the SQLite row, score, query vector, and embedding time."""
        key = digest([scope, prompt])
        now = time()
        with closing(self.database.connect()) as db:
            row = db.execute("SELECT * FROM response_cache WHERE cache_key=? AND expires>?", (key, now)).fetchone()
            candidates = []
            if row is None and mode == "semantic" and encoder is not None and faiss_module() is not None:
                candidates = db.execute("""
                    SELECT * FROM response_cache WHERE scope=? AND intent=? AND expires>? AND vector IS NOT NULL
                    ORDER BY id
                """, (scope, intent, now)).fetchall()
        if row is not None:
            return row, None, None, None
        if mode != "semantic" or encoder is None or faiss_module() is None:
            return None, None, None, None

        import numpy as np
        from backend.ml.features import EMBEDDING_DIMENSIONS, encode

        faiss = faiss_module()
        started = perf_counter()
        vector = np.ascontiguousarray(encode(encoder, [prompt]), dtype=np.float32)
        faiss.normalize_L2(vector)
        embedding_ms = (perf_counter() - started) * 1000
        if not candidates:
            return None, None, vector.tobytes(), embedding_ms
        # SQLite is the durable source of truth. Rebuilding a bounded index avoids stale IDs
        # after expiration, deletion, crashes, or writes from another process.
        index = faiss.IndexIDMap2(faiss.IndexFlatIP(EMBEDDING_DIMENSIONS))
        vectors = np.stack([np.frombuffer(item["vector"], dtype=np.float32) for item in candidates])
        ids = np.asarray([item["id"] for item in candidates], dtype=np.int64)
        index.add_with_ids(vectors, ids)
        distances, matches = index.search(vector, 1)
        score = float(distances[0, 0])
        if score >= self.settings.cache_similarity:
            found = next(item for item in candidates if item["id"] == int(matches[0, 0]))
            return found, score, vector.tobytes(), embedding_ms
        return None, score, vector.tobytes(), embedding_ms

    def insert(self, prompt, scope, intent, vector, response, telemetry):
        if len(response.encode()) > self.settings.cache_max_response_bytes:
            return
        now = time()
        with closing(self.database.connect()) as db, db:
            db.execute("DELETE FROM response_cache WHERE expires<=?", (now,))
            db.execute("""
                INSERT INTO response_cache(cache_key,scope,intent,vector,response,origin,expires)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(cache_key) DO UPDATE SET vector=excluded.vector, response=excluded.response,
                    origin=excluded.origin, expires=excluded.expires
            """, (digest([scope, prompt]), scope, intent, vector, response, telemetry.model_dump_json(),
                  now + self.settings.cache_ttl))
            db.execute("""
                DELETE FROM response_cache WHERE id IN (
                    SELECT id FROM response_cache ORDER BY id DESC LIMIT -1 OFFSET ?
                )
            """, (self.settings.cache_max_entries,))

    def stats(self):
        with closing(self.database.connect()) as db:
            entries = db.execute("SELECT COUNT(*) FROM response_cache WHERE expires>?", (time(),)).fetchone()[0]
            events = dict(db.execute("""
                SELECT json_extract(routing_json,'$.cache_status'),COUNT(*) FROM requests
                WHERE json_valid(routing_json) GROUP BY 1
            """))
        return {"entries": entries, "exact_hits": events.get("exact_hit", 0),
                "semantic_hits": events.get("semantic_hit", 0), "misses": events.get("miss", 0),
                "bypassed": events.get("bypass", 0)}

    def invalidate(self):
        with closing(self.database.connect()) as db, db:
            return db.execute("DELETE FROM response_cache").rowcount
