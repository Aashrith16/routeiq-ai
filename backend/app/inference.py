import os
from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from .config import Settings
from .schemas import Telemetry

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
os.environ["LITELLM_TELEMETRY"] = "False"
import litellm

litellm.turn_off_message_logging = True
litellm.suppress_debug_info = True


class ProviderError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code, self.status = code, status
        self.telemetry = None


def parse_telemetry(raw: dict) -> Telemetry:
    def number(key):
        value = raw.get(key)
        return value if type(value) is int and value >= 0 else None

    def milliseconds(key):
        value = number(key)
        return None if value is None else value / 1_000_000

    input_tokens = number("prompt_eval_count")
    output_tokens = number("eval_count")
    generation_ms = milliseconds("eval_duration")
    responding_model = raw.get("model")
    return Telemetry(
        done_reason=raw.get("done_reason") if isinstance(raw.get("done_reason"), str) else None,
        responding_model=responding_model if isinstance(responding_model, str) else None,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=input_tokens + output_tokens
        if input_tokens is not None and output_tokens is not None else None,
        ollama_total_ms=milliseconds("total_duration"),
        load_ms=milliseconds("load_duration"),
        prompt_eval_ms=milliseconds("prompt_eval_duration"),
        generation_ms=generation_ms,
        tokens_per_second=output_tokens * 1000 / generation_ms
        if output_tokens is not None and generation_ms else None,
    )


@dataclass
class NativeCall:
    provider: "OllamaProvider"
    keep_alive: str
    seed: int | None = None
    output_limit: int | None = None
    telemetry: Telemetry | None = None
    error: ProviderError | None = None


active_call: ContextVar[NativeCall] = ContextVar("routeiq_ollama_call")


class NativeOllamaHandler(litellm.CustomLLM):
    """Keep Ollama's native timing fields alongside LiteLLM's normalized text."""

    def completion(self, model, messages, model_response, **kwargs):
        call = active_call.get()
        settings = call.provider.settings
        try:
            raw = call.provider.request(
                "POST",
                "/api/chat",
                json={
                    "model": model,
                    "messages": messages,
                    "stream": False,
                    "keep_alive": call.keep_alive,
                    "options": {
                        "num_ctx": settings.context_size,
                        "num_predict": call.output_limit if call.output_limit is not None else settings.max_tokens,
                        "temperature": settings.temperature,
                        **({"seed": call.seed} if call.seed is not None else {}),
                    },
                },
            )
            message = raw.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            call.telemetry = parse_telemetry(raw)
            if not isinstance(content, str) or not content.strip():
                error = ProviderError("invalid_response", "Ollama returned no generated text", 502)
                error.telemetry = call.telemetry
                raise error
        except ProviderError as exc:
            call.error = exc
            raise

        model_response.model = call.telemetry.responding_model or model
        model_response.choices[0].message.content = content
        return model_response


PROVIDER = "routeiq_ollama"
litellm.custom_provider_map = [
    *litellm.custom_provider_map,
    {"provider": PROVIDER, "custom_handler": NativeOllamaHandler()},
]


class OllamaProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = httpx.Client(
            base_url=settings.ollama_url, timeout=settings.timeout, trust_env=False
        )

    def close(self):
        self.client.close()

    def request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self.client.request(method, path, **kwargs)
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise ProviderError("ollama_timeout", "Ollama timed out", 504) from exc
        except httpx.RequestError as exc:
            raise ProviderError("ollama_unreachable", "Ollama is unreachable", 503) from exc
        except httpx.HTTPStatusError as exc:
            if path == "/api/chat" and exc.response.status_code == 404:
                raise ProviderError("model_unavailable", "Model is unavailable in Ollama", 503) from exc
            raise ProviderError("ollama_error", "Ollama rejected the request", 502) from exc
        except ValueError as exc:
            raise ProviderError("invalid_response", "Ollama returned invalid JSON", 502) from exc
        if not isinstance(data, dict):
            raise ProviderError("invalid_response", "Ollama returned an invalid response", 502)
        return data

    def catalog(self) -> dict[str, str | None]:
        payload = self.request("GET", "/api/tags", timeout=min(5, self.settings.timeout))
        models = payload.get("models")
        if not isinstance(models, list):
            raise ProviderError("invalid_response", "Ollama returned an invalid model list", 502)
        return {item["name"]: item.get("digest") for item in models
                if isinstance(item, dict) and isinstance(item.get("name"), str)}

    def installed(self) -> set[str]:
        return set(self.catalog())

    def chat(self, model: str, prompt: str, keep_alive: str = "2m", seed: int | None = None, *, output_limit: int | None = None) -> tuple[str, Telemetry]:
        call = NativeCall(self, keep_alive, seed, output_limit)
        token = active_call.set(call)
        try:
            response = litellm.completion(
                model=f"{PROVIDER}/{model}",
                messages=[{"role": "user", "content": prompt}],
                timeout=self.settings.timeout,
                num_retries=0,
            )
            if call.telemetry is None:
                raise RuntimeError("Native Ollama handler did not return telemetry")
            return response.choices[0].message.content, call.telemetry
        except Exception as exc:
            if call.error is not None:
                raise call.error from None
            raise ProviderError("provider_error", "Inference provider failed", 502) from exc
        finally:
            active_call.reset(token)
