"""FastAPI app factory and module-level app instance."""

from __future__ import annotations

import mariadb
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from daystar.api.errors import mariadb_connection_error_handler
from daystar.api.routers import days, foods, health, notes, work
from daystar.api.version import app_version
from daystar.config import settings
from daystar.core.logging_setup import configure_logging


def _cors_origins() -> list[str]:
    return [origin.strip() for origin in settings.API_CORS_ORIGINS.split(",") if origin.strip()]


def _configure_cors(app: FastAPI) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins(),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def create_app() -> FastAPI:
    """Build the Daystar FastAPI application."""
    configure_logging()
    app = FastAPI(
        title="Daystar API",
        version=app_version(),
        summary="Per-circadian-day health/fitness bundles.",
    )
    app.add_exception_handler(mariadb.InterfaceError, mariadb_connection_error_handler)
    app.add_exception_handler(mariadb.OperationalError, mariadb_connection_error_handler)
    _configure_cors(app)
    app.include_router(health.router)
    app.include_router(days.router)
    app.include_router(foods.router)
    app.include_router(work.router)
    app.include_router(notes.router)
    return app


app = create_app()
