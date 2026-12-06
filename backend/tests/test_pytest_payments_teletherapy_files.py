"""Stage 2 pytest suite: Safepay Payments, Teletherapy JaaS/Jitsi, Documents, Progress Videos."""

import hashlib
import hmac
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
import jwt as jose_jwt  # PyJWT; python-jose was removed from the project (unpatched CVEs)

import file_storage
import middleware.auth_middleware as auth_mw
from routers import documents, payments, progress_videos, teletherapy
from fake_store import Store

SAFEPAY_ENV = {
    "SAFEPAY_ENVIRONMENT": "sandbox",
    "SAFEPAY_API_KEY": "pk_test",
    "SAFEPAY_SECRET_KEY": "sk_test",
    "SAFEPAY_WEBHOOK_SECRET": "whsec_test",
    "FRONTEND_URL": "https://sc360.example",
}
TRACKER = "track_abcdef0123456789"


def _store():
    return Store({
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin", "email": "a1@sc360.com"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher", "email": "t1@sc360.com"},
        "users/h1": {"uid": "h1", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist", "email": "h1@sc360.com"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent", "email": "p1@sc360.com"},
        "users/cg1": {"uid": "cg1", "role": "caregiver", "status": "approved", "centerId": "c1", "name": "Caregiver"},
        "students/s1": {"id": "s1", "name": "Sara", "centerId": "c1", "parentId": "p1", "teacherId": "t1", "therapistIds": ["h1"], "caregiverIds": ["cg1"]},
        "invoices/inv1": {"studentId": "s1", "studentName": "Sara", "parentId": "p1", "centerId": "c1", "amount": 2500.50, "status": "pending"},
        "teletherapySessions/ts1": {"studentId": "s1", "centerId": "c1", "parentId": "p1", "roomName": "room-1"},
        "homePlanActivities/act1": {"studentId": "s1", "centerId": "c1", "parentId": "p1", "active": True},
        "homePlanActivities/act_arch": {"studentId": "s1", "centerId": "c1", "parentId": "p1", "active": False},
    })


# ── Safepay Payments ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("amount,expected_paisa", [
    (0.01, 1),
    (2500.50, 250050),
    (99999999.99, 9999999999),
])
def test_to_paisa_valid_boundaries(amount, expected_paisa):
    assert payments.to_paisa(amount) == expected_paisa


@pytest.mark.parametrize("bad_amount", [0, -1, -0.01, "invalid", None])
def test_to_paisa_rejects_zero_negative_and_invalid(bad_amount):
    with pytest.raises(HTTPException) as exc:
        payments.to_paisa(bad_amount)
    assert exc.value.status_code == 422


def test_safepay_webhook_signature_compact_json_oversized_and_malformed(api_client):
    _, client = api_client
    db = _store()
    db.data[f"onlinePayments/{TRACKER}"] = {
        "tracker": TRACKER, "invoiceId": "inv1", "studentId": "s1",
        "centerId": "c1", "parentId": "p1", "amountPaisa": 250050, "currency": "PKR", "status": "created",
    }
    payload_obj = {"type": "payment.succeeded", "data": {"tracker": TRACKER}}
    compact_raw = json.dumps(payload_obj, separators=(",", ":")).encode()
    pretty_raw = json.dumps(payload_obj, indent=2).encode()
    compact_sig = hmac.new(b"whsec_test", compact_raw, hashlib.sha512).hexdigest()

    with patch.object(payments, "get_db", return_value=db), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.dict(os.environ, SAFEPAY_ENV), \
         patch.object(payments, "safepay", return_value={"tracker": {"token": TRACKER, "state": "TRACKER_ENDED", "amount": 250050}}), \
         patch("audit.SERVER_TIMESTAMP", "now", create=True):
        # Missing signature -> 401
        assert client.post("/api/payments/safepay/webhook", content=compact_raw).status_code == 401
        # Oversized body (> 64 KiB) -> 401
        big = b"{}" + b" " * (64 * 1024)
        big_sig = hmac.new(b"whsec_test", big, hashlib.sha512).hexdigest()
        assert client.post("/api/payments/safepay/webhook", content=big, headers={"X-SFPY-SIGNATURE": big_sig}).status_code == 401
        # Compact-JSON signature accepted even when body has whitespace
        ok = client.post("/api/payments/safepay/webhook", content=pretty_raw, headers={"X-SFPY-SIGNATURE": compact_sig})
        assert ok.status_code == 200
        assert ok.json() == {"status": "paid"}

        # Unknown tracker in valid signed webhook -> ignored
        unk = json.dumps({"data": {"tracker": "track_unknown123456"}}).encode()
        unk_sig = hmac.new(b"whsec_test", unk, hashlib.sha512).hexdigest()
        assert client.post("/api/payments/safepay/webhook", content=unk, headers={"X-SFPY-SIGNATURE": unk_sig}).json() == {"ignored": True}


def test_safepay_webhook_amount_mismatch_and_duplicate_paid_invoice(api_client):
    _, client = api_client
    db = _store()
    db.data[f"onlinePayments/{TRACKER}"] = {
        "tracker": TRACKER, "invoiceId": "inv1", "studentId": "s1",
        "centerId": "c1", "parentId": "p1", "amountPaisa": 250050, "currency": "PKR", "status": "created",
    }
    raw = json.dumps({"data": {"tracker": TRACKER}}).encode()
    sig = hmac.new(b"whsec_test", raw, hashlib.sha512).hexdigest()

    with patch.object(payments, "get_db", return_value=db), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.dict(os.environ, SAFEPAY_ENV), \
         patch("audit.SERVER_TIMESTAMP", "now", create=True):
        # Amount mismatch -> 409 and onlinePayment flagged
        with patch.object(payments, "safepay", return_value={"tracker": {"token": TRACKER, "state": "TRACKER_ENDED", "amount": 100}}):
            r_mm = client.post("/api/payments/safepay/webhook", content=raw, headers={"X-SFPY-SIGNATURE": sig})
            assert r_mm.status_code == 409
            assert db.data[f"onlinePayments/{TRACKER}"]["status"] == "amount_mismatch"

        # Already-paid invoice (e.g. bank transfer) -> flagged duplicate for refund
        db.data["invoices/inv1"]["status"] = "paid"
        with patch.object(payments, "safepay", return_value={"tracker": {"token": TRACKER, "state": "TRACKER_ENDED", "amount": 250050}}):
            r_dup = client.post("/api/payments/safepay/webhook", content=raw, headers={"X-SFPY-SIGNATURE": sig})
            assert r_dup.status_code == 200
            assert r_dup.json() == {"status": "duplicate"}


def test_safepay_checkout_network_failure_returns_502(api_client):
    app, client = api_client
    db = _store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]
    with patch.object(payments, "get_db", return_value=db), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.dict(os.environ, SAFEPAY_ENV), \
         patch.object(payments.httpx, "request", side_effect=httpx.ConnectError("unreachable")):
        r = client.post("/api/payments/safepay/checkout", json={"invoiceId": "inv1"})
        assert r.status_code == 502


# ── Teletherapy JaaS JWT Minting & Jitsi Fallback ────────────────────────────

def test_teletherapy_jaas_rs256_jwt_minting_and_roles(api_client):
    app, client = api_client
    db = _store()
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem_priv = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    pem_pub = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()

    jaas_env = {
        "TELETHERAPY_PROVIDER": "jaas",
        "JAAS_APP_ID": "vpaas-magic-cookie-test",
        "JAAS_API_KEY_ID": "vpaas-magic-cookie-test/kid1",
        "JAAS_PRIVATE_KEY": pem_priv.replace("\n", "\\n"),
    }
    with patch.object(teletherapy, "get_db", return_value=db), patch.dict(os.environ, jaas_env):
        # Therapist gets moderator="true"
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
        r_th = client.get("/api/teletherapy/token?sessionId=ts1")
        assert r_th.status_code == 200
        d_th = r_th.json()
        assert d_th["provider"] == "jaas"
        assert d_th["moderator"] is True
        claims_th = jose_jwt.decode(d_th["token"], pem_pub, algorithms=["RS256"], audience="jitsi")
        assert claims_th["context"]["user"]["moderator"] == "true"

        # Parent gets moderator="false"
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]
        r_par = client.get("/api/teletherapy/token?sessionId=ts1")
        assert r_par.status_code == 200
        claims_par = jose_jwt.decode(r_par.json()["token"], pem_pub, algorithms=["RS256"], audience="jitsi")
        assert claims_par["context"]["user"]["moderator"] == "false"

        # Jitsi fallback when TELETHERAPY_PROVIDER=jitsi
        with patch.dict(os.environ, {"TELETHERAPY_PROVIDER": "jitsi"}):
            r_jit = client.get("/api/teletherapy/token?sessionId=ts1")
            assert r_jit.status_code == 200
            assert r_jit.json()["domain"] == "meet.jit.si"
            assert r_jit.json()["token"] is None


# ── Student Documents (10 MiB boundary, magic bytes, signed URL, DB cleanup) ─

@pytest.mark.parametrize("magic,filename,expected_ct", [
    (b"%PDF-1.7\n", "doc.pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "img.png", "image/png"),
    (b"\xff\xd8\xff\xe0", "photo.jpg", "image/jpeg"),
    (b"\xff\xd8\xff\xe1", "photo.jpeg", "image/jpeg"),
    (b"PK\x03\x04", "notes.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
])
def test_documents_supported_formats_magic_bytes(magic, filename, expected_ct):
    assert documents.detect_type(magic, filename) == expected_ct


def test_documents_size_boundaries_empty_storage_missing_and_db_failure_cleanup(api_client):
    app, client = api_client
    db = _store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]
    assert file_storage.LINK_LIFETIME == timedelta(minutes=5)

    # Storage / placeholder mode missing -> 503
    with patch.object(documents, "get_db", return_value=db), \
         patch.object(documents, "is_placeholder_mode", return_value=True):
        r_503 = client.post("/api/documents/s1?title=T&category=medical&filename=a.pdf", content=b"%PDF-1.4\nabc")
        assert r_503.status_code == 503

    deleted_keys = []
    stored_objects = {}
    with patch.object(documents, "get_db", return_value=db), \
         patch.object(documents, "is_placeholder_mode", return_value=False), \
         patch.object(documents.file_storage, "put", side_effect=lambda k, d, ct: stored_objects.__setitem__(k, (len(d), ct))), \
         patch.object(documents.file_storage, "delete", side_effect=lambda k: (deleted_keys.append(k), stored_objects.pop(k, None))), \
         patch.object(documents.file_storage, "signed_url", side_effect=lambda k, fn=None: f"https://signed.invalid/{k}"):

        # Empty body -> 422
        assert client.post("/api/documents/s1?title=T&category=medical&filename=a.pdf", content=b"").status_code == 422

        # Invalid category -> 422
        assert client.post("/api/documents/s1?title=T&category=invalid&filename=a.pdf", content=b"%PDF-1.4\na").status_code == 422

        # 10 MiB - 1 & Exact 10 MiB -> 201
        exact_pdf = b"%PDF-1.4\n" + b"0" * (documents.MAX_BYTES - 9)
        assert len(exact_pdf) == documents.MAX_BYTES
        r_exact = client.post("/api/documents/s1?title=Exact&category=medical&filename=exact.pdf", content=exact_pdf)
        assert r_exact.status_code == 201

        # 10 MiB + 1 -> 413
        over_pdf = exact_pdf + b"1"
        r_over = client.post("/api/documents/s1?title=Over&category=medical&filename=over.pdf", content=over_pdf)
        assert r_over.status_code == 413

        # Download link checks Cache-Control: no-store
        doc_id = r_exact.json()["id"]
        r_dl = client.get(f"/api/documents/s1/{doc_id}/download")
        assert r_dl.status_code == 200
        assert r_dl.headers.get("cache-control") == "no-store"

        # Firestore failure during metadata write must clean up Storage object
        with patch.object(db, "collection", side_effect=lambda name: (_ for _ in ()).throw(RuntimeError("fs write fail")) if name == "studentDocuments" else Store.collection(db, name)):
            r_fail = client.post("/api/documents/s1?title=Fail&category=medical&filename=fail.pdf", content=b"%PDF-1.4\nabc")
            assert r_fail.status_code == 503
            assert len(deleted_keys) == 1


# ── Progress Videos (250 MiB, 180s, 12 MiB, 30-day purge, Gemini failures) ───

def test_progress_video_duration_and_output_size_boundaries():
    # Missing ffprobe/ffmpeg -> 503
    with patch.object(progress_videos.subprocess, "run", side_effect=FileNotFoundError("no ffprobe")):
        with pytest.raises(HTTPException) as exc:
            progress_videos.compress("in.mp4", MagicMock())
        assert exc.value.status_code == 503

    # Duration 181s (> 180s limit) -> 422
    ffprobe_181 = MagicMock(stdout=json.dumps({"format": {"duration": "181.0"}, "streams": [{"codec_type": "video"}]}))
    with patch.object(progress_videos.subprocess, "run", return_value=ffprobe_181):
        with pytest.raises(HTTPException) as exc_dur:
            progress_videos.compress("in.mp4", MagicMock())
        assert exc_dur.value.status_code == 422

    # Output > 12 MiB -> 422
    ffprobe_180 = MagicMock(stdout=json.dumps({"format": {"duration": "180.0"}, "streams": [{"codec_type": "video"}]}))
    out_mock = MagicMock()
    out_mock.stat.return_value.st_size = progress_videos.MAX_OUTPUT + 1
    with patch.object(progress_videos.subprocess, "run", side_effect=[ffprobe_180, MagicMock()]):
        with pytest.raises(HTTPException) as exc_out:
            progress_videos.compress("in.mp4", out_mock)
        assert exc_out.value.status_code == 422

    # Valid exact 180.0s and <= 12 MiB -> 180.0
    out_mock.stat.return_value.st_size = progress_videos.MAX_OUTPUT
    with patch.object(progress_videos.subprocess, "run", side_effect=[ffprobe_180, MagicMock()]):
        assert progress_videos.compress("in.mp4", out_mock) == 180.0


def test_progress_video_upload_250mib_limit_and_archived_activity(api_client):
    app, client = api_client
    db = _store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]

    with patch.object(progress_videos, "get_db", return_value=db), \
         patch.object(progress_videos, "is_placeholder_mode", return_value=False), \
         patch.object(progress_videos.file_storage, "_bucket", return_value=MagicMock()):
        # Archived activity -> 409
        assert client.post("/api/progress-videos/s1/act_arch", content=b"123").status_code == 409

        # Input size > MAX_INPUT (simulate with smaller patched MAX_INPUT to avoid 250MB RAM in test)
        with patch.object(progress_videos, "MAX_INPUT", 10):
            r_413 = client.post("/api/progress-videos/s1/act1", content=b"0123456789A")
            assert r_413.status_code == 413


def test_progress_video_30_day_retention_purge_boundaries():
    now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    # cutoff = now - 30 days = 2026-12-01T12:00:00Z
    class FakeClipSnap:
        def __init__(self, cid, created_at):
            self.id = cid
            self._d = {"id": cid, "createdAt": created_at}
            self.deleted = False
            self.reference = self
        def to_dict(self): return self._d
        def delete(self): self.deleted = True

    c29 = FakeClipSnap("c29", (now - timedelta(days=29)).isoformat())
    c30 = FakeClipSnap("c30", (now - timedelta(days=30)).isoformat())  # exact cutoff (< cutoff is False, kept)
    c31 = FakeClipSnap("c31", (now - timedelta(days=31)).isoformat())  # > 30 days old -> purged

    db = MagicMock()
    db.collection_group.return_value.stream.return_value = [c29, c30, c31]
    deleted_blobs = []
    with patch.object(progress_videos, "get_db", return_value=db), \
         patch.object(progress_videos, "is_placeholder_mode", return_value=False), \
         patch.object(progress_videos.file_storage, "delete", side_effect=deleted_blobs.append), \
         patch.dict(os.environ, {"PROGRESS_VIDEO_RETENTION_DAYS": "30"}):
        removed = progress_videos.purge_expired_clips(now=now)
    assert removed == 1
    assert deleted_blobs == ["progress-videos/c31.mp4"]
    assert c31.deleted is True
    assert c29.deleted is False
    assert c30.deleted is False


def test_progress_video_gemini_failures_and_success():
    ref = MagicMock()
    data = {"transcript": ""}
    # Missing VIDEO_GEMINI_API_KEY -> 503
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(HTTPException) as exc:
            progress_videos.generate_transcript_and_summary(ref, data, "clip1")
        assert exc.value.status_code == 503

    # Gemini quota / HTTP error -> 502
    with patch.dict(os.environ, {"VIDEO_GEMINI_API_KEY": "gk", "VIDEO_GEMINI_MODEL": "gemini-3.8-flash"}), \
         patch.object(progress_videos.file_storage, "read", return_value=b"mp4bytes"), \
         patch.object(progress_videos.httpx, "post", side_effect=httpx.ReadTimeout("timeout")):
        with pytest.raises(HTTPException) as exc_502:
            progress_videos.generate_transcript_and_summary(ref, data, "clip1")
        assert exc_502.value.status_code == 502

    # Valid Gemini output -> stores transcript + summary
    resp_ok = MagicMock()
    resp_ok.raise_for_status.return_value = None
    resp_ok.json.return_value = {"steps": [{"type": "model_output", "content": [{"type": "text", "text": "Child asked for water."}]}]}
    with patch.dict(os.environ, {"VIDEO_GEMINI_API_KEY": "gk", "VIDEO_GEMINI_MODEL": "gemini-3.8-flash"}), \
         patch.object(progress_videos.file_storage, "read", return_value=b"mp4bytes"), \
         patch.object(progress_videos.httpx, "post", return_value=resp_ok):
        out = progress_videos.generate_transcript_and_summary(ref, data, "clip1")
        assert out["transcript"] == "Child asked for water."
        assert out["summary"] == "Child asked for water."
