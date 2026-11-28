# RouteIQ AI - Intelligent LLM Routing and Inference Optimization Gateway

RouteIQ AI is a local Python inference gateway and React workspace for studying quality and latency across local Qwen models. It combines a frozen supervised router, resource-aware admission, cache controls, and recorded experiments so that model choices and inference costs can be inspected.

## Resume bullets

- Built an opt-in Random Forest LLM router using prompt statistics, TF-IDF and MiniLM embeddings. Offline policy replay on 45 audited validation questions observed 42.9% lower mean model-call latency than fixed 3B, with a 2.2 percentage-point answer accuracy decrease.
- Implemented exact and FAISS semantic caching with model and generation scoping, conservative eligibility, and SQLite traces for cache lookup and per-attempt telemetry.
- Integrated resource-aware model admission, thermal hysteresis, cumulative provider output budgets, native Ollama streaming, and a bearer-authenticated local OpenAI-compatible API.
- Packaged the React workspace with Nginx and Docker Compose while keeping Ollama and thermal monitoring on Windows. Added regression tests and a recorded Model Arena with CSV and JSON exports.

## Technical skills

Python, FastAPI, scikit-learn, Random Forest, TF-IDF, Sentence Transformers, FAISS, Ollama, LiteLLM, SQLite, HTTP/SSE, API authentication, React, TypeScript, Playwright, Docker Compose, Nginx, reproducible benchmark analysis.

## Portfolio description

RouteIQ AI is a local LLM routing and evaluation project. Users can inspect model choices, trace actual inference attempts, review cache behavior and compare saved model outputs without running new generation. The project keeps routing replay, live probes and simulated integration tests separate. The held-out evaluation is partial following thermal stops. The release is intended for a local demonstration.
