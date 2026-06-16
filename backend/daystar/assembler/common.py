"""
Common utilities for health data assembly.

Provides timezone handling, timestamp normalization, and JSON serialization
for datetime objects and time-series arrays from various health data sources.
"""

from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Union
from zoneinfo import ZoneInfo

from daystar.config import settings
LOCAL_TZ = ZoneInfo(settings.LOCAL_TZ)

def to_naive_local(ts: Union[str, datetime, float]) -> datetime:
    """
    Convert a timestamp to naive local datetime.
    
    Handles three input formats:
    - ISO8601 string with timezone info
    - datetime object (aware or naive)
    - UNIX timestamp (float/int)
    
    Args:
        ts: Timestamp in ISO8601 string, datetime object, or UNIX float format
        
    Returns:
        Naive datetime in local timezone (America/Phoenix)
        
    Examples:
        >>> to_naive_local("2026-02-12T05:08:02-07:00")
        datetime(2026, 2, 12, 5, 8, 2)
        
        >>> to_naive_local(1707737282.0)  # UNIX timestamp
        datetime(2026, 2, 12, 5, 8, 2)
    """
    # Handle UNIX timestamps (from Apple Health exports)
    if isinstance(ts, (int, float)):
        dt = datetime.fromtimestamp(ts, tz=LOCAL_TZ)
        return dt.replace(tzinfo=None)
    
    # Handle string timestamps (from Oura API)
    if isinstance(ts, str):
        dt = datetime.fromisoformat(ts)
    else:
        dt = ts
    
    # Convert to local timezone if aware, otherwise assume already local
    if dt.tzinfo is not None:
        dt = dt.astimezone(LOCAL_TZ).replace(tzinfo=None)
    
    return dt

def normalize_timeseries_array(array: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Normalize timestamp in a time-series array from health data APIs.
    
    Health data APIs (Oura, Apple Health) return arrays with this structure:
    {
        "interval": 5.0,  # seconds between samples
        "items": [...],    # the data points
        "timestamp": "2026-02-12T05:08:02+00:00"  # ISO8601 start time
    }
    
    This function converts the timestamp to naive local time while preserving
    the rest of the structure.
    
    Args:
        array: Time-series dict with 'timestamp', 'interval', and 'items' keys,
               or None if the array doesn't exist
               
    Returns:
        Same dict structure with normalized timestamp, or None if input is None
    """
    if not array or not isinstance(array, dict):
        return array
    
    if "timestamp" in array:
        array["timestamp"] = to_naive_local(array["timestamp"])
    
    return array

def normalize_hr_array(
    hr_array: Optional[Union[List, Dict]], 
    is_unix_list: bool = False
) -> Optional[Union[List, Dict]]:
    """
    Normalize heart rate array timestamps.
    
    HR arrays come in different formats depending on the source:
    - Oura: {"interval": 5.0, "items": [...], "timestamp": "ISO8601"}
    - Apple: [UNIX_ts1, UNIX_ts2, ...] (list of UNIX floats)
    
    Args:
        hr_array: HR data in list or dict format, or None
        is_unix_list: If True, treat list as UNIX timestamps to convert
        
    Returns:
        Normalized array with local timestamps, or None if input is None
    """
    if not hr_array:
        return hr_array
    
    # Handle dict format (Oura style)
    if isinstance(hr_array, dict):
        return normalize_timeseries_array(hr_array)
    
    # Handle list format (Apple Health style - list of UNIX timestamps)
    if isinstance(hr_array, list) and is_unix_list:
        return [to_naive_local(ts) if isinstance(ts, (int, float)) else ts 
                for ts in hr_array]
    
    return hr_array

def normalize_daily_hr_block(dh):
    if not dh:
        return None

    # Convert Apple UNIX timestamps to naive local
    samples = []
    for s in dh.get("samples", []):
        ts = s.get("timestamp")
        bpm = s.get("bpm")
        if ts is None or bpm is None:
            continue
        samples.append({
            "bpm": bpm,
            "timestamp": datetime.fromtimestamp(ts) 
            # "timestamp": to_naive_local(datetime.fromtimestamp(ts)) ???
        })

    return {
        "avg_hr": dh.get("avg_hr"),
        "min_hr": dh.get("min_hr"),
        "max_hr": dh.get("max_hr"),
        "sample_count": dh.get("sample_count"),
        "samples": samples,
    }

def serialize_for_json(obj: Any) -> Any:
    """
    Recursively convert datetime objects to ISO8601 strings for JSON serialization.
    
    This allows the assembled payloads containing datetime objects to be written
    to JSON files without custom encoders.
    
    Args:
        obj: Any Python object (dict, list, datetime, or primitive)
        
    Returns:
        Same structure with all datetime objects converted to ISO8601 strings
        
    Examples:
        >>> from datetime import datetime
        >>> data = {"ts": datetime(2026, 2, 12, 5, 8, 2), "val": 42}
        >>> serialize_for_json(data)
        {'ts': '2026-02-12T05:08:02', 'val': 42}
    """
    if isinstance(obj, dict):
        return {k: serialize_for_json(v) for k, v in obj.items()}

    if isinstance(obj, list):
        return [serialize_for_json(v) for v in obj]

    if isinstance(obj, datetime):
        return obj.isoformat()

    if isinstance(obj, date):
        return obj.isoformat()

    return obj
