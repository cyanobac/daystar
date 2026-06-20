"""Filesystem paths shared across the pipeline."""

import os

# backend/ directory — two levels up from backend/daystar/core/.
_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# Root for assembled per-day JSON; each source writes to its own subdirectory.
ASSEMBLIES_ROOT = os.path.join(_BACKEND_DIR, "assemblies")

# Root for bundled per-day JSON built from the imported DB state.
BUNDLES_ROOT = os.path.join(_BACKEND_DIR, "bundles")

# OCR'd Oura "Daytime Stress" screenshot CSVs (3rd, ad-hoc data source).
STRESSCHARTS_ROOT = os.path.join(_BACKEND_DIR, "stresscharts")

# Locally exported Apple Health JSON (workouts + daily HR); gitignored.
WORKOUTS_ROOT = os.path.join(_BACKEND_DIR, "workouts")

# JSON backups of the user-entered custom tables (food/work/notes).
BACKUPS_ROOT = os.path.join(_BACKEND_DIR, "backups")


def assemblies_dir(source: str) -> str:
    """Absolute path to the assembly dir for a source, e.g. backend/assemblies/oura."""
    return os.path.join(ASSEMBLIES_ROOT, source)


def bundles_dir() -> str:
    """Absolute path to backend/bundles/."""
    return BUNDLES_ROOT


def stresscharts_dir() -> str:
    """Absolute path to backend/stresscharts/ (OCR'd stress CSVs)."""
    return STRESSCHARTS_ROOT


def workouts_dir() -> str:
    """Absolute path to backend/workouts/ (local Apple Health export JSON)."""
    return WORKOUTS_ROOT


def backups_dir() -> str:
    """Absolute path to backend/backups/ (custom-table JSON backups)."""
    return BACKUPS_ROOT
