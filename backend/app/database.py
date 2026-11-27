import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .schemas import RequestRecord, RoutingMetadata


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
            """)
            with connection:
                connection.execute("BEGIN IMMEDIATE")
                for table, column in (("requests", "routing_json"), ("inference_attempts", "done_reason")):
                    if column not in {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}:
                        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    def record(self, record: RequestRecord, attempt_timestamp=None, attempt_latency_ms=None):
        values = record.model_dump()
        values["routing_json"] = json.dumps({key: values[key] for key in RoutingMetadata.model_fields})
        values["attempt_model"] = record.selected_model or record.requested_model
        with closing(self.connect()) as connection, connection:
            connection.execute("""
                INSERT INTO requests (
                    request_id, requested_model, timestamp, latency_ms, status, error_code, error_message, routing_json
                ) VALUES (
                    :request_id, :requested_model, :timestamp, :latency_ms,
                    :status, :error_code, :error_message, :routing_json
                )
            """, values)
            if attempt_timestamp is not None:
                connection.execute("""
                    INSERT INTO inference_attempts (
                        request_id, model, timestamp, attempt_latency_ms, status, error_code,
                        error_message, responding_model, input_tokens, output_tokens,
                        total_tokens, ollama_total_ms, load_ms, prompt_eval_ms, generation_ms,
                        tokens_per_second, done_reason
                    ) VALUES (
                        :request_id, :attempt_model, :attempt_timestamp, :attempt_latency_ms,
                        :status, :error_code, :error_message, :responding_model, :input_tokens,
                        :output_tokens, :total_tokens, :ollama_total_ms, :load_ms,
                        :prompt_eval_ms, :generation_ms, :tokens_per_second, :done_reason
                    )
                """, dict(values, attempt_timestamp=attempt_timestamp, attempt_latency_ms=attempt_latency_ms))

    def recent(self, limit: int, offset: int):
        with closing(self.connect()) as connection:
            rows = connection.execute("""
                SELECT r.*, a.responding_model, a.input_tokens, a.output_tokens,
                       a.total_tokens, a.ollama_total_ms, a.load_ms, a.prompt_eval_ms,
                       a.generation_ms, a.tokens_per_second, a.done_reason
                FROM requests r LEFT JOIN inference_attempts a ON a.attempt_id = (
                    SELECT MAX(attempt_id) FROM inference_attempts WHERE request_id = r.request_id
                )
                ORDER BY r.timestamp DESC, r.request_id DESC LIMIT ? OFFSET ?
            """, (limit, offset))
            records = []
            for row in rows:
                data = dict(row)
                stored = data.pop("routing_json")
                routing = json.loads(stored) if stored else {"selected_model": data["responding_model"]}
                records.append(RequestRecord.model_validate(data | routing))
            return records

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
