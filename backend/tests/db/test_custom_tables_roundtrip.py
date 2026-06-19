"""DB round-trip test for the custom-table backup/restore tools.

Exercises restore -> backup -> restore against the real test schema: foreign-key
insert ordering, the --clear path, datetime coercion, and that a backup of a
restored dataset reproduces it. Cleans up the custom tables afterwards so it
leaves daystar_test as it found it.
"""

import json

import pytest

from daystar.core.database import transaction
from daystar.tools._custom_tables import TABLES
from daystar.tools.backup_custom_tables import backup
from daystar.tools.restore_custom_tables import restore

pytestmark = pytest.mark.db


SEED = {
    "tables": {
        "food_types": [
            {
                "id": 1,
                "food_name": "Coffee",
                "food_type": "breakfast",
                "qualifiers": "black",
                "score": 1,
                "created_at": "2026-02-04T03:37:31",
                "updated_at": "2026-02-04T03:37:31",
            },
            {
                "id": 2,
                "food_name": "Egg",
                "food_type": "breakfast",
                "qualifiers": None,
                "score": 2,
                "created_at": "2026-02-04T03:37:31",
                "updated_at": "2026-02-04T03:37:31",
            },
        ],
        "work_types": [
            {
                "id": 1,
                "item": "daystar",
                "details": "health tracker",
                "created_at": "2026-02-04T21:28:51",
                "updated_at": "2026-02-04T21:28:51",
            },
        ],
        "note_content": [],
        "foods": [
            {
                "id": 1,
                "start_ts": "2026-01-16T09:15:00",
                "end_ts": None,
                "food_id": 1,
                "qty": 2,
                "details": None,
                "created_at": "2026-02-04T03:37:31",
                "updated_at": "2026-02-04T03:37:31",
            },
            {
                "id": 2,
                "start_ts": "2026-01-16T09:15:00",
                "end_ts": None,
                "food_id": 2,
                "qty": 3,
                "details": "scrambled",
                "created_at": "2026-02-04T03:37:31",
                "updated_at": "2026-02-04T03:37:31",
            },
        ],
        "work_sessions": [
            {
                "id": 1,
                "start_ts": "2026-01-20T05:45:00",
                "end_ts": "2026-01-20T08:45:00",
                "type_id": 1,
                "details": "coding",
                "created_at": "2026-02-04T21:28:51",
                "updated_at": "2026-02-04T21:28:51",
            },
        ],
        "notes": [],
    }
}


def _clear():
    with transaction() as session:
        for table in reversed(list(TABLES)):
            session.execute(f"DELETE FROM {table}")


def test_restore_backup_roundtrip(_db_ready, tmp_path):
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(json.dumps(SEED))
    out_path = tmp_path / "out.json"

    try:
        restore(str(seed_path), clear=True)
        backup(str(out_path))

        produced = json.loads(out_path.read_text())["tables"]
        assert len(produced["food_types"]) == 2
        assert len(produced["foods"]) == 2
        assert len(produced["work_sessions"]) == 1
        assert len(produced["notes"]) == 0

        coffee = next(r for r in produced["food_types"] if r["id"] == 1)
        assert coffee["food_name"] == "Coffee"

        # end_ts on a point event round-trips as null; a work session keeps its end.
        assert produced["foods"][0]["end_ts"] is None
        assert produced["work_sessions"][0]["end_ts"] == "2026-01-20T08:45:00"

        # --clear + re-restore is idempotent (no FK or duplicate-key errors).
        restore(str(seed_path), clear=True)
        backup(str(out_path))
        assert len(json.loads(out_path.read_text())["tables"]["foods"]) == 2
    finally:
        _clear()
