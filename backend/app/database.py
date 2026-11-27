import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .schemas import AttemptRecord, RequestRecord, RoutingMetadata


class Database:
    def __init__(self, path: Path):
        self.path = path

    def connect(self):
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS requests (
                    request_id TEXT PRIMARY KEY,
                    requested_model TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    latency_ms REAL NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('success', 'failure')),
                    error_code TEXT,
                    error_message TEXT
                );
                CREATE INDEX IF NOT EXISTS requests_timestamp ON requests(timestamp);
                CREATE TABLE IF NOT EXISTS inference_attempts (
                    attempt_id INTEGER PRIMARY KEY,
                    request_id TEXT NOT NULL REFERENCES requests(request_id),
                    model TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    attempt_latency_ms REAL NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('success', 'failure')),
                    error_code TEXT,
                    error_message TEXT,
                    responding_model TEXT,
                    input_tokens INTEGER,
                    output_tokens INTEGER,
                    total_tokens INTEGER,
                    ollama_total_ms REAL,
                    load_ms REAL,
                    prompt_eval_ms REAL,
                    generation_ms REAL,
                    tokens_per_second REAL
                );
                CREATE INDEX IF NOT EXISTS attempts_request ON inference_attempts(request_id);
                CREATE TABLE IF NOT EXISTS response_cache (
                    id INTEGER PRIMARY KEY,
                    cache_key TEXT UNIQUE NOT NULL,
                    scope TEXT NOT NULL,
                    intent TEXT NOT NULL,
                    vector BLOB,
                    response TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    expires REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS cache_scope ON response_cache(scope,intent,expires);
            """)
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for table, column in (("requests", "routing_json"), ("inference_attempts", "done_reason")):
                    if column not in {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}:
                        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    def record(self, record: RequestRecord, attempts: list[AttemptRecord]):
        values = record.model_dump()
        values["routing_json"] = json.dumps({key: values[key] for key in RoutingMetadata.model_fields})
        with closing(self.connect()) as connection, connection:
            connection.execute("""
                INSERT INTO requests (
                    request_id, requested_model, timestamp, latency_ms, status, error_code, error_message, routing_json
                ) VALUES (
                    :request_id, :requested_model, :timestamp, :latency_ms,
                    :status, :error_code, :error_message, :routing_json
                )
            """, values)
            for attempt in attempts:
                connection.execute("""
                    INSERT INTO inference_attempts (
                        request_id, model, timestamp, attempt_latency_ms, status, error_code,
                        error_message, responding_model, input_tokens, output_tokens,
                        total_tokens, ollama_total_ms, load_ms, prompt_eval_ms, generation_ms,
                        tokens_per_second, done_reason
                    ) VALUES (
                        :request_id, :model, :timestamp, :latency_ms,
                        :status, :error_code, :error_message, :responding_model, :input_tokens,
                        :output_tokens, :total_tokens, :ollama_total_ms, :load_ms,
                        :prompt_eval_ms, :generation_ms, :tokens_per_second, :done_reason
                    )
                """, attempt.model_dump() | {"request_id": record.request_id})

    def request_rows(self, connection, request_id=None, limit=50, offset=0):
        where = "WHERE r.request_id=?" if request_id is not None else ""
        params = (request_id, limit, offset) if request_id is not None else (limit, offset)
        rows = connection.execute(f"""
                SELECT r.*, a.responding_model, a.input_tokens, a.output_tokens,
                       a.total_tokens, a.ollama_total_ms, a.load_ms, a.prompt_eval_ms,
                       a.generation_ms, a.tokens_per_second, a.done_reason,
                       (SELECT COUNT(*) FROM inference_attempts WHERE request_id=r.request_id) AS historical_attempts
                FROM requests r LEFT JOIN inference_attempts a ON a.attempt_id = (
                    SELECT MAX(attempt_id) FROM inference_attempts WHERE request_id = r.request_id
                )
                {where} ORDER BY r.timestamp DESC, r.request_id DESC LIMIT ? OFFSET ?
            """, params)
        records = []
        for row in rows:
            data = dict(row)
            stored = data.pop("routing_json")
            routing = json.loads(stored) if stored else {"selected_model": data["responding_model"]}
            if routing.get("cache_status") in {"exact_hit", "semantic_hit"}:
                data.update(responding_model=routing["cached_responding_model"], input_tokens=0,
                            output_tokens=0, total_tokens=0)
            history = data.pop("historical_attempts")
            routing.setdefault("attempt_count", history)
            if history == 1 and "live_total_tokens" not in routing:
                for field in ("input_tokens", "output_tokens", "total_tokens"):
                    routing.setdefault(f"live_{field}", data[field])
                routing.setdefault("live_token_totals_complete", data["total_tokens"] is not None)
            records.append(RequestRecord.model_validate(data | routing))
        return records

    def recent(self, limit: int, offset: int):
        with closing(self.connect()) as connection:
            return self.request_rows(connection, limit=limit, offset=offset)

    def trace(self, request_id):
        with closing(self.connect()) as connection:
            connection.execute("BEGIN")
            records = self.request_rows(connection, request_id, limit=1)
            if not records:
                return None
            rows = connection.execute("""
                SELECT *, attempt_latency_ms AS latency_ms FROM inference_attempts
                WHERE request_id=? ORDER BY attempt_id
            """, (request_id,))
            return records[0], [AttemptRecord.model_validate(dict(row)) for row in rows]

    def check(self):
        with closing(self.connect()) as connection:
            connection.execute("SELECT 1 FROM requests LIMIT 1").fetchone()

    def summary(self):
        with closing(self.connect()) as connection:
            requests = connection.execute("""
                SELECT COUNT(*) AS requests, COUNT(CASE WHEN status = 'success' THEN 1 END) AS successes,
                       COUNT(CASE WHEN status = 'failure' THEN 1 END) AS failures,
                       AVG(CASE WHEN status = 'success' THEN latency_ms END) AS mean_success_latency_ms
                FROM requests
            """).fetchone()
            attempts = connection.execute("""
                SELECT COUNT(*) AS attempts, COUNT(total_tokens) AS attempts_with_token_totals,
                       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                       SUM(total_tokens) AS total_tokens
                FROM inference_attempts
            """).fetchone()
            return dict(requests) | dict(attempts)

    def models(self):
        with closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute("""
                SELECT model, COUNT(*) AS attempts,
                       COUNT(CASE WHEN status='success' THEN 1 END) AS successes,
                       COUNT(CASE WHEN status='failure' THEN 1 END) AS failures,
                       COUNT(total_tokens) AS attempts_with_token_totals,
                       SUM(input_tokens) AS input_tokens, SUM(output_tokens) AS output_tokens,
                       SUM(total_tokens) AS total_tokens, AVG(attempt_latency_ms) AS mean_attempt_latency_ms
                FROM inference_attempts GROUP BY model ORDER BY model
            """)]
