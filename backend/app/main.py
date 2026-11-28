import logging
import sqlite3
from ipaddress import ip_address
from secrets import compare_digest
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from types import SimpleNamespace
from threading import BoundedSemaphore, Lock
from time import perf_counter, time
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from backend.ml.router import LABELS, load_router

from .compatibility import ALIASES, Completion, bounded_body, compatible_error, completion_json, openai_encoder
from .streaming import Stream, response_for, sse
from .arena import Arena, ComparisonInput, export_csv
from .experiments import recorded_experiments
from .cache import ResponseCache, digest, faiss_module, public_intent
from .config import DAY2_ARTIFACTS, DAY3_ARTIFACTS, MODELS, Settings
from .database import Database
from .generation import account_tokens, generate, generation_prompt
from .inference import OllamaProvider, ProviderError
from .resources import ResourceMonitor, choose_model, eligibility
from .reports import BenchmarkReport, benchmark_reports
from .schemas import InferenceOptions, ChatRequest, ChatResponse, RequestRecord, RequestTrace, RouterInfo, RoutingMetadata, Telemetry

logger = logging.getLogger(__name__)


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
    cache = ResponseCache(database, settings)
    gate = Lock()
    resources = ResourceMonitor()
    arena = Arena(database)

    def check_pause():
        if settings.inference_paused:
            raise ProviderError("inference_paused", "Inference is paused for thermal safety", 503)

    streaming_slot = BoundedSemaphore(1)

    @contextmanager
    def admission(bounded, routing):
        if not gate.acquire(blocking=not bounded):
            if routing.resource is not None:
                routing.resource["queue"] = "deferred"
            raise ProviderError("gateway_busy", "Inference is busy. Retry when the active request finishes.", 429)
        resources.active = 1
        try:
            yield
        finally:
            resources.active = 0
            gate.release()

    thermal_guard = None
    if settings.gpu_guard:
        from benchmarks.thermal import ThermalGuard

        thermal_guard = ThermalGuard(batch=12, pause=8)

    @asynccontextmanager
    async def lifespan(app):
        database.initialize()
        resources.monitor_fault = arena.initialize()
        app.state.provider = provider_factory(settings)
        app.state.router = None
        app.state.reference = None
        app.state.encoder = None
        app.state.router_status = "untrained"
        try:
            app.state.router = load_router(settings.router_artifacts)
            if app.state.router is None and settings.router_artifacts == DAY3_ARTIFACTS:
                app.state.router = load_router(DAY2_ARTIFACTS)
            if app.state.router is not None:
                app.state.router_status = "ready"
                app.state.encoder = getattr(app.state.router, "encoder", None)
        except Exception as exc:
            app.state.router_status = "invalid"
            logger.warning("Router artifact unavailable (%s)", type(exc).__name__)
        if settings.router_artifacts == DAY3_ARTIFACTS and app.state.encoder is not None:
            try:
                app.state.reference = load_router(DAY2_ARTIFACTS, encoder=app.state.encoder)
            except Exception as exc:
                logger.warning("Reference router unavailable (%s)", type(exc).__name__)
        try:
            yield
        finally:
            app.state.provider.close()

    app = FastAPI(title="RouteIQ AI", version="0.4.0", lifespan=lifespan)

    @app.middleware("http")
    async def bound_legacy_chat(request, call_next):
        if request.method == "POST" and request.url.path.rstrip("/") == "/api/v1/chat":
            # A bounded pre-read keeps the legacy route's Pydantic/OpenAPI contract.
            # Starlette replays the cached body to the endpoint.
            length = 0
            parts = []
            try:
                async for chunk in request.stream():
                    length += len(chunk)
                    if length > settings.request_max_bytes:
                        return error("request_too_large", "Request body exceeds the configured byte limit",
                                     413, request.state.request_id)
                    parts.append(chunk)
            except ClientDisconnect:
                return error("client_disconnected", "Client disconnected before sending the body",
                             400, request.state.request_id)
            request._body = b"".join(parts)
        return await call_next(request)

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
        if request.url.path.startswith("/v1/"):
            headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
            return JSONResponse(compatible_error(exc.code, str(exc), exc.status), status_code=exc.status, headers=headers)
        return error(exc.code, str(exc), exc.status, request.state.request_id)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return error("invalid_request", "Check the request against the API schema", 422, request.state.request_id)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error("http_error", str(exc.detail), exc.status_code, request.state.request_id, exc.headers)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(request, exc):
        if request.url.path.startswith("/v1/"):
            return JSONResponse(compatible_error("storage_error", "Request storage is unavailable"),
                                status_code=503)
        return error("storage_error", "Request storage is unavailable", 503, request.state.request_id)

    @app.get("/health")
    def health(request: Request):
        database.check()
        request.app.state.provider.installed()
        return {"status": "ok", "ollama": "connected", "router": request.app.state.router_status,
                "sqlite": "connected", "version": app.version,
                "cache": {"exact": True, "semantic": request.app.state.encoder is not None and faiss_module() is not None}}

    @app.get("/api/v1/router/info", response_model=RouterInfo)
    def router_info(request: Request):
        router = request.app.state.router
        info = router.info if router else {}
        fields = {key: info[key] for key in RouterInfo.model_fields if key in info}
        strategies = ["manual", "fixed_3b", "resource_aware"]
        if router:
            strategies.append("ml")
        if request.app.state.reference:
            strategies.append("day2_reference")
        return RouterInfo(status=request.app.state.router_status, supported_labels=list(LABELS),
                          trained_labels=info.get("label_mapping", []),
                          available_strategies=strategies, **fields)

    @app.get("/api/v1/models")
    def models(request: Request):
        installed = request.app.state.provider.installed()
        return {"models": [{"name": model, "available": model in installed} for model in MODELS]}

    @app.get("/api/v1/resources")
    def resource_status(request: Request):
        snapshot = resources.read(request.app.state.provider)
        return snapshot | {"state": "paused", "inference_paused": True} if settings.inference_paused else snapshot

    @app.post("/api/v1/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request):
        return run_chat(body, request)

    def authorize(request):
        key = settings.api_key.get_secret_value() if settings.api_key else ""
        if not key:
            raise ProviderError("api_disabled", "Configure a local API key to enable this interface", 503)
        if not compare_digest(request.headers.get("authorization", "").encode(), ("Bearer " + key).encode()):
            raise ProviderError("invalid_api_key", "Invalid local API key", 401)

    def start_stream(body, request, encode, **kwargs):
        check_pause()
        if body.cascade or body.expected_format or body.fallback:
            raise ProviderError("unsupported_stream_controls", "Live streaming requires unrestricted text without fallback or cascading", 422)
        if not streaming_slot.acquire(blocking=False):
            raise ProviderError("gateway_busy", "A stream is already active", 429)
        stream = Stream(request.state.started, resources)
        return response_for(stream, lambda: run_chat(body, request, stream=stream, **kwargs),
                            encode, streaming_slot.release)

    @app.post("/api/v1/chat/stream")
    async def chat_stream(request: Request):
        body = await bounded_body(request, ChatRequest, settings.request_max_bytes)

        def encode(kind, data):
            yield sse(data.model_dump() if kind == "done" else data, kind)

        return start_stream(body, request, encode)

    @app.get("/v1/models")
    async def compatible_models(request: Request):
        authorize(request)
        return {"object": "list", "data": [{"id": model, "object": "model", "created": 0,
                                            "owned_by": "routeiq-local"} for model in (*MODELS, *ALIASES)]}

    @app.post("/v1/chat/completions")
    async def compatible_chat(request: Request):
        authorize(request)
        payload = await bounded_body(request, Completion, settings.request_max_bytes)
        body, provider_options, budget = payload.translate(settings.max_tokens)
        created = int(time())
        kwargs = dict(provider_options=provider_options, external_budget=budget, alias=payload.model)
        if payload.stream:
            encode = openai_encoder(request.state.request_id, created,
                                    bool(payload.stream_options and payload.stream_options.include_usage))
            return start_stream(body, request, encode, **kwargs)
        return completion_json(await run_in_threadpool(run_chat, body, request, **kwargs), created)

    def run_chat(body, request, *, stream=None, provider_options=None, external_budget=None, alias=None, comparison_id=None, comparison_check=None):
        provider = request.app.state.provider
        telemetry = Telemetry()
        routing = RoutingMetadata(routing_strategy=body.strategy if body.model == "auto" else "manual")
        failure = None
        attempts = []
        resource_mode = body.strategy == "resource_aware"
        guarded_interface = stream is not None or alias is not None or comparison_id is not None
        delivery = stream.metrics if stream else ({} if guarded_interface else None)
        if delivery is not None:
            delivery.update(interface="arena" if comparison_id else "compatible" if alias else "native",
                            alias=alias, request_id=request.state.request_id, comparison_id=comparison_id,
                            requested=stream is not None)
        budget = external_budget if external_budget is not None else (settings.max_tokens if stream else None)
        admit_model = None
        if resource_mode:
            options = body.inference or InferenceOptions()
            routing.resource = options.model_dump() | {"queue": "no_wait"}
        try:
            check_pause()
            if comparison_check:
                comparison_check()
            if body.inference is not None and not resource_mode:
                raise ProviderError("invalid_inference_options", "Inference options require resource-aware routing", 422)
            if resource_mode and body.model != "auto":
                raise ProviderError("invalid_inference_options", "Resource-aware routing requires model auto", 422)
            if stream:
                stream.emit("state", {"state": "accepted", "request_id": request.state.request_id})
                body = body.model_copy(update={"fallback": False})
            if resource_mode:
                budget = options.max_output_tokens
            if budget is not None:
                messages = (provider_options or {}).get("messages")
                estimated = (sum(len(message["content"].encode("utf-8")) + 16 for message in messages)
                             if messages else len(generation_prompt(body).encode("utf-8"))) + 128
                if routing.resource is None:
                    routing.resource = {}

                routing.resource.update(input_token_estimate=estimated, remaining_budget=budget,
                                        estimate_method="UTF-8 bytes plus 128 template reserve")
                if budget > settings.max_tokens or estimated + budget > settings.context_size:
                    raise ProviderError("context_budget_exceeded", "Prompt and output budget exceed configured limits", 422)

            if body.model not in (*MODELS, "auto"):
                raise ProviderError("unsupported_model", "Select a supported model", 400)
            if (body.cascade and body.expected_format is None) or (body.model != "auto" and body.strategy != "ml"):
                raise ProviderError("invalid_request", "Cascade needs a format and strategy needs model auto", 422)
            if body.required_fields and body.expected_format != "json_object":
                raise ProviderError("invalid_request", "Required fields need JSON object format", 422)
            queue_start = perf_counter()
            with admission(resource_mode or guarded_interface, routing):
                if delivery is not None:
                    delivery["queue_ms"] = (perf_counter() - queue_start) * 1000
                if stream:
                    stream.emit("state", {"state": "selecting", "request_id": request.state.request_id})
                selected_model = body.model
                artifact = None
                if body.model == "auto" and body.strategy == "fixed_3b":
                    selected_model = MODELS[1]
                    routing.routing_explanation = "Fixed Qwen 3B baseline"
                elif body.model == "auto":
                    router = request.app.state.reference if body.strategy == "day2_reference" else request.app.state.router
                    if router is None and not resource_mode:
                        raise ProviderError("router_unavailable", "Automatic routing is unavailable", 503)
                    decision_started = perf_counter()
                    try:
                        selected_model, label, confidence, explanation = (router.decide(body.prompt) if router
                            else (None, None, None, "Frozen router unavailable"))
                    except Exception as exc:
                        logger.warning("Router prediction failed (%s)", type(exc).__name__)
                        raise ProviderError("routing_failed", "Automatic routing failed", 503) from None
                    routing = RoutingMetadata(
                        resource=routing.resource, routing_strategy=body.strategy, predicted_complexity=label, router_confidence=confidence,
                        confidence_calibration=router.info.get("calibration") if router else None,
                        selected_model=selected_model, routing_explanation=explanation,
                        routing_duration_ms=(perf_counter() - decision_started) * 1000,
                    )
                    artifact = router.info.get("artifact_sha256") if router else None
                if resource_mode:
                    installed = provider.installed()
                    recommendation = selected_model

                    def refresh_eligibility(fresh=False):
                        snapshot = resources.read(provider, fresh=fresh)
                        decisions = eligibility(snapshot, installed, settings.context_size)
                        routing.resource.update(hardware=snapshot, eligibility=decisions)
                        return decisions

                    def admit_model(model):
                        decisions = refresh_eligibility(fresh=True)
                        if not decisions[model]["eligible"]:
                            raise ProviderError("resource_deferred", f"Dispatch deferred: {decisions[model]['reason']}", 503)

                    decisions = refresh_eligibility()
                    selected_model = choose_model(decisions, recommendation, options.mode, options.prefer_latency)
                    routing.resource["ml_recommendation"] = recommendation
                    if selected_model is None:
                        state = routing.resource["hardware"]["state"]
                        raise ProviderError("resource_deferred", f"No eligible model. Hardware state: {state}.", 503)
                    routing.routing_explanation = (
                        f"{options.mode.title()} selected {selected_model} among eligible models"
                        + (" with best-effort residency preference" if options.prefer_latency else "")
                    )
                else:
                    routing.routing_explanation = "Model explicitly selected by the caller"
                routing.selected_model = selected_model
                if selected_model not in MODELS:
                    raise ProviderError("routing_failed", "Automatic routing selected an invalid model", 503)
                intent = public_intent(body.prompt) if body.cache != "off" and not body.expected_format else None
                scope = None
                if intent is not None and hasattr(provider, "catalog"):
                    catalog = provider.catalog()
                    installed = set(catalog)
                    if catalog.get(selected_model):
                        scope = digest([1, settings.ollama_url, routing.routing_strategy, artifact, selected_model,
                                        catalog[selected_model], settings.context_size,
                                        settings.max_tokens, settings.temperature]
                                       + ([2, options.model_dump()] if resource_mode else []))
                else:
                    installed = provider.installed()
                cached, vector = None, None
                if scope is not None:
                    started = perf_counter()
                    cached, similarity, vector, embed_ms = cache.lookup(
                        body.prompt, scope, intent, body.cache, request.app.state.encoder)
                    routing.cache_lookup_ms = (perf_counter() - started) * 1000
                    routing.cache_similarity = similarity
                    routing.embedding_duration_ms = embed_ms
                    routing.cache_status = ("semantic_hit" if similarity is not None else "exact_hit") if cached else "miss"
                if cached and resource_mode:
                    cached_usage = Telemetry.model_validate_json(cached["origin"]).output_tokens
                    if cached_usage is None or cached_usage > budget:
                        cached = None
                        routing.cache_status = "miss"
                if cached:
                    origin = Telemetry.model_validate_json(cached["origin"])
                    routing.cached_original_tokens = origin.total_tokens
                    routing.cached_responding_model = origin.responding_model
                    telemetry = Telemetry(responding_model=origin.responding_model, input_tokens=0,
                                          output_tokens=0, total_tokens=0)
                    response = cached["response"]
                    telemetry.done_reason = origin.done_reason
                    if stream:
                        stream.metrics["mode"] = "cache"
                        stream.emit("cached", {"model": selected_model, "content": response, "cache_status": routing.cache_status})
                else:
                    def check_legacy_safety(_model):
                        check_pause()
                        if comparison_check:
                            comparison_check()
                        snapshot = resources.read(provider, fresh=True)
                        if guarded_interface:
                            routing.resource = routing.resource or {}
                            decisions = eligibility(snapshot, installed, settings.context_size)
                            routing.resource.update(hardware=snapshot, eligibility=decisions)
                            if not decisions[_model]["eligible"]:
                                raise ProviderError("resource_deferred", f"Dispatch deferred: {decisions[_model]['reason']}", 503)
                        if snapshot["state"] not in {"normal", "watch"}:
                            raise ProviderError("gpu_safety_stop", f"GPU dispatch deferred: {snapshot['state']}", 503)

                    guarded = (guarded_interface or resource_mode or settings.gpu_guard or resources.stopped
                               or resources.cooling or resources.monitor_fault)
                    response, telemetry = generate(provider, body, installed, routing, attempts,
                                                   thermal_guard.before_request if thermal_guard and not resource_mode else None,
                                                   admit_model=admit_model or (check_legacy_safety if guarded else None),
                                                   budget=budget, monitor=resources.during_generation
                                                   if guarded else None, stream=stream, provider_options=provider_options)
                    if stream:
                        stream.check()
                        if telemetry.done_reason not in {"stop", "length"}:
                            raise ProviderError("stream_interrupted", "Provider reported no supported finish reason", 502)
                    if comparison_check:
                        comparison_check()
                        routing.resource["hardware_after"] = resources.read(provider, fresh=True)
                        if routing.resource["hardware_after"]["state"] not in {"normal", "watch"}:
                            raise ProviderError("gpu_safety_stop", "Admission changed during the comparison", 503)
                    if resource_mode:
                        routing.resource["hardware_after"] = resources.read(provider, fresh=True)
                    if (scope is not None and len(attempts) == 1 and telemetry.responding_model == selected_model
                            and telemetry.done_reason == "stop"
                            and (not resource_mode or telemetry.output_tokens is not None)):
                        cache.insert(body.prompt, scope, intent, vector, response, telemetry)
        except ProviderError as exc:
            failure = exc

        if delivery is not None:
            if stream:
                delivery["partial"] = stream.visible and failure is not None
                delivery["client_disconnected"] = stream.cancelled.is_set()
            delivery["finish_reason"] = telemetry.done_reason if not failure else None
            routing.delivery = delivery
        account_tokens(routing, attempts)
        record = RequestRecord(
            **telemetry.model_dump(),
            **routing.model_dump(),
            request_id=request.state.request_id,
            requested_model=body.model,
            timestamp=request.state.timestamp,
            latency_ms=(perf_counter() - request.state.started) * 1000,
            status="failure" if failure else "success",
            error_code=failure.code if failure else None,
            error_message=str(failure) if failure else None,
        )
        database.record(record, attempts)
        if failure:
            raise failure
        return ChatResponse(**record.model_dump(), response=response)

    def require_local_arena(request):
        if request.url.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ProviderError("arena_host_forbidden", "Use the local workspace to access comparisons", 403)
        origin = request.headers.get("origin")
        allowed_origins = {f"http://{host}:{port}" for host in ("127.0.0.1", "localhost")
                           for port in (4173, 5173, 8000, 8081, 8789)}
        if origin and origin not in allowed_origins:
            raise ProviderError("arena_origin_forbidden", "Use the local workspace to change comparisons", 403)

    @app.post("/api/v1/comparisons", status_code=201)
    async def create_comparison(request: Request):
        require_local_arena(request)
        options = await bounded_body(request, ComparisonInput, settings.request_max_bytes)
        if (options.max_output_tokens > settings.max_tokens
                or len(options.prompt.encode("utf-8")) + 128 + options.max_output_tokens > settings.context_size):
            raise ProviderError("context_budget_exceeded", "Comparison prompt and budget exceed gateway limits", 422)
        return await run_in_threadpool(arena.create, options, settings.context_size)

    @app.get("/api/v1/comparisons")
    def list_comparisons(request: Request, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0)):
        require_local_arena(request)
        return arena.list(limit, offset)

    @app.get("/api/v1/comparisons/{identifier}")
    def get_comparison(identifier: str, request: Request):
        require_local_arena(request)
        return arena.get(identifier)

    @app.post("/api/v1/comparisons/{identifier}/start", status_code=202)
    def start_comparison(identifier: str, request: Request, background: BackgroundTasks):
        require_local_arena(request)
        check_pause()
        with resources.lock:
            if resources.stopped or resources.monitor_fault:
                raise ProviderError("gpu_safety_stop", "GPU monitoring stopped inference", 503)
        if not arena.slot.acquire(blocking=False):
            raise ProviderError("gateway_busy", "A comparison is already active", 429)
        try:
            arena.claim(identifier)
        except Exception:
            arena.slot.release()
            raise

        def cancellation():
            if arena.cancelled(identifier):
                raise ProviderError("comparison_cancelled", "Comparison was cancelled", 409)

        def dispatch(model, result, options):
            context = SimpleNamespace(app=request.app, state=SimpleNamespace(
                request_id=uuid4().hex, started=perf_counter(), timestamp=timestamp()))
            result["request_id"] = context.state.request_id
            try:
                return run_chat(ChatRequest(model=model, prompt=options["prompt"], fallback=False),
                                context, provider_options={"temperature": options["temperature"]},
                                external_budget=options["max_output_tokens"], comparison_id=identifier,
                                comparison_check=cancellation)
            except ProviderError as exc:
                if exc.code in {"ollama_timeout", "ollama_unreachable", "provider_error"}:
                    if exc.code != "ollama_timeout":
                        raise ProviderError("upstream_unconfirmed", "Upstream termination is unconfirmed", 503) from exc
                raise
            finally:
                trace = database.trace(context.state.request_id)
                if trace is not None:
                    record, attempts = trace
                    result["metrics"] = record.model_dump() | {"attempts": [item.model_dump() for item in attempts]}

        def execute():
            try:
                arena.execute(identifier, dispatch)
            finally:
                arena.slot.release()

        background.add_task(execute)
        return arena.get(identifier)

    @app.post("/api/v1/comparisons/{identifier}/cancel")
    def cancel_comparison(identifier: str, request: Request):
        require_local_arena(request)
        return arena.cancel(identifier)

    @app.get("/api/v1/comparisons/{identifier}/export")
    def comparison_export(identifier: str, request: Request, format: str = Query(pattern="^(json|csv)$")):
        require_local_arena(request)
        session = arena.get(identifier)
        filename = f"routeiq-comparison-{session['id']}.{format}"
        headers = {"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"}
        if format == "csv":
            return Response(export_csv(session), headers=headers, media_type="text/csv")
        return JSONResponse(session, headers=headers)

    @app.get("/api/v1/experiments")
    def experiments(request: Request):
        require_local_arena(request)
        return recorded_experiments()

    @app.get("/api/v1/metrics/summary")
    def summary():
        return database.summary() | {"paid_api_expenditure_usd": 0}

    @app.get("/api/v1/metrics/requests", response_model=list[RequestRecord])
    def requests(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
        return database.recent(limit, offset)

    @app.get("/api/v1/metrics/requests/{request_id}", response_model=RequestTrace)
    def request_trace(request_id: str):
        trace = database.trace(request_id)
        if trace is None:
            raise ProviderError("request_not_found", "Request was not found", 404)
        return RequestTrace(request=trace[0], attempts=trace[1])

    @app.get("/api/v1/benchmarks", response_model=list[BenchmarkReport])
    def benchmarks():
        return benchmark_reports()

    @app.get("/api/v1/metrics/models")
    def model_metrics():
        return database.models()

    @app.get("/api/v1/cache/stats")
    def cache_stats(request: Request):
        return cache.stats() | {"similarity_threshold": settings.cache_similarity, "ttl_seconds": settings.cache_ttl,
                                "exact_ready": True, "semantic_ready": request.app.state.encoder is not None
                                and faiss_module() is not None}

    @app.delete("/api/v1/cache")
    def clear_cache(request: Request):
        try:
            local = request.client is not None and ip_address(request.client.host).is_loopback
        except ValueError:
            local = False
        token = settings.cache_admin_token
        value = request.headers.get("Authorization", "")
        if not local or token is None or not token.get_secret_value() or not compare_digest(
            value.encode(), f"Bearer {token.get_secret_value()}".encode()
        ):
            raise ProviderError("cache_admin_forbidden", "Local cache authorization required", 403)
        with gate:
            return {"deleted": cache.invalidate()}

    return app


app = create_app()
