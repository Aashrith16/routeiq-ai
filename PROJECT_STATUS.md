# Project status

## Day 2 · 27 November 2026

### Data and labeling

- Acquired **1,000 unique questions** with seed 42 and normalized cross-split deduplication. The 12 Day 1 pilot texts were excluded.
- Training contains 700 questions, with 275 from MMLU `all/dev` and 425 from GSM8K `main/train`. Validation contains 150, with 75 from MMLU `all/validation` and 75 different GSM8K training rows. The 150 held-out questions use the two official test splits, 75 per dataset, and are reserved for Day 5. MMLU coverage spans all 57 subjects.
- Verified MMLU revision `c30699e8356da336a370243923dbaf21066bb9fe` and GSM8K revision `740312add88f781978c0658806c59bc2815b9866`. The sources list the MIT license. The [acquisition manifest](data/day2/manifest.json) records the source splits, revisions and question-file SHA-256. [MMLU publisher metadata](https://huggingface.co/api/datasets/cais/mmlu) · [GSM8K publisher metadata](https://huggingface.co/api/datasets/openai/gsm8k)
- The 50-question development run completed 150 generations with zero provider failures and six truncations. Reviewing the raw responses revealed unrecognized option-letter-plus-text answers and inline math answer markers. Rescoring the same generations reduced parse failures from 68 to 9. The resulting classes were 31 Easy, 11 Medium, 8 Hard, and 0 Unresolved.
- The model-major runner recorded Ollama text, tokens, finish reasons, and latency separately from parsing and correctness. Each successful pair has one durable SQLite record. All three model outcomes are required for a complexity label. A timed-out or failed inference stays unscored.
- The completed tranche covers 100 train and 50 validation questions with **450 successful generations**, **zero provider failures**, 37 response parsing failures, and 14 truncations after rescoring. The 50 development questions are included in the 100 training rows.
- Training class support was 58 Easy, 29 Medium, 10 Hard, and 3 Unresolved. Validation class support was 31 Easy, 10 Medium, 1 Hard, and 8 Unresolved.

### Implementation

- Added prompt-only statistics, training-fitted word TF-IDF, and cached 384-dimensional MiniLM embeddings. PyTorch `2.15.0+cpu` reported no CUDA build and the cached encoder produced a real `(1, 384)` vector offline.
- Added model training, validation-only classifier and threshold selection, offline policy replay, and automatic chat routing. The serving path loads the locally trained artifact only after version, dependency, checksum and encoder checks. Existing clients can still choose a Qwen model explicitly.
- The SQLite migration adds routing data and generation finish reasons while preserving earlier rows. Development and live smoke checks use separate databases. The prior default database `data/routeiq.sqlite3` contained one request at inspection and was opened read-only for verification.
- See [README.md](README.md) for environment, dataset, labeling, training, testing, and startup commands. Day 1 source was checkpointed locally as `fbe0e81`.

### Labeling limit

NVIDIA reported active software thermal throttling at 88°C during sustained 7B generation. The current serial throughput put the remaining 700 train and validation questions at about an additional hour of GPU work. The benchmark can resume from its durable attempt log with `python -m benchmarks.label expand`.

### Validation results

The three candidates fit the same 100 training questions and were compared on 50 validation questions. The labeled training rows include 45 MMLU and 55 GSM8K questions. The labeled validation rows include 23 MMLU and 27 GSM8K questions. Across the 450 requests, recorded model-call time totaled 778.7 seconds.

- **Logistic Regression**, selected for the highest validation macro F1, achieved 40% classification accuracy, 0.204 macro precision, 0.212 macro recall, 0.204 macro F1, and 0.410 weighted F1.
- **Random Forest** achieved 50% classification accuracy, 0.156 macro precision, 0.202 macro recall, 0.176 macro F1, and 0.437 weighted F1.
- **XGBoost** achieved 42% classification accuracy, 0.138 macro precision, 0.169 macro recall, 0.152 macro F1, and 0.377 weighted F1.
- **Majority-class baseline**, predicting Easy, achieved 62% classification accuracy, 0.191 macro F1, and 0.475 weighted F1.

Selected-classifier precision, recall, F1, and support by class were Easy (0.630, 0.548, 0.586, 31), Medium (0.188, 0.300, 0.231, 10), Hard (0, 0, 0, 1), and Unresolved (0, 0, 0, 8). The confusion matrix uses Easy, Medium, Hard, Unresolved order for actual rows and predicted columns.

```text
17  9  2  3
 7  3  0  0
 1  0  0  0
 2  4  2  0
```

Training had only three Unresolved examples and validation had only one Hard example. Training-only cross-validation and probability calibration were skipped. The 7B training outcomes had only ten incorrect responses, below the configured minimum support of 15 in both outcomes for each model-specific estimator. The served confidence is the top uncalibrated complexity score. The validation-selected floor was 0.65. Economy, Balanced, and Quality are deferred pending stronger validation.

### Validation policy replay

Each policy was replayed against the same 50 recorded outcomes. Selection counts are ordered 1.5B, 3B, 7B. Latency is recorded model-call latency.

- **Fixed 1.5B** achieved 62% answer accuracy at 828.4 ms, with selections 50/0/0. Relative to fixed 7B it retained 77.5% of answer accuracy and reduced recorded latency by 64.1%.
- **Fixed 3B** achieved 78% at 1,455.1 ms, with selections 0/50/0. It retained 97.5% of 7B accuracy and reduced recorded latency by 37.0%.
- **Fixed 7B** achieved 80% at 2,308.1 ms, with selections 0/0/50.
- **Seeded random** achieved 68% at 1,340.9 ms, with selections 22/12/16. It retained 85.0% of 7B accuracy and reduced recorded latency by 41.9%.
- **Rule-based** achieved 74% at 1,782.3 ms, with selections 11/17/22. It retained 92.5% of 7B accuracy and reduced recorded latency by 22.8%.
- **Trained ML** achieved 80% at 2,309.6 ms, with selections 1/0/49. It retained 100% of 7B accuracy with a 0.07% latency increase.
- **Offline oracle** achieved 84% at 1,047.6 ms, with selections 31/10/9. It reached 105% of 7B accuracy and reduced recorded latency by 54.6%. It picked the smallest correct model when one existed and counted Unresolved rows as incorrect.

Fixed 3B delivered the stronger measured speed and quality trade-off at the selected policy's five-percentage-point tolerance. The ML result is an experimental validation outcome. Full per-class metrics, policy metadata, dependency versions, and data provenance are in [router.json](data/day2/artifacts/router.json). Training reloaded the saved classifier and preprocessing and verified prediction consistency, including features generated by the serving encoder.

### Live API and test verification

Uvicorn loaded the artifact on loopback and `/health` and `/api/v1/router/info` reported ready. Four previously unseen automatic requests returned HTTP 200 with generated answers. All selected and used Qwen 7B.

- A request to explain machine learning predicted Unresolved at 0.996 and returned a colored-ball example of learning from labeled examples.
- The Red Planet question predicted Medium at 0.476 and returned “Mars is known as the Red Planet.”
- The workshop arithmetic question predicted Easy at 0.456 and returned “Therefore, each station receives 13 bolts.”
- The SQLite index question predicted Unresolved at 0.998 and returned an explanation of index maintenance during writes.

The two numerical scores below 0.65 used the fallback, as did both Unresolved predictions. Decision time ranged from 10.0 to 17.0 ms. A manual Qwen 1.5B request returned `17` with null classifier confidence. The isolated API database stored five successful requests and five attempts totaling 694 tokens. See the [live response log](data/day2/live-responses.jsonl).

Verified `python -m benchmarks.label dev`, `initial --train-limit 100 --validation-limit 50`, and `rescore`, plus `python -m backend.ml.train` and the restart and inference checks above. The full automated suite passed **20 of 20 tests** in 2.130 seconds, including all nine Day 1 tests, and `pip check` found no broken requirements. Windows reported that the Hugging Face cache could not use symlinks, and LiteLLM emitted upstream Pydantic TypedDict warnings. The pinned encoder loaded from disk and used CPU after caching.

### Day 3 next steps

Use fixed 3B as the strongest measured latency baseline for new work. Prioritize expanding the resumable labels under a workable thermal schedule and collecting more examples of the rare classes before tuning automatic routing further. Evaluate caching and cascading with separate latency and quality measurements, and keep the official held-out questions for Day 5.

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
