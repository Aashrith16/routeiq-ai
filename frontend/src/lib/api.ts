import type { ArenaExperiments, ArenaHistory, ArenaSession, ArenaSettings, Benchmark, CacheStats, ChatPayload, ChatResponse, Hardware, Health, ModelAvailability, ModelMetric,
  RequestRecord, RouterInfo, Summary, Trace } from "../types";

export class ApiError extends Error {
  constructor(message: string, public status: number, public code?: string, public requestId?: string) {
    super(message);
  }
}

async function request<T>(path: string, options: RequestInit = {}, timeout = 12000): Promise<T> {
  const signal = AbortSignal.any([AbortSignal.timeout(timeout), ...(options.signal ? [options.signal] : [])]);
  let response: Response;
  try {
    response = await fetch(path, { ...options, signal, cache: "no-store" });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    if (signal.aborted) throw new ApiError("The gateway did not respond in time.", 0, "client_timeout");
    throw new ApiError("Could not reach the local gateway.", 0, "offline");
  }
  const content = await response.json().catch(() => null);
  if (!response.ok || content === null) {
    const error = content?.error;
    throw new ApiError(error?.message ?? "The local gateway returned an unexpected response.",
      response.status, error?.code, error?.request_id);
  }
  return content as T;
}

export async function streamChat(body: ChatPayload, signal: AbortSignal,
    receive: (kind: string, data: {content?: string; model?: string; state?: string}) => void): Promise<ChatResponse> {
  const response = await fetch("/api/v1/chat/stream", {signal, method: "POST",
    headers: {"Content-Type": "application/json", "Accept": "text/event-stream"}, body: JSON.stringify(body)});
  if (!response.ok || !response.body) {
    const failure = await response.json().catch(() => null);
    throw new ApiError(failure?.error?.message ?? "Could not start streaming.", response.status);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) break;
      buffer += value;
      let end;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        const kind = frame.match(/^event: (.+)$/m)?.[1];
        const raw = frame.match(/^data: (.+)$/m)?.[1];
        if (!kind || !raw) continue;
        const data = JSON.parse(raw);
        if (kind === "done") return data as ChatResponse;
        if (kind === "error") throw new ApiError(data.message, data.status, data.code,
          response.headers.get("X-Request-ID") ?? undefined);
        receive(kind, data);
      }
    }
    throw new ApiError("The stream closed without completion.", 0, "stream_interrupted");
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

const prefix = "/api/v1";
export const api = {
  arenaExperiments: (signal?: AbortSignal) => request<ArenaExperiments>(prefix + "/experiments", {signal}),
  arenaHistory: (signal?: AbortSignal) => request<ArenaHistory[]>(prefix + "/comparisons", {signal}),
  arenaSession: (id: string, signal?: AbortSignal) => request<ArenaSession>(prefix + "/comparisons/" + encodeURIComponent(id), {signal}),
  arenaCreate: (settings: ArenaSettings) => request<ArenaSession>(prefix + "/comparisons", {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(settings),
  }),
  arenaAction: (id: string, action: "start" | "cancel") => request<ArenaSession>(
    prefix + "/comparisons/" + encodeURIComponent(id) + "/" + action, {method: "POST"}),
  resources: (signal?: AbortSignal) => request<Hardware>(prefix + "/resources", { signal }),
  health: (signal?: AbortSignal) => request<Health>("/health", { signal }),
  summary: (signal?: AbortSignal) => request<Summary>(prefix + "/metrics/summary", { signal }),
  requests: (limit: number, offset = 0, signal?: AbortSignal) =>
    request<RequestRecord[]>(prefix + "/metrics/requests?limit=" + limit + "&offset=" + offset, { signal }),
  trace: (id: string, signal?: AbortSignal) =>
    request<Trace>(prefix + "/metrics/requests/" + encodeURIComponent(id), { signal }),
  modelMetrics: (signal?: AbortSignal) => request<ModelMetric[]>(prefix + "/metrics/models", { signal }),
  models: (signal?: AbortSignal) => request<{models: ModelAvailability[]}>(prefix + "/models", { signal }),
  router: (signal?: AbortSignal) => request<RouterInfo>(prefix + "/router/info", { signal }),
  cache: (signal?: AbortSignal) => request<CacheStats>(prefix + "/cache/stats", { signal }),
  benchmarks: (signal?: AbortSignal) => request<Benchmark[]>(prefix + "/benchmarks", { signal }),
  chat: (body: ChatPayload, signal: AbortSignal) => request<ChatResponse>(prefix + "/chat", {
    signal, method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  }, 420000),
  invalidate: (token: string) => request<{deleted: number}>(prefix + "/cache", {
    method: "DELETE", headers: {Authorization: "Bearer " + token},
  }),
};
