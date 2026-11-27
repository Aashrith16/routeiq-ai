from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=100)
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Telemetry(BaseModel):
    done_reason: str | None = None
    responding_model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    ollama_total_ms: float | None = None
    load_ms: float | None = None
    prompt_eval_ms: float | None = None
    generation_ms: float | None = None
    tokens_per_second: float | None = None


class RoutingMetadata(BaseModel):
    routing_strategy: Literal["manual", "ml"] = "manual"
    predicted_complexity: Literal["easy", "medium", "hard", "unresolved"] | None = None
    router_confidence: float | None = Field(default=None, ge=0, le=1)
    selected_model: str | None = None
    routing_explanation: str | None = None
    routing_duration_ms: float | None = Field(default=None, ge=0)


class RouterInfo(BaseModel):
    status: Literal["ready", "untrained", "invalid"]
    algorithm: str | None = None
    artifact_version: int | None = None
    artifact_sha256: str | None = None
    training_samples: int | None = None
    supported_labels: list[str]
    trained_labels: list[str] = Field(default_factory=list)
    available_strategies: list[str]
    calibration: str | None = None
    validation_metrics: dict[str, Any] | None = None


class RequestRecord(Telemetry, RoutingMetadata):
    request_id: str
    requested_model: str
    timestamp: str
    latency_ms: float
    status: Literal["success", "failure"]
    error_code: str | None = None
    error_message: str | None = None


class ChatResponse(RequestRecord):
    response: str
