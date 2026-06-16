"""Shared FastAPI exception handlers for the API layer."""

from __future__ import annotations

import logging

import mariadb
from fastapi import Request
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


async def mariadb_connection_error_handler(
    request: Request, exc: mariadb.OperationalError | mariadb.InterfaceError
) -> JSONResponse:
    """Convert MariaDB connection errors into a readiness-style 503 response."""
    logger.error("database error on %s: %s", request.url.path, exc)
    return JSONResponse(
        status_code=503,
        content={
            "status": "error",
            "database": "down",
            "detail": "database unavailable",
        },
    )
