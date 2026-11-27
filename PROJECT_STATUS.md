# Project status

## Day 1 complete · 27 November 2026

- Initialized local Git and verified ignore rules for the virtual environment, environment files, datasets, and generated data. Project files are present in the working tree.
- Reused the Python 3.12.6 environment. The Windows wheel resolution and installation succeeded, and `pip check` reported no broken requirements. Git 2.46.2 and Ollama 0.40.16 were verified.
- The Windows memory API reported 15.70 GiB usable physical RAM, with 2.82 GiB available at inspection. Available disk space was 15.67 GiB on C: and 295.14 GiB on D:. The RTX 4060 Laptop GPU reported 8,188 MiB VRAM. Install and tokenizer caches and the benchmark data were placed on D:.
- FastAPI startup, health, and all five OpenAPI paths were verified. `/docs` and `/openapi.json` returned HTTP 200. The existing Ollama server reported all three Qwen tags.
- Live `POST /api/v1/chat` returned HTTP 200 and actual text on all three models. Token totals were 67, 62, and 53 in ascending model size. Gateway processing latency was 2,457.6 ms, 3,184.0 ms, and 299.0 ms, respectively. Observed model loads were 1,814.6 ms, 2,809.4 ms, and 2.8 ms, so these individual API checks are not comparable speed tests.
- Metrics endpoints returned three successes, three attempts, 120 input tokens, and 62 output tokens. Direct SQLite inspection returned `integrity_check = ok` and three attempt records. The automated restart test reopened the same database and recovered its request history.
- `python -m unittest discover -s backend/tests -v` passed all 9 tests in 1.845 seconds. Coverage includes Pydantic validation, telemetry conversion and missing values, HTTP health and OpenAPI, rejected models, errors, SQLite privacy and restart persistence, and benchmark answer parsing.

## Benchmark pilot

Six MMLU and six GSM8K test questions were each sent to all three models. All 36 scored generations and three warmups succeeded. Mean wall latency and mean generation throughput below use scored requests. Ollama load time from each warmup is reported separately.

- **Qwen 1.5B** scored 3/6 MMLU and 1/6 GSM8K. Mean wall latency was 628.3 ms, mean generation throughput was 196.9 tokens/s, and warmup load was 2,700.9 ms. Mean scored load was 3.3 ms.
- **Qwen 3B** scored 4/6 MMLU and 1/6 GSM8K. Mean wall latency was 1,159.5 ms, mean generation throughput was 126.1 tokens/s, and warmup load was 2,816.5 ms. Mean scored load was 3.8 ms.
- **Qwen 7B** scored 4/6 MMLU and 5/6 GSM8K. Mean wall latency was 2,036.6 ms, mean generation throughput was 72.5 tokens/s, and warmup load was 5,990.0 ms. Mean scored load was 3.4 ms.

The sum of measured request times including warmups was 58.35 seconds. At the same mix and output limits, a sequential run of 1,000 questions would take roughly 10.5, 19.3, and 33.9 minutes per model, or about 64 minutes to evaluate all 1,000 against each of the three models. This planning estimate excludes additional loads, retries, and longer responses and comes from a small, fixed sample.

The sample is in `data/pilot-sample.json` and the successful raw run is in `data/pilot-results.jsonl`. Sample SHA-256 is `190f0467db5646c92c8a1ddd56ef9d98d6766a8dfba5879fba6dee863b44e67e`. The isolated live API verification database is `data/api-smoke.sqlite3`. Generated data is ignored by Git.

## Files and verified commands

- `backend/app/` contains settings, schemas, the LiteLLM-native Ollama adapter, SQLite persistence, and the HTTP API.
- `backend/tests/test_day1.py` and `benchmarks/pilot.py` contain the automated tests and pilot runner.
- `.gitignore`, `.env.example`, `requirements.txt`, `README.md`, and this file provide repository, setup, and project information.
- Verified with the existing virtual environment interpreter using `-m pip install --only-binary=:all: -r requirements.txt`, `-m pip check`, `-m uvicorn backend.app.main:app --host 127.0.0.1 --port 8766 --workers 1`, `-m unittest discover -s backend/tests -v`, `-m benchmarks.pilot --fetch`, `-m benchmarks.pilot --output data/pilot-day1.jsonl` (moved to the default results path after completion), and `-m benchmarks.pilot --summarize`.

## Decisions and known issues

- LiteLLM supplies the provider interface. A custom Ollama handler makes one native chat call per attempt and extracts the original timings and token counts. The app serializes generation in one worker and keeps request content out of SQLite.
- The first test and pilot attempts uncovered a LiteLLM tokenizer cache override. The README sets both cache variables and primes the tokenizer on D:. The failed pilot log is retained as `data/pilot-setup-failure.jsonl`. A subsequent run passed both the tests and the live checks. Upstream Pydantic TypedDict warnings appeared during LiteLLM initialization.
- The persisted gateway latency ends before the database write. `Server-Timing` includes database writes and response preparation. Ollama durations describe the model call, and loopback round-trip time is measured by an HTTP client.
- The router is untrained. The pilot's strict parser counts unparseable answers as incorrect. Local paid API expenditure is USD 0. Energy usage and monetary savings were not measured.

## Day 2 next steps

Expand the benchmark sample with recorded dataset revisions and split provenance. Extract prompt-only features, build a routing target from measured correctness and latency, and train a simple supervised baseline. Use held-out questions to compare with fixed-model policies before introducing caching or cascading.
