"""Shared fixtures for the offline bundler unit tests.

These tests exercise ``build_bundle`` with ``queries.fetch_*`` monkeypatched, so
they must never open a real DB connection. ``build_bundle`` wraps its reads in
``transaction()`` (a pooled connection); stub it here to yield a dummy session
(the patched query functions ignore it), keeping the suite fully offline.
"""

from contextlib import contextmanager

import pytest

from daystar.bundler import builder


@pytest.fixture(autouse=True)
def _stub_builder_transaction(monkeypatch):
    @contextmanager
    def _no_db_transaction():
        yield None  # patched queries.fetch_* ignore the session argument

    monkeypatch.setattr(builder, "transaction", _no_db_transaction)
