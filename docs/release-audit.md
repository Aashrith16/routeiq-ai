# Local v2 release audit

See the [final pre-publication review](#final-pre-publication-security-review) for remediation and remaining coverage.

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
- At the time of the initial audit, RouteIQ had no chosen project license. If the owner wants permissive source reuse, MIT is a simple option and Apache 2.0 adds explicit patent terms. Select only after reviewing ownership and third-party obligations.

## Publication after explicit owner approval

1. Decide project licensing and review screenshot, author metadata, artifact provenance and model or dataset redistribution terms. Publish sanitized summaries and reviewed screenshots. Provide authorized artifact acquisition instructions in place of local model or dataset files.
2. Use the remediated packaging tools, review residual coverage and run a dedicated secret scanner across every ref intended for publication. Re-run local checks with the pause enabled.
3. After creating an approved GitHub repository outside this task, set the remote with `git remote add origin <approved-url>`, then publish only the reviewed branch with `git push -u origin feature/routeiq-v2`. Review the remote diff and branch protection. Merge and tag only after the owner approves that separate release decision.


## Final pre-publication security review

### Python packaging tools

Updating just the two installer tools preserved Python 3.12 and the frozen ML dependency versions. pip 24.2 became 26.2 and setuptools 78.1.0 became 84.1.0. The nine historical advisories above were absent in the follow-up pip-audit scan of 90 entries, with one skipped CPU Torch build and zero findings among the other 89. Dependency consistency passed. The affected paths concern installation, archives, package retrieval or distribution building. The serving API does not install or build packages.

The pip fixes, in the order of the six linked advisories above, are 25.3, 26.0, 26.1, 26.1, 26.1.2 and 26.2. The setuptools fixes, in the order of the three linked advisories above, are 78.1.1, 83.0.0 and 84.1.0. These versions are the published first fixes referenced by the audit.

### PyTorch

The installed Windows x64 CPython 3.12 CPU build is 2.15.0+cpu, with embedded revision d0f2af8b66b20da4baa50644c0cd3f887a2eae2e and no CUDA build tag. The documented installation uses the official PyTorch CPU index, which lists the matching wheel. The local distribution lacks a direct URL record, so original download provenance and wheel identity were not independently authenticated. PyPI and OSV returned zero matches for the normalized upstream version 2.15.0. Those lookups do not cover every bundled component or verify the exact binary. [Official CPU index](https://download.pytorch.org/whl/cpu/torch/) | [PyPI release](https://pypi.org/project/torch/2.15.0/) | [OSV](https://osv.dev/)

PyTorch identifies 2.15.0 as the fix for the high-severity checkpoint file-read advisory. The older checkpoint and TensorPipe advisories list fixes at 2.10.0, 2.6.0 and 2.9.0. The repository loads pinned local MiniLM safetensors on CPU with remote code disabled. It does not expose checkpoint uploads or directly call torch.load. Joblib still requires a trusted bundle, including the checksum metadata. Torch and the frozen artifacts were retained. [Checkpoint file read](https://github.com/pytorch/pytorch/security/advisories/GHSA-v32g-mr63-3j83) | [Checkpoint memory corruption](https://github.com/pytorch/pytorch/security/advisories/GHSA-63cw-57p8-fm3p) | [Older checkpoint advisory](https://github.com/pytorch/pytorch/security/advisories/GHSA-53q9-r3pm-6pq6) | [TensorPipe advisory](https://github.com/pytorch/pytorch/security/advisories/GHSA-2rj9-7h5r-q4h8)

### Docker runtime

The Alpine 3.24.4 / Nginx 1.30.8 v2 runtime image was checked using its installed APK inventory, Alpine 3.24 main and community security feeds, and Alpine's native version comparator. There were 71 installed packages and 460 comparisons before and after. Four below-fix entries covering 16 identifiers fell to zero with the targeted upgrades. The v2 Compose build selects the hardened stage. The separate stable image was left in place.

- libexpat 2.10.0-r0 to 2.11.0-r0. CVE-2026-124317 and CVE-2026-128241 are medium. CVE-2026-134703 has low and medium scores in different published assessments.
- libxml2 2.13.9-r3 to 2.13.9-r5. The r4 fix group includes low CVE-2026-0992, -86137 and -86141, medium CVE-2026-0990, -86138, -86139, -86142 and -86143, and high CVE-2026-86140. The r5 fix group includes low CVE-2026-0989 and -11979 and medium CVE-2026-1757.
- zlib 1.3.2-r1 to 1.4-r0. Alpine associates the fix with CVE-2026-4738, whose CVE record carries a critical score. This is a distribution package-level match. The CVE record discusses a GDAL-bundled zlib path, and reachability through RouteIQ was not established.

The affected libraries are installed runtime components. RouteIQ serves a static frontend and proxies API traffic. Package matches alone do not establish reachability through that configuration. The Alpine comparison covers known fixed-version records from those feeds. Coverage excludes unfixed advisories without usable version boundaries, vendored libraries, build-stage packages, the host and the preserved v1 image. [Alpine main security feed](https://secdb.alpinelinux.org/v3.24/main.json) | [Alpine community security feed](https://secdb.alpinelinux.org/v3.24/community.json) | [CVE records](https://www.cve.org/)

### Repository, licensing and verdict

The follow-up token and private-key signature scan found zero hits across 220 reachable local blobs, 96 tracked files, nine local production assets and two downloaded Arena exports. The prior assignment review identified placeholders and test fixtures. Screenshots were reviewed visually. These checks do not prove absence of credentials outside their patterns or in unscanned copies. The export checks covered one saved draft in two formats.

Apache 2.0 is recommended for RouteIQ source because it includes an explicit patent grant and clearly defines redistribution obligations. MIT is shorter and primarily requires retaining its copyright and permission notice. Retain applicable dependency license and attribution notices in distributed bundles, including Inter's OFL notice, and apply the original terms of the model and dataset to any redistribution. The Qwen 3B Research terms need separate review. The owner subsequently approved Apache 2.0 for the original project code. [Apache 2.0 terms](https://www.apache.org/licenses/LICENSE-2.0)

The candidate is suitable for owner review. The owner subsequently accepted the documented coverage limits for this source release. Preserve the stable checkpoint, thermal pause and measured evidence. Successful live content streaming and live Arena execution remain unverified.
