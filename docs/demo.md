# Four-minute no-inference demonstration

1. **0:00-0:25.** Explain the problem. A single model size can be unnecessarily expensive in elapsed time for some requests. Show the Overview and explain which panels are live telemetry versus saved evaluation.
2. **0:25-0:55.** Show the Playground. Fixed 3B is the default. Show Experimental ML, resource-aware preferences, the output budget and Stream response. Leave the thermal pause active and move on without submitting.
3. **0:55-1:30.** Open the saved trace screenshot. Point out provider load, output tokens, and dispatch reasons. Open Semantic Cache and explain the scope and public-intent rules. Keep any cache administration token off screen.
4. **1:30-2:05.** In Benchmark Lab choose Day 3. Explain 45-question offline replay, the 42.9% mean recorded latency difference versus fixed 3B, and the 2.2 percentage-point accuracy trade-off. Show Day 5 as partial with 21 of 450 generations.
5. **2:05-2:35.** Open System Health. Point out read-only Ollama connectivity, router readiness and the Arena pause. Explain that a process restart must preserve the administrative restriction.
6. **2:35-3:25.** Open Model Arena and select Recorded experiments, then the Day 5 run. Show three saved outputs for the same paired question. In Comparison history download the verified saved draft as CSV or JSON. Its empty result fields reflect its draft status. Use the saved historical pair and the published-ready Day 5 JSON summary to discuss real measurements.
7. **3:25-4:00.** Show the developer API example. Model discovery is read-only and authenticated. Mention that SDK completion paths passed with a fixture provider, while successful live SDK completion and streaming remain unverified.

**Backup plan.** Open the [screenshot gallery](screenshots.md), the [frozen evidence](evaluation.md), and the saved draft export captured before the talk. Walk through the same sequence without the local UI. Keep the record of which results were measured and which tests used fixtures.
