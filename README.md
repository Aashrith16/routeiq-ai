# RouteIQ AI

RouteIQ AI is a local inference gateway for measuring the quality and performance trade-offs between language models. Sending every request to one model can spend more inference time than a workload needs. The project will use supervised routing, semantic caching, and cascading to test whether smaller models can handle suitable prompts while preserving answer quality.

The FastAPI gateway provides manual selection of three local Qwen models, a LiteLLM provider adapter, native Ollama telemetry, and SQLite request history. Day 2 adds supervised routing when a compatible local artifact is available. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for verification and results.

## Setup on Windows

Use Python 3.12, the existing project virtual environment, and an Ollama server listening on loopback. The verified machine has 16 GB of RAM and an NVIDIA RTX 4060 Laptop GPU with 8 GB VRAM. Install the Ollama tags `qwen2.5:1.5b`, `qwen2.5:3b`, and `qwen2.5:7b` if they are missing. Allow roughly 8 GB for these model files plus room for dependencies and generated data.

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
& .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Optionally copy `.env.example` to `.env` and edit it. Environment variables override the file. Defaults are a 2,048-token context, 256 generated tokens, temperature 0.2, and a 120-second HTTP timeout. Run a single gateway worker to serialize generation and avoid competing model loads. Run the pilot with no concurrent chat traffic.

The tokenizer setup command fills LiteLLM's cache once. Request token counts come from Ollama. Use the same cache path in test and gateway sessions.

## Try the API

Open [Swagger UI](http://127.0.0.1:8000/docs) or use a second terminal.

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

Ollama provides model load, prompt evaluation, generation, and overall processing durations. The adapter converts nanoseconds to milliseconds and computes generation throughput as output tokens divided by generation seconds. A JSON `null` means a measurement was unavailable. Summary token sums cover recorded measurements, with complete totals counted separately. SQLite stores neither raw prompts nor generated text. Errors use a common `error` object and include a request ID.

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

Use the D-drive variables in Setup. Install the CPU PyTorch wheel first, then the remaining ML dependencies. Prime the pinned MiniLM weights once. This downloads the safetensors model and tokenizer to `HF_HOME`; training and serving subsequently use local files.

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
