"""A Firestore quota or outage error reaches the browser as a readable 503, with CORS headers."""
from fastapi.testclient import TestClient
from google.api_core import exceptions as google_errors

import main

ORIGIN = main.ALLOWED_ORIGINS[0]


def _client_raising(exc):
    path = f"/__test_raise_{type(exc).__name__}"
    if not any(getattr(r, "path", None) == path for r in main.app.router.routes):
        @main.app.get(path)
        async def _raise():
            raise exc
    return TestClient(main.app, raise_server_exceptions=False), path


def test_quota_error_is_a_503_with_a_message_and_cors():
    client, path = _client_raising(google_errors.ResourceExhausted("429 Quota exceeded."))
    res = client.get(path, headers={"Origin": ORIGIN})
    assert res.status_code == 503
    assert "temporarily unavailable" in res.json()["detail"]
    assert res.headers.get("access-control-allow-origin") == ORIGIN
    assert res.headers.get("retry-after") == "60"


def test_timeout_and_outage_are_503_too():
    for exc in (google_errors.ServiceUnavailable("down"), google_errors.DeadlineExceeded("slow")):
        client, path = _client_raising(exc)
        assert client.get(path, headers={"Origin": ORIGIN}).status_code == 503
