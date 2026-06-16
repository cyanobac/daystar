Nice, this is a good moment to formalize the DB seam.

Here’s a **full, minimal repository layer** for Daystar aligned with your schema and expected usage patterns, and designed to sit on top of the pooled helpers (`db_query`, `db_execute`, `db_execute_many`).

Drop these under:

```text
backend/daystar/core/repositories/
    __init__.py
    oura_repo.py
    apple_repo.py
    stress_repo.py
    bundle_repo.py
    presence_repo.py
```

---

### `core/repositories/__init__.py`

```python
from . import oura_repo
from . import apple_repo
from . import stress_repo
from . import bundle_repo
from . import presence_repo

__all__ = [
    "oura_repo",
    "apple_repo",
    "stress_repo",
    "bundle_repo",
    "presence_repo",
]
```

---

### `core/repositories/presence_repo.py`

Used by the orchestrator and `/day/{date}/status`.

```python
from datetime import date
from daystar.core.db import db_query

def has_oura_data(day: date) -> bool:
    row = db_query(
        "SELECT 1 FROM sleeps WHERE day = ? LIMIT 1",
        (day,),
        fetch="one",
    )
    return row is not None

def has_apple_data(day: date) -> bool:
    row = db_query(
        "SELECT 1 FROM workouts WHERE day = ? LIMIT 1",
        (day,),
        fetch="one",
    )
    return row is not None

def has_stress_data(day: date) -> bool:
    row = db_query(
        "SELECT 1 FROM stress_samples WHERE day = ? LIMIT 1",
        (day,),
        fetch="one",
    )
    return row is not None
```

---

### `core/repositories/oura_repo.py`

Sleeps, sessions, Oura metrics, etc.

```python
from datetime import date
from typing import List, Dict, Any, Sequence
from daystar.core.db import db_query, db_execute_many

# ---------- Reads ----------

def get_sleeps_for_day(day: date) -> List[Dict[str, Any]]:
    return db_query(
        "SELECT * FROM sleeps WHERE day = ? ORDER BY start",
        (day,),
        fetch="all",
    )

def get_sessions_for_day(day: date) -> List[Dict[str, Any]]:
    return db_query(
        "SELECT * FROM sessions WHERE day = ? ORDER BY start",
        (day,),
        fetch="all",
    )

def get_oura_metrics_for_day(day: date) -> Dict[str, Any] | None:
    return db_query(
        "SELECT * FROM oura_metrics WHERE day = ? LIMIT 1",
        (day,),
        fetch="one",
    )

# ---------- Writes (bulk upsert) ----------

def upsert_sleeps(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO sleeps (
            id, day, start, end,
            session_type,
            durations_json,
            metrics_json,
            series_hr_json,
            series_hrv_json,
            series_motion_json,
            series_stages_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            start = VALUES(start),
            end = VALUES(end),
            session_type = VALUES(session_type),
            durations_json = VALUES(durations_json),
            metrics_json = VALUES(metrics_json),
            series_hr_json = VALUES(series_hr_json),
            series_hrv_json = VALUES(series_hrv_json),
            series_motion_json = VALUES(series_motion_json),
            series_stages_json = VALUES(series_stages_json)
        """,
        list(rows),
    )

def upsert_sessions(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO sessions (
            id, day, start, end,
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

def upsert_oura_metrics(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO oura_metrics (
            day,
            metrics_json
        )
        VALUES (?, ?)
        ON DUPLICATE KEY UPDATE
            metrics_json = VALUES(metrics_json)
        """,
        list(rows),
    )
```

---

### `core/repositories/apple_repo.py`

Workouts, Apple metrics, daily HR samples.

```python
from datetime import date
from typing import List, Dict, Any, Sequence
from daystar.core.db import db_query, db_execute_many

# ---------- Reads ----------

def get_workouts_for_day(day: date) -> List[Dict[str, Any]]:
    return db_query(
        "SELECT * FROM workouts WHERE day = ? ORDER BY start",
        (day,),
        fetch="all",
    )

def get_apple_metrics_for_day(day: date) -> Dict[str, Any] | None:
    return db_query(
        "SELECT * FROM apple_metrics WHERE day = ? LIMIT 1",
        (day,),
        fetch="one",
    )

def get_daily_hr_samples_for_day(day: date) -> List[Dict[str, Any]]:
    return db_query(
        "SELECT * FROM daily_hr_samples WHERE day = ? ORDER BY sample_ts",
        (day,),
        fetch="all",
    )

# ---------- Writes ----------

def upsert_workouts(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO workouts (
            id, day, start, end,
            workout_type,
            payload_json,
            series_hr_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            start = VALUES(start),
            end = VALUES(end),
            workout_type = VALUES(workout_type),
            payload_json = VALUES(payload_json),
            series_hr_json = VALUES(series_hr_json)
        """,
        list(rows),
    )

def upsert_apple_metrics(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO apple_metrics (
            day,
            metrics_json
        )
        VALUES (?, ?)
        ON DUPLICATE KEY UPDATE
            metrics_json = VALUES(metrics_json)
        """,
        list(rows),
    )

def upsert_daily_hr_samples(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO daily_hr_samples (
            day,
            sample_ts,
            bpm,
            source
        )
        VALUES (?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            bpm = VALUES(bpm),
            source = VALUES(source)
        """,
        list(rows),
    )
```

---

### `core/repositories/stress_repo.py`

Stress samples.

```python
from datetime import date
from typing import List, Dict, Any, Sequence
from daystar.core.db import db_query, db_execute_many

# ---------- Reads ----------

def get_stress_samples_for_day(day: date) -> List[Dict[str, Any]]:
    return db_query(
        "SELECT * FROM stress_samples WHERE day = ? ORDER BY sample_ts",
        (day,),
        fetch="all",
    )

# ---------- Writes ----------

def upsert_stress_samples(rows: Sequence[tuple]) -> int:
    if not rows:
        return 0
    return db_execute_many(
        """
        INSERT INTO stress_samples (
            day,
            sample_ts,
            zone,
            source
        )
        VALUES (?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE
            zone = VALUES(zone),
            source = VALUES(source)
        """,
        list(rows),
    )
```

---

### `core/repositories/bundle_repo.py`

Bundle presence + load/save.

```python
from datetime import date
from pathlib import Path
from typing import Any, Dict
import json

BUNDLES_DIR = Path("backend/bundles")

def bundle_path_for_day(day: date) -> Path:
    return BUNDLES_DIR / f"bundle_{day}.json"

def has_bundle(day: date) -> bool:
    return bundle_path_for_day(day).exists()

def load_bundle(day: date) -> Dict[str, Any]:
    path = bundle_path_for_day(day)
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def save_bundle(day: date, bundle: Dict[str, Any]) -> None:
    BUNDLES_DIR.mkdir(parents=True, exist_ok=True)
    path = bundle_path_for_day(day)
    with path.open("w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, indent=2)
```

---

### How this plugs into your existing code

- **Orchestrator** uses `presence_repo` + `bundle_repo.has_bundle`.
- **Importer** uses `oura_repo`, `apple_repo`, `stress_repo` for upserts.
- **Bundler** uses `oura_repo`, `apple_repo`, `stress_repo` for reads, and `bundle_repo.save_bundle` to persist.

If you want, next step could be: refactor one importer (say, Oura) to use these repos so you can feel the difference in clarity.