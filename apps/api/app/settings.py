from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


API_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(API_ROOT / ".env")


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    storage_backend: str = os.getenv("STORAGE_BACKEND", "postgres")
    storage_fallback_to_memory: bool = _env_flag("STORAGE_FALLBACK_TO_MEMORY", True)
    postgres_url: str = os.getenv(
        "POSTGRES_URL",
        "postgresql://cslearning:cslearning@localhost:5432/cslearning",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    cache_enabled: bool = _env_flag("CACHE_ENABLED", True)
    redis_cache_ttl_seconds: int = int(os.getenv("REDIS_CACHE_TTL_SECONDS", "300"))
    langsmith_tracing: bool = _env_flag("LANGSMITH_TRACING", False)
    openai_api_key: str | None = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-5-mini")
    openai_base_url: str | None = os.getenv("OPENAI_BASE_URL") or None
    openai_embedding_api_key: str | None = os.getenv("OPENAI_EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
    openai_embedding_model: str | None = os.getenv("OPENAI_EMBEDDING_MODEL") or None
    openai_embedding_base_url: str | None = (
        os.getenv("OPENAI_EMBEDDING_BASE_URL") or os.getenv("OPENAI_BASE_URL") or None
    )
    openai_timeout_seconds: float = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "60"))
    openai_max_output_tokens: int = int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS", "1600"))
    ingest_fetch_timeout_seconds: float = float(os.getenv("INGEST_FETCH_TIMEOUT_SECONDS", "15"))
    ingest_max_content_chars: int = int(os.getenv("INGEST_MAX_CONTENT_CHARS", "12000"))
    ingest_user_agent: str = os.getenv("INGEST_USER_AGENT", "CSLearningBot/0.1 (+https://localhost)")
    serpapi_api_key: str | None = os.getenv("SERPAPI_API_KEY") or None
    serpapi_mcp_url: str | None = os.getenv("SERPAPI_MCP_URL") or None
    serpapi_engine: str = os.getenv("SERPAPI_ENGINE", "google")
    serpapi_hl: str | None = os.getenv("SERPAPI_HL") or None
    serpapi_gl: str | None = os.getenv("SERPAPI_GL") or None
    web_search_enabled: bool = _env_flag("WEB_SEARCH_ENABLED", True)
    web_search_timeout_seconds: float = float(os.getenv("WEB_SEARCH_TIMEOUT_SECONDS", "10"))
    web_search_max_results_per_node: int = int(os.getenv("WEB_SEARCH_MAX_RESULTS_PER_NODE", "3"))
    web_search_engine_url: str = os.getenv("WEB_SEARCH_ENGINE_URL", "https://html.duckduckgo.com/html/")
    web_search_lite_engine_url: str = os.getenv("WEB_SEARCH_LITE_ENGINE_URL", "https://lite.duckduckgo.com/lite/")
    rag_recommendation_top_k: int = int(os.getenv("RAG_RECOMMENDATION_TOP_K", "3"))
    rag_tutor_top_k: int = int(os.getenv("RAG_TUTOR_TOP_K", "4"))
    rag_min_similarity: float = float(os.getenv("RAG_MIN_SIMILARITY", "0.1"))
    web_search_user_agent: str = os.getenv(
        "WEB_SEARCH_USER_AGENT",
        (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        ),
    )


def get_settings() -> Settings:
    return Settings()
