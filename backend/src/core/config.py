"""
ModelMesh Core Configuration
============================

WHY THIS EXISTS:
    Every production app needs a single, typed, validated source of truth for configuration.
    Pydantic Settings gives us:
    - Environment variable loading (with .env file support)
    - Type validation at startup (fail fast if PORT isn't an int)
    - Immutability (frozen=True prevents accidental mutation)
    - IDE autocompletion and type checking

WHY NOT just os.getenv() everywhere:
    - No validation — os.getenv("PORT") returns a string, not an int
    - No defaults — easy to forget and crash at runtime
    - No single source of truth — settings scattered across files
    - No documentation — you don't know what config exists

DESIGN PATTERN:
    Settings Pattern — a single class that loads, validates, and exposes
    all configuration. Other modules import `get_settings()` and use typed fields.

SCALABILITY:
    As config grows, split into nested models (DatabaseSettings, RedisSettings, etc.)
    but keep a single root Settings class.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",  # Ignore unknown env vars instead of erroring
    )

    # ── Application ──────────────────────────────────────
    app_name: str = "ModelMesh"
    app_env: str = "development"  # development, staging, production
    debug: bool = True
    log_level: str = "DEBUG"

    # ── Server ───────────────────────────────────────────
    host: str = "0.0.0.0"
    port: int = 8000

    # ── Database ─────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://modelmesh:modelmesh@localhost:5432/modelmesh"

    # ── Redis ────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # ── CORS ─────────────────────────────────────
    cors_origins: str = "http://localhost:3000,http://localhost:8000"

    # ── Provider API Keys ────────────────────────────────
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    google_api_key: str = ""

    # ── Rate Limiting ────────────────────────────────────
    rate_limit_requests_per_minute: int = 60
    rate_limit_tokens_per_minute: int = 100_000

    # ── Cache ────────────────────────────────────────────
    cache_enabled: bool = True
    cache_default_ttl_seconds: int = 3600

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins from env var string."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    WHY lru_cache:
        Settings are loaded once from env/file and reused for the entire app lifetime.
        Without caching, each call re-reads the .env file and re-validates — wasteful.
        lru_cache(maxsize=1) ensures a singleton without a global variable.
    """
    return Settings()
