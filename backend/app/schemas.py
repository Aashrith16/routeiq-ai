from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class InferenceOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["economy", "balanced", "quality"] = "balanced"
    max_output_tokens: Annotated[int, Field(strict=True, ge=1, le=1024)] = 128
    prefer_latency: Annotated[bool, Field(strict=True)] = False


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str = Field(min_length=1, max_length=100)
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    strategy: Literal["ml", "fixed_3b", "day2_reference", "resource_aware"] = "ml"
    inference: InferenceOptions | None = None
    cache: Literal["off", "exact", "semantic"] = "off"
    fallback: bool | None = None
    cascade: bool = False
    expected_format: Literal["integer", "json_object"] | None = None
    required_fields: list[Annotated[str, StringConstraints(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=12
    )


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
    routing_strategy: Literal["manual", "ml", "fixed_3b", "day2_reference", "resource_aware"] = "manual"
    predicted_complexity: Literal["easy", "medium", "hard", "unresolved"] | None = None
    router_confidence: float | None = Field(default=None, ge=0, le=1)
    confidence_calibration: str | None = None
    selected_model: str | None = None
    routing_explanation: str | None = None
    routing_duration_ms: float | None = Field(default=None, ge=0)
    cache_status: Literal["bypass", "miss", "exact_hit", "semantic_hit"] = "bypass"
    cache_similarity: float | None = None
    cache_lookup_ms: float | None = None
    embedding_duration_ms: float | None = None
    cached_original_tokens: int | None = None
    cached_responding_model: str | None = None
    resource: dict[str, Any] | None = None
    delivery: dict[str, Any] | None = None
    attempt_count: int = 0
    escalation_reasons: list[str] = Field(default_factory=list)
    fallback_reasons: list[str] = Field(default_factory=list)
    live_input_tokens: int | None = None
    live_output_tokens: int | None = None
    live_total_tokens: int | None = None
    live_token_totals_complete: bool | None = None


class RouterInfo(BaseModel):
    status: Literal["ready", "untrained", "invalid"]
    algorithm: str | None = None
    artifact_version: int | None = None
    artifact_sha256: str | None = None
    model_version: str | None = None
    feature_subset: str | None = None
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


class AttemptRecord(Telemetry):
    model: str
    timestamp: str
    latency_ms: float
    status: Literal["success", "failure"]
    error_code: str | None = None
    error_message: str | None = None


class ChatResponse(RequestRecord):
    response: str


class RequestTrace(BaseModel):
    request: RequestRecord
    attempts: list[AttemptRecord]
