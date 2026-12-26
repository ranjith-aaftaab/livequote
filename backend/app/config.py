"""Typed runtime settings (v3, section 3.5). One place reads the environment; startup validates it.

Names only are documented in .env.example. Values never appear in logs or docs.
"""

import os
import secrets
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

AppEnv = Literal["demo", "development", "production"]


class ConfigError(RuntimeError):
    """Raised at startup with every configuration problem listed in plain language."""


class Settings(BaseModel):
    app_env: AppEnv = "development"
    database_url: str = ""
    cors_origins: list[str] = Field(default_factory=list)
    secret_key: str = ""
    session_ttl_hours: int = 12
    cookie_secure: bool = True
    max_json_bytes: int = 2_000_000
    max_upload_bytes: int = 25_000_000
    demo_password: str = ""
    log_level: str = "INFO"
    sentry_dsn: str = ""
    upload_dir: str = ""
    backup_dir: str = ""
    backup_retention_days: int = 14
    # AI layer (used from milestone U2 on; names listed now so .env.example is complete)
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_model_reasoning: str = ""
    anthropic_api_key: str = ""
    stt_provider: str = ""
    ai_send_customer_data: bool = False

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_demo(self) -> bool:
        return self.app_env == "demo"


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    return default if raw is None or raw == "" else raw.strip().lower() in ("1", "true", "yes")


def _int(name: str, default: int, problems: list[str]) -> int:
    raw = os.environ.get(name, "")
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        problems.append(f"{name} must be a whole number")
        return default


def load_settings() -> Settings:
    problems: list[str] = []
    env_raw = os.environ.get("APP_ENV", "").strip().lower()
    if not env_raw:
        # Backwards compatible: v2 deployments only set DEMO_MODE.
        env_raw = "demo" if os.environ.get("DEMO_MODE", "true").lower() == "true" else "development"
    if env_raw not in ("demo", "development", "production"):
        problems.append("APP_ENV must be one of demo, development, production")
        env_raw = "production"  # fail closed
    app_env: AppEnv = env_raw  # type: ignore[assignment]
    origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
    if not origins and app_env != "production":
        origins = ["http://localhost:3000"]
    secret = os.environ.get("SECRET_KEY", "")
    if app_env == "production":
        if len(secret) < 32:
            problems.append("SECRET_KEY must be set to at least 32 random characters in production")
        if "*" in origins:
            problems.append("CORS_ORIGINS may not contain * in production")
        if not os.environ.get("DATABASE_URL"):
            problems.append("DATABASE_URL must be set explicitly in production")
        if os.environ.get("DEMO_PASSWORD"):
            problems.append("DEMO_PASSWORD is only allowed when APP_ENV=demo")
    if not secret:
        secret = secrets.token_urlsafe(48)  # per-process; fine outside production
    s = Settings(
        app_env=app_env,
        database_url=os.environ.get("DATABASE_URL", ""),
        cors_origins=origins,
        secret_key=secret,
        session_ttl_hours=_int("SESSION_TTL_HOURS", 12, problems),
        cookie_secure=_bool("COOKIE_SECURE", app_env != "development"),
        max_json_bytes=_int("MAX_JSON_BYTES", 2_000_000, problems),
        max_upload_bytes=_int("MAX_UPLOAD_BYTES", 25_000_000, problems),
        demo_password=os.environ.get("DEMO_PASSWORD", ""),
        log_level=os.environ.get("LOG_LEVEL", "INFO"),
        sentry_dsn=os.environ.get("SENTRY_DSN", ""),
        upload_dir=os.environ.get("UPLOAD_DIR", ""),
        backup_dir=os.environ.get("BACKUP_DIR", ""),
        backup_retention_days=_int("BACKUP_RETENTION_DAYS", 14, problems),
        gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
        gemini_model=os.environ.get("GEMINI_MODEL", ""),
        gemini_model_reasoning=os.environ.get("GEMINI_MODEL_REASONING", ""),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        stt_provider=os.environ.get("STT_PROVIDER", ""),
        ai_send_customer_data=_bool("AI_SEND_CUSTOMER_DATA", app_env != "production"),
    )
    if s.demo_password and len(s.demo_password) < 12:
        problems.append("DEMO_PASSWORD must be at least 12 characters")
    if problems:
        raise ConfigError("Configuration problems:\n- " + "\n- ".join(problems))
    return s


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
