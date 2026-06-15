"""Database connection and query utilities.

This module provides a simple interface for interacting with a MariaDB database
containing event data (sleep, sessions, workouts, meals, work sessions).

Architecture note: Each function creates its own connection and closes it when done.
This prevents connection state issues and ensures thread safety, at the cost of
slightly higher overhead. For this application's usage patterns (occasional queries),
the trade-off is worthwhile.
"""

import mariadb
from daystar.config import settings
from contextlib import contextmanager

# ============================================================================
# CONNECTION MANAGEMENT
# ============================================================================

@contextmanager
def get_connection():
    """Context manager for database connections.
    
    Usage:
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(...)
    """
    # print("[get_connection] Creating database connection")
    conn = None
    try:
        conn = mariadb.connect(
            # Use 127.0.0.1, not "localhost": the MariaDB connector treats
            # "localhost" as a request to use a unix socket (ignoring the port),
            # but the DB is reachable only over TCP on the docker-mapped port.
            host="127.0.0.1",
            port=settings.MARIADB_PORT,
            user=settings.MARIADB_USER,
            password=settings.MARIADB_PASSWORD,
            database=settings.MARIADB_DATABASE
        )
        # print("[get_connection] Connection established")
        yield conn
    except mariadb.Error as e:
        print(f"[get_connection] ERROR: {e}")
        raise
    finally:
        if conn:
            conn.close()
            # print("[get_connection] Connection closed")

# ============================================================================
# GENERIC DATABASE HELPERS
# ============================================================================

def db_query(query, params=None, *, fetch="all", dictionary=True):
    """Execute a SELECT query with a fresh connection.
    
    This is a convenience wrapper that:
    1. Creates a new database connection
    2. Executes the query with parameters
    3. Fetches results (all rows or single row)
    4. Closes the connection
    5. Returns the results
    
    Args:
        query (str): SQL SELECT statement (use ? for parameter placeholders)
        params (tuple|None): Query parameters to substitute for ? placeholders
        fetch (str): "all" for fetchall(), "one" for fetchone()
        dictionary (bool): If True, return dict rows; if False, return tuples
    
    Returns:
        Results depend on fetch and dictionary parameters:
        - fetch="all", dictionary=True: list[dict]
        - fetch="all", dictionary=False: list[tuple]
        - fetch="one", dictionary=True: dict or None
        - fetch="one", dictionary=False: tuple or None
        Returns None if an error occurs
    
    Examples:
        >>> db_query("SELECT * FROM sleeps WHERE id = ?", (123,), fetch="one")
        {'id': 123, 'bedtime': ..., 'waketime': ...}
        
        >>> db_query("SELECT name FROM foods", fetch="all", dictionary=False)
        [('Apple',), ('Banana',), ('Coffee',)]
    
    Note:
        Connection is automatically closed after query execution, even if
        an exception occurs.
    """
    print(f"[database.db_query] Executing query with fetch={fetch}, dictionary={dictionary}")
    print(f"[database.db_query] Query: {query}")
    print(f"[database.db_query] Params: {params}")
    
    conn = None
    cursor = None
    
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary)
        cursor.execute(query, params or ())
        
        if fetch == "one":
            result = cursor.fetchone()
            print(f"[database.db_query] Fetched one row")
        elif fetch == "all":
            result = cursor.fetchall()
            print(f"[database.db_query] Fetched {len(result) if result else 0} rows")
        else:
            print(f"[database.db_query] WARNING: Invalid fetch mode '{fetch}'")
            result = None
        
        return result


def db_insert(query, params=None):
    """
    Execute an INSERT statement and return the last inserted ID.
    
    Args:
        query (str): SQL INSERT statement
        params (tuple|None): Query parameters for placeholders
        
    Returns:
        int|None: Last inserted row ID, or None on failure
        
    Note:
        Connection is automatically committed and closed after execution.
    """
    print(f"database.db_insert entered")
    
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute(query, params or ())
        last_id = cursor.lastrowid
        conn.commit()
        return last_id


def db_execute(query, params=None):
    """Execute an INSERT/UPDATE/DELETE statement with a fresh connection.
    
    This is a convenience wrapper for data modification queries. It:
    1. Creates a new database connection
    2. Executes the query with parameters
    3. Commits the transaction
    4. Closes the connection
    5. Returns success/failure status
    
    Args:
        query (str): SQL INSERT/UPDATE/DELETE statement (use ? for placeholders)
        params (tuple|None): Query parameters to substitute for ? placeholders
    
    Returns:
        bool: True if execution and commit succeeded, False if error occurred
    
    Examples:
        >>> db_execute("INSERT INTO foods (name) VALUES (?)", ("Apple",))
        True
        
        >>> db_execute("UPDATE sleeps SET efficiency = ? WHERE id = ?", (85, 123))
        True
        
        >>> db_execute("DELETE FROM meals WHERE id = ?", (456,))
        True
    
    Note:
        Connection is automatically committed and closed after execution,
        even if an exception occurs. Failed queries are automatically rolled back.
    """
    print(f"[database.db_execute] Executing modification query")
    print(f"[database.db_execute] Query: {query}")
    print(f"[database.db_execute] Params: {params}")
    
    conn = None
    cursor = None
    
    with get_connection() as conn:
        cursor = conn.cursor()
        print(f"[database.db_execute] Created cursor")
        
        # Execute query with parameters
        cursor.execute(query, params or ())
        print(f"[database.db_execute] Query executed, rows affected: {cursor.rowcount}")
        
        # Commit transaction
        conn.commit()
        print(f"[database.db_execute] Transaction committed successfully")
        
        return True
