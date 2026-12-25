from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ORACLE_", env_file=ROOT / ".env", extra="ignore")

    database_url: str = f"sqlite+aiosqlite:///{(ROOT / 'data' / 'oracle.db').as_posix()}"
    allowed_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    allowed_hosts: list[str] = ["127.0.0.1", "localhost"]
    ai_provider: str = "ollama"
    ai_base_url: str = "http://127.0.0.1:11434"
    ai_model: str = ""
    ai_api_key: str = ""

    @field_validator("database_url")
    @classmethod
    def require_async_database(cls, value: str) -> str:
        if not value.startswith(("sqlite+aiosqlite:///", "postgresql+asyncpg://")):
            raise ValueError("Ожидается URL асинхронного драйвера базы данных")
        return value
