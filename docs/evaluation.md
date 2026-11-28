# Evaluation evidence

## Day 1 pilot

The original local log, data/pilot-results.jsonl, contains 36 scored generations on 12 shared questions and three separate warmups. The summaries exclude warmups. Qwen 1.5B scored 4/12 at 628.34 ms mean model-call time, 3B scored 5/12 at 1,159.47 ms, and 7B scored 9/12 at 2,036.56 ms. This small pilot is separate from the later datasets.

## Day 2 validation

The local split manifest, data/day2/manifest.json, records 1,000 unique questions, normalized deduplication, and exclusion of the 12 pilot questions. MMLU and GSM8K contributed 275 and 425 train, 75 and 75 validation, and 75 and 75 held-out questions respectively. MMLU used its official dev, validation and test splits. GSM8K's train partition supplied disjoint project train and validation questions, and its official test split supplied held-out questions.

The Day 2 router artifact used 100 labeled training questions and 50 validation questions. Labels were assigned from the smallest model with a correct scored answer, with unresolved for no correct answer. Training support was 58 Easy, 29 Medium, 10 Hard and 3 Unresolved. Confidence is uncalibrated. On the 50-question replay, fixed 1.5B, 3B and 7B achieved 62%, 78% and 80% at 828.41, 1,455.11 and 2,308.08 ms mean recorded model-call time. The original ML router achieved 80% at 2,309.63 ms. The larger-model default eroded its latency advantage. Source: local data/day2/artifacts/router.json.

## Day 3 audited validation

The frozen Random Forest used combined features, 78 reliably labeled training questions, and a separate 45-question audited validation cohort. Training support was 58 Easy, 13 Medium and 7 Hard, with no Unresolved examples. Ambiguous or truncated generations were excluded from determining reliable labels. Source: local data/day3/artifacts/router.json, validation_metrics.routing_replay.

| Policy | Correct / 45 | Answer accuracy | Mean recorded model-call latency |
| --- | ---: | ---: | ---: |
| Fixed 1.5B | 34 | 75.6% | 799.21 ms |
| Fixed 3B | 36 | 80.0% | 1,407.23 ms |
| Fixed 7B | 37 | 82.2% | 2,417.99 ms |
| Refined ML | 35 | 77.8% | 803.31 ms |

Offline policy replay on these 45 questions showed 42.9% lower mean recorded model-call latency than fixed 3B, with an accuracy decrease of 2.2 percentage points. The replay reuses observed per-model calls. It does not include a new live gateway timing run or evaluate the later v2 resource-aware policy. Fixed 1.5B had a slightly lower measured mean than refined ML in this cohort.

## Day 5 held-out

The frozen configuration remains unchanged. Two thermal interruptions left 21/450 generations, five paired question groups and four common reliably scored groups. Experimental ML had 4/5 strict successes versus 3/5 for fixed 1.5B and 3B and 5/5 for fixed 7B. This partial sample cannot rank the policies or support confidence intervals. [Frozen configuration](../data/day5/manifest.json) ? [Routing results](../data/day5/routing-results.json) ? [Technical report](../data/day5/final-report.md)

## Guarded integration probes

- Day 7 recorded one Qwen 1.5B Economy response with 3 of 8 allowed output tokens. Gateway time was 7.96 seconds, including 6.99 seconds of model load. Temperatures were 56 and 61 degrees C at the two snapshots. Source: local data/day7/live-verification.json.
- Day 8 model listing succeeded through Docker. The official SDK's real completion timed out after 35 seconds. The gateway later recorded 82.58 seconds and three generated tokens under an eight-token allowance. Active thermal slowdown triggered the stop. Native live content streaming and successful live SDK completion delivery remain unverified. Official SDK success cases used an isolated simulated provider. Source: compatible request trace in local data/day8/gateway.sqlite3 and simulated integration tests.
- Day 9 used simulated providers for sequential comparison and cancellation tests. Saved historical records and export downloads were verified using genuine artifacts and a draft. There were no live comparison requests. [Arena design](model-arena.md)
- Day 10 performed no new generation. The release audit preserves these cohorts, timing boundaries and gaps.

Model calls, tokens, and latency are reported as separate observations. No energy, paid-API savings or universal accuracy improvement was measured.
