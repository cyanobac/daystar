from datetime import datetime, timedelta
from typing import Optional, Union
from daystar.core.database import db_query

def query_event_near(dt: datetime, event_type: str, is_morning_sleep: bool = False) -> Optional[Union[dict, list]]:
    """Query database for an event near a given datetime.
    
    Searches for events within a ±10 minute window of the given datetime.
    Different span types query different tables:
    - sleep: sleeps table
    - meditation: sessions table
    - workout: workouts table
    - meal/coffee: meals table
    - note: daily_notes (+ notes join)
    - work: work_sessions table
    
    Special handling for sleep events that span the circadian boundary:
    When is_morning_sleep=True (dt is at 04:00:00), searches for a sleep
    event that started before dt and ends after dt (spans the boundary).
    
    Args:
        dt: Target datetime to search near
        span_type: Type of event ("sleep", "meditation", "workout", "meal", "coffee", "note", "work")
        is_morning_sleep: If True, search for sleep spanning circadian boundary (default: False)
    
    Returns:
        For meal/coffee/note: a list of event dicts (all matching rows in the
        window), which may be empty. For all other types: a single event dict,
        or None if not found or unsupported type.
    """
    print(f"[dumper.query_event_near] Searching for {event_type} near {dt}, is_morning_sleep={is_morning_sleep}")
    
    # Define search window (±10 minutes)
    window = timedelta(minutes=10)
    start = dt - window
    end = dt + window
    
    print(f"[dumper.query_event_near] Window: {start} to {end}")

    # Select appropriate query based on event type
    if event_type == "sleep":
        if is_morning_sleep:
            # Special case: Find sleep that spans the circadian boundary
            # We're looking for a sleep where:
            # - bedtime < dt (started before 04:00)
            # - waketime > dt (ends after 04:00)
            sql = """
                SELECT * FROM sleeps 
                WHERE start_ts < ? 
                AND end_ts > ?
                ORDER BY start_ts DESC
                LIMIT 1
            """
            # Use dt for both parameters (we want sleep spanning this time)
            params = (dt, dt)
            print(f"[dumper.query_event_near] Using morning sleep query (spanning circadian boundary)")
        else:
            # Normal case: bedtime near the target time
            sql = "SELECT * FROM sleeps WHERE start_ts BETWEEN ? AND ?"
            params = (start, end)

    elif event_type == "meditation":
        sql = "SELECT * FROM sessions WHERE start_ts BETWEEN ? AND ?"
        params = (start, end)

    elif event_type == "workout":
        sql = "SELECT * FROM workouts WHERE start_ts BETWEEN ? AND ?"
        params = (start, end)
        
    elif event_type in ("meal", "coffee"):
        # Both meal and coffee events are stored in the meals table.
        # Coffee is identified by food_id=1.
        # Meals can have multiple rows in the same timeslot (e.g. an apple and
        # a sandwich eaten together), so we fetch ALL matching rows.
        if event_type == "coffee":
            sql = "SELECT * FROM meals WHERE start_ts BETWEEN ? AND ? AND food_id = 1 ORDER BY start_ts"
            print(f"[dumper.query_event_near] Filtering for coffee (food_id=1)")
        else:
            sql = "SELECT * FROM meals WHERE start_ts BETWEEN ? AND ? AND food_id != 1 ORDER BY start_ts"
            print(f"[dumper.query_event_near] Filtering for non-coffee meals (food_id != 1)")
        params = (start, end)

        # --- Multi-row path: return a (possibly empty) list of events ---
        rows = db_query(sql, params, fetch="all", dictionary=True)
        print(f"[dumper.query_event_near] Found {len(rows) if rows else 0} {event_type} row(s)")
        print(f"[core.query_event_near] SQL: {sql}")
        print(f"[core.query_event_near] Params: {params}")

        events = [build_event_from_row(row, event_type) for row in (rows or [])]
        return [ev for ev in events if ev is not None]  # list (may be empty)

    elif event_type == "note":
        sql = """
            SELECT dn.*, n.note
            FROM daily_notes dn
            JOIN notes n ON dn.note_id = n.id
            WHERE dn.ts BETWEEN ? AND ?
            ORDER BY dn.ts
        """
        params = (start, end)

        # --- Multi-row path: return a (possibly empty) list of events ---
        rows = db_query(sql, params, fetch="all", dictionary=True)
        print(f"[dumper.query_event_near] Found {len(rows) if rows else 0} {event_type} row(s)")
        print(f"[core.query_event_near] SQL: {sql}")
        print(f"[core.query_event_near] Params: {params}")

        events = [build_event_from_row(row, event_type) for row in (rows or [])]
        return [ev for ev in events if ev is not None]  # list (may be empty)

    elif event_type in ("work", "shopping", "driving"):
        sql = """
            SELECT *
            FROM work_sessions
            WHERE start_ts >= ?
            AND start_ts   <= ?
        """
        params = (start, end)
    else:
        print(f"[dumper.query_event_near] WARNING: Unsupported span_type: {event_type}")
        return None

    # Execute query (single-row path for all non-meal/coffee types)
    response = db_query(sql, params, fetch="one", dictionary=True)

    resp = build_event_from_row(response, event_type)

    print(f"[core.query_event_near] SQL: {sql}")
    print(f"[core.query_event_near] Params: {params}")

    return resp


def build_event_from_row(row, span_type):
    """Convert a raw DB row into a canonical event dict."""
    if not row:
        return None

    # Map DB fields to canonical fields
    if span_type == "sleep":
        start = row.get("bedtime")
        end   = row.get("waketime")
        kind  = "sleep"

    elif span_type == "meditation":
        start = row.get("start_time")
        end   = row.get("end_time")
        kind  = "session"

    elif span_type == "workout":
        start = row.get("start_time")
        end   = row.get("end_time")
        kind  = "workout"

    elif span_type in ("meal", "coffee"):
        start = row.get("start_ts")
        end   = row.get("end_ts")
        kind  = "meal" if span_type == "meal" else "coffee"

    elif span_type == "note":
        start = row.get("ts")
        end   = row.get("ts")
        kind  = "note"

    elif span_type in ("work", "shopping", "driving"):
        start = row.get("start_ts")
        end   = row.get("end_ts")
        kind  = span_type          # preserves "work", "shopping", or "driving"

    else:
        return None

    return {
        "kind": kind,
        "day": row.get("day"),
        "start": start,
        "end": end,
        "summary": {},   # optional; you can fill this later
        "raw": row,      # the printer uses this
    }
