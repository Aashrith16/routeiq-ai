from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=100)
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Telemetry(BaseModel):
    responding_model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    ollama_total_ms: float | None = None
    load_ms: float | None = None
    prompt_eval_ms: float | None = None
    generation_ms: float | None = None
    tokens_per_second: float | None = None


class RequestRecord(Telemetry):
    request_id: str
    requested_model: str
    timestamp: str
    latency_ms: float
    status: Literal["success", "failure"]
    error_code: str | None = None
    error_message: str | None = None


class ChatResponse(RequestRecord):
    response: str
