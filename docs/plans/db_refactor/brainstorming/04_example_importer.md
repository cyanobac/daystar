# Proposed `import_sessions.py` (Repository‑based)

```python
#!/usr/bin/env python3
"""
importer/import_sessions.py
"""

import json
import logging
from datetime import date
from typing import Dict, Any, List, Tuple

from daystar.core.repositories import oura_repo

logger = logging.getLogger(__name__)


def import_sessions(day: date, payload: Dict[str, Any], do_delete: bool = False) -> int:
    """
    Import Oura sessions for a circadian day using the repository layer.
    """

    records = payload.get("sessions", [])
    if not records:
        logger.debug("no session records for %s", day)
        return 0

    # ------------------------------------------------------------
    # Optional destructive delete (rarely used)
    # ------------------------------------------------------------
    if do_delete:
        logger.debug("deleting existing session records for %s", day)
        oura_repo.delete_sessions_for_day(day)

    # ------------------------------------------------------------
    # Transform payload → DB rows
    # ------------------------------------------------------------
    rows: List[Tuple] = []

    for rec in records:
        rows.append(
            (
                rec["session_id"],     # id
                day,                   # day
                rec["start_ts"],       # start
                rec["end_ts"],         # end
                rec.get("session_type"),
                json.dumps(rec.get("payload") or {}),  # optional structured payload
                json.dumps(rec.get("hr")),
                json.dumps(rec.get("hrv")),
            )
        )

    # ------------------------------------------------------------
    # Bulk upsert
    # ------------------------------------------------------------
    count = oura_repo.upsert_sessions(rows)

    logger.info("imported %d session records for %s", count, day)
    return count
```

---

# And here is the matching repository function

_(this is the version you drop into `oura_repo.py`)_

```python
def delete_sessions_for_day(day: date) -> int:
    return db_execute(
        "DELETE FROM sessions WHERE day = ?",
        (day,),
    )


def upsert_sessions(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0

    return db_execute_many(
        """
        INSERT INTO sessions (
            id,
            day,
            start,
            end,
            type,
            payload_json,
            series_hr_json,
            series_hrv_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            start = VALUES(start),
            end = VALUES(end),
            type = VALUES(type),
            payload_json = VALUES(payload_json),
            series_hr_json = VALUES(series_hr_json),
            series_hrv_json = VALUES(series_hrv_json)
        """,
        list(rows),
    )
```

---

# Why this rewrite is a huge improvement

### The importer is now **pure logic**

No SQL.  
No cursor.  
No commit/rollback.  
No DB details.

Just:

- transform payload → rows
- call repository

### Bulk upsert = **fast**

One `executemany()` instead of 500–2000 individual inserts.

### Repository isolates SQL

If you ever change:

- table names
- column names
- JSON structure
- DB engine

…you only update the repository, not the importer.

### Perfect fit for FastAPI

The importer is now safe to call from:

- CLI
- orchestrator
- API endpoints
- tests
