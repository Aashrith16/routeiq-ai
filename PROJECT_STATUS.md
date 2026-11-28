# Project status

## v2.0.0 source release

The owner approved Apache 2.0 for the original project code and accepted the documented security coverage and experimental limits. Third-party terms remain separate. The historical v1.0.0 snapshot predates this license. The local v1 workspace continues to run its historical image, while the v2 workspace remains thermally paused. Source publication does not deploy a public inference service. [License](LICENSE) | [Third-party notices](THIRD_PARTY_NOTICES.md) | [Release evidence](docs/evaluation.md)

## Final pre-publication security review

pip 26.2 and setuptools 84.1.0 cleared the nine previously recorded tooling advisories in the follow-up scan. The v2 Docker image contains the published Alpine fixes for libexpat, libxml2 and zlib. The stable image and CPU Torch build were preserved. The exact CPU wheel and unscanned host or vendored components remain coverage limits. Apache 2.0 is recommended for owner approval. [Final security review](docs/release-audit.md#final-pre-publication-security-review)

## Day 10 local release candidate

The release audit applies a byte cap to legacy chat, quarantines guarded upstream timeouts before gate release, and restores Arena access from the documented local Vite origin. The stable checkpoint and frozen measurements were preserved. All 70 backend tests, three stable smoke tests, TypeScript checks and Vite build passed. The isolated v2 gateway remains paused. Edge verified all seven routes and both viewport classes. No new inference ran. The local release candidate awaits owner review, with packaging-tool advisories, CPU Torch coverage and project licensing still open. [Release audit](docs/release-audit.md) | [Evaluation evidence](docs/evaluation.md) | [Demo](docs/demo.md)

## Day 9 Model Arena

The v2 workspace adds Model Arena as its seventh route. The Arena saves comparison sessions and per-model results, shares the gateway admission and telemetry path, and supports cancellation, history, and CSV or JSON export. The Day 9 launcher sets a thermal pause before startup.

Recorded mode shows the 12-question Day 1 pilot, 50-question Day 2 validation, 45-question Day 3 audited validation, and the partial Day 5 held-out evaluation with 21 of 450 scheduled generations and five matched question groups. The saved Day 7 and Day 8 integration probes are independent records. The Day 8 probe has no saved response text.

All 67 backend tests passed with simulated inference where applicable. Three stable deployment smoke tests, TypeScript and the Vite production build passed. Edge verified all seven routes, desktop and mobile Arena rendering, historical data, a saved draft, export downloads, and the disabled live action. The deployed Day 9 database had zero inference request records. Live comparisons remain unverified because of the existing thermal stop. [Arena runbook and data retention](README.md#day-9-model-arena)

## Day 8 streaming and local SDK integration

V2 adds native Ollama SSE streaming and a bearer-authenticated local chat completion API. The live SDK model list passed through Docker. A single Qwen 1.5B attempt generated 3 of 8 allowed output tokens in the gateway, after the SDK deadline. The gateway latched a thermal stop and further GPU probes were withheld. Simulated tests cover compatible streaming and non-streaming completion, cancellation, partial persistence, and cache behavior. [API guide and verification boundaries](README.md#day-8-streaming-and-local-sdk-integration)

Verification passed 58 backend tests, including the official Python SDK against a local simulated provider, 3 stable smoke tests, TypeScript, and the Vite production build. Edge checked the streaming controls and a real pre-dispatch SSE rejection through the v2 Docker proxy at desktop and mobile widths.

## Day 7 resource-aware inference

V2 adds an opt-in resource-aware strategy and provider-enforced cumulative output budgets. One guarded Economy request returned 42 from Qwen 1.5B using 3 of 8 allowed output tokens. The gateway measured 7,956.1 ms wall latency and 6,991.7 ms of model load. Before and after samples were 56 and 61 degrees C with no active slowdown in either snapshot. No sustained generation or held-out evaluation ran. The isolated v2 deployment uses port 8081 and the stable workspace remains on port 8080. [Day 7 design and verification](README.md#day-7-resource-aware-inference)

## Day 6 Windows Docker deployment

The Obsidian Chrome workspace runs in a healthy Docker Desktop container using the existing image `routeiq-workspace:local` (`4caeec110609`). The Windows gateway retains Ollama, SQLite, router artifacts and GPU monitoring. Nginx config, all six SPA entry points, proxied health, benchmark coverage, origin checks and cache authorization passed deployment verification. Edge rendered the partial results in the deployed Benchmark Lab at desktop and mobile widths. Day 5 remains partial and no new inference was run. [Deployment runbook](README.md#day-6-windows-docker-deployment)

## Day 5 thermal recovery

The held-out benchmark is partial with 21/450 committed generations, five paired questions and four common reliable scores. SQLite integrity passed. Repeated 7B thermal stops block the balanced 50-pair milestone. The latest stop recorded active slowdown at 52?55 ?C. The original configuration and result ledger were preserved. Benchmark Lab displays recovered live, cache and cascade summaries alongside the partial held-out results. [Technical report](data/day5/final-report.md)

## Obsidian Chrome Edition

- All six pages use the eight Obsidian and Chrome tones documented in the README. Operational states and chart series use labels, shapes, line patterns, and grayscale contrast. The sidebar and topbar use 80% and 83% Deep Obsidian with 14 px and 12 px blur. Selected analytics panels and the Playground toolbar use 76% Charcoal Black with 18 px blur. Glass borders use 19% Chrome Silver.
- A local variable Inter font covers the interface, including chart labels and technical metadata. Measurements use tabular figures. Fenced code blocks use monospace. The split-pane Playground retains Fixed 3B as its default and identifies Experimental ML separately.
- All 34 backend tests, TypeScript checks, and the Vite 7.3.8 production build passed. An isolated Edge session verified manual and Experimental ML inference, clipboard, trace details, exact-cache miss and hit, authenticated invalidation, retry after disconnection, recorded benchmarks, mobile navigation, and reduced motion. All six pages fit at 1920, 1440, 1280, 768, and 390 px.
- Sampled glass text contrast ranged from 6.74:1 to 16.38:1. The chrome primary action measured 10.81:1. A 25-frame Edge scroll sample recorded 6.1 ms median and 6.2 ms p95. These measurements cover one local Edge configuration and representative surfaces.

Edge captures show isolated live development records and existing evaluation summaries. [Overview](data/obsidian-chrome/screenshots/overview-desktop.png), [Playground](data/obsidian-chrome/screenshots/playground-desktop.png), [Routing & Traces](data/obsidian-chrome/screenshots/routing-traces.png), [Semantic Cache](data/obsidian-chrome/screenshots/semantic-cache.png), [Benchmark Lab](data/obsidian-chrome/screenshots/benchmark-lab.png), [System Health](data/obsidian-chrome/screenshots/system-health.png), and [mobile Playground](data/obsidian-chrome/screenshots/playground-mobile.png). The captures are Git-ignored.

Day 5 held-out evaluation remains pending.

## Mocha Glass Edition · Final frontend refinement

- The interface keeps the approved mocha, platinum, and lavender palette. The frosted sidebar uses 80% deep mocha and 14 px blur, the topbar uses 83% deep mocha and 12 px blur, and selected analytics surfaces and the inference toolbar use 76% dark mocha and 18 px blur. Glass borders use 19% platinum. The static mocha background fades into the base canvas, with opaque fallbacks for unsupported blur, reduced transparency, and mobile analytics panels.
- The revised RouteIQ mark, sticky navigation, and focus return on mobile preserve the six-page shell. The shared Playground toolbar contains routing and run controls above a split editor and opaque response surface. A five-field strip presents measured values as soon as a response completes. Fixed 3B remains the default.
- Overview gives glass treatment to live metrics and activity, uses interval summaries for sparse observations, and shows a static system architecture. Benchmark Lab places the speed–quality chart and selection distribution ahead of its recorded comparison table. Traces separate timestamp-based attempt positions from a breakdown of measured load, prompt evaluation, and generation. Cache retains real counts and authenticated invalidation, while System Health uses a frosted connectivity panel. Historical token recovery already exists for reliably measured single attempts and remains available.
- All 34 backend tests, TypeScript, and the Vite 7.3.8 production build passed. Edge checks used an isolated SQLite database with GPU guarding. They verified manual and Experimental ML inference, real responses, copy, traces, exact cache miss and hit, confirmation and authorization of invalidation, benchmark replay, error recovery, mobile keyboard focus, and reduced motion. All six pages fit 1920×1080, 1440×900, 1280×800, 768×1024, and 390×844.
- Four sampled text/background pairs on the rendered desktop glass surfaces measured 6.22:1–13.81:1 contrast. This is a representative check. The short default Edge scroll sample recorded 6.2 ms at p95 across 30 animation-frame intervals. A separate forced-software sample reached about 50 ms at p95. These are device-specific probes.

Actual Edge captures: [Overview](data/mocha-glass/screenshots/overview-desktop.png), [Playground](data/mocha-glass/screenshots/playground-desktop.png), [Routing & Traces](data/mocha-glass/screenshots/routing-traces.png), [Semantic Cache](data/mocha-glass/screenshots/semantic-cache.png), [Benchmark Lab](data/mocha-glass/screenshots/benchmark-lab.png), [System Health](data/mocha-glass/screenshots/system-health.png), and [mobile Playground](data/mocha-glass/screenshots/playground-mobile.png). They show isolated live development records and existing evaluation artifacts. The captures are Git-ignored.

The gateway API, model artifacts, routing and cache policies, and dataset files were preserved. Day 5 held-out evaluation remains pending.

## Mocha Signature Edition · Frontend refinement

- Reworked all six views around an original RouteIQ glyph, a deep mocha sidebar, platinum typography, lavender navigation and actions, and compact technical surfaces. Normal status dots and outlined diamond indicators use shape and text to communicate success and errors. Primary and muted platinum measure 12.04:1 and 6.46:1 on dark mocha. The primary button pair measures 11.94:1.
- The desktop Playground places the editor and generated response together, with a result strip and expandable inspector. Overview uses interval summaries for sparse activity and a static pipeline map. Cache statistics present human-readable expiry and a real lookup distribution. Traces highlight the selected request. Benchmark Lab adds labeled markers, nearby-point tooltips, and collapsible classifier comparisons. System Health retains actual service, model, and router checks.
- Older single-attempt traces recover recorded tokens on read when their historical request metadata predates the new-token fields. Records with multiple attempts and no explicit aggregate remain unavailable. The router, thresholds, inference providers, cache rules, and datasets were preserved.
- Edge smoke verified manual and experimental ML inference, real responses, clipboard, selected trace, cache default and miss/hit, invalidation dialog cancellation, benchmark values, error recovery, and keyboard navigation. All six pages fit 1920, 1440, 1280, 768, and 390 px. The browser used the already-running loopback services. Its limited inference requests are visible in that gateway's history. The historical token read change is covered by isolated tests and takes effect after restarting FastAPI.
- TypeScript and the Vite 7.3.8 production build passed. All 34 backend tests passed, including the 33 existing tests and a regression case for historical token recovery.

Actual captures: [Overview](data/mocha/screenshots/overview-desktop.png), [Playground](data/mocha/screenshots/playground-desktop.png), [Routing & Traces](data/mocha/screenshots/routing-traces.png), [Semantic Cache](data/mocha/screenshots/semantic-cache.png), [Benchmark Lab](data/mocha/screenshots/benchmark-lab.png), [System Health](data/mocha/screenshots/system-health.png), and [mobile Playground](data/mocha/screenshots/playground-mobile.png). Captures reflect the local gateway and are ignored by Git.

## Day 4 · Local frontend workspace

Built all six pages with React, TypeScript, Vite, Tailwind, Recharts, and Lucide. The Obsidian & Platinum workspace uses bundled Geist and JetBrains Mono, a geometric RouteIQ mark, a collapsible sidebar, and narrow-screen navigation. Overview and Benchmark Lab load their chart code on demand. The Playground exposes fixed 3B, experimental ML, Day 2 reference when available, and manual model selection.

### API and data boundaries

- Added `GET /api/v1/metrics/requests/{request_id}` for ordered attempt metadata and `GET /api/v1/benchmarks` for fixed, typed artifact summaries. The trace response omits user prompts and generated text. The artifact catalog offers no caller-supplied file path and keeps the held-out run pending.
- Added SQLite readiness and version to health, cache threshold and expiry to cache stats, and recorded calibration status to new ML request metadata. Existing callers and migrations were verified by the backend suite.
- Live history, model counts, and cache activity come from SQLite. Benchmark data is separate. Overview latency is stored gateway processing time. Playground also displays the measured browser round trip. The browser Stop waiting action aborts the HTTP wait and Ollama may still complete the inference.

### Verification

- npm installed the frontend dependencies and produced the lockfile. The install reported zero known vulnerabilities. `npm.cmd --prefix frontend run build` passed TypeScript and produced the Vite 7.3.8 production bundle.
- **33 backend tests passed** in 4.113 seconds, including the original 30 and three new API tests for trace ordering and privacy, cache/health configuration, and benchmark aggregation.
- Automated Edge checks at 1440px and 390px exercised all six views. The tests verified an empty Overview, live Qwen 1.5B and ML inference, real response rendering and clipboard copy, request search and attempt traces, errors and read retry, and cache miss, hit, cancellation, and authenticated invalidation. The browser used an isolated SQLite database and enabled the GPU guard.
- Live structured inference recorded a failed Qwen 1.5B attempt followed by a successful Qwen 3B attempt returning `{"status": "ok"}`. The trace displayed both entries. The audited benchmark API and UI matched the 45-question Day 3 cohort and its fixed 3B result of 80% at 1,407.2 ms recorded model latency.
- The initial in-app preview failed to initialize. Installed Edge supplied browser automation and verified screenshots. The initial narrow resize exposed a chart-layout overflow. The final check verified all six views within 390px and captured both desktop and narrow layouts.

Actual browser captures from the isolated QA database: [Overview desktop](data/day4-qa/screenshots/overview-desktop.png), [Playground desktop](data/day4-qa/screenshots/playground-desktop.png), [routing trace](data/day4-qa/screenshots/routing-trace.png), [Benchmark Lab](data/day4-qa/screenshots/benchmark-lab.png), [Overview mobile](data/day4-qa/screenshots/overview-mobile.png), and [Playground mobile](data/day4-qa/screenshots/playground-mobile.png). These local captures and other generated files are ignored by Git.

The tested dev workspace URL is `http://127.0.0.1:5173/`. Its same-origin Vite proxy sends local API requests to `http://127.0.0.1:8000`. See [README.md](README.md) for startup commands.

### Day 5 next steps

Keep the 150 reserved questions separate from UI smoke data. Evaluate fixed and experimental routing, cache correctness, and escalation overhead on controlled cohorts. Report warm model duration, cold loading, and full client round trip separately.

## Day 3 · Router refinement and inference optimization

### Thermal and label audit

- Preflight measured 45°C, no active throttling, 7,956 MiB free GPU memory, and 3.69 GiB available system RAM. The guard checked NVIDIA temperature and throttle flags before each request, with an 80°C ceiling, a 72°C resume target, and a bounded cooling wait. It paused repeatedly on transient software throttle flags, even at lower reported core temperatures. Peak sampled temperature in the completed labeling tranche was 62°C.
- Added 12 train and 8 validation questions, for 112 and 58 questions attempted on all three models. The total is **510 successful provider generations**, including 60 newly recorded, and zero provider failures. Day 5's 150 held-out questions remain reserved.
- Day 2 treated format misses as incorrect under scoring version 2. Scorer version 3 preserves raw outcomes and excludes unparseable, ambiguous, truncated, and provider-failed outcomes from definitive correctness. The audit classified 382 responses as correct, 79 incorrect, 35 unparseable, and 14 truncated. The 43 legacy parse misses and 14 truncations overlapped.
- All three model answers were reliably scorable on 78 training and 45 validation questions. In Easy, Medium, Hard, Unresolved order the supports were **58/13/7/0** and **34/4/0/7**. Excluding ambiguous results reduces sample size and can change the population being measured.
- Day 2 replay on its original 50 validation prompts found 45 below the 0.65 confidence floor and three predicted Unresolved. Both cases went to 7B. The remaining two direct predictions selected 1.5B and 7B. Sparse rare-class support and uncalibrated scores made the floor a poor operational proxy.

### Classifier and policy

Fitted Logistic Regression, Random Forest, and XGBoost across four subsets of prompt features. The best macro F1 for stats only was 0.246 (Random Forest), for stats plus TF-IDF 0.267 (XGBoost), for stats plus embeddings 0.264 (XGBoost), and for the combined features 0.295 (Random Forest). In the combined subset, Logistic Regression scored 0.216 macro F1 and 55.6% accuracy, and XGBoost 0.260 and 66.7%. The selected Random Forest scored **0.295 macro F1 and 71.1% accuracy**. Day 2's originally published Logistic Regression metrics were 0.204 and 40.0%, on its original score rules and cohort.

The selected policy uses a 0.35 confidence floor. The artifact labels confidence as uncalibrated. Only 10 reliably incorrect 7B training outcomes were available, so model-specific estimators remain deferred. The four-way comparison includes zero-support classes in macro F1. Class and policy metrics are stored in [Day 3 router metadata](data/day3/artifacts/router.json). That artifact is separate from the [Day 2 reference](data/day2/artifacts/router.json).

On the same audited cohort, the Day 2 classifier scored 0.158 macro F1 and 42.2% accuracy. The always-Easy classifier scored 0.215 macro F1 and 75.6% accuracy. The refined classifier was selected for the best macro F1. A 3B-default variant of the selected policy reached the same 77.8% answer accuracy at 804.5 ms, with selections 36/9/0. Its observed latency differed by only 1.2 ms from the selected 7B-default variant.

Offline replay on the same 45 audited validation questions measured:

- **Fixed 1.5B** answered 75.6% correctly at 799 ms mean recorded model latency.
- **Fixed 3B** answered 80.0% correctly at 1,407 ms.
- **Fixed 7B** answered 82.2% correctly at 2,418 ms.
- **Day 2 router** answered 82.2% correctly at 2,420 ms, using 7B on 44/45 requests.
- **Refined router** answered 77.8% correctly at 803 ms, selecting models 36/8/1 in ascending size. It retained 94.6% of fixed 7B answer accuracy at 66.8% lower recorded latency. It gave up one correct answer relative to fixed 3B and saved 42.9% in recorded latency. Fixed 3B remains the named conservative serving baseline and refined ML remains experimental.

### Inference implementation

The SQLite response cache is opt-in and restricted to public definition intents. FAISS CPU 1.16.0 installed successfully from a CPython 3.12 Windows wheel. Normalized MiniLM vectors are shared with the router and indexed against compatible SQLite cache rows. Cache calibration used three paraphrase pairs and four negatives. All paraphrases scored at least 0.897 cosine and passed the intent gate. A near match that added a number scored 0.902 and was rejected by the gate. The default threshold is 0.89. Cache payloads, model measurements, and private request histories are excluded from Git.

The backend now supports bounded format checks and cascading, distinct operational fallback, per-model aggregate telemetry, and local authenticated cache invalidation. The additive SQLite migration preserves existing history. At most three distinct models can be attempted in one request. Every attempt is recorded, including measured tokens on rejected generations. Replay timing and client wall timing are reported separately. Paid API expenditure remains USD 0.

### Live checks and tests

- Loopback Uvicorn used an isolated Day 3 database. On a one-sentence binary-search prompt, fixed 3B took 4,501 ms on its first run with a 3,394 ms native load, then 790 ms warm. An isolated fixed 7B run after unloading the resident 7B model took 14,497 ms with 12,859 ms native load, then 1,441 ms warm. Day 2 selected an already resident 7B and took 1,035 and 896 ms. Refined ML selected 1.5B, taking 2,849 ms with a 2,356 ms native load, then 312 ms warm. These individual client timings include gateway overhead, and cooling sleeps inside the gateway can affect wall time. They are separate from replay.
- The first RAM response ended at the token limit and was excluded from insertion. The next complete response, which explained volatile memory, took 1,656 ms and populated the cache. The paraphrase hit in 97 ms at cosine 0.931. Restarted Uvicorn served an exact hit in 84 ms and a semantic hit in 102 ms. All reuse returned the completed response byte-for-byte with zero new tokens and zero attempts, preserving its 163 original tokens as separate metadata.
- Across the 11 cache probes including restart, there were three hits, two misses, and six bypasses. All six negative near-matches bypassed reuse, for 0/6 false reuse and three avoided inference calls. This small probe cannot establish a production false-reuse rate. A DELETE without authorization returned 403. A locally authenticated DELETE removed the stored answer.
- The refined router returned the integer `20` on its first attempt with either cascade setting. For another prompt, 1.5B alone returned a format failure and the real cascade escalated to 3B and returned `{"status":"ok"}`. The successful cascade cost 155 total tokens and 1,141 ms client wall time across both attempts. A conflicting format stress case exhausted three models and returned a structured error after 440 measured tokens and 17,503 ms. This verifies format recovery and its overhead. General factual quality remains untested by the format validator.
- A real gateway instance pointed at an unavailable loopback Ollama port returned HTTP 503 with `ollama_unreachable` and persisted a failed request with zero model attempts. Successful recovery after injected timeout or model failure was exercised in isolated tests.
- All **30 automated tests passed** in 3.542 seconds, including the 20 Day 1 and Day 2 tests. `pip check` found no broken dependencies. SQLite integrity checks passed for both live verification databases, the labeling log, and the separate application database. The live evaluation sampled a peak of 64°C before requests.

Raw evidence is in the [live comparisons](data/day3/live.jsonl), [restart and cold-start checks](data/day3/recheck.jsonl), and [outage trace](data/day3/outage.json). Reproduction commands and API configuration are in [README.md](README.md).

### Day 4 next steps

Expose fixed 3B and the experimental router as distinct choices. Show cache status, original versus newly consumed tokens, individual attempt counts, and quality escalation versus operational fallback in the frontend. Keep public cache reuse opt-in and reserve the held-out system evaluation for Day 5.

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
