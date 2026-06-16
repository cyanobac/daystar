"""FastAPI application package for the Daystar API."""

from __future__ import annotations

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Lazily import and build the FastAPI application."""
    from daystar.api.main import create_app as _create_app

    return _create_app()


__all__ = ["create_app"]
