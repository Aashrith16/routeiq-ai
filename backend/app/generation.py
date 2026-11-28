"""Run bounded provider attempts and validate explicitly requested formats."""

import json
import re
from contextlib import nullcontext
from datetime import datetime, timezone
from time import perf_counter

from .config import MODELS
from .inference import ProviderError
from .schemas import AttemptRecord, Telemetry

MAX_ATTEMPTS = 3
RETRYABLE = {"model_unavailable", "ollama_timeout", "ollama_unreachable", "invalid_response", "ollama_error"}
FORMAT_INSTRUCTIONS = {
    "integer": "Return only a single integer, with no prose or formatting.",
    "json_object": "Return only a valid JSON object, with no prose or markdown.",
}


def reject_constant(value):
    raise ValueError(f"Invalid JSON constant {value}")


def format_valid(response, expected, required_fields=()):
    if not response.strip():
        return False
    if expected == "integer":
        return re.fullmatch(r"[+-]?[0-9]+", response.strip()) is not None
    if expected == "json_object":
        try:
            value = json.loads(response, parse_constant=reject_constant)
            return isinstance(value, dict) and all(field in value for field in required_fields)
        except (ValueError, RecursionError):
            return False
    return True


def generation_prompt(body):
    prompt = body.prompt
    if body.expected_format is not None:
        prompt = f"{prompt}\n\n{FORMAT_INSTRUCTIONS[body.expected_format]}"
        if body.required_fields:
            prompt += f" Required top-level keys: {json.dumps(body.required_fields, ensure_ascii=False)}."
    return prompt


def generate(provider, body, installed, routing, attempts, before_attempt=None, *, admit_model=None, budget=None, monitor=None, stream=None, provider_options=None):
    selected = routing.selected_model
    allow_fallback = body.fallback if body.fallback is not None else body.model == "auto"
    available = [model for model in MODELS if model in installed]
    pending = list(sorted(available, key=lambda model: abs(MODELS.index(model) - MODELS.index(selected))))
    if selected not in pending:
        if not allow_fallback or not pending:
            raise ProviderError("model_unavailable", "No requested compatible model is available", 503)
        routing.fallback_reasons.append(f"{selected}:model_unavailable")
    prompt = generation_prompt(body)
    remaining = budget
    last_error = None
    while pending and len(attempts) < MAX_ATTEMPTS:
        if before_attempt is not None:
            try:
                before_attempt()
            except (RuntimeError, OSError, TimeoutError) as error:
                raise ProviderError("gpu_safety_stop", "GPU cooling or thermal monitoring needs attention", 503) from error
        model = pending.pop(0)
        if admit_model is not None:
            admit_model(model)
        if remaining is not None and remaining < 1:
            raise ProviderError("output_budget_exhausted", "No output budget remains for another attempt", 422)
        telemetry = Telemetry()
        timestamp = datetime.now(timezone.utc).isoformat()
        started = perf_counter()
        quality_failure = False
        try:
            options = dict(provider_options or {})
            if remaining is not None:
                options["output_limit"] = remaining
            if remaining is not None:
                routing.resource["effective_provider_limit"] = remaining
            with monitor() if monitor else nullcontext():
                if stream is not None:
                    stream.check()
                    stream.model = model
                    stream.metrics["dispatch_ms"] = (perf_counter() - stream.started) * 1000
                    stream.emit("state", {"state": "provider_dispatch", "model": model})
                    response, telemetry = provider.stream_chat(model, prompt, stream, **options)
                else:
                    response, telemetry = provider.chat(model, prompt, **options)
            if not format_valid(response, body.expected_format, body.required_fields) or (
                body.expected_format is not None and telemetry.done_reason == "length"
            ):
                quality_failure = True
                raise ProviderError("format_validation_failed", "Generated text failed the requested format check", 502)
        except ProviderError as error:
            telemetry = getattr(error, "telemetry", None) or telemetry
            last_error = error
        else:
            last_error = None
        attempts.append(AttemptRecord(
            **telemetry.model_dump(), model=model, timestamp=timestamp,
            latency_ms=(perf_counter() - started) * 1000, status="failure" if last_error else "success",
            error_code=last_error.code if last_error else None,
            error_message=str(last_error) if last_error else None,
        ))
        if remaining is not None:
            measured = telemetry.output_tokens
            remaining = max(0, remaining - measured) if measured is not None else 0
            routing.resource["remaining_budget"] = remaining
            if measured is not None and measured > options["output_limit"]:
                raise ProviderError("provider_budget_violation", "Provider exceeded its output limit", 502)
        if last_error is None:
            return response, telemetry
        if quality_failure:
            pending = sorted((candidate for candidate in pending if MODELS.index(candidate) > MODELS.index(model)),
                             key=MODELS.index)
            if body.cascade and pending and len(attempts) < MAX_ATTEMPTS:
                routing.escalation_reasons.append(f"{model}:{last_error.code}")
                continue
        elif allow_fallback and pending and last_error.code in RETRYABLE and len(attempts) < MAX_ATTEMPTS:
            routing.fallback_reasons.append(f"{model}:{last_error.code}")
            continue
        break
    if last_error is not None:
        raise last_error
    raise ProviderError("model_unavailable", "No compatible model is available", 503)


def account_tokens(routing, attempts):
    routing.attempt_count = len(attempts)
    for field in ("input_tokens", "output_tokens", "total_tokens"):
        values = [getattr(attempt, field) for attempt in attempts if getattr(attempt, field) is not None]
        setattr(routing, f"live_{field}", sum(values) if values else (0 if not attempts else None))
    routing.live_token_totals_complete = all(attempt.total_tokens is not None for attempt in attempts)
