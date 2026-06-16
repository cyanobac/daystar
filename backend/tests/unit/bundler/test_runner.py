import json
from datetime import datetime

from daystar.bundler.runner import run_bundler


def test_run_bundler_writes_bundle_file(tmp_path):
    def build_fn(start_str, end_str):
        assert start_str == "2026-02-27"
        assert end_str == "2026-02-27"
        return {
            "2026-02-27": {
                "bundle_version": "v1",
                "generated_at": datetime(2026, 6, 15, 17, 0),
                "day": "2026-02-27",
                "day_start": datetime(2026, 2, 27, 4, 0),
                "day_end": datetime(2026, 2, 28, 4, 0),
                "sleep": {"all": [], "primary_id": None, "nap_ids": [], "carryover_ids": []},
                "sessions": [],
                "workouts": [],
                "meals": [],
                "coffee": [],
                "notes": [],
                "work": [],
                "sources": {"oura": False, "apple": False},
                "metrics": {"oura": None, "apple": None, "derived": None},
                "timeseries": {"daily_hr_samples": [], "stress_bins": [], "stress_summary": None},
                "summary": {
                    "sleep": {"primary_minutes": None},
                    "physiology": {"daily_hr_sample_count": 0},
                },
            }
        }

    run_bundler(
        ["2026-02-27", "2026-02-27", str(tmp_path)],
        build_fn=build_fn,
        usage="usage",
    )

    output_path = tmp_path / "bundle_2026-02-27.json"
    assert output_path.exists()

    payload = json.loads(output_path.read_text())
    assert payload["day"] == "2026-02-27"
    assert payload["day_start"] == "2026-02-27T04:00:00"
