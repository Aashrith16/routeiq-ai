"""Arena session records and exports. Inference stays in the shared gateway."""
import csv
import io
import json
from contextlib import closing
from datetime import datetime, timezone
from threading import BoundedSemaphore
from typing import Annotated
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .config import MODELS
from .inference import ProviderError


class ComparisonInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    models: Annotated[list[str], Field(min_length=2, max_length=3)]
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    max_output_tokens: Annotated[int, Field(strict=True, ge=1, le=1024)] = 64
    temperature: Annotated[float, Field(strict=True, ge=0, le=2)] = 0
    reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)] | None = None

    @field_validator("models")
    @classmethod
    def validate_models(cls, models):
        if len(set(models)) != len(models) or any(model not in MODELS for model in models):
            raise ValueError("Choose distinct supported models")
        return models


def score(response, reference):
    if reference is None or response is None:
        return None
    return dict(method="trimmed_exact_match", matched=response.strip() == reference.strip())


class Arena:
    def __init__(self, database):
        self.database = database
        self.slot = BoundedSemaphore(1)

    def initialize(self):
        with closing(self.database.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS comparisons (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL,
                cancel_requested INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL)""")
            unfinished = db.execute("SELECT id, body FROM comparisons WHERE status='running'").fetchall()
            for row in unfinished:
                body = json.loads(row["body"])
                for result in body["results"]:
                    if result["status"] in {"running", "pending"}:
                        result["status"] = "unknown_upstream" if result["status"] == "running" else "skipped"
                        result["reason"] = "Gateway restarted before session finished"
                db.execute("UPDATE comparisons SET status='interrupted', body=? WHERE id=?",
                           (json.dumps(body), row["id"]))
            return bool(unfinished)

    def create(self, options, context_size):
        identifier = uuid4().hex
        created = datetime.now(timezone.utc).isoformat()
        body = dict(settings=options.model_dump() | {"context_size": context_size, "cache": "off"},
                    provenance="local_live", results=[
                        dict(model=model, status="pending", response=None, metrics=None, scoring=None, reason=None)
                        for model in options.models])
        with closing(self.database.connect()) as db, db:
            db.execute("INSERT INTO comparisons VALUES (?,?,?,0,?)",
                       (identifier, created, "created", json.dumps(body)))
        return self.get(identifier)

    def get(self, identifier):
        with closing(self.database.connect()) as db:
            row = db.execute("SELECT * FROM comparisons WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ProviderError("comparison_not_found", "Comparison not found", 404)
        return dict(id=row["id"], created=row["created"], status=row["status"],
                    cancel_requested=bool(row["cancel_requested"])) | json.loads(row["body"])

    def list(self, limit, offset):
        with closing(self.database.connect()) as db:
            rows = db.execute("SELECT id,created,status,body FROM comparisons ORDER BY created DESC LIMIT ? OFFSET ?",
                              (limit, offset)).fetchall()
        return [dict(id=row["id"], created=row["created"], status=row["status"],
                     models=json.loads(row["body"])["settings"]["models"]) for row in rows]

    def claim(self, identifier):
        self.get(identifier)
        with closing(self.database.connect()) as db, db:
            changed = db.execute("""UPDATE comparisons SET status='running'
                                    WHERE id=? AND status='created' AND cancel_requested=0""",
                                 (identifier,)).rowcount
        if not changed:
            raise ProviderError("comparison_state", "Only a new comparison can be started", 409)

    def save(self, session, status):
        body = {key: session[key] for key in ("settings", "provenance", "results")}
        with closing(self.database.connect()) as db, db:
            # Preserve an asynchronous cancellation request even during final commit.
            db.execute("""UPDATE comparisons SET status=CASE WHEN cancel_requested=1 AND ?!='running'
                         THEN 'cancelled' ELSE ? END,body=? WHERE id=?""",
                       (status, status, json.dumps(body), session["id"]))

    def cancel(self, identifier):
        self.get(identifier)
        with closing(self.database.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status,body FROM comparisons WHERE id=?", (identifier,)).fetchone()
            if row["status"] == "created":
                body = json.loads(row["body"])
                for result in body["results"]:
                    result.update(status="skipped", reason="Cancelled before dispatch")
                db.execute("UPDATE comparisons SET cancel_requested=1,status='cancelled',body=? WHERE id=?",
                           (json.dumps(body), identifier))
            elif row["status"] == "running":
                db.execute("UPDATE comparisons SET cancel_requested=1 WHERE id=?", (identifier,))
        return self.get(identifier)

    def cancelled(self, identifier):
        with closing(self.database.connect()) as db:
            return bool(db.execute("SELECT cancel_requested FROM comparisons WHERE id=?", (identifier,)).fetchone()[0])

    def execute(self, identifier, dispatch):
        session = self.get(identifier)
        settings = session["settings"]
        final, interruption = "completed", None
        for result in session["results"]:
            if self.cancelled(identifier):
                final, interruption = "cancelled", "Cancellation requested"
            if interruption:
                result.update(status="skipped", reason=interruption)
                continue
            result["status"] = "running"
            self.save(session, "running")
            try:
                answer = dispatch(result["model"], result, settings)
                if answer.responding_model != result["model"]:
                    raise ProviderError("model_identity_unconfirmed", "Provider model identity did not match the selection", 502)
                if answer.done_reason != "stop":
                    result.update(status="incomplete", response=answer.response,
                                  reason="Output limit reached" if answer.done_reason == "length"
                                  else "Provider completion reason is unavailable")
                    final = "partial"
                else:
                    result.update(status="completed", response=answer.response,
                                  scoring=score(answer.response, settings["reference"]))
            except ProviderError as error:
                blocked = error.code in {"inference_paused", "resource_deferred", "gpu_safety_stop", "gateway_busy"}
                cancelled = error.code == "comparison_cancelled"
                unknown = error.code in {"ollama_timeout", "upstream_unconfirmed"}
                status = "cancelled" if cancelled else "unknown_upstream" if unknown else "deferred" if blocked else "failed"
                result.update(status=status, reason=str(error))
                if blocked or cancelled or unknown:
                    interruption = str(error)
                    final = "cancelled" if cancelled else "deferred" if blocked else "failed"
                else:
                    final = "failed"
            except Exception:
                result.update(status="failed", reason="Gateway could not persist or complete the attempt")
                final, interruption = "failed", result["reason"]
            self.save(session, "running")
        if final not in {"completed", "cancelled"} and any(r["status"] == "completed" for r in session["results"]):
            final = "partial"
        self.save(session, final)


def export_csv(session):
    def safe(value):
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or
                                       value.startswith(("\t", "\r", "\n"))):
            return "'" + value
        return value

    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["comparison_id", "created", "provenance", "session_status", "model", "status", "temperature",
                     "context_size", "max_output_tokens", "cache", "latency_ms", "load_ms", "generation_ms",
                     "input_tokens", "output_tokens", "finish_reason", "response", "scoring", "reason", "metrics"])
    for result in session["results"]:
        settings = session["settings"]
        metrics = result["metrics"] or {}
        writer.writerow(map(safe, [session["id"], session["created"], session["provenance"], session["status"],
                                  result["model"], result["status"], settings["temperature"], settings["context_size"],
                                  settings["max_output_tokens"], settings["cache"], metrics.get("latency_ms"),
                                  metrics.get("load_ms"), metrics.get("generation_ms"), metrics.get("input_tokens"),
                                  metrics.get("output_tokens"), metrics.get("done_reason"), result["response"],
                                  result["scoring"], result["reason"], result["metrics"]]))
    return stream.getvalue()
