"""
JSON serialization utilities for datetime-aware data structures.

This module provides custom JSON encoding/decoding that automatically
handles Python datetime and date objects, converting them to/from
ISO8601 string format.

Example:
    >>> from datetime import datetime
    >>> data = {"timestamp": datetime(2026, 2, 12, 4, 0)}
    >>> save_json(data, "output.json")
    >>> loaded = load_json("output.json")
    >>> loaded["timestamp"]
    datetime.datetime(2026, 2, 12, 4, 0)
"""

import json
from datetime import datetime, date
from typing import Any


class DateTimeEncoder(json.JSONEncoder):
    """
    Custom JSON encoder that serializes datetime/date objects to ISO8601 strings.
    
    This encoder extends the standard json.JSONEncoder to handle Python
    datetime and date objects, which are not natively JSON-serializable.
    
    Example:
        >>> json.dumps({"time": datetime.now()}, cls=DateTimeEncoder)
        '{"time": "2026-02-12T04:00:00"}'
    """
    
    def default(self, obj):
        """
        Override default serialization for datetime/date objects.
        
        Args:
            obj: The object to serialize
            
        Returns:
            ISO8601 string for datetime/date objects, or delegates to parent
        """
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, date):
            return obj.isoformat()
        return super().default(obj)


def datetime_decoder(dct: dict) -> dict:
    """
    JSON decoder hook that converts ISO8601 strings back to datetime objects.
    
    This hook is called for every JSON object decoded. It attempts to parse
    string values that look like ISO8601 timestamps back into datetime objects.
    
    Args:
        dct: Dictionary decoded from JSON
        
    Returns:
        The same dictionary with datetime strings converted to datetime objects
        
    Note:
        Only attempts to parse strings that contain 'T' (datetime) or are
        exactly 10 characters long (date). Silently ignores unparseable strings.
    """
    for key, value in dct.items():
        if isinstance(value, str):
            # Try to parse as datetime
            try:
                # Check if it looks like an ISO datetime string
                if 'T' in value or len(value) == 10:  # datetime or date
                    parsed = datetime.fromisoformat(value)
                    dct[key] = parsed
            except (ValueError, AttributeError):
                pass
    return dct


def save_json(obj: Any, filepath: str) -> None:
    """
    Save an object to a JSON file with automatic datetime serialization.
    
    Writes the object to a JSON file with pretty-printing (2-space indent)
    and automatic conversion of datetime/date objects to ISO8601 strings.
    
    Args:
        obj: The object to serialize (must be JSON-compatible)
        filepath: Path to the output JSON file
        
    Raises:
        TypeError: If obj contains non-serializable types (besides datetime/date)
        IOError: If file cannot be written
        
    Example:
        >>> data = {"timestamp": datetime.now(), "value": 42}
        >>> save_json(data, "output.json")
    """
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(obj, f, cls=DateTimeEncoder, indent=2)


def load_json(filepath: str) -> Any:
    """
    Load a JSON file with automatic datetime deserialization.
    
    Reads a JSON file and automatically converts ISO8601 timestamp strings
    back into Python datetime objects.
    
    Args:
        filepath: Path to the JSON file to load
        
    Returns:
        The deserialized object with datetime strings converted back to datetime objects
        
    Raises:
        FileNotFoundError: If the file doesn't exist
        json.JSONDecodeError: If the file contains invalid JSON
        
    Example:
        >>> data = load_json("output.json")
        >>> isinstance(data["timestamp"], datetime)
        True
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f, object_hook=datetime_decoder)
