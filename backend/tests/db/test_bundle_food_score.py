"""DB integration: a negative food score survives the bundler.

The mariadb connector returns signed TINYINT as unsigned under the prepared
protocol, so the parameterized food query would turn a -1 score into 255 without
the CAST in fetch_foods_for_window. This pins that behavior.
"""

from datetime import date, datetime

import pytest

from daystar.bundler.builder import build_bundle
from daystar.core.database import transaction

pytestmark = pytest.mark.db

DAY = date(2099, 6, 2)
FOOD_TYPE_ID = 90001  # far out of the way of any seeded ids


def test_negative_food_score_is_signed(_db_ready):
    try:
        with transaction() as session:
            session.execute(
                "INSERT INTO food_types (id, food_name, food_type, qualifiers, score) "
                "VALUES (?, ?, ?, ?, ?)",
                (FOOD_TYPE_ID, "Junk", "junk", None, -1),
            )
            session.execute(
                "INSERT INTO foods (start_ts, end_ts, food_id, qty, details) "
                "VALUES (?, ?, ?, ?, ?)",
                (datetime(2099, 6, 2, 12, 0), None, FOOD_TYPE_ID, 1, None),
            )

        bundle = build_bundle(DAY)
        meals = [m for m in bundle["meals"] if m["food"]["id"] == FOOD_TYPE_ID]
        assert len(meals) == 1
        assert meals[0]["food"]["score"] == -1
    finally:
        with transaction() as session:
            session.execute("DELETE FROM foods WHERE food_id = ?", (FOOD_TYPE_ID,))
            session.execute("DELETE FROM food_types WHERE id = ?", (FOOD_TYPE_ID,))
