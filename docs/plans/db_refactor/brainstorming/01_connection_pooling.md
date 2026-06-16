
# Proposed version

```python
import mariadb
from backend.config import settings
from contextlib import contextmanager

# ============================================================================
# POOL INITIALIZATION
# ============================================================================

try:
    db_pool = mariadb.ConnectionPool(
        pool_name="app_pool",
        pool_size=5,
        host="127.0.0.1",  # important: avoid unix socket fallback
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
```

---

# What this unlocks for Daystar

- FastAPI can handle **many concurrent requests**
- The orchestrator can call multiple importers safely
- The bundle builder can query multiple tables efficiently
- The UI can refresh days rapidly
- No more TCP connection storms
- No more “too many connections” errors
- No more latency spikes
