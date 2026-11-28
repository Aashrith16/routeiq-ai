# RouteIQ AI — Intelligent LLM Routing and Inference Optimization Gateway

RouteIQ AI is a local, resource-aware LLM inference gateway and evaluation workspace. It measures the quality and latency trade-off between fixed Qwen model choices and supervised routing, and provides a way to inspect time, token usage, cache reuse, and hardware admission on a single Windows machine.

Version 2.0 includes fixed and opt-in resource-aware routing, exact and FAISS semantic caching, bounded retries and format escalation, native streaming, a local OpenAI-compatible API, and a recorded Model Arena. It uses Python 3.12, FastAPI, Ollama, LiteLLM, SQLite, scikit-learn, Sentence Transformers, FAISS, React, TypeScript, Vite, Nginx, and Docker Compose.

![Model Arena showing genuine recorded held-out results](docs/screenshots/arena.png)

[Architecture](docs/architecture.md) | [Evaluation evidence](docs/evaluation.md) | [Release audit](docs/release-audit.md) | [Demo](docs/demo.md) | [Portfolio](docs/portfolio.md) | [Interview guide](docs/interview.md) | [Changelog](CHANGELOG.md)

## Frontend workspace

RouteIQ Obsidian Chrome Edition pairs Deep Obsidian `#08080A` and Obsidian Black `#0B0B0D` with Charcoal Black `#18181B` and Graphite `#29292D` surfaces. Dark Chrome `#77777C`, Muted Chrome `#A1A1A6`, Chrome Silver `#C0C0C0`, and Light Chrome `#E8E8EC` provide structure, text, and emphasis. The variable Inter font is bundled locally with the stack `"Inter", Arial, sans-serif`. Measurements use tabular numerals and fenced programming code uses monospace. The smoked-glass sidebar, topbar, and selected panels use 14 px, 12 px, and 18 px blur respectively. Generated responses and tables use opaque surfaces. Local Edge captures are linked in the [project status](PROJECT_STATUS.md#obsidian-chrome-edition).

Start the backend in a PowerShell terminal using the setup block below. Keep `ROUTEIQ_INFERENCE_PAUSED=true` for the release demonstration. In a second terminal at the repository root:

```powershell
$env:npm_config_cache = 'D:\AI-Cache\npm'
$env:TEMP = 'D:\AI-Cache\temp'
$env:TMP = $env:TEMP
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
```

Open [RouteIQ](http://127.0.0.1:5173/) while the backend runs on [127.0.0.1:8000](http://127.0.0.1:8000/docs). Vite serves React and TypeScript on loopback and proxies same-origin API calls to FastAPI. To verify or serve the production build, run `npm.cmd --prefix frontend run build` and `npm.cmd --prefix frontend run preview`. The loopback preview runs at [127.0.0.1:4173](http://127.0.0.1:4173/).

- **Overview** shows application request counts, successful gateway latency, new tokens, cache outcomes, model utilization, recent requests, and a static gateway architecture map. Sparse intervals are displayed as measured observations.
- **Playground** defaults to fixed 3B and provides separate experimental ML and manual Qwen choices. Its shared toolbar sits over the prompt, response, and result summary on desktop. The inspector provides expandable routing, timing, token, and cache details. Markdown is rendered without raw HTML. Stop waiting cancels the browser request. Ollama may still finish a submitted generation.
- **Routing & traces** provides pagination, filters on the current page, and ordered attempt timing from SQLite.
- **Semantic cache** shows actual settings and lookup activity. Configure `ROUTEIQ_CACHE_ADMIN_TOKEN` privately in the backend environment to authorize cache invalidation. Enter the token in the local confirmation dialog. The browser holds it in memory while the dialog is open.
- **Benchmark lab** reads allowlisted Day 1–3 artifacts, with separate pilot, validation replay, and live probe views. Day 5 displays partial held-out outcomes and available probe summaries.
- **System health** displays available service and model diagnostics. GPU telemetry includes temperature, memory, utilization, model residency, and pause state.
- **Model Arena** shows matched historical records, comparison drafts, and exports.

`GET /api/v1/metrics/requests/{request_id}` returns the request and its ordered attempts without prompt or response text. `GET /api/v1/benchmarks` exposes fixed report summaries without filesystem selectors or raw questions. The health and cache responses include SQLite readiness, gateway version, cache capabilities, and expiry settings. Live overview metrics come from the request database. Benchmark rows come from separate artifacts.

The [screenshot gallery](docs/screenshots.md) links reviewed desktop and mobile captures.

## Repository layout

- `backend/app` holds routing orchestration, provider adapters, telemetry, authentication, resource monitoring, and the Arena.
- `backend/ml` holds dataset, feature, training, and frozen artifact loading code.
- `benchmarks` contains separate pilot, validation, and held-out tooling.
- `frontend` contains the React workspace and Nginx image.
- `deploy` contains guarded Windows launchers and deployment smoke checks.
- `docs` contains release evidence and the no-inference demo guide.

## Setup on Windows

Use Python 3.12, Node.js 24, and an Ollama server listening on loopback. On a fresh machine, create the environment with `py -3.12 -m venv .venv`. The existing workspace reuses its environment. The verified machine has 16 GB of RAM and an NVIDIA RTX 4060 Laptop GPU with 8 GB VRAM. For a new machine, obtain the permitted model tags with `ollama pull qwen2.5:1.5b`, `ollama pull qwen2.5:3b`, and `ollama pull qwen2.5:7b`. Existing installations can reuse their cached models. Review model terms first. Allow roughly 8 GB for these model files plus room for dependencies and generated data.

From the repository root, set the storage locations in each new PowerShell session. The running Ollama process reads its own environment independently of the gateway.

```powershell
$env:OLLAMA_MODELS = 'D:\Ollama\Models'
$env:PIP_CACHE_DIR = 'D:\AI-Cache\pip'
$env:HF_HOME = 'D:\AI-Cache\huggingface'
$env:TEMP = 'D:\AI-Cache\temp'
$env:TMP = $env:TEMP
$env:TIKTOKEN_CACHE_DIR = 'D:\AI-Cache\temp\tiktoken'
$env:CUSTOM_TIKTOKEN_CACHE_DIR = $env:TIKTOKEN_CACHE_DIR
& .\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
$env:ROUTEIQ_INFERENCE_PAUSED = 'true'
$env:ROUTEIQ_GPU_GUARD = 'true'
& .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Install `requirements-ml.txt` with the matching CPU PyTorch wheel index documented below for the frozen router and semantic cache.

Optionally copy `.env.example` to `.env` and edit it. Environment variables override the file. Defaults are a 2,048-token context, 256 generated tokens, temperature 0.2, and a 120-second HTTP timeout. Run a single gateway worker to serialize generation and avoid competing model loads. Run the pilot with no concurrent chat traffic.

The tokenizer setup command fills LiteLLM's cache once. Request token counts come from Ollama. Use the same cache path in test and gateway sessions.

## Try the API

Open [local Swagger UI](http://127.0.0.1:8000/docs) or use a second terminal. The example chat POSTs return a thermal deferral while the release pause is active.

```powershell
$base = 'http://127.0.0.1:8000'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/api/v1/models"
$body = @{ model = 'qwen2.5:1.5b'; prompt = 'What does SQLite do? Answer in one sentence.' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/api/v1/chat" -ContentType 'application/json' -Body $body
Invoke-RestMethod "$base/api/v1/metrics/summary"
Invoke-RestMethod "$base/api/v1/metrics/requests?limit=5"
Invoke-RestMethod "$base/api/v1/router/info"
$auto = @{ model = 'auto'; prompt = 'Explain machine learning in simple terms.' } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$base/api/v1/chat" -ContentType 'application/json' -Body $auto
```

Each schema-valid chat request records a request ID, UTC timestamp, model, status, and gateway processing latency. An inference attempt is stored when model generation is called. The persisted timer covers validation, queueing, model discovery, and generation up to constructing the database record. The `Server-Timing` header measures from middleware entry through database writes and response preparation. Client-observed round-trip time also includes HTTP transport.

Ollama provides model load, prompt evaluation, generation, and overall processing durations. The adapter converts nanoseconds to milliseconds and computes generation throughput as output tokens divided by generation seconds. A JSON `null` means a measurement was unavailable. Summary token sums cover recorded measurements, with complete totals counted separately. Request traces omit prompt and response text. Opt-in caching stores eligible responses and Arena sessions store their submitted prompts, references, and saved responses. Errors use a common `error` object and include a request ID.

## Tests and pilot

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
& .\.venv\Scripts\python.exe -m benchmarks.pilot --fetch
& .\.venv\Scripts\python.exe -m benchmarks.pilot
& .\.venv\Scripts\python.exe -m benchmarks.pilot --summarize
```

Fetch reads the first two test rows from each of three MMLU subject configurations and the first six `main/test` GSM8K rows via the Hugging Face Dataset Viewer. MMLU supplies `question`, `subject`, `choices`, and a zero-based `answer` label. GSM8K supplies `question` and a solution string whose final number follows `####`. Both dataset cards list the MIT license. [MMLU](https://huggingface.co/datasets/cais/mmlu) · [GSM8K](https://huggingface.co/datasets/openai/gsm8k)

The runner keeps the original records and answers in `data/pilot-sample.json`. It sends only the formatted question to the model. It writes raw responses, telemetry, and scores incrementally to `data/pilot-results.jsonl`, with an unscored warmup per model. Use `--sample` or `--output` with a fresh path to keep an earlier run. The fixed pilot settings are a 2,048-token context, a 256-token output limit, and temperature 0.

## Train and evaluate the router

Use the D-drive variables in Setup. This section documents earlier acquisition and training for a future authorized reproduction. The release audit performs no new inference or training. To use the existing frozen router, obtain its trusted metadata and matching model file from the owner and verify the recorded digest. Install the CPU PyTorch wheel first, then the remaining ML dependencies. Prime the pinned MiniLM weights once. This downloads the safetensors model and tokenizer to `HF_HOME`; training and serving subsequently use local files.

```powershell
& .\.venv\Scripts\python.exe -m pip install --only-binary=:all: --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu
& .\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements-ml.txt
& .\.venv\Scripts\python.exe -m backend.ml.features
& .\.venv\Scripts\python.exe -m benchmarks.pilot --fetch # Only if the Day 1 sample is missing
& .\.venv\Scripts\python.exe -m backend.ml.dataset
& .\.venv\Scripts\python.exe -m benchmarks.label dev
& .\.venv\Scripts\python.exe -m benchmarks.label initial --train-limit 100 --validation-limit 50
& .\.venv\Scripts\python.exe -m benchmarks.label rescore
& .\.venv\Scripts\python.exe -m backend.ml.train
& .\.venv\Scripts\python.exe -m benchmarks.label status
```

`benchmarks.label expand` resumes through every train and validation question. Keep one labeling process and avoid other Ollama traffic while it runs. The SQLite log commits each attempt, fingerprints the question file and generation configuration, and records the scoring version. Reruns skip successful pairs and retry prior failures with at most two attempts per pair per invocation. Ctrl+C preserves committed work. A hard termination can leave `data/day2/inference.lock`. Confirm the PID in the file has exited before moving the stale lock aside.

The manifest records seed 42, publisher revisions, source row indices, source and project splits, dataset licenses, and the question-file hash. Training uses MMLU `all/dev` and GSM8K `main/train`. Validation uses MMLU `all/validation` and disjoint rows from GSM8K `main/train`. Both official test splits stay reserved for Day 5. Deduplication uses normalized question text and excludes Day 1 pilot overlap. The Dataset Viewer serves current rows, so the acquisition script checks publisher heads before and after fetching. Preserve the manifest and question file to reproduce a specific run.

Labeling uses a 2,048-token context, seed 42, temperature 0, and output limits of 32 tokens for MMLU and 512 for GSM8K. A completed response that misses the required answer format scores as incorrect, with parse failure and truncation recorded independently. Provider failures have no correctness label. Easy, Medium, and Hard identify the smallest model that answered correctly. Unresolved means all three completed but scored incorrect. These labels describe measured answerability for the task and settings.

The classifier uses prompt statistics, training-only word-level TF-IDF, and cached 384-dimensional MiniLM CPU embeddings. The comparison selects by validation macro F1, using replay outcomes to break ties. The online policy uses a fitted confidence floor and, when enough data is available, per-model correctness scores. The validation threshold search favors lower recorded latency within five percentage points of the fixed 7B answer accuracy where possible. The 7B model is the fallback for unresolved or low-confidence predictions and when no model meets the score threshold. The fallback offers no correctness guarantee.

The offline replay includes three fixed models, seeded random, a word-count and linguistic-indicator heuristic, ML, and an oracle. The oracle uses known correctness and exists only in evaluation. Replay uses recorded provider latency. The live gateway uses its configured generation settings and adds routing, queuing and database work. Model behavior on arbitrary chat prompts can differ from benchmark replay.

Training saves the labels and per-model flags to `data/day2/labels.jsonl`, evaluation and provenance to `data/day2/artifacts/router.json`, and the fitted pipeline to a digest-named Joblib file in the same directory. Only load artifacts produced locally by this training command. Joblib files can execute code during deserialization. On startup the app checks the artifact version, dependencies, digest, and local encoder before marking the router ready. Missing or invalid artifacts return an explicit error for `auto`. Manual requests continue through the Day 1 path.

## Limitations

The gateway serves non-streaming, single-turn requests with one process-local generation lock. A waiting request can exceed the configured provider timeout because that timeout applies to Ollama I/O. The pilot is a fixed sample of 12 questions and uses strict output parsing, so its scores and throughput estimates depend on those prompts and settings. Paid API expenditure is USD 0 for local-only inference. Electricity, hardware cost, and cost reductions are unmeasured.

## Day 3 routing and inference controls

`model: "auto"` uses the experimental ML artifact. Add `strategy: "fixed_3b"` for the fixed 3B baseline, or `strategy: "day2_reference"` to replay the earlier router. Explicit Qwen tags retain manual selection. The router info endpoint reports the loaded algorithm, artifact version, and available strategies. The Day 3 artifact and Day 2 reference are separate.

```json
{"model":"auto","strategy":"fixed_3b","prompt":"What is DNS?","cache":"semantic"}
```

Caching is off by default. `cache: "exact"` and `cache: "semantic"` accept a small catalog of unqualified public definition prompts. Requests involving personal context, numbers, dates, negation, additional identifiers, units, or special response requirements bypass this catalog. Cache scope includes the Ollama endpoint, model digest, routing strategy and artifact digest where applicable, context size, output budget, and temperature. The exact key hashes the received prompt. For semantic lookup, normalized MiniLM vectors use FAISS inner product within the same definition intent and scope. The default 0.89 threshold comes from a small separate calibration set. Compatibility gates still apply above the threshold.

SQLite stores a hash, public intent, response, expiry, originating token metadata, and an embedding for semantic entries. It rebuilds a bounded FAISS index from eligible rows on lookup, including after restart or invalidation. A cache hit records zero new inference tokens and zero attempts. Stored responses and embeddings remain accessible to local database readers. These controls provide bounded public-response reuse. Cache invalidation is logical deletion and SQLite files or backups may retain previous bytes.

`GET /api/v1/cache/stats` returns active entries and lifetime outcomes. `DELETE /api/v1/cache` requires a loopback client and an `Authorization: Bearer <token>` header matching a locally configured `ROUTEIQ_CACHE_ADMIN_TOKEN`. Bind to loopback with proxy headers disabled. `GET /api/v1/metrics/models` summarizes recorded attempts by model.

```json
{"model":"qwen2.5:1.5b","prompt":"What is 5 times 4?","expected_format":"integer","cascade":true}
```

Cascade requires an explicit integer or JSON-object check. JSON can include `required_fields` for top-level keys. A rejected response can move to a stronger available model. The check verifies syntax and required fields. Mathematical and factual accuracy still require task-specific validation. Operational fallback handles provider and model failures separately, is enabled for automatic requests, and is opt-in for manual requests. There are at most three distinct model attempts. Every actual attempt contributes its known tokens and timing, including rejected outputs. Unknown token use after failures is flagged as incomplete.

### Reproduce Day 3

After setting up the existing environment and installing `requirements-ml.txt`, use:

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks.label initial --train-limit 112 --validation-limit 58
& $py -m backend.ml.refine
& $py -m benchmarks.day3 calibrate --output data/day3/cache-calibration.json
& $py -m unittest discover -s backend/tests -v
```

The labeler checks NVIDIA telemetry before every attempt, pauses periodically, and pauses on any active thermal throttling or a measured temperature at or above 80°C. It resumes after cooling to 72°C or lower with throttling cleared. If cooling fails within 45 seconds, it stops with committed results intact. The CLI exposes bounded temperature, wait, check interval, and batch settings. `ROUTEIQ_GPU_GUARD=true` enables an analogous check before each gateway inference attempt.

The refinement audits saved outputs without modifying the Day 2 artifact or rescoring its historical report. Correct and incorrect require an identifiable complete answer. Truncation, parsing ambiguity, and provider failure are separately recorded and excluded from definite labels. The 150 test questions remain reserved for Day 5. Start a separate Uvicorn instance on port 8768 with `ROUTEIQ_DATABASE=data/day3/api-smoke.sqlite3` and `ROUTEIQ_GPU_GUARD=true`, then run `python -m benchmarks.day3 live` against that instance. Use a fresh database and output path for repeat measurements. [FAISS inner-product indexing](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes)


## Day 5 scientific evaluation

The held-out run is partial after two thermal stops. The latest stop detected active slowdown at 52?55 ?C. The [technical report](data/day5/final-report.md) documents the measured coverage, paired routing results, probe methodology, and remaining work. [Frozen configuration](data/day5/manifest.json) | [Routing results](data/day5/routing-results.json)

Use the Day 6 stable source checkpoint for Day 5 reproduction. The v2 branch changes the live gateway sources and intentionally fails the frozen Day 5 source fingerprint check. Use the existing Windows virtual environment and local model cache. Avoid other Ollama users during an evaluation. Keep the existing immutable Day 2 dataset, pilot sample, and Day 2 and Day 3 router artifacts in place.

```powershell
$py = ".\.venv\Scripts\python.exe"
$env:HF_HOME = "D:\AI-Cache\huggingface"
$env:HF_HUB_OFFLINE = "1"
$env:TMP = "D:\AI-Cache\temp"
$env:TEMP = $env:TMP
$env:CUSTOM_TIKTOKEN_CACHE_DIR = "D:\AI-Cache\temp\tiktoken"
$env:TIKTOKEN_CACHE_DIR = $env:CUSTOM_TIKTOKEN_CACHE_DIR
$env:LITELLM_LOCAL_MODEL_COST_MAP = "True"
& $py -m benchmarks.day5 report
```

After confirming stable cooling and idle model residency, resume with `& $py -m benchmarks.day5 run --model qwen2.5:7b --target-paired 50 --max-calls 1 --cooling-interval 3 --batch-size 1 --batch-pause 20`. The default milestone is the balanced first 50 questions. Use `--target-paired 150` for the full cohort. Increase the tranche size only after establishing thermal stability. Do not immediately repeat a workload that reached the stop threshold. Each completed generation commits once to `data/day5/evaluation.sqlite3`, including normal provider failures. Keep that database and the manifest together. A hard interruption may leave `data/day5/inference.lock`. Check that its recorded process has exited before moving the stale lock aside. Re-run `report` to refresh the aggregate and the local raw JSONL export. Keep question-level results and SQLite stores local.

The independent gateway stages use `& $py -m benchmarks.day5_probes cache`, `cascade`, and `live`. Run one stage at a time with an idle Ollama server and separate probe databases. Retain the original logs and use fresh stage files for a new run. The Benchmark Lab reads typed public summaries through `GET /api/v1/benchmarks`.


## Day 6 Windows Docker deployment

The Compose workspace serves the Obsidian Chrome frontend at http://127.0.0.1:8080. Nginx proxies API requests through Docker Desktop to the Windows FastAPI gateway on loopback port 8767. The gateway uses the existing virtual environment, Ollama on port 11434, the existing router artifacts and D-drive caches, and a separate SQLite database at `data/day6/gateway.sqlite3`. The launcher enables GPU thermal checks. Day 5 benchmark inputs and records remain separate.

Start Ollama, then run the gateway in a dedicated PowerShell window.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File deploy/start-gateway.ps1
```

Start the workspace from a second window. Compose applies the versioned Nginx configuration through a read-only mount, so proxy configuration edits can use the existing image.

```powershell
docker compose config --quiet
docker compose up -d --no-build --wait --wait-timeout 40
& .\.venv\Scripts\python.exe deploy/smoke.py -v
```

Build with `docker compose build workspace` if the image is missing or the frontend source changes. Check available space on D: before building. Keep the existing Docker Desktop disk image location. Use `docker compose stop workspace` and Ctrl+C in the gateway window to stop this deployment.

`/ready` probes Nginx. `/health` checks the proxied backend, SQLite, Ollama and router readiness. The workspace verifies the request Host and rejects unrecognized API Origin values. Cache invalidation retains the backend's local client and bearer-token checks. With no token configured, invalidation is denied. The workspace uses no published Ollama or database ports, Docker socket mount, or privileged container. Docker documents a same-segment port publishing limitation before Engine 28. This deployment was verified from the Windows host only. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

### Backend containerization assessment

Docker Desktop's WSL 2 backend supports NVIDIA GPU passthrough, so full containerization is technically possible. An isolated telemetry-only probe accepted the GPU request but could not execute `nvidia-smi` in the existing Alpine workspace image. It did not validate active-thermal flag parity. A Linux gateway deployment would also require validating the frozen router's pinned dependency and encoder versions, mounting trusted router artifacts and persistent SQLite storage, and keeping Ollama and the guarded inference path on an isolated network. Keep the Windows gateway for Day 6 because its existing monitoring path is available and the proxy was verified end to end. [Docker Desktop GPU support](https://docs.docker.com/desktop/features/gpu/)


## Day 7 resource-aware inference

Fixed 3B remains the Playground default. Resource-aware is a separate opt-in strategy. A single gateway dispatch gate serializes inference. Resource-aware requests do not wait behind active work and return HTTP 429 with `gateway_busy`. The frozen router supplies a model recommendation with uncalibrated confidence. If the router artifact is unavailable, policy ranking can proceed without its recommendation.

The hardware sampler uses bounded NVIDIA commands and Ollama residency queries in synchronous FastAPI workers. A fresh sample is required immediately before every resource-aware provider attempt. The monitor samples active inference roughly once a second and uses a shorter cache interval at 70 degrees C. At 80 degrees C admission pauses until cooling to 69 degrees C. At 85 degrees C or active thermal slowdown the process latches a stop. Active monitoring faults also inhibit further dispatch. Review cooling and flags before a deliberate gateway restart. Native in-flight calls may finish and still report their measured usage. Legacy requests also obey the safety state in guarded deployments and after this process observes a stop, cooling state, or active monitoring fault.

Eligibility uses installed models, observed thermal state, available VRAM, observed fully loaded weights, and conservative configured reserves. Cold reserves for 1.5B, 3B and 7B are 2,304, 4,096 and 6,912 MiB plus 768 MiB per 2,048 context tokens. The KV reserve also applies to resident models. These are estimates. Economy prefers the smallest eligible model. Balanced prefers the frozen recommendation and then resident smaller models. Quality prefers the largest eligible model. The best-effort latency preference ranks eligible resident models first in Economy and Balanced. Quality retains capability ordering. There is no latency guarantee.

```json
{
  "model": "auto",
  "strategy": "resource_aware",
  "prompt": "Reply with only the integer 42.",
  "inference": {"mode": "economy", "max_output_tokens": 8, "prefer_latency": false},
  "fallback": false
}
```

POST this request to `/api/v1/chat`. The response includes `resource` metadata with eligibility, hardware snapshots and provider limit. The live eight-token probe returned model `qwen2.5:1.5b`, generated 3 output tokens and had 5 output tokens remaining. `GET /api/v1/resources` reports current dispatch state, sample age, temperature, VRAM and residency. Missing measurements return unavailable or null. Model timing and output totals remain provider measurements.

Prompt admission estimates tokens conservatively using UTF-8 bytes plus 128 tokens for the chat template, including generated format instructions. It rejects overflow instead of truncating user text. The requested budget cannot exceed the gateway generation cap. Ollama receives each attempt's remaining budget as `num_predict`. Retries subtract provider-measured output. Unknown usage consumes the remaining allowance for retry purposes, while actual usage remains unavailable. The provider response and attempt records report actual usage when available.

Resource-aware cache scope includes the selected model digest, artifact, deployment generation settings and inference options. Reuse requires a recorded output count within the request budget. Incomplete responses stay out of cache. Existing cache entries and semantic intent checks remain in place. Resource-aware requests currently require safe admission before cache lookup. Legacy cache behavior remains available. Traces use the existing SQLite routing metadata column and omit prompt and response bodies.

### Development verification

Use the Windows virtual environment and the same offline cache variables as the Day 6 launcher. Set `ROUTEIQ_DATABASE=data/day7/gateway.sqlite3` and `ROUTEIQ_GPU_GUARD=true`. Launch `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8787 --workers 1 --no-proxy-headers`, then run `docker compose -f compose.v2.yaml up -d --build --wait`. The development UI uses port 8081 and the separate image tag `routeiq-workspace:v2-dev`. The stable port 8080 and its tag remain separate. Keep other Ollama clients idle during live verification because the dispatch gate is process-local.

Run `python -m unittest discover -s backend/tests` and the stable `python deploy/smoke.py -v` regression checks. Day 7 policy tests simulate thermal transitions, missing and stale telemetry, capacity, residency, retry budgeting, cache separation and queueing. The single real probe only verified the small-model path and the provider limit. It does not establish changes in accuracy, energy, throughput, or cost.


## Day 8 streaming and local SDK integration

The Playground has an optional Stream response control. Native `POST /api/v1/chat/stream` accepts the v2 chat request format and returns SSE. The existing non-streaming endpoint retains its request format. A bounded worker bridges Ollama's native NDJSON into the async SSE response. Both paths use the same dispatch gate, routing, budget enforcement, SQLite traces, and cache policy. The compatible non-streaming path retains the LiteLLM adapter and preserves ordered provider messages.

The native stream emits `state` (accepted, selecting, provider dispatch), `content`, `cached`, `done`, or `error`. Provider dispatch indicates the gateway started a provider call. Model load progress is unavailable. Time to first content is monotonic time from gateway request start to the first nonempty provider chunk. The terminal record includes provider usage and durations when reported. Cached delivery has no generated first-content or throughput measurement. Disconnects, errors and stopped streams are recorded as failures with partial and usage availability metadata. A token limit can produce a valid response with finish reason `length`.

Live streaming supports unrestricted text without fallback, format validation, or cascading. Unsupported combinations are rejected before starting SSE. The gateway closes the upstream connection when cancellation or a thermal stop is observed. Observation may wait for the next provider chunk or read timeout. If provider completion cannot be confirmed, the process keeps inference blocked until an operator verifies safe conditions and restarts the gateway. The response never switches models after emitting content. Incomplete streams are excluded from cache. Native cache hits preserve cache scope and have a separate event. Compatible chat does not cache conversations.

### Authenticated local API

Set a strong random `ROUTEIQ_API_KEY` in the gateway process environment or its untracked local .env file. Restart the gateway when changing the key, then update clients. The compatibility API remains disabled without a key. Keep the client key in `ROUTEIQ_API_KEY` in the client shell as well. Only use a local base URL.

- `GET /v1/models` lists configured local model IDs and the four aliases.
- `POST /v1/chat/completions` supports text messages with ordered system, user and assistant roles, `stream`, `max_tokens` or `max_completion_tokens`, `temperature` and `stream_options.include_usage`. Two supplied limits must agree. The request must fit the gateway context and output cap.
- `routeiq-auto` and `routeiq-balanced` use resource-aware Balanced. `routeiq-economy` and `routeiq-quality` use their corresponding modes. Qwen model IDs request a fixed local model. All compatible calls require hardware admission.
- Tool calls, multimodal content, log probabilities, multiple choices, and structured response settings return validation errors. Missing or rejected credentials return an authentication error when the interface is configured. Oversized requests return HTTP 413. The default request size limit is 32,768 bytes and can be configured with `ROUTEIQ_REQUEST_MAX_BYTES`.
- Compatible streaming uses role and content deltas, a finish chunk, an optional usage chunk, and `[DONE]` on successful transport completion. Mid-stream failures emit an error object and omit the successful terminal frames. Clients may raise an SDK error while iterating. Retain any previously displayed text as partial.

```python
import os
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8081/v1", api_key=os.environ["ROUTEIQ_API_KEY"])
print([model.id for model in client.models.list().data])
options = {
    "model": "qwen2.5:1.5b",
    "messages": [{"role": "user", "content": "Reply with the integer 42."}],
    "max_completion_tokens": 8,
}
reply = client.chat.completions.create(**options)
print(reply.choices[0].message.content, reply.usage)
with client.chat.completions.create(**options, stream=True, stream_options={"include_usage": True}) as events:
    for event in events:
        if event.choices:
            print(event.choices[0].delta.content or "", end="")
        if event.usage:
            print(event.usage)
```

The Day 8 development backend uses port 8788 and a separate `data/day8/gateway.sqlite3`. Start it using the Day 7 environment settings with these values and a local API key, then start the v2 Compose workspace on 8081. The v2 proxy disables buffering for API responses and passes the authorization header. The stable deployment retains its original image, proxy rules and port. The Docker Engine localhost publication caveat documented above still applies.


### Day 8 verification boundaries

The official OpenAI Python SDK version used for verification was `3.60.0`. Authenticated model discovery succeeded through the v2 Docker proxy. The one live non-streaming SDK request reached the 35-second client timeout. The gateway later recorded a natural Qwen 1.5B completion with 3 generated tokens under the 8-token limit and 82.58 seconds of gateway time. The SDK did not receive that completion. Active thermal slowdown was observed and all further GPU probes were withheld. Live content streaming and live SDK completion delivery remain unverified. Simulated provider tests cover the streaming protocol and SDK success cases.


## Day 9 Model Arena

Open [Model Arena](http://127.0.0.1:8081/arena) to review recorded experiments or save and export a comparison draft. The Day 9 launcher applies an inference pause before the gateway starts. It uses `data/day9/gateway.sqlite3` and port 8789. Hosted health, history, API model discovery when authenticated, and recorded analysis remain available.

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File deploy/start-arena-gateway.ps1
# In a second shell
docker compose -f compose.v2.yaml up -d --build --wait
```

The comparison API uses the same local workspace trust boundary as the native Playground, and write requests carrying a browser Origin must come from the permitted local workspace. The OpenAI-compatible API retains its separate bearer authentication. These routes are for local use.

- `POST /api/v1/comparisons` saves a validated draft. Example JSON is below.
- `POST /api/v1/comparisons/{id}/start` schedules sequential execution. It returns HTTP 503 during the thermal pause.
- `GET /api/v1/comparisons/{id}` returns status and recorded model rows. `GET /api/v1/comparisons?limit=20&offset=0` lists summaries.
- `POST /api/v1/comparisons/{id}/cancel` cancels a draft or requests cancellation of an active session.
- `GET /api/v1/comparisons/{id}/export?format=json` or `format=csv` downloads the saved result. CSV leaves absent measurements empty and escapes spreadsheet formula prefixes.
- `GET /api/v1/experiments` returns historical aggregates, strictly matched Day 5 generations and independent Day 7 and Day 8 integration probes.

```json
{
  "models": ["qwen2.5:1.5b", "qwen2.5:3b"],
  "prompt": "What is six times seven?",
  "max_output_tokens": 16,
  "temperature": 0,
  "reference": "42"
}
```

See the [Arena architecture and data lifecycle](docs/model-arena.md). Day 9 live comparisons were not verified because of the existing thermal stop. Automated execution tests use simulated providers. Only saved historical measurements appear in recorded experiment mode.


## Future research

A fresh independent test cohort can validate routing utility after thermal conditions allow collection. Further work includes calibrated confidence, stronger semantic cache correctness assessment, and cancellable provider transport with independent acknowledgement. The present evidence supports a local engineering portfolio demonstration.

## License

Original RouteIQ project code is released under [Apache License 2.0](LICENSE). Model weights, datasets, fonts, and dependencies retain their own terms. See [Third-party notices](THIRD_PARTY_NOTICES.md).
