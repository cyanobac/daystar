#!/usr/bin/env python3
# assembler/oura_client.py
import requests
from datetime import timedelta
from daystar.config import settings

OURA_API_BASE = "https://api.ouraring.com"

# ------------------------------------------------------------
# Oura API fetch with pagination
# ------------------------------------------------------------

def fetch_oura_range(endpoint, start_day, end_day):
    """
    Fetch all records from a given Oura endpoint for the range:
        start_day → end_day + 1 days. 

    Handles pagination by following next_token until exhausted.

    NOTE: Oura's API treats the `end_date` parameter as **exclusive**.
    E.g., providing an `end_date` of `2026-06-12` often only yields
    records up to `2026-06-11`.

    Args:
        endpoint: The Oura API endpoint to fetch from (e.g., "sleep", "session")
        start_day: The starting date for the range (inclusive)
        end_day: The ending date for the range (inclusive)
    
    Returns:
        A dictionary containing all records under the "data" key.

    """
    end = end_day + timedelta(days=1)
    headers = {
    "Authorization": f"Bearer {settings.OURA_TOKEN}",
    "Accept": "application/json",
    }

    url = f"{OURA_API_BASE}/v2/usercollection/{endpoint}"
    params = {
        "start_date": start_day.isoformat(),
        "end_date": end.isoformat(),
    }

    all_records = []
    next_token = None

    while True:
        if next_token:
            params["next_token"] = next_token

        resp = requests.get(url, headers=headers, params=params)
        data = resp.json()

        if settings.DEBUG:
            print("[fetch_oura_range] ", resp.url,
                "  Status:",
                resp.status_code,
                "  resp size:",
                len(resp.content),
                "  next_token:",
                data.get("next_token"),
            )
            # print(data)

        all_records.extend(data.get("data", []))

        next_token = data.get("next_token")
        if not next_token:
            break

    return {"data": all_records}


def oura_api_request(endpoint: str, params: dict):
    url = f"{OURA_API_BASE}{endpoint}"

    # Build the full URL with encoded params for debugging
    from urllib.parse import urlencode
    full_url = f"{url}?{urlencode(params)}"
    print("oura_api_request full_url:", full_url)

    headers = {
        "Authorization": f"Bearer {settings.OURA_TOKEN}",
        "Accept": "application/json",
    }

    resp = requests.get(url, headers=headers, params=params, timeout=10)

    if resp.status_code != 200:
        raise RuntimeError(
            f"Oura API error {resp.status_code}: {resp.text}"
        )

    return resp.json()
