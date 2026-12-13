"""Settings loaded from environment variables (and a local, git-ignored `.env` file).

A plain frozen dataclass is enough here: there are only a handful of settings and we
want every one of them to be visible in a single place.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_enabled: bool
    llm_json_mode: str  # "json_object" (most servers) or "json_schema" (llama.cpp grammar)
    llm_max_tokens: int
    llm_batch_size: int
    llm_timeout: float  # seconds to wait for one answer
    blocklist_mode: str  # "hint" (LLM sees the list as a clue) or "shortcut" (fewer LLM calls)
    hmac_key: str
    retention_days: int
    upstream_dns: str
    data_dir: Path


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_settings(env_file: str | Path | None = ".env") -> Settings:
    """Build Settings from the environment.

    Values already present in the process environment win over the `.env` file,
    so tests and CI can override anything without touching files.
    """
    if env_file is not None:
        load_dotenv(env_file, override=False)

    env = os.environ
    return Settings(
        llm_base_url=env.get("LLM_BASE_URL", "http://localhost:11434/v1"),
        llm_api_key=env.get("LLM_API_KEY", ""),
        llm_model=env.get("LLM_MODEL", "qwen2.5:7b"),
        llm_enabled=_parse_bool(env.get("LLM_ENABLED", "true")),
        llm_json_mode=env.get("LLM_JSON_MODE", "json_object"),
        llm_max_tokens=int(env.get("LLM_MAX_TOKENS", "4096")),
        llm_batch_size=int(env.get("LLM_BATCH_SIZE", "50")),
        llm_timeout=float(env.get("LLM_TIMEOUT", "120")),
        blocklist_mode=env.get("KASTELL_BLOCKLIST_MODE", "hint"),
        hmac_key=env.get("KASTELL_HMAC_KEY", ""),
        retention_days=int(env.get("KASTELL_RETENTION_DAYS", "7")),
        upstream_dns=env.get("KASTELL_UPSTREAM_DNS", "1.1.1.1"),
        data_dir=Path(env.get("KASTELL_DATA_DIR", "data")),
    )


def mask_secret(value: str) -> str:
    """Hide a secret so it can be printed safely, e.g. "sk-abcdef123456" -> "sk-a…3456".

    Rules:
      * empty string            -> "(not set)"
      * 8 characters or fewer   -> "****" (too short to reveal any part of it)
      * otherwise               -> first 4 chars + "…" + last 4 chars
    """
    if not value:
        return "(not set)"
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}…{value[-4:]}"
