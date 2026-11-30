"""Runtime configuration. Everything is env-driven so providers/budgets change without code."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT.parent / ".env", ROOT / ".env"), extra="ignore", populate_by_name=True
    )

    # --- LLM (any OpenAI-compatible endpoint: Gemini, Groq, OpenRouter, vLLM, ...) ---
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_api_key: str = Field(default="", validation_alias=AliasChoices("LLM_API_KEY", "GEMINI_API_KEY"))
    llm_model: str = "gemini-3.5-flash-lite"
    llm_fast_model: str = ""  # optional cheaper model for extraction/verification; defaults to llm_model
    llm_fallback_base_url: str = ""  # defaults to llm_base_url
    llm_fallback_api_key: str = ""  # defaults to llm_api_key
    llm_fallback_model: str = "gemini-3.1-flash-lite"  # used on 429/5xx from the primary
    # USD per 1M tokens for per-run cost tracking. Default = Gemini 3.5 Flash-Lite list price
    # (ai.google.dev/gemini-api/docs/pricing, checked 2026-11-30). Free-tier usage is billed $0.
    llm_price_in: float = 0.30
    llm_price_out: float = 2.50
    llm_timeout_s: float = 90.0

    # --- Search ---
    tavily_api_key: str = ""  # if set, Tavily is used; otherwise DuckDuckGo (no key)
    search_results_per_query: int = 6
    pages_per_subquestion: int = 3
    page_chars: int = 6000

    # --- Agent budgets (hard caps) ---
    max_subquestions: int = 6
    max_tool_calls: int = 30
    max_tokens_per_run: int = 120_000
    max_verify_loops: int = 2
    max_question_chars: int = 500

    # --- Abuse / cost protection ---
    runs_per_ip_per_hour: int = 5
    runs_per_day_global: int = 60

    # --- State ---
    data_dir: Path = ROOT / "data"
    database_url: str = ""  # optional Postgres for checkpoints (else SQLite)
    redis_url: str = ""  # optional Redis cache (else in-process TTL cache)

    cors_origins: str = "*"
    log_level: str = "INFO"

    @property
    def fast_model(self) -> str:
        return self.llm_fast_model or self.llm_model


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
