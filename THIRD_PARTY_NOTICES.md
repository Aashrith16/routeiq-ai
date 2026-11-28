# Third-party notices

The root Apache 2.0 license applies to original RouteIQ code. Third-party software, model weights, datasets, and fonts retain their own terms.

## Included materials

Inter is copyright the Inter Project Authors and is distributed under the SIL Open Font License 1.1. The frontend bundles the font from Fontsource and includes the [Inter license and copyright notice](frontend/public/third-party/inter-license.txt). The project includes UI screenshots and aggregate evaluation summaries. Raw benchmark data, weights, derived Joblib router bundles, and runtime databases remain local. Screenshots of recorded results and the summaries retain their original experiment context.

## Separately acquired models and datasets

- Qwen2.5 Instruct has variant-specific terms. The 1.5B and 7B upstream cards list Apache 2.0. The 3B card lists Qwen Research terms. Check the precise Ollama model distribution before redistribution. [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) | [3B](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct) | [7B](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct)
- all-MiniLM-L6-v2 and Sentence Transformers list Apache 2.0. Obtain weights and tokenizer files from the pinned upstream source. [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | [Sentence Transformers](https://github.com/UKPLab/sentence-transformers)
- The dataset cards list MIT for MMLU and GSM8K. Retain original notices and assess any underlying source obligations before redistributing raw questions. [MMLU](https://huggingface.co/datasets/cais/mmlu) | [GSM8K](https://huggingface.co/datasets/openai/gsm8k)

## Build and runtime dependencies

- Scikit-learn uses BSD-3-Clause. XGBoost uses Apache 2.0. FAISS uses MIT. The PyTorch wheel contains components with multiple terms. [Scikit-learn](https://github.com/scikit-learn/scikit-learn/blob/main/COPYING) | [XGBoost](https://github.com/dmlc/xgboost/blob/master/LICENSE) | [FAISS](https://github.com/facebookresearch/faiss/blob/main/LICENSE) | [PyTorch](https://github.com/pytorch/pytorch/blob/main/LICENSE)
- FastAPI, LiteLLM, Ollama and React use MIT for the local software used here. TypeScript uses Apache 2.0. Nginx uses BSD-2-Clause. [FastAPI](https://github.com/fastapi/fastapi/blob/master/LICENSE) | [LiteLLM](https://github.com/BerriAI/litellm/blob/main/LICENSE) | [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE) | [React](https://github.com/facebook/react/blob/main/LICENSE) | [TypeScript](https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt) | [Nginx](https://nginx.org/LICENSE)
- The lockfile and requirements files identify dependency versions. When redistributing a built image or frontend, retain applicable dependency and base image notices and review the full distribution inventory. The GitHub release distributes source and documentation.
