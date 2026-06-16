"""Pydantic response schemas for the API layer."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response contract for the readiness endpoint."""

    status: Literal["ok"]
    database: Literal["up"]
    version: str
