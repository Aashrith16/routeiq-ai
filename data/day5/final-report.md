# RouteIQ AI Day 5 scientific evaluation

## Status

**Partial held-out evaluation.** The ledger passed SQLite integrity verification and contains 21 of 450 scheduled generations. There are five paired questions, four with reliable scores across all three models. The intermediate milestone is the first 50 questions in the frozen order, balanced at 25 per source. The full target remains 150.

Experimental ML achieved 4/5 strict successes, compared with 3/5 for fixed 1.5B and 3B and 5/5 for fixed 7B. Four common scored questions and five latency pairs are insufficient to establish superiority.

## Frozen setup and sample

The [manifest](manifest.json) records base checkpoint `0cd7145`, software versions, model digests, source fingerprints, and unchanged Day 2 and Day 3 router metadata. Model IDs were `qwen2.5:1.5b`, `qwen2.5:3b`, and `qwen2.5:7b`, served by Ollama 0.40.16. The host used Windows 11, Python 3.12.6, an Intel Core i9-13900HX, and an RTX 4060 Laptop GPU with 8 GB VRAM and driver 610.91. The project has 16 GB system RAM. Torch and the encoder ran on CPU. The reported versions include FastAPI 0.165.0, LiteLLM 1.111.0, scikit-learn 1.9.1, Sentence Transformers 6.3.0, and FAISS CPU 1.16.0.

The frozen manifest was written before loading held-out answers. The dataset hash, publisher revisions, split-to-source mapping, unique source rows and normalized text, and absence of Day 1 pilot overlap were checked across all 1,000 questions. The reserved 150 consist of 75 MMLU and 75 GSM8K from their official test splits. An interleaved seed-42 order balanced the first tranche by source. Each of 1.5B and 3B completed eight generations, four per source. 7B completed three MMLU and two GSM8K questions.

Generation used temperature 0, seed 42, 2,048 context tokens, and 32 MMLU or 512 GSM8K output tokens, with the existing task templates. The Day 3 audited scorer identifies a multiple-choice letter or normalized numerical answer and separates incomplete, malformed, and provider-failed responses. Paired strict success counts non-answers as unsuccessful. Common-subset accuracy requires all three models to have a definite outcome. Two primary answers were unparseable, both from 1.5B. No recorded primary generations failed at the provider or were marked truncated. Unattempted questions stay outside completed-cohort denominators. No held-out answers were sent to a router or included in the public report endpoint.

## Paired policy replay

Each policy used the same five questions, three MMLU and two GSM8K. Strict success includes non-answers as failures. Common accuracy uses four reliably scored questions. Recorded model-call latency includes model loading where observed and excludes gateway overhead. The oracle uses observed correctness.

| Policy | Strict successes / 5 | Common correct / 4 | Mean ms | Median ms | P95 ms | Tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed 1.5B | 3 | 3 | 1,256.4 | 984.1 | 2,996.9 | 1,400 |
| Fixed 3B | 3 | 2 | 1,461.7 | 1,190.8 | 3,024.5 | 1,304 |
| Fixed 7B | 5 | 4 | 5,035.5 | 6,291.5 | 7,887.0 | 1,373 |
| Seeded random | 4 | 4 | 2,565.2 | 1,909.9 | 6,613.9 | 1,380 |
| Rule-based | 3 | 2 | 2,134.2 | 1,190.8 | 5,643.1 | 1,324 |
| Day 2 router | 5 | 4 | 4,362.1 | 3,346.3 | 7,887.0 | 1,354 |
| Experimental ML | 4 | 4 | 1,260.3 | 984.1 | 2,996.9 | 1,399 |
| Offline oracle | 5 | 4 | 1,463.3 | 984.1 | 3,199.9 | 1,373 |

The paired bootstrap uses seed 42 and 5,000 resamples when at least ten pairs are available. This run yielded no intervals. [Policy aggregates, selections and differences](routing-results.json)

## Frozen Random Forest classifier

Three Easy and one Medium were identified correctly. Hard and Unresolved had zero observed support. Accuracy and weighted F1 were 1.00. Macro precision, recall and F1 were each 0.50 with zero-scoring unsupported classes. The classifier trained on 78 reliably labeled examples without Unresolved support. Confidence remains uncalibrated. [Per-class metrics and confusion matrix](classifier-results.json)

## Thermal stop and limitations

The first stop reached 85 ?C. The second stop occurred after the fifth 7B generation, an 8,001 ms correct response. Seven samples showed active thermal slowdown between 52 and 55 ?C, with zero monitor errors. The historical telemetry stores a combined flag and cannot identify the software or hardware source of that slowdown. Across both tranches there were 75 observations, with an 85 ?C peak. The current parser distinguishes active software or hardware thermal slowdown from idle, power capping, and cumulative microsecond counters. New runs identify the exact stop reason in their console output. They stop scheduling after the in-flight provider call returns and is committed. [Thermal aggregates](thermal-summary.json)

The repeated 7B stops block reaching the 50-pair milestone under current conditions. Recovery changed scheduling and diagnostics only. The original source bytes remain archived for manifest validation. Additional held-out GPU inference was paused after the second stop. Any future CPU measurements require a separate configuration.

## Recovered gateway experiments

All 48 cache records, nine cascade records and 14 live/residency records were recovered from the saved probe logs. Separate SQLite databases kept requests isolated. These experiments used real Ollama calls through FastAPI via an in-process ASGI client. Client time excludes TCP transport. Probe peaks were 73 ?C for cache, 62 ?C for cascading and 63 ?C for live and residency.

- **Cache.** Four of 40 probes were semantic hits, all appropriate under the predeclared content rubric. None of 28 unsafe near-matches reused a response. Eight of 12 equivalent probes missed. All four initial seeds truncated under the 128-token probe cap, so the identical repeats recorded zero exact hits. The four semantic hits avoided four model calls. Median client hit time was 40.1 ms. Median lookup and embedding times were 8.8 and 7.0 ms across 12 measured probes. In the matched repeat ablation, enabled and disabled each made four calls and consumed 619 and 621 observed tokens, respectively. One small rubric-based workload cannot establish a population false-reuse rate.
- **Cascading.** The three prompts each ran with escalation disabled, enabled, and fixed 7B. Format success was 1/3, 3/3 and 3/3; factual success was 1/3, 3/3 and 2/3. Enabled cascading escalated twice and used five attempts and 382 observed tokens versus three attempts and 236 tokens disabled. Mean gateway time was 3,228.6 ms enabled versus 1,633.1 ms disabled and 4,922.7 ms with fixed 7B. There were no exhausted chains. These are structured-output results on three prompts.
- **Live routing and residency.** Two arithmetic prompts ran cold and warm on each fixed model, with residency confirmed by Ollama. Each model answered both correctly in both conditions. Mean client times for cold/warm were 2,923.7/117.0 ms for 1.5B, 3,260.7/133.1 ms for 3B, and 6,326.3/175.9 ms for 7B. Warm repeated prompts may benefit from provider prefix reuse. Experimental ML answered both additional requests correctly. Its mean client time was 5,161.4 ms under the observed residency conditions. Individual timings and router/gateway boundaries are in the aggregate.
- **Ablation scope.** Isolated routing, matched cache repeats and format escalation were measured. The combined factorial workload remains pending following the thermal interruptions.

[Recovered probe aggregates](routing-results.json)

## Reliability and verification

The regression suite covers bounded retries, provider timeouts, unavailable models, malformed provider responses, structured failure handling, SQLite traces, cache restart persistence, and cache policy. The real outage integration test uses an isolated loopback endpoint with no listening service and verifies the error through an actual provider connection, error mapping, and persistence after gateway restart. The other injected failure paths use mocks.

## Reproduction and resource accounting

Follow the environment and exact commands in the [README](../../README.md#day-5-scientific-evaluation). The SQLite primary key prevents duplicate completed question/model pairs. Publish updated aggregates with `python -m benchmarks.day5 report`. Keep the frozen source bytes, model and artifact hashes, dataset, and database together. Exported raw JSONL and probe SQLite databases stay local.

Ollama executed locally and paid API expenditure was zero. Model calls, tokens, processing time, and temperature are resource observations. The run measured neither electricity consumption nor paid-API savings. A supported project claim is that the evaluation preserves a verified immutable model/dataset configuration, records per-call quality and resource telemetry, and resumes after a thermal stop without duplicating committed calls.

Verification passed all 43 backend tests, TypeScript, and the Vite 7.3.8 production build. Edge verified the partial coverage, comparison, confusion matrix, probe summaries, Inter, 390 px layout, and historical selector. The unavailable loopback endpoint produced a structured timeout on this Windows host.
