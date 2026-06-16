
# 1. **Bulk inserts (`executemany`) **

This is the single biggest performance win for Daystar’s importer.

Your importers routinely insert:

- 3,000–10,000 Apple HR samples
- 500–1,500 Oura HR/HRV samples
- 96 stress samples per day
- multiple workouts, sleeps, sessions

Right now, each row is inserted individually.  
With a pooled connection, this is _fine_, but still slow.

`executemany()` turns:

```
5000 INSERTs → 1 round trip
```

This is a **10×–50× speedup** depending on the day.

This is especially important because:

- Apple HR samples are evenly spaced → perfect for batching
- Oura HR/HRV arrays are dense → perfect for batching
- Stress samples are small but frequent → batching avoids overhead

So yes: **add `db_execute_many()`**.

---

# 2. **Proper rollback on failure — absolutely yes**

Your current pattern:

```
cursor.execute(...)
conn.commit()
```

If commit fails, the connection is returned to the pool in a _dirty_ transactional state.  
This is dangerous in a pooled environment.

A pooled connection must **always** be returned in a clean state.

So yes: wrap every write in:

```
try:
    cursor.execute(...)
    conn.commit()
except:
    conn.rollback()
    raise
```

This is not optional when using a pool.

---

# 3. **Explicit cursor closing — yes, but your context manager already makes this trivial**

Your current `get_connection()` returns a pooled connection.  
But your importer code often does:

```python
cur = conn.cursor()
cur.execute(...)
```

Without closing the cursor.

MariaDB cursors are lightweight, but in a long‑running API server, you want:

```
with conn.cursor() as cur:
    ...
```

This ensures:

- cursor is freed immediately
- memory is returned
- no cursor leaks across pooled connections

So yes: adopt this.

---

# 4. **Raise errors instead of returning None — yes**

Silent failures are poison in a pipeline.

Your importer should _never_ swallow errors.  
If a query is malformed, you want:

- a stack trace
- a clear exception
- a failed API call
- a failed CLI run

Returning `None` hides bugs.

So yes: raise `ValueError` for invalid fetch modes.

---

Here is the **Daystar‑ready DB helper module**:

```python
import mariadb
from typing import List, Tuple, Any, Optional, Union
from contextlib import contextmanager

from backend.config import settings

# ============================================================================
# POOL INITIALIZATION
# ============================================================================

try:
    db_pool = mariadb.ConnectionPool(
        pool_name="app_pool",
        pool_size=5,
        host="127.0.0.1",
        port=settings.MARIADB_PORT,
        user=settings.MARIADB_USER,
        password=settings.MARIADB_PASSWORD,
        database=settings.MARIADB_DATABASE,
    )
except mariadb.Error as e:
    print(f"[pool_init] ERROR creating connection pool: {e}") # USE LOGGING
    raise


# ============================================================================
# CONNECTION MANAGEMENT
# ============================================================================

@contextmanager
def get_connection():
    """Context manager for pooled MariaDB connections."""
    conn = None
    try:
        conn = db_pool.get_connection()
        yield conn
    except mariadb.Error as e:
        print(f"[get_connection] ERROR: {e}") # USE LOGGING
        raise
    finally:
        if conn:
            conn.close()  # returns to pool

# ============================================================
# Query Helpers
# ============================================================

def db_query(
    query: str,
    params: Optional[Union[Tuple[Any, ...], List[Any]]] = None,
    *,
    fetch: str = "all",
    dictionary: bool = True,
):
    if fetch not in ("one", "all"):
        raise ValueError(f"Invalid fetch mode '{fetch}'")

    with get_connection() as conn:
        with conn.cursor(dictionary=dictionary) as cur:
            cur.execute(query, params or ())
            return cur.fetchone() if fetch == "one" else cur.fetchall()


def db_execute(query: str, params: Optional[Union[Tuple[Any, ...], List[Any]]] = None) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(query, params or ())
                affected = cur.rowcount
                conn.commit()
                return affected
            except mariadb.Error:
                conn.rollback()
                raise


def db_insert(query: str, params: Optional[Union[Tuple[Any, ...], List[Any]]] = None) -> int:
    with get_connection() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(query, params or ())
                last_id = cur.lastrowid
                conn.commit()
                return last_id
            except mariadb.Error:
                conn.rollback()
                raise


def db_execute_many(query: str, params_list: List[Union[Tuple[Any, ...], List[Any]]]) -> int:
    if not params_list:
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            try:
                cur.executemany(query, params_list)
                affected = cur.rowcount
                conn.commit()
                return affected
            except mariadb.Error:
                conn.rollback()
                raise
```
