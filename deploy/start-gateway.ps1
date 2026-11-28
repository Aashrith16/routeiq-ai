$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $env:ROUTEIQ_GPU_GUARD = 'true'
    $env:ROUTEIQ_OLLAMA_URL = 'http://127.0.0.1:11434'
    if (-not $env:ROUTEIQ_DATABASE) { $env:ROUTEIQ_DATABASE = 'data/day6/gateway.sqlite3' }
    if (-not $env:HF_HOME) { $env:HF_HOME = 'D:\AI-Cache\huggingface' }
    $env:HF_HUB_OFFLINE = '1'
    if (-not $env:CUSTOM_TIKTOKEN_CACHE_DIR) { $env:CUSTOM_TIKTOKEN_CACHE_DIR = 'D:\AI-Cache\temp\tiktoken' }
    $env:TIKTOKEN_CACHE_DIR = $env:CUSTOM_TIKTOKEN_CACHE_DIR
    $env:LITELLM_LOCAL_MODEL_COST_MAP = 'True'
    & .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8767 --workers 1 --no-proxy-headers
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
