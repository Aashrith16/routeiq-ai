import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[2]
MODELS = ("qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:7b")


class Settings(BaseModel):
    ollama_url: str = "http://127.0.0.1:11434"
    context_size: int = Field(default=2048, ge=512, le=4096)
    max_tokens: int = Field(default=256, ge=1, le=1024)
    temperature: float = Field(default=0.2, ge=0, le=2)
    timeout: float = Field(default=120, gt=0, le=600)
    database: Path = ROOT / "data" / "routeiq.sqlite3"
    router_artifacts: Path = ROOT / "data" / "day2" / "artifacts"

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
