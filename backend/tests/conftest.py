"""Shared pytest configuration and fixtures for Stage 2 backend tests.

Tests run against real FastAPI routers and middleware with Firebase Admin
replaced by the in-memory transactional Store (mock mode).
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("ALLOW_LOCAL_MOCK", "true")

BACKEND_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(BACKEND_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from fake_store import Store  # noqa: E402


@pytest.fixture
def store_factory():
    """Return a factory creating isolated in-memory Store instances."""
    def _make(initial=None):
        return Store(initial or {})
    return _make


@pytest.fixture
def api_client():
    """Return a TestClient bound to the real FastAPI app with clean overrides."""
    from main import app
    client = TestClient(app, raise_server_exceptions=False)
    yield app, client
    app.dependency_overrides.clear()
