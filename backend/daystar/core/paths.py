"""Filesystem paths shared across the pipeline."""

import os

# backend/ directory — two levels up from backend/daystar/core/.
_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Root for assembled per-day JSON; each source writes to its own subdirectory.
ASSEMBLIES_ROOT = os.path.join(_BACKEND_DIR, "assemblies")

# Root for bundled per-day JSON built from the imported DB state.
BUNDLES_ROOT = os.path.join(_BACKEND_DIR, "bundles")


def assemblies_dir(source: str) -> str:
    """Absolute path to the assembly dir for a source, e.g. backend/assemblies/oura."""
    return os.path.join(ASSEMBLIES_ROOT, source)


def bundles_dir() -> str:
    """Absolute path to backend/bundles/."""
    return BUNDLES_ROOT
