import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr, field_validator

ROOT = Path(__file__).resolve().parents[2]
MODELS = ("qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:7b")
DAY2_ARTIFACTS = ROOT / "data" / "day2" / "artifacts"
DAY3_ARTIFACTS = ROOT / "data" / "day3" / "artifacts"


class Settings(BaseModel):
    ollama_url: str = "http://127.0.0.1:11434"
    context_size: int = Field(default=2048, ge=512, le=4096)
    max_tokens: int = Field(default=256, ge=1, le=1024)
    temperature: float = Field(default=0.2, ge=0, le=2)
    timeout: float = Field(default=120, gt=0, le=600)
    database: Path = ROOT / "data" / "routeiq.sqlite3"
    router_artifacts: Path = DAY3_ARTIFACTS
    cache_similarity: float = Field(default=.89, ge=.5, le=1)
    cache_ttl: int = Field(default=3600, ge=1, le=86400)
    cache_max_entries: int = Field(default=256, ge=1, le=2048)
    cache_max_response_bytes: int = Field(default=16384, ge=256, le=65536)
    cache_admin_token: SecretStr | None = None
    gpu_guard: bool = False
    inference_paused: bool = False
    api_key: SecretStr | None = None
    request_max_bytes: int = Field(default=32768, ge=1024, le=262144)

    @field_validator("ollama_url")
    @classmethod
    def local_ollama(cls, value: str) -> str:
        url = urlsplit(value)
        if (
            url.scheme != "http"
            or url.hostname not in {"127.0.0.1", "localhost", "::1"}
            or url.username is not None
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
            or url.port is None
        ):
            raise ValueError("Use an explicit loopback Ollama URL and port")
        return value.rstrip("/")

    @field_validator("database", "router_artifacts")
    @classmethod
    def resolve_database(cls, value: Path) -> Path:
        return ROOT / value

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        values = {}
        for name in cls.model_fields:
            key = f"ROUTEIQ_{name.upper()}"
            if key in os.environ:
                values[name] = os.environ[key]
        return cls.model_validate(values)
