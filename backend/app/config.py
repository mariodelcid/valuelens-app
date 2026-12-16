"""Runtime configuration.

Environment variables are read once. Tests set them before importing the app.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default).strip().lower() in {"1", "true", "yes", "on"}


def normalize_database_url(url: str) -> str:
    """Accept Railway's postgres:// URLs and plain postgresql:// URLs."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    jwt_days: int
    frontend_origins: tuple[str, ...]
    refresh_on_startup: bool
    on_demand: bool
    use_edgar: bool
    edgar_user_agent: str
    demo_email: str
    demo_password: str


def get_settings() -> Settings:
    origins = os.environ.get(
        "FRONTEND_ORIGIN",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    return Settings(
        database_url=normalize_database_url(
            os.environ.get("DATABASE_URL", "sqlite:///./valuelens.db")
        ),
        jwt_secret=os.environ.get("JWT_SECRET", "dev-only-change-me"),
        jwt_days=int(os.environ.get("JWT_DAYS", "14")),
        frontend_origins=tuple(part.strip() for part in origins.split(",") if part.strip()),
        refresh_on_startup=_flag("REFRESH_ON_STARTUP", "1"),
        on_demand=_flag("ON_DEMAND_FETCH", "1"),
        use_edgar=_flag("USE_EDGAR", "0"),
        edgar_user_agent=os.environ.get(
            "EDGAR_USER_AGENT",
            "ValueLens research prototype contact@example.com",
        ),
        demo_email=os.environ.get("DEMO_EMAIL", "demo@valuelens.app"),
        demo_password=os.environ.get("DEMO_PASSWORD", "demo1234"),
    )


settings = get_settings()
