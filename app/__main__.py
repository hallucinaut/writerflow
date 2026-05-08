"""FastAPI application factory with security middleware and initialization."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import AppSettings
from app.routes.admin_routes import router as admin_router
from app.routes.api_routes import router as api_router
from app.routes.public_routes import router as public_router
from app.services.base import DatabaseManager


# ────────────────────────────────────────────────────────────────────
# Security helpers
# ────────────────────────────────────────────────────────────────────

def _apply_security_headers(response: JSONResponse) -> None:
    """Apply hardening headers to every response."""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self'"
    )


def _security_middleware(app: FastAPI) -> None:
    """Attach middleware that enforces security headers on all responses."""

    @app.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        if hasattr(response, "headers"):
            _apply_security_headers(response)
        return response


# ────────────────────────────────────────────────────────────────────
# Lifespan: init DB + seed defaults
# ────────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    """Startup: create DB, initialize routes. Shutdown: cleanup."""
    db_path = AppSettings.DATABASE_URL or "writerflow.db"
    app_instance.state.db = DatabaseManager(db_path)

    # Seed default author if none exist
    authors = app_instance.state.db.get_all_authors()
    if not authors:
        from app.models.entities import Author
        default_author = Author.create(
            name="Admin User",
            bio="WriterFlow platform administrator",
        )
        app_instance.state.db.save_author(default_author)

    yield

    # Cleanup handled by GC; SQLite auto-close on disconnect


# ────────────────────────────────────────────────────────────────────
# App factory
# ────────────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    """Create and configure the WriterFlow FastAPI application."""

    app = FastAPI(
        title="WriterFlow",
        description="Clean article reader & blog platform",
        version="2.0.0",
        docs_url="/docs" if os.environ.get("DEBUG") else None,
        redoc_url="/redoc" if os.environ.get("DEBUG") else None,
        lifespan=lifespan,
    )

    # CORS: lock down to known origins only (never "*")
    allowed_origins = [
        o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()
    ] or ["http://localhost:8000"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "X-Admin-Token", "X-Forwarded-For", "X-Real-Ip"],
    )

    # Security headers middleware
    _security_middleware(app)

    # Register routes – each router is independent and namespaced
    app.include_router(public_router, prefix="", tags=["public"])
    app.include_router(admin_router, prefix="/admin", tags=["admin"])
    app.include_router(api_router, prefix="/api", tags=["api"])

    return app


app = create_app()


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(app, host=host, port=port)
