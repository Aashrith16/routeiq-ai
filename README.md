# RouteIQ AI

RouteIQ AI is a local inference gateway for measuring the quality and performance trade-offs between language models. Sending every request to one model can spend more inference time than a workload needs. The project will use supervised routing, semantic caching, and cascading to test whether smaller models can handle suitable prompts while preserving answer quality.

Day 1 provides a FastAPI gateway with manual selection of three local Qwen models, a LiteLLM provider adapter, native Ollama telemetry, SQLite request history, and a small reproducible benchmark. The router is untrained. See [PROJECT_STATUS.md](PROJECT_STATUS.md) for verification and results.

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

## Limitations

The gateway serves non-streaming, single-turn requests with one process-local generation lock. A waiting request can exceed the configured provider timeout because that timeout applies to Ollama I/O. The pilot is a fixed sample of 12 questions and uses strict output parsing, so its scores and throughput estimates depend on those prompts and settings. Paid API expenditure is USD 0 for local-only inference. Electricity, hardware cost, and cost reductions are unmeasured.
