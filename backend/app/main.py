import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Lock
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .config import MODELS, Settings
from .database import Database
from .inference import OllamaProvider, ProviderError
from .schemas import ChatRequest, ChatResponse, RequestRecord, Telemetry


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def error(code, message, status, request_id=None, headers=None):
    return JSONResponse(
        {"error": {"code": code, "message": message, "request_id": request_id}},
        status_code=status,
        headers=headers,
    )


def create_app(settings=None, provider_factory=OllamaProvider):
    settings = settings or Settings.from_env()
    database = Database(settings.database)
    gate = Lock()

    @asynccontextmanager
    async def lifespan(app):
        database.initialize()
        app.state.provider = provider_factory(settings)
        try:
            yield
        finally:
            app.state.provider.close()

    app = FastAPI(title="RouteIQ AI", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def request_context(request, call_next):
        request.state.request_id = uuid4().hex
        request.state.started = perf_counter()
        request.state.timestamp = timestamp()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Server-Timing"] = f"routeiq;dur={(perf_counter() - request.state.started) * 1000:.3f}"
        return response

    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return error(exc.code, str(exc), exc.status, request.state.request_id)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return error("invalid_request", "Check the request against the API schema", 422, request.state.request_id)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error("http_error", str(exc.detail), exc.status_code, request.state.request_id, exc.headers)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(request, exc):
        return error("storage_error", "Request storage is unavailable", 503, request.state.request_id)

    @app.get("/health")
    def health(request: Request):
        request.app.state.provider.installed()
        return {"status": "ok", "ollama": "connected", "router": "untrained"}

    @app.get("/api/v1/models")
    def models(request: Request):
        installed = request.app.state.provider.installed()
        return {"models": [{"name": model, "available": model in installed} for model in MODELS]}

    @app.post("/api/v1/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request):
        provider = request.app.state.provider
        telemetry = Telemetry()
        failure = None
        attempt_time = None
        attempt_latency = None
        try:
            if body.model not in MODELS:
                raise ProviderError("unsupported_model", "Select a supported model", 400)
            with gate:
                if body.model not in provider.installed():
                    raise ProviderError("model_unavailable", "Model is unavailable in Ollama", 503)
                attempt_time = timestamp()
                started = perf_counter()
                try:
                    response, telemetry = provider.chat(body.model, body.prompt)
                finally:
                    attempt_latency = (perf_counter() - started) * 1000
        except ProviderError as exc:
            failure = exc

        record = RequestRecord(
            **telemetry.model_dump(),
            request_id=request.state.request_id,
            requested_model=body.model,
            timestamp=request.state.timestamp,
            latency_ms=(perf_counter() - request.state.started) * 1000,
            status="failure" if failure else "success",
            error_code=failure.code if failure else None,
            error_message=str(failure) if failure else None,
        )
        database.record(record, attempt_time, attempt_latency)
        if failure:
            raise failure
        return ChatResponse(**record.model_dump(), response=response)

    @app.get("/api/v1/metrics/summary")
    def summary():
        return database.summary() | {"paid_api_expenditure_usd": 0}

    @app.get("/api/v1/metrics/requests", response_model=list[RequestRecord])
    def requests(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
        return database.recent(limit, offset)

    return app


app = create_app()
