"""run-local.sh mode: no credentials, emulators on this machine only, never in production."""
import pytest

import firebase_admin_init as fai

LOCAL = {"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8087", "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099"}


def _env(monkeypatch, values):
    for name in list(LOCAL) + ["ENVIRONMENT", "K_SERVICE", "RENDER", "RAILWAY_ENVIRONMENT"]:
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)


def test_both_local_emulators_enable_local_mode(monkeypatch):
    _env(monkeypatch, LOCAL)
    assert fai.using_local_emulators()


@pytest.mark.parametrize("values", [
    {},
    {"FIRESTORE_EMULATOR_HOST": "127.0.0.1:8087"},
    {"FIRESTORE_EMULATOR_HOST": "10.0.0.5:8087", "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099"},
])
def test_partial_or_remote_settings_do_not(monkeypatch, values):
    _env(monkeypatch, values)
    assert not fai.using_local_emulators()


def test_refused_on_a_deployed_server(monkeypatch):
    _env(monkeypatch, {**LOCAL, "RAILWAY_ENVIRONMENT": "production"})
    monkeypatch.setattr(fai, "_app", None)
    monkeypatch.setattr(fai, "_placeholder_mode", False)
    with pytest.raises(RuntimeError, match="production"):
        fai.init_firebase()
