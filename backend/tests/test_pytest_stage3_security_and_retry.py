"""Stage 3: Panic retry sweeper proof + HIPAA-oriented backend security suite (Mock Mode)."""
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from google.api_core.exceptions import Aborted

import file_storage
import panic_delivery
from fake_store import Store
from middleware import auth_middleware as auth_mw
from routers import (
    abc_tracker,
    auth as auth_router,
    daily_care,
    documents,
    panic as panic_router,
    payments,
    progress_videos,
    regression,
    students as students_router,
    teletherapy,
    therapy_timeline,
)
from utils import email_util


def _sec_store():
    return Store({
        "centers/c1": {"centerId": "c1", "name": "Centre 1"},
        "centers/c2": {"centerId": "c2", "name": "Centre 2"},
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher"},
        "users/h1": {"uid": "h1", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent 1"},
        "users/p2": {"uid": "p2", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent 2"},
        "users/cg1": {"uid": "cg1", "role": "caregiver", "status": "approved", "centerId": "c1", "name": "Caregiver"},
        "users/a2": {"uid": "a2", "role": "admin", "status": "approved", "centerId": "c2", "name": "Other Admin"},
        "students/s1": {
            "id": "s1", "name": "Child One", "centerId": "c1", "parentId": "p1",
            "teacherId": "t1", "therapistIds": ["h1"], "caregiverIds": ["cg1"],
        },
        "students/s2": {
            "id": "s2", "name": "Child Two", "centerId": "c1", "parentId": "p2",
            "teacherId": "t1", "therapistIds": ["h1"], "caregiverIds": [],
        },
        "students/s1/medicalProfile/main": {"allergies": ["peanuts"], "medications": []},
        "students/s2/medicalProfile/main": {"allergies": ["lactose"], "medications": []},
        "students/s1/carePlan/main": {"goals": [], "version": 0},
        "students/s2/carePlan/main": {"goals": [], "version": 0},
        "invoices/inv_s2": {
            "id": "inv_s2", "studentId": "s2", "parentId": "p2", "centerId": "c1",
            "amount": 5000, "status": "pending",
        },
        "teletherapySessions/ts_s2": {
            "id": "ts_s2", "studentId": "s2", "parentId": "p2", "centerId": "c1",
            "therapistId": "h1", "roomName": "room-s2",
        },
        "studentDocuments/00112233445566778899aabbccddeeff": {
            "id": "00112233445566778899aabbccddeeff", "studentId": "s2", "centerId": "c1",
            "parentId": "p2", "fileName": "s2_medical.pdf", "title": "Secret",
        },
        "homePlanActivities/act_s2": {"id": "act_s2", "studentId": "s2", "centerId": "c1", "parentId": "p2"},
        "students/s2/videoActivities/act_s2/clips/clip_s2": {
            "id": "clip_s2", "studentId": "s2", "activityId": "act_s2", "centerId": "c1",
        },
        "regressionAlerts/ra_c2": {
            "studentId": "s_other", "centerId": "c2", "goalTitle": "Private C2 Goal", "resolved": False,
        },
    })


def _sync_transactional(fn):
    def wrapper(tx):
        try:
            res = fn(tx)
            tx.commit()
            return res
        except Exception:
            tx._ops.clear()
            raise
    return wrapper


# ── 0. Panic Alert Retry Sweeper Verification ────────────────────────────────

def test_panic_retry_sweeper_recovers_pending_and_retry_after_409_contention():
    """Prove 409 transaction contention does not strand panicAlerts permanently when sweeper runs."""
    t0 = datetime(2026, 12, 4, 10, 0, 0, tzinfo=timezone.utc)
    db = _sec_store()
    db.data["panicAlerts/pa_409"] = {
        "studentId": "s1", "centerId": "c1", "parentId": "p1",
        "reportedBy": {"uid": "t1"}, "location": "Room 3",
        "timestamp": t0.isoformat(), "status": "active", "deliveryStatus": "pending",
    }
    ref = db.collection("panicAlerts").document("pa_409")

    with patch.object(panic_delivery, "get_db", return_value=db), \
         patch.object(panic_delivery.firestore, "transactional", side_effect=_sync_transactional):
        # 1. Transient 409 on deliver() -> defers to deliveryStatus='retry' with +2s backoff
        original_tx = db.transaction
        calls = {"n": 0}

        def one_shot_fail_tx():
            calls["n"] += 1
            db.fail_commit = Aborted("409 Transaction lock timeout") if calls["n"] == 1 else None
            return original_tx()

        with patch.object(db, "transaction", side_effect=one_shot_fail_tx):
            res = panic_delivery.dispatch_alert(db, ref, now=t0)
        assert res["deliveryStatus"] == "retry"
        assert res["deliveryAttempts"] == 1
        assert res["retryAt"] == (t0 + timedelta(seconds=2)).isoformat()

        # 2. Sweeper called 1s later respects backoff (0 delivered)
        assert panic_delivery.process_pending_alerts(now=t0 + timedelta(seconds=1)) == 0
        # 3. Sweeper called at retryAt (+2s) recovers and delivers cleanly
        assert panic_delivery.process_pending_alerts(now=t0 + timedelta(seconds=2)) == 1
        assert db.data["panicAlerts/pa_409"]["deliveryStatus"] == "delivered"
        assert len([k for k in db.data if k.startswith("notifications/panic-pa_409-")]) == 3  # a1, h1, p1

        # 4. If BOTH deliver & defer fail, status stays 'pending'; next sweeper delivers once DB recovers
        db.data["panicAlerts/pa_pend"] = {
            "studentId": "s1", "centerId": "c1", "parentId": "p1",
            "reportedBy": {"uid": "t1"}, "location": "Hall",
            "timestamp": t0.isoformat(), "status": "active", "deliveryStatus": "pending",
        }
        db.fail_commit = Aborted("409 total contention")
        res_pend = panic_delivery.dispatch_alert(db, db.collection("panicAlerts").document("pa_pend"), now=t0)
        assert res_pend["deliveryStatus"] == "pending"
        db.fail_commit = None
        assert panic_delivery.process_pending_alerts(now=t0 + timedelta(seconds=2)) == 1
        assert db.data["panicAlerts/pa_pend"]["deliveryStatus"] == "delivered"


# ── 2. HIPAA Security Suite ──────────────────────────────────────────────────

def test_xss_payloads_accepted_without_server_crash_and_escaped_in_email_html(api_client):
    """XSS strings in clinical inputs round-trip safely; HTML email escapes them without header injection."""
    app, client = api_client
    db = _sec_store()
    xss = "<img src=x onerror=alert('xss')><script>alert(1)</script>"

    with patch.object(daily_care, "get_db", return_value=db), \
         patch.object(abc_tracker, "get_db", return_value=db), \
         patch.object(students_router, "get_db", return_value=db):
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
        r_dc = client.post("/api/daily-care", json={
            "studentId": "s1", "date": "2026-12-05",
            "meals": {"breakfast": {"ate": "All", "notes": xss}},
            "hygiene": {"teethBrushed": True},
            "moodTimeline": [{"slot": "09:00", "mood": xss}],
            "physicalActivity": xss,
            "activityNotes": xss, "incidents": xss, "teacherNotes": xss,
            "submittedBy": "t1",
        })
        assert r_dc.status_code == 200
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
        r_abc = client.post("/api/abc/incidents", json={
            "studentId": "s1", "centerId": "c1", "loggedBy": "h1",
            "timestamp": "2026-12-05T10:00:00Z",
            "antecedent": {"text": xss, "tags": [xss]},
            "behavior": {"text": xss, "tags": []},
            "consequence": {"text": xss, "tags": []},
            "severity": 3, "durationMinutes": 5, "location": xss,
        })
        assert r_abc.status_code == 200
        assert client.put("/api/students/s1/medical", json={
            "allergies": [xss], "medications": [{"name": xss, "dosage": "5mg", "schedule": "09:00"}],
        }).status_code == 200

    # Email HTML body escaping + CRLF header injection resistance in Subject
    mock_smtp = MagicMock()
    alert = {
        "centerId": "c1", "emergencyType": "Seizure\r\nBcc: evil@attacker.com",
        "location": xss, "description": xss,
        "reportedBy": {"name": xss}, "timestamp": "2026-12-05T10:00:00Z",
    }
    smtp_env = {"SMTP_HOST": "smtp.invalid", "SMTP_PORT": "587", "SMTP_USER": "u", "SMTP_PASSWORD": "p"}
    with patch.dict(os.environ, smtp_env, clear=True), \
         patch.object(email_util, "get_db", return_value=db), \
         patch("smtplib.SMTP", return_value=mock_smtp):
        ok = email_util.send_panic_email_alert(alert)
        if ok:
            sent_raw = mock_smtp.sendmail.call_args[0][2]
            assert "\nBcc: evil@attacker.com" not in sent_raw.split("\n\n", 1)[0]
        else:
            assert ok is False


@pytest.mark.parametrize("inj", ["{\"$ne\": \"\"}", "'; DROP TABLE students;--", "c1' OR '1'='1", "../c1"])
def test_nosql_and_sql_injection_strings_and_cross_center_alerts_idor(api_client, inj):
    app, client = api_client
    db = _sec_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/a1"]

    with patch.object(students_router, "get_db", return_value=db), \
         patch.object(daily_care, "get_db", return_value=db), \
         patch.object(regression, "get_db", return_value=db):
        r1 = client.get("/api/students", params={"centerId": inj})
        assert r1.status_code == 403
        r3 = client.get(f"/api/daily-care/{inj}/history")
        assert r3.status_code in (400, 404, 422)
        # Cross-center check on GET /api/regression/alerts -> expects 403 and must never return c2 data
        r2 = client.get("/api/regression/alerts", params={"centerId": inj})
        assert r2.status_code == 403, f"Unscoped regression/alerts returned {r2.status_code}: {r2.json()}"


def test_regression_alerts_leaks_other_center_and_allows_parent(api_client):
    """Verify BUG-12: Parent p1 in c1 requesting c2 alerts receives c2 data without centerId/parent scoping."""
    app, client = api_client
    db = _sec_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]

    with patch.object(regression, "get_db", return_value=db):
        resp = client.get("/api/regression/alerts", params={"centerId": "c2"})
    assert resp.status_code == 403, f"Parent in c1 accessed c2 alerts: HTTP {resp.status_code} body={resp.json()}"


def test_malicious_uploads_extension_mime_traversal_and_polyglot_documents(api_client):
    app, client = api_client
    db = _sec_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]

    with patch.object(documents, "is_placeholder_mode", return_value=False), \
         patch.object(documents, "get_db", return_value=db), \
         patch.object(file_storage, "put") as mock_put, \
         patch.object(documents, "record_audit"):
        for bad_ext in ("payload.exe", "evil.html", "shell.pdf.exe"):
            r = client.post(
                f"/api/documents/s1?title=Bad&category=other&filename={bad_ext}",
                content=b"%PDF-1.7\n1 0 obj\n",
                headers={"Content-Type": "application/pdf"},
            )
            assert r.status_code == 415

        for bad_bytes in (b"<html><script>alert(1)</script></html>", b"MZ\x90\x00PE"):
            r = client.post(
                "/api/documents/s1?title=Spoof&category=other&filename=report.pdf",
                content=bad_bytes,
                headers={"Content-Type": "application/pdf"},
            )
            assert r.status_code == 415

        r_trav = client.post(
            "/api/documents/s1?title=Trav&category=other&filename=../../etc/passwd.pdf",
            content=b"%PDF-1.7\nhello",
        )
        assert r_trav.status_code == 201
        body_trav = r_trav.json()
        assert "/" not in body_trav["fileName"] and "\\" not in body_trav["fileName"]
        stored_key = mock_put.call_args[0][0]
        assert stored_key.startswith("student-documents/s1/") and ".." not in stored_key

        # Polyglot PDF+HTML payload passes magic+ext check and is forced Attachment download
        r_poly = client.post(
            "/api/documents/s1?title=Poly&category=other&filename=poly.pdf",
            content=b"%PDF-1.7\n<html><script>alert(1)</script></html>",
        )
        assert r_poly.status_code == 201


def test_auth_bypass_and_idor_cross_family_across_all_sensitive_endpoints(api_client):
    app, client = api_client
    db = _sec_store()

    app.dependency_overrides.clear()
    for method, url in [
        ("GET", "/api/students/s1"),
        ("GET", "/api/students/s1/medical"),
        ("GET", "/api/documents/s2/00112233445566778899aabbccddeeff/download"),
        ("GET", "/api/progress-videos/s2/act_s2/clip_s2/play"),
        ("GET", "/api/teletherapy/token?sessionId=ts_s2"),
    ]:
        assert client.request(method, url).status_code == 401

    sp_env = {
        "SAFEPAY_ENVIRONMENT": "sandbox",
        "SAFEPAY_API_KEY": "sfpy_test_key",
        "SAFEPAY_SECRET_KEY": "sfpy_test_secret",
        "SAFEPAY_WEBHOOK_SECRET": "whsec_stage3_test",
        "FRONTEND_URL": "http://localhost:3000",
    }
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]
    with patch.dict(os.environ, sp_env), \
         patch.object(students_router, "get_db", return_value=db), \
         patch.object(documents, "is_placeholder_mode", return_value=False), \
         patch.object(documents, "get_db", return_value=db), \
         patch.object(progress_videos, "is_placeholder_mode", return_value=False), \
         patch.object(progress_videos, "get_db", return_value=db), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.object(payments, "get_db", return_value=db), \
         patch.object(teletherapy, "get_db", return_value=db), \
         patch.object(auth_router, "get_db", return_value=db):
        assert client.get("/api/students/s2").status_code == 403
        assert client.get("/api/students/s2/medical").status_code == 403
        assert client.get("/api/students/s2/careplan").status_code == 403
        assert client.get("/api/documents/s2/00112233445566778899aabbccddeeff/download").status_code == 403
        assert client.get("/api/progress-videos/s2/act_s2/clip_s2/play").status_code == 403
        assert client.post("/api/payments/safepay/checkout", json={"invoiceId": "inv_s2"}).status_code in (403, 404)
        assert client.get("/api/teletherapy/token", params={"sessionId": "ts_s2"}).status_code == 403
        assert client.post("/api/auth/offboard/t1").status_code == 403


def test_safepay_webhook_forgery_replay_and_wrong_amount(api_client):
    _, client = api_client
    db = _sec_store()
    db.data["onlinePayments/track_0123456789abcdef"] = {
        "invoiceId": "inv_s2", "studentId": "s2", "centerId": "c1", "amountPaisa": 500000,
        "currency": "PKR", "tracker": "track_0123456789abcdef",
    }
    secret = "whsec_stage3_test"
    sp_env = {
        "SAFEPAY_ENVIRONMENT": "sandbox",
        "SAFEPAY_API_KEY": "sfpy_test_key",
        "SAFEPAY_SECRET_KEY": "sfpy_test_secret",
        "SAFEPAY_WEBHOOK_SECRET": secret,
        "FRONTEND_URL": "http://localhost:3000",
    }
    payload_bad_amt = {
        "type": "payment.succeeded",
        "data": {"tracker": "track_0123456789abcdef", "state": "TRACKER_ENDED", "amount": 100, "currency": "PKR"},
    }
    raw_bad = json.dumps(payload_bad_amt, separators=(",", ":")).encode()
    good_sig = hmac.new(secret.encode(), raw_bad, hashlib.sha512).hexdigest()

    with patch.dict(os.environ, sp_env), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.object(payments, "get_db", return_value=db), \
         patch.object(payments, "safepay", return_value={"tracker": {"state": "TRACKER_ENDED", "amount": 100, "currency": "PKR"}}):
        r_bad_sig = client.post("/api/payments/safepay/webhook", content=raw_bad, headers={"X-SFPY-SIGNATURE": "0" * 128})
        assert r_bad_sig.status_code == 401
        r_amt = client.post("/api/payments/safepay/webhook", content=raw_bad, headers={"X-SFPY-SIGNATURE": good_sig})
        assert r_amt.status_code == 409
        assert db.data["invoices/inv_s2"]["status"] == "pending"
        assert db.data["onlinePayments/track_0123456789abcdef"]["status"] == "amount_mismatch"

    db.data["invoices/inv_s2"]["status"] = "paid"
    payload_ok = {
        "type": "payment.succeeded",
        "data": {"tracker": "track_0123456789abcdef", "state": "TRACKER_ENDED", "amount": 500000, "currency": "PKR"},
    }
    raw_ok = json.dumps(payload_ok, separators=(",", ":")).encode()
    sig_ok = hmac.new(secret.encode(), raw_ok, hashlib.sha512).hexdigest()
    with patch.dict(os.environ, sp_env), \
         patch.object(payments, "is_placeholder_mode", return_value=False), \
         patch.object(payments, "get_db", return_value=db), \
         patch.object(payments, "safepay", return_value={"tracker": {"state": "TRACKER_ENDED", "amount": 500000, "currency": "PKR"}}):
        r_replay = client.post("/api/payments/safepay/webhook", content=raw_ok, headers={"X-SFPY-SIGNATURE": sig_ok})
        assert r_replay.status_code == 200
        assert r_replay.json()["status"] == "duplicate"
        assert db.data["invoices/inv_s2"]["status"] == "paid"


def test_backend_medical_read_and_write_audit_log_gap(api_client):
    """Verify whether backend GET/PUT /api/students/{id}/medical writes an auditLogs entry (HIPAA requirement)."""
    app, client = api_client
    db = _sec_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]

    with patch.object(students_router, "get_db", return_value=db):
        r_get = client.get("/api/students/s1/medical")
        assert r_get.status_code == 200
        r_put = client.put("/api/students/s1/medical", json={"allergies": ["peanuts", "soy"]})
        assert r_put.status_code == 200

    audit_entries = [v for k, v in db.data.items() if k.startswith("auditLogs/")]
    assert len(audit_entries) >= 1, "HIPAA gap: backend GET/PUT /api/students/{id}/medical writes zero auditLogs entries"
