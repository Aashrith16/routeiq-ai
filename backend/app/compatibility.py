"""Local OpenAI chat subset, translated into the existing RouteIQ pipeline."""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.requests import ClientDisconnect

from .inference import ProviderError
from .schemas import ChatRequest, InferenceOptions
from .streaming import sse

ALIASES = {"routeiq-auto": "balanced", "routeiq-balanced": "balanced",
           "routeiq-economy": "economy", "routeiq-quality": "quality"}
Budget = Annotated[int, Field(strict=True, ge=1, le=1024)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Message(Strict):
    role: Literal["system", "user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=8000)]


class StreamOptions(Strict):
    include_usage: bool = False


class Completion(Strict):
    model: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    messages: Annotated[list[Message], Field(min_length=1, max_length=32)]
    stream: bool = False
    max_tokens: Budget | None = None
    max_completion_tokens: Budget | None = None
    temperature: Annotated[float, Field(strict=True, ge=0, le=2)] | None = None
    stream_options: StreamOptions | None = None

    def translate(self, default_limit):
        from .config import MODELS

        if self.model not in (*MODELS, *ALIASES):
            raise ProviderError("model_not_found", "Unknown local model or routing alias", 404)
        if self.max_tokens and self.max_completion_tokens and self.max_tokens != self.max_completion_tokens:
            raise ProviderError("conflicting_token_limits", "The two output limits must agree", 400)
        if self.stream_options is not None and not self.stream:
            raise ProviderError("invalid_stream_options", "stream_options requires stream=true", 400)
        messages = [message.model_dump() for message in self.messages]
        prompt = next((message["content"] for message in reversed(messages) if message["role"] == "user"), "")
        if not prompt.strip():
            raise ProviderError("missing_user_message", "At least one nonempty user message is required", 400)
        alias = self.model in ALIASES
        budget = self.max_completion_tokens or self.max_tokens or default_limit
        body = ChatRequest(model="auto" if alias else self.model, prompt=prompt, fallback=False,
                           strategy="resource_aware" if alias else "ml", inference=InferenceOptions(
                               mode=ALIASES.get(self.model, "balanced"), max_output_tokens=budget) if alias else None)
        options = {"messages": messages}
        if self.temperature is not None:
            options["temperature"] = self.temperature
        return body, options, budget


async def bounded_body(request, schema, limit):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise ProviderError("invalid_content_type", "Send application/json", 415)
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                raise ProviderError("request_too_large", "Request body exceeds the configured byte limit", 413)
            body.extend(chunk)
        return schema.model_validate_json(body)
    except (ValidationError, ClientDisconnect) as exc:
        fields = ", ".join(".".join(str(part) for part in item["loc"]) for item in exc.errors()[:5]) if (
            isinstance(exc, ValidationError)
        ) else ""
        raise ProviderError("invalid_request", "Invalid or unsupported request fields" + (f": {fields}" if fields else ""), 400) from None


def usage(result):
    if None in (result.live_input_tokens, result.live_output_tokens, result.live_total_tokens):
        return None
    return dict(prompt_tokens=result.live_input_tokens, completion_tokens=result.live_output_tokens,
                total_tokens=result.live_total_tokens)


def finish(result):
    return "length" if result.done_reason == "length" else "stop" if result.done_reason == "stop" else None


def compatible_error(code, message, status=500):
    kind = "authentication_error" if status == 401 else "invalid_request_error" if status < 500 else "server_error"
    return {"error": {"message": message, "type": kind, "param": None, "code": code}}


def completion_json(result, created):
    data = dict(id="chatcmpl-" + result.request_id, object="chat.completion", created=created,
                model=result.responding_model or result.selected_model,
                choices=[dict(index=0, message=dict(role="assistant", content=result.response),
                              finish_reason=finish(result))])
    if (measured := usage(result)) is not None:
        data["usage"] = measured
    return data


def openai_encoder(request_id, created, include_usage):
    model = None

    def encode(kind, data):
        nonlocal model
        if kind == "error":
            yield sse(compatible_error(data["code"], data["message"], data["status"]))
            return
        if kind == "state" and data["state"] != "provider_dispatch":
            return
        model = data.responding_model or data.selected_model if kind == "done" else data.get("model") or model
        base = dict(id="chatcmpl-" + request_id, object="chat.completion.chunk", created=created, model=model)
        delta = {"role": "assistant", "content": ""} if kind == "state" else (
            {"content": data["content"]} if kind == "content" else {})
        yield sse(base | {"choices": [dict(index=0, delta=delta,
                                          finish_reason=finish(data) if kind == "done" else None)]}
                  | ({"usage": None} if include_usage else {}))
        if kind == "done":
            if include_usage and (measured := usage(data)) is not None:
                yield sse(base | {"choices": [], "usage": measured})
            yield sse("[DONE]")

    return encode
