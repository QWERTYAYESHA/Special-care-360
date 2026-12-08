"""A sign-in check that cannot complete is a retryable 503, never 'invalid token'."""
import asyncio
import time

import pytest
from fastapi import HTTPException
from firebase_admin import auth as firebase_auth

from middleware import auth_middleware


def _run(header="Bearer token"):
    return asyncio.run(auth_middleware.get_verified_identity(header))


def test_slow_verification_is_503(monkeypatch):
    monkeypatch.setattr(auth_middleware, "VERIFY_TIMEOUT_S", 0.05)
    monkeypatch.setattr(auth_middleware, "verify_token", lambda t: time.sleep(0.3) or {"uid": "u1"})
    with pytest.raises(HTTPException) as err:
        _run()
    assert err.value.status_code == 503


def test_certificate_fetch_failure_is_503(monkeypatch):
    def fail(_):
        raise firebase_auth.CertificateFetchError("no keys", cause=None)
    monkeypatch.setattr(auth_middleware, "verify_token", fail)
    with pytest.raises(HTTPException) as err:
        _run()
    assert err.value.status_code == 503


def test_bad_token_is_still_401(monkeypatch):
    def fail(_):
        raise firebase_auth.InvalidIdTokenError("bad")
    monkeypatch.setattr(auth_middleware, "verify_token", fail)
    with pytest.raises(HTTPException) as err:
        _run()
    assert err.value.status_code == 401


def test_missing_uid_is_401(monkeypatch):
    monkeypatch.setattr(auth_middleware, "verify_token", lambda t: {"email": "x@y.z"})
    with pytest.raises(HTTPException) as err:
        _run()
    assert err.value.status_code == 401


def test_valid_token_returns_identity(monkeypatch):
    monkeypatch.setattr(auth_middleware, "verify_token", lambda t: {"uid": "u1", "email": "a@b.c"})
    assert _run()["uid"] == "u1"
