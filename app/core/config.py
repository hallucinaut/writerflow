"""Application configuration with secure defaults."""

from __future__ import annotations

import os
from pathlib import Path


def _require_env(key: str) -> str:
    """Require an environment variable at startup."""
    value = os.environ.get(key)
    if not value:
        msg = f"Environment variable '{key}' must be set"
        raise RuntimeError(msg)
    return value


class AppSettings:
    """Immutable application settings loaded from environment variables."""

    SECRET_KEY: str = _require_env("SECRET_KEY")
    BASE_URL: str = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
    DATABASE_URL: str = os.environ.get(
        "DATABASE_URL", "sqlite:///./writerflow.db"
    ).replace("sqlite:///", "")
    MEDIA_DIR: Path = Path(os.environ.get("MEDIA_DIR", "media"))
    STATIC_DIR: Path = Path(os.environ.get("STATIC_DIR", "static"))
