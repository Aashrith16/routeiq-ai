export type CacheStatus = "bypass" | "miss" | "exact_hit" | "semantic_hit";
export type Strategy = "manual" | "ml" | "fixed_3b" | "day2_reference" | "resource_aware";
export type RequestStatus = "success" | "failure";

export interface Telemetry {
  done_reason: string | null;
  responding_model: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  ollama_total_ms: number | null;
  load_ms: number | null;
  prompt_eval_ms: number | null;
  generation_ms: number | null;
  tokens_per_second: number | null;
}
export type InferenceMode = "economy" | "balanced" | "quality";
export interface InferenceOptions { mode: InferenceMode; max_output_tokens: number; prefer_latency: boolean }
export interface Hardware {
  timestamp: string; state: string; age_seconds: number; active_requests: number;
  temperature_c: number | null; utilization_pct: number | null; total_mib: number | null;
  used_mib: number | null; free_mib: number | null; throttled: boolean | null;
  resident: {model: string}[] | null; error: string | null;
}
export interface ResourceTrace extends InferenceOptions {
  queue: string; input_token_estimate?: number; remaining_budget?: number;
  effective_provider_limit?: number; ml_recommendation?: string | null; hardware?: Hardware;
  hardware_after?: Hardware;
  eligibility?: Record<string, {eligible: boolean; reason: string | null; resident: boolean; reserve_mib: number}>;
}
export interface RequestRecord extends Telemetry {
  request_id: string;
  requested_model: string;
  timestamp: string;
  latency_ms: number;
  status: RequestStatus;
  error_code: string | null;
  error_message: string | null;
  routing_strategy: Strategy;
  resource?: ResourceTrace | null;
  delivery?: {mode?: string; ttft_ms?: number | null; partial?: boolean; finish_reason?: string | null} | null;
  predicted_complexity: string | null;
  router_confidence: number | null;
  confidence_calibration: string | null;
  selected_model: string | null;
  routing_explanation: string | null;
  routing_duration_ms: number | null;
  cache_status: CacheStatus;
  cache_similarity: number | null;
  cache_lookup_ms: number | null;
  embedding_duration_ms: number | null;
  cached_original_tokens: number | null;
  cached_responding_model: string | null;
  attempt_count: number;
  escalation_reasons: string[];
  fallback_reasons: string[];
  live_input_tokens: number | null;
  live_output_tokens: number | null;
  live_total_tokens: number | null;
  live_token_totals_complete: boolean | null;
}
export interface Attempt extends Telemetry {
  model: string;
  timestamp: string;
  latency_ms: number;
  status: RequestStatus;
  error_code: string | null;
  error_message: string | null;
}
export interface Trace { request: RequestRecord; attempts: Attempt[] }
export interface ChatResponse extends RequestRecord { response: string }
export interface ChatPayload {
  model: string;
  prompt: string;
  strategy?: Exclude<Strategy, "manual">;
  inference?: InferenceOptions;
  cache?: "off" | "exact" | "semantic";
  fallback?: boolean;
  cascade?: boolean;
  expected_format?: "integer" | "json_object";
  required_fields?: string[];
}
export interface Summary {
  requests: number; successes: number; failures: number; mean_success_latency_ms: number | null;
  attempts: number; attempts_with_token_totals: number; input_tokens: number | null;
  output_tokens: number | null; total_tokens: number | null; paid_api_expenditure_usd: number;
}
export interface ModelMetric {
  model: string; attempts: number; successes: number; failures: number;
  attempts_with_token_totals: number; input_tokens: number | null; output_tokens: number | null;
  total_tokens: number | null; mean_attempt_latency_ms: number | null;
}
export interface CacheStats {
  entries: number; exact_hits: number; semantic_hits: number; misses: number; bypassed: number;
  similarity_threshold: number; ttl_seconds: number; exact_ready: boolean; semantic_ready: boolean;
}
export interface Health {
  status: string; ollama: string; sqlite: string; version: string; router: string;
  cache: { exact: boolean; semantic: boolean };
}
export interface ModelAvailability { name: string; available: boolean }
export interface RouterInfo {
  status: "ready" | "untrained" | "invalid"; algorithm: string | null; model_version: string | null;
  artifact_version: number | null; artifact_sha256: string | null; feature_subset: string | null;
  training_samples: number | null; available_strategies: Strategy[]; calibration: string | null;
}
export interface Comparison {
  name: string; accuracy: number | null; latency_ms: number | null; samples: number;
  strict_success?: number | null; reliable_samples?: number | null; observed_tokens?: number | null;
  selections: Record<string, number>; load_ms: number | null; condition: string | null;
}
export interface Classifier {
  name: string; accuracy: number; macro_f1: number; weighted_f1: number; confusion: number[][];
}
export interface BenchmarkProbe {
  mode: string; condition: string | null; client_ms: number; gateway_ms: number | null;
  load_ms: number | null; routing_duration_ms: number | null; observed_tokens: number | null; correct: boolean | null;
}
export interface Benchmark {
  id: string; name: string; kind: "pilot" | "validation" | "live_probe" | "held_out";
  methodology: string; latency_label: string; samples: number | null; rows: Comparison[];
  classifiers: Classifier[]; labels: string[];
  evaluation_status?: "partial" | "complete" | null;
  scheduled_generations?: number | null; completed_generations?: number | null; reliable_samples?: number | null;
  limitations?: string[];
  probes?: {
    cache: Record<string, number | null>; cascading: Record<string, Record<string, number | null>>;
    live: BenchmarkProbe[]; residency: BenchmarkProbe[];
  } | null;
}
export interface ArenaSettings {
  models: string[]; prompt: string; max_output_tokens: number; temperature: number; reference?: string | null;
}
export interface ArenaMetrics {
  latency_ms?: number | null; load_ms?: number | null; generation_ms?: number | null;
  input_tokens?: number | null; output_tokens?: number | null; tokens_per_second?: number | null;
  done_reason?: string | null; cache_status?: string | null;
  resource?: {hardware?: Hardware; hardware_after?: Hardware} | null;
  delivery?: {queue_ms?: number; ttft_ms?: number | null} | null;
}
export interface ArenaResult {
  model: string; status: string; response: string | null; metrics: ArenaMetrics | null;
  reason?: string | null; scoring?: {method: string; matched: boolean | null} | null; timestamp?: string;
}
export interface ArenaSession {
  id: string; created: string; status: string; cancel_requested: boolean;
  settings: ArenaSettings & {context_size: number; cache: string};
  provenance: string; results: ArenaResult[];
}
export interface ArenaHistory {id: string; created: string; status: string; models: string[]}
export interface ArenaExperiments {
  aggregates: Benchmark[];
  held_out_pairs: {question_id: string; dataset: string; fingerprint: string; results: ArenaResult[]}[];
  probes: {id: string; name: string; split: string; rows: ArenaResult[]}[];
}
