"""Application settings — Vault path, LLM, server port, etc."""

import os
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Monorepo root (OpenTrace/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

VAULT_SUBDIRS = (
    "00_Inbox/WebClips",
    "10_ResearchSessions",
    "20_KnowledgeCards",
    "30_TraceGraphs",
)


def _default_vault_path() -> Path:
    env_val = os.getenv("OPENTRACE_VAULT_PATH")
    if env_val:
        return Path(env_val).expanduser().resolve()
    return (PROJECT_ROOT / "vault-template").resolve()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OPENTRACE_",
        populate_by_name=True,
        extra="ignore",
    )

    # SQLite database path
    database_url: str = f"sqlite:///{PROJECT_ROOT / 'opentrace-server' / 'data' / 'opentrace.db'}"

    # Obsidian Vault root (OPENTRACE_VAULT_PATH env var takes priority)
    vault_path: Path = Field(default_factory=_default_vault_path)

    # Max raw text length (chunk upload reference limit)
    max_raw_text_length: int = 30000

    # Excerpt length for single-page Markdown output
    page_excerpt_length: int = 10000

    # Server bind address (used in docs / health hint)
    host: str = "127.0.0.1"
    port: int = 9876

    # LLM settings (env vars without OPENTRACE_ prefix)
    llm_provider: Literal["none", "ollama", "openai-compatible"] = Field(
        default="none", validation_alias="LLM_PROVIDER"
    )
    llm_base_url: str = Field(default="", validation_alias="LLM_BASE_URL")
    llm_model: str = Field(default="", validation_alias="LLM_MODEL")
    llm_api_key: str = Field(default="", validation_alias="LLM_API_KEY")
    llm_timeout: int = Field(default=90, validation_alias="LLM_TIMEOUT")

    @field_validator("vault_path", mode="before")
    @classmethod
    def resolve_vault_path(cls, v: object) -> Path:
        if v is None or (isinstance(v, str) and not v.strip()):
            return _default_vault_path()
        return Path(str(v)).expanduser().resolve()

    @field_validator("llm_provider", mode="before")
    @classmethod
    def normalize_llm_provider(cls, v: object) -> str:
        if v is None:
            return "none"
        return str(v).strip().lower() or "none"


settings = Settings()


def ensure_vault_dirs() -> None:
    """Create required Obsidian Vault subdirectories if missing."""
    settings.vault_path.mkdir(parents=True, exist_ok=True)
    for sub in VAULT_SUBDIRS:
        (settings.vault_path / sub).mkdir(parents=True, exist_ok=True)
