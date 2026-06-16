"""DB integration: build_bundle's session-injection seam (bundler/builder.py).

A bundle built with an injected request-scoped session must match one built with
the default self-opened session. Uses an empty circadian day so no seeding or
cleanup is needed — the point is that both code paths run and agree.
"""

from datetime import date

import pytest

from daystar.bundler.builder import build_bundle
from daystar.core.database import transaction

pytestmark = pytest.mark.db

EMPTY_DAY = date(2099, 6, 1)


def _without_generated_at(bundle):
    return {k: v for k, v in bundle.items() if k != "generated_at"}


def test_injected_session_matches_default(_db_ready):
    default_bundle = build_bundle(EMPTY_DAY)

    with transaction() as session:
        injected_bundle = build_bundle(EMPTY_DAY, session=session)

    assert _without_generated_at(injected_bundle) == _without_generated_at(default_bundle)
