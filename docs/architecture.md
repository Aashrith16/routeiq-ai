# RouteIQ architecture

```mermaid
flowchart LR
    UI[React workspace] --> Proxy[Nginx in Docker]
    SDK[Local authenticated SDK] --> Proxy
    Proxy --> API[Windows FastAPI gateway]
    API --> Pause[Administrative pause and shared dispatch gate]
    Pause --> Policy[Fixed or opt-in routing]
    Policy --> Cache[Exact lookup or FAISS semantic lookup]
    Cache --> Native[LiteLLM adapter or native Ollama NDJSON]
    Native --> Ollama[Windows Ollama]
    Policy --> GPU[NVIDIA monitoring and model residency]
    API --> DB[(SQLite telemetry and Arena)]
    API --> Reports[Saved benchmark summaries]
```

FastAPI owns validation, the process-local dispatch gate, and request/attempt persistence. Uvicorn runs one worker. Windows retains the proven Ollama paths, NVIDIA thermal telemetry, data directories, and router environment. Nginx serves static React assets and proxies loopback API traffic. The Docker workspace has no direct GPU assignment. A separate Compose project and SQLite database isolate the development workspace from the running v1 stack.

Fixed 3B remains the UI default so the documented baseline remains reproducible. Experimental ML is opt-in because a limited validation cohort and uncalibrated confidence cannot establish a universal improvement. Resource-aware is opt-in because its eligibility reserves and mode ranking are engineering heuristics.

Frozen routing uses prompt-only statistics, TF-IDF unigrams and bigrams, and pinned MiniLM embeddings. Candidate training compared multiple classifiers and feature subsets. The selected artifact is a Random Forest with combined features. It estimates model-relative answerability labels from saved model correctness. A low-confidence or unresolved prediction follows the artifact policy. Classifier confidence remains uncalibrated.

For resource-aware or compatible requests, the gateway estimates context from UTF-8 bytes plus template and message allowances, rejects overflow, and supplies a per-attempt native output limit. Attempts share one remaining budget. Missing usage prevents assuming a safe retry allowance. Resident weights and conservative KV headroom inform eligibility. Fresh data and cooling state govern admission.

The opt-in cache limits reuse to recognized public definition intents. Scope includes model digest, strategy, artifact and effective generation settings. Exact keys use the prompt and scope. Semantic matching uses normalized embeddings and a scoped FAISS inner-product index. SQLite stores committed cache records. Incomplete generation is excluded. The Arena and compatible multi-turn conversations use fresh inference when permitted.

Format cascading progresses to stronger eligible models when explicit validation fails. Operational fallback handles designated provider errors. Both are bounded, and guarded uncertainty inhibits further generation. Forward-only streaming uses genuine Ollama NDJSON and a bounded worker-to-SSE bridge. Native events distinguish state, content, cache, completion, and error. The SDK receives compatible chunks and successful stream termination. TTFT starts at gateway entry and ends at first nonempty content. An unconfirmed upstream cancellation can leave a provider call active and inhibits further dispatch.

Arena sessions select explicit models and use shared settings and serial gateway attempts. Its SQLite tables record outcomes and cancellation without generating historical text. See [Arena lifecycle](model-arena.md). [Evaluation evidence](evaluation.md) keeps pilot, validation, incomplete held-out, and integration probes separate.

The local security boundary includes loopback binding, proxy host/origin checks, bounded request and token limits, bearer-protected compatible endpoints, and separate cache invalidation authorization. Trace records omit prompt/response content. Arena history and opt-in cache have explicit content retention. Joblib files are executable data and must come from a trusted source. The loader verifies the file against trusted metadata before deserializing. The whole bundle and metadata must be trusted.

Run the release workspace under the explicit administrative pause. Benchmark thermal guards stop or pause a resumable batch and preserve results. Live guards independently enforce cooling, latch hard stops, and protect the dispatch gate across attempts. A process restart loses in-memory safety state unless an operational restriction is reestablished. The Day 9 launcher sets the pause before starting the gateway.
