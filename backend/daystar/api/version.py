"""Version helpers for the API metadata."""

from __future__ import annotations

from functools import cache
from importlib.metadata import PackageNotFoundError, version


@cache
def app_version() -> str:
    """Return the installed daystar package version."""
    try:
        return version("daystar")
    except PackageNotFoundError:
        return "0.0.0"
