# RouteIQ project interview guide

## Purpose and model choices

**1. Why did you build it?** I wanted to quantify the trade-off between local model size, answer quality and time, and make routing behavior inspectable.

**2. What is an LLM router?** It is a policy that selects a candidate model before generation. It can use a fixed rule, a learned recommendation or hardware conditions.

**3. Why three sizes of the same model family?** They provide comparable interface behavior and different memory and latency profiles. Shared family does not imply equal answers.

**4. Why is fixed 3B the default?** It is a stable baseline. The measured data is too limited to make an experimental strategy the universal default.

**5. What were the inputs to the router?** Prompt-derived statistics, TF-IDF features and MiniLM vectors. Outcomes and reference answers are used for labels, not routing inputs.

## Dataset and model validation

**6. How was the dataset constructed?** Seeded source row selection from MMLU and GSM8K produced 1,000 distinct questions across 700 train, 150 validation and 150 held-out.

**7. How did you reduce leakage?** I kept official test partitions held out, used disjoint project rows, normalized text for deduplication, and excluded the earlier pilot questions.

**8. How did you generate labels?** Run the same question against the three sizes, score deterministically, and assign it to the smallest model that answered correctly.

**9. What does Easy mean?** The smallest local model answered correctly under the measured configuration. It is a model-relative label.

**10. How did you handle uncertain answers?** The audited scorer distinguishes incorrect, unparseable, truncated and provider-failed results. Only reliable outcomes establish a definite answerability label.

**11. What is TF-IDF?** It weights terms that occur in a prompt more strongly when they are less common across the corpus. The implementation includes unigrams and bigrams.

**12. What does MiniLM add?** It provides dense semantic features so related prompts can share signals even when vocabulary differs.

**13. Why Random Forest?** It is a nonlinear baseline with useful probability outputs and supports a mix of transformed prompt features. The selected frozen Day 3 artifact is a Random Forest.

**14. Why evaluate logistic regression and XGBoost?** Logistic regression gives an interpretable linear baseline. Boosting provides a different nonlinear alternative. Comparing them avoids assuming the most complex candidate is best.

**15. Was the dataset balanced?** No. Day 3 reliably labeled training rows included 58 Easy, 13 Medium and 7 Hard, with no Unresolved. Macro metrics expose weak minority coverage.

**16. Is router confidence a correctness probability?** No. The frozen classifier confidence is uncalibrated and refers to the predicted class.

**17. What did the audited validation show?** On 45 shared questions, offline replay measured 803.31 ms for refined ML and 1,407.23 ms for fixed 3B. Accuracy was 77.8% and 80.0%, respectively.

**18. Why can't you infer production latency from that?** Replay uses recorded model-call durations. It excludes gateway overhead and reflects a small fixed cohort and model residency conditions.

**19. Why is Day 5 partial?** Thermal stops interrupted 7B generation. It contains 21 of 450 runs and five shared model groups, four of which are reliably scored.

## Cache and orchestration

**20. How does exact caching work?** It checks a hash based on request scope and exact prompt. The scope includes model and generation settings.

**21. How does semantic caching work?** It embeds eligible public definition prompts and searches same-scope candidates in FAISS.

**22. Why an inner product for similarity?** With normalized vectors the inner product equals cosine similarity. It measures vector alignment; it does not establish semantic equivalence on its own.

**23. What keeps cache reuse conservative?** A bounded public intent catalog, compatible model and generation settings, similarity threshold, expiry and complete-response admission.

**24. What is cascading?** Escalating to a stronger model after a configured format validation failure.

**25. What is operational fallback?** Trying another installed model after a supported provider failure. It is distinct from structured-output validation.

**26. Why account for tokens cumulatively?** A retry consumes resources. The remaining provider budget must reflect measured tokens across attempts.

**27. How does context validation work?** It uses a conservative UTF-8 byte estimate and a template allowance. Requests beyond available context are rejected rather than trimmed.

## Hardware and live protocols

**28. What does resource-aware routing check?** Model installation, estimates for weights and context reserve, observed VRAM, whether the model is resident and current cooling state.

**29. What is VRAM residency?** Model weights may already be loaded on the GPU. A resident model can avoid loading overhead, but still needs headroom for inference context.

**30. How does thermal protection work?** Admission checks current temperature and active thermal flags. It uses cooling hysteresis, blocks on stop or untrusted measurements, and supports an explicit operational pause.

**31. How do model loading and throughput differ?** Load time measures bringing a model into execution state. Throughput uses generated tokens over measured generation time, excluding loading.

**32. Is streaming generated client-side?** No. Ollama sends NDJSON content. A bounded bridge forwards corresponding SSE events to the browser or compatible client.

**33. How do you define TTFT?** Time from gateway request start to the first nonempty provider content. Metadata, role and cache events do not count as generation.

**34. Does cancelling guarantee upstream termination?** No. The gateway closes the transport when it can. Unconfirmed termination blocks further guarded dispatch until operator recovery.

**35. What does OpenAI compatibility cover?** Authenticated local model listing and chat completions, including text roles, supported generation options, usage and streaming chunks. Tools and multimodal requests are outside the subset.

**36. How are API keys handled?** A local secret is provided by environment and compared in constant time. It is absent from the frontend bundle. Cache administration uses separate authorization.

## Deployment and evidence

**37. Why SQLite?** It provides a transactional local store for traces, cache records and comparison sessions with almost no additional operations.

**38. Why keep the gateway on Windows?** The existing native NVIDIA telemetry, Ollama setup and D-drive caches were verified there. Docker provides a reproducible UI packaging boundary.

**39. What does Nginx do?** Serves the SPA and proxies same-origin API traffic. It disables buffering for development SSE and preserves compatible bearer authorization.

**40. How do Arena comparisons stay fair?** Explicit models run sequentially with common prompt, generation options, no fallback and cache disabled. Load time and recorded residency remain separate.

**41. What does the verification prove?** UI and local deployment work, fixture execution exercises the provider contract, and historical records are exportable. Live streaming and Arena execution remain unverified.

**42. How would you scale?** Use one coordinated admission controller per GPU, bounded scheduling, external tracing and durable job state with explicit upstream termination. Validate on new independent and larger cohorts before tuning.

**43. What would you improve first?** Improve safe cancellation confirmation, measure quality on a fresh balanced cohort, calibrate recommendations and quantify which prompts benefit from each cache policy.
