"""Development server entry point for the Daystar API."""

from __future__ import annotations

import uvicorn

from daystar.config import settings


def main() -> None:
    """Run the FastAPI development server."""
    uvicorn.run(
        "daystar.api.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
    )


if __name__ == "__main__":
    main()
