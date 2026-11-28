# Local v2 release audit

## Review order

1. Confirm the v2 branch and stable checkpoint, preserve the explicit pause, and prevent generation in verification.
2. Inspect admission, cancellation, budgets, request validation, persistence and local access controls.
3. Compare reported evaluation values with frozen source records, then inspect historical coverage and UI/export behavior.
4. Check dependency advisories, reachable Git history, screenshot disclosure and redistribution obligations.
5. Record regression, browser and deployment results, then prepare the local checkpoint for owner review.

## Application findings

- **Legacy request size.** Older native chat could buffer a large JSON body before validating prompt length. The configured byte limit now applies before that buffer grows beyond the cap. The endpoint retains its request schema and validation contract.
- **Timeout admission race.** Arena guard logic previously marked uncertain provider termination after the shared dispatch gate could be released. Guarded generation now sets the quarantine inside the provider monitoring context before releasing the gate. A timeout regression verifies that a later manual request is denied without another provider call.
- **Native development origin.** The Arena's origin allowlist previously omitted the documented Vite development and preview origins. It now permits those specific loopback origins, and the rejection of other origins remains covered.
- **Thermal continuity.** Launch the development deployment with the Day 9 launcher. It sets the administrative pause before startup and the pause covers legacy, fixed, ML, resource-aware, streaming, compatible and comparison dispatch. Live stop detection and upstream uncertainty also block guarded dispatch. The benchmark thermal controller applies independently to offline tooling and does not consume the deployment setting.
- **Native privacy and local trust.** API keys are environment-owned and compared using constant-time comparison. Cache invalidation has a separate local client and bearer-token check. Arena API Host/Origin checks and Nginx allowlists protect the local browser boundary. Markdown skips raw HTML and CSV string cells with formula prefixes are escaped. Traces omit raw prompt and response. Opt-in cache and Arena records may retain content locally.
- **Artifact trust.** Joblib requires a trusted artifact and metadata bundle. SHA-256 guards integrity against the supplied metadata, while provenance and access to that metadata determine trust. Never load an arbitrary user-supplied bundle.
- **Remaining scope.** The thermal and dispatch state is process-local. Confirm safe recovery before restarting a gateway with an unresolved provider call. The local Windows deployment was verified on the same host. Docker Engine 27.2 still has the documented same-segment publication limitation. The container base packages and host software were not comprehensively scanned. [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/)

## Dependency advisory results

npm audit returned zero known findings for the current lockfile, with 282 dependencies in its reported inventory. Python dependency consistency passed. pip-audit 2.10.1 inspected 90 installed package entries and reported nine distinct advisories after deduplication. It skipped torch 2.15.0+cpu because the installed CPU build could not be matched to PyPI.

- **pip 24.2.** Six findings. Five are moderate and one is low. The affected operations concern package installation and distribution handling. The gateway does not install packages from API requests. Move tooling to at least pip 26.2 in a separately verified setup before distributing installation instructions as a release guarantee. [Moderate 5.9](https://github.com/advisories/GHSA-4xh5-x5gv-qwph) ? [Low 2.0](https://github.com/advisories/GHSA-6vgw-5pg2-w6jp) ? [Moderate 4.6](https://github.com/advisories/GHSA-58qw-9mgm-455v) ? [Moderate 5.3](https://github.com/advisories/GHSA-jp4c-xjxw-mgf9) ? [Moderate 4.1](https://github.com/advisories/GHSA-wf93-45jw-7689) ? [Moderate 5.6](https://github.com/advisories/GHSA-qwm4-qh6w-59xr)
- **setuptools 78.1.0.** Three findings. One is high, one moderate, and one low. The high finding affects package retrieval. The moderate macOS source distribution case is outside the verified Windows wheel workflow. The low Windows case depends on a legacy installation workflow. Resolve through a verified packaging-tool upgrade and rescan. The latest fixed version among these reports is 84.1.0. [High 7.7](https://github.com/advisories/GHSA-5rjg-fvgr-3xxf) ? [Moderate 6.1](https://github.com/advisories/GHSA-h35f-9h28-mq5c) ? [Low 1.0](https://github.com/advisories/GHSA-xmj3-9gf7-h52w)

The working virtual environment and frozen model artifacts were preserved. npm and Python advisory results cover their respective package inventories. They do not establish image, driver or operating-system security.

## Verified release tests

All 70 backend tests passed, including the three release regressions. Inference-related tests used deterministic fixtures. Python dependency consistency, three stable deployment smoke tests, TypeScript checking and the Vite production build passed. Edge covered all seven routes at 1440 and 390 px, keyboard navigation, the paused Arena, and export downloads.

The paused Windows gateway and Vite proxy were also tested independently of Docker using an isolated SQLite database without a router artifact. The deployed stacks separately verified real router readiness. Both Compose configurations validated. Docker reported image inspect sizes of 28,873,362 bytes for stable and 28,880,032 bytes for v2. The v2 checks verified SQLite, Ollama and FAISS readiness, model discovery authorization, denied cache administration, the safe pause response, and zero inference attempts. No GPU generation ran.

## Repository and licensing

The history scan searched reachable local blobs for provider and GitHub token patterns, private key blocks, secret assignments and personal home paths. The secret-shaped assignment candidates in example configuration, code and tests were placeholders, environment lookups or fixture credentials. No confirmed real secret or personal home path was found by this pattern-based scan. Review author metadata and run a dedicated secret-scanning tool before publication. Tracked model weights, joblib bundles, databases, virtual environments and dependency caches were excluded. The tracked Day 5 files are sanitized summaries and configuration evidence.

- The upstream Qwen 1.5B and 7B Instruct cards state Apache 2.0. The 3B Instruct card states Qwen Research terms. Review each Ollama distribution's terms before any redistribution. [1.5B card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) ? [3B card](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) ? [7B card](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)
- The pinned dataset manifest records MIT for MMLU and GSM8K. Review original notices and any underlying MMLU source obligations before publishing raw questions or bundled datasets. MiniLM's model card identifies Apache 2.0. Raw benchmark data and model files remain local. [MMLU](https://huggingface.co/datasets/cais/mmlu) ? [GSM8K](https://huggingface.co/datasets/openai/gsm8k) ? [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
- The bundled Inter font uses SIL OFL 1.1. The frontend image serves the installed package's notice. Review runtime, build-time, and base-image dependency licenses before distributing a binary bundle. [Inter notice](../frontend/public/third-party/inter-license.txt)
- Installed dependency metadata lists MIT for FastAPI and LiteLLM, BSD-3-Clause for scikit-learn, and Apache 2.0 for Sentence Transformers. The frontend lockfile lists MIT for React, Vite, Recharts and react-markdown. Torch's installed distribution declares multiple component licenses. These are representative metadata checks. Retain dependency notices and review the full distribution inventory before publishing a bundled image.
- RouteIQ itself has no chosen project license. If the owner wants permissive source reuse, MIT is a simple option and Apache 2.0 adds explicit patent terms. Select only after reviewing ownership and third-party obligations.

## Publication after explicit owner approval

1. Decide project licensing and review screenshot, author metadata, artifact provenance and model or dataset redistribution terms. Publish sanitized summaries and reviewed screenshots. Provide authorized artifact acquisition instructions in place of local model or dataset files.
2. Upgrade and recheck packaging tools in a disposable environment. Complete the CPU Torch and image advisory review and run a dedicated secret scanner across every ref intended for publication. Re-run local checks with the pause enabled.
3. After creating an approved GitHub repository outside this task, set the remote with `git remote add origin <approved-url>`, then publish only the reviewed branch with `git push -u origin feature/routeiq-v2`. Review the remote diff and branch protection. Merge and tag only after the owner approves that separate release decision.
