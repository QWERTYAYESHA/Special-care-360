"""Stage 2 pytest suite: Medication Monitor, Panic Fan-out/Email, Appointment Reminders, Audit Log."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo
import os
import pytest

import audit
import appointment_reminders
import medication_monitor
import medication_schedule
import panic_delivery
import middleware.auth_middleware as auth_mw
from routers import panic as panic_router
from utils import email_util
from fake_store import Store, transactional

PKT = ZoneInfo("Asia/Karachi")


# ── Medication Schedule & Monitor (59 / 60 / 61 min grace boundaries) ────────

@pytest.mark.parametrize("minutes_late,expected_overdue", [
    (59, False),
    (60, True),
    (61, True),
])
def test_medication_grace_59_60_61_minutes(minutes_late, expected_overdue):
    sched = datetime(2026, 12, 4, 8, 0, tzinfo=PKT)
    now = sched + timedelta(minutes=minutes_late)
    assert medication_schedule.dose_is_overdue(now, sched, grace_minutes=60) is expected_overdue

    db = Store({
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1"},
        "students/s1": {"name": "Sara", "centerId": "c1", "parentId": "p1"},
        "students/s1/medicalProfile/main": {"medications": [{"id": "med1", "name": "Risperidone", "times": ["08:00"]}]},
        "systemState/medicationMonitor": {"checkedThrough": "2026-12-04T00:00:00+05:00"},
    })
    with patch.object(medication_monitor, "get_db", return_value=db), \
         patch.object(medication_monitor, "is_placeholder_mode", return_value=False), \
         patch("firebase_admin.firestore.transactional", transactional), \
         patch("firebase_admin.firestore.SERVER_TIMESTAMP", "now", create=True):
        count = medication_monitor.check_missed_medication_doses(now=now)
        expected_count = 1 if expected_overdue else 0
        assert count == expected_count
        dose_key = "students/s1/medicationAdministrations/" + medication_schedule.dose_id("s1", "med1", "2026-12-04", "08:00")
        if expected_overdue:
            assert db.data[dose_key]["status"] == "missed"
            # Repeat scan must NOT duplicate alerts
            assert medication_monitor.check_missed_medication_doses(now=now + timedelta(minutes=1)) == 0
            assert len([k for k in db.data if k.startswith("notifications/")]) == 2  # p1 + a1
        else:
            assert dose_key not in db.data


def test_medication_monitor_placeholder_mode_and_db_failure_cursor():
    db = Store({"users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"}})
    with patch.object(medication_monitor, "is_placeholder_mode", return_value=True):
        assert medication_monitor.check_missed_medication_doses() == 0

    # Firestore write failure on commit must NOT advance checkpoint cursor
    db_fail = Store({
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"},
        "students/s1": {"name": "Sara", "centerId": "c1", "parentId": "p1"},
        "students/s1/medicalProfile/main": {"medications": [{"id": "med1", "name": "Med", "times": ["08:00"]}]},
        "systemState/medicationMonitor": {"checkedThrough": "2026-12-04T00:00:00+05:00"},
    })
    db_fail.fail_commit = True
    with patch.object(medication_monitor, "get_db", return_value=db_fail), \
         patch.object(medication_monitor, "is_placeholder_mode", return_value=False), \
         patch("firebase_admin.firestore.transactional", transactional), \
         patch("firebase_admin.firestore.SERVER_TIMESTAMP", "now", create=True):
        medication_monitor.check_missed_medication_doses(now=datetime(2026, 12, 4, 10, 0, tzinfo=PKT))
    assert db_fail.data["systemState/medicationMonitor"]["checkedThrough"] == "2026-12-04T00:00:00+05:00"


# ── Panic Alert Fan-out & SMTP Email ─────────────────────────────────────────

def test_panic_endpoint_fanout_and_firestore_defer_on_failure(api_client):
    app, client = api_client
    db = Store({
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher"},
        "users/h1": {"uid": "h1", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent"},
        "students/s1": {"name": "Ali", "centerId": "c1", "parentId": "p1", "teacherId": "t1", "therapistIds": ["h1"]},
    })
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
    with patch.object(panic_router, "get_db", return_value=db), \
         patch("firebase_admin.firestore.transactional", transactional), \
         patch("firebase_admin.firestore.SERVER_TIMESTAMP", "now", create=True):
        resp = client.post("/api/panic/alert", json={
            "studentId": "s1", "centerId": "c1", "reportedBy": {"uid": "t1", "name": "Teacher"},
            "emergencyType": "Seizure", "description": "فوری مدد 🆘", "location": "Classroom 1",
        })
        assert resp.status_code == 200
        body = resp.json()
        assert body["deliveryStatus"] == "delivered"
        assert body["staffNotified"] == 3  # a1, h1, p1 (reporter t1 excluded)

        # Resolve as admin
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/a1"]
        r_res = client.put(f"/api/panic/alerts/{body['id']}/resolve", json={"resolvedBy": "a1"})
        assert r_res.status_code == 200
        assert db.data[f"panicAlerts/{body['id']}"]["status"] == "resolved"

    # Parent cannot trigger panic alert
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/p1"]
    with patch.object(panic_router, "get_db", return_value=db):
        assert client.post("/api/panic/alert", json={
            "studentId": "s1", "centerId": "c1", "reportedBy": {"uid": "p1"}, "emergencyType": "Other", "location": "Room",
        }).status_code == 403


def test_panic_email_missing_smtp_failure_and_html_escaping():
    alert = {
        "centerId": "c1", "emergencyType": "<script>alert(1)</script>",
        "location": "Room 2", "description": "ہنگامی صورتحال 🚨",
        "reportedBy": {"name": "<b>Ms. Sana</b>"}, "timestamp": "2026-12-04T10:00:00Z",
    }
    # Missing SMTP -> False
    with patch.dict(os.environ, {}, clear=True):
        assert email_util.send_panic_email_alert(alert) is False

    db = Store({"users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "email": "admin@sc360.com"}})
    smtp_env = {"SMTP_HOST": "smtp.invalid", "SMTP_PORT": "587", "SMTP_USER": "u", "SMTP_PASSWORD": "p"}
    with patch.dict(os.environ, smtp_env, clear=True), patch.object(email_util, "get_db", return_value=db):
        # SMTP failure -> False (swallowed cleanly)
        with patch("smtplib.SMTP", side_effect=OSError("connection refused")):
            assert email_util.send_panic_email_alert(alert) is False

        # Mocked SMTP success -> HTML escaped (decode MIME base64 HTML part)
        mock_server = MagicMock()
        with patch("smtplib.SMTP", return_value=mock_server):
            import email as py_email
            assert email_util.send_panic_email_alert(alert) is True
            sent_raw = mock_server.sendmail.call_args[0][2]
            parsed = py_email.message_from_string(sent_raw)
            html_parts = [
                p.get_payload(decode=True).decode("utf-8")
                for p in parsed.walk()
                if p.get_content_type() == "text/html"
            ]
            assert html_parts
            html_body = html_parts[0]
            assert "<script>alert(1)</script>" not in html_body
            assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_body
            assert "&lt;b&gt;Ms. Sana&lt;/b&gt;" in html_body
            assert "ہنگامی صورتحال" in html_body


# ── Appointment Reminders (24h-1m / 24h / 24h+1m & 1h-1m / 1h / 1h+1m) ────────

@pytest.mark.parametrize("lead_minutes,expected_window", [
    (24 * 60 + 1, None),   # 24h + 1 min -> too early
    (24 * 60, "24h"),      # 24h exact
    (24 * 60 - 1, "24h"),  # 24h - 1 min
    (60 + 1, "24h"),       # 1h + 1 min -> 24h window
    (60, "1h"),            # 1h exact
    (59, "1h"),            # 1h - 1 min
    (0, None),             # at start time -> past/due
    (-10, None),           # past session
])
def test_appointment_reminder_window_boundaries(lead_minutes, expected_window):
    now = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    start = now + timedelta(minutes=lead_minutes)
    sessions = [("sess1", {
        "status": "scheduled", "scheduledAt": start.isoformat(),
        "studentId": "s1", "centerId": "c1", "parentId": "p1", "therapistId": "h1",
    })]
    due = appointment_reminders.due_reminders("teletherapySessions", sessions, now)
    if expected_window is None:
        assert due == []
    else:
        assert len(due) == 1
        assert due[0].window == expected_window


def test_appointment_reminders_send_once_and_reschedule():
    now = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)
    start = now + timedelta(hours=23)
    db = Store({
        "students/s1": {"name": "Ali", "centerId": "c1", "parentId": "p1", "caregiverIds": ["cg1", "cg2"]},
        "teletherapySessions/t1": {
            "status": "scheduled", "scheduledAt": start.isoformat(),
            "studentId": "s1", "studentName": "Ali", "centerId": "c1", "parentId": "p1", "therapistId": "h1",
        },
        # Linked therapySession must be skipped so one session doesn't double-remind
        "therapySessions/linked1": {
            "status": "Scheduled", "scheduledAt": start.isoformat(), "teletherapySessionId": "t1",
            "studentId": "s1", "centerId": "c1", "parentId": "p1", "therapistId": "h1",
        },
    })
    with patch("firebase_admin.firestore.SERVER_TIMESTAMP", "now", create=True):
        assert appointment_reminders.send_appointment_reminders(db=db, now=now) == 1
        # parent + therapist; stale caregiverIds from the retired role are ignored
        notifs = [v for k, v in db.data.items() if k.startswith("notifications/")]
        assert {n["recipientId"] for n in notifs} == {"p1", "h1"}
        # Repeat scan sends nothing (marker already exists)
        assert appointment_reminders.send_appointment_reminders(db=db, now=now + timedelta(minutes=5)) == 0
        # Rescheduled session produces a new reminder
        db.data["teletherapySessions/t1"]["scheduledAt"] = (now + timedelta(hours=22)).isoformat()
        assert appointment_reminders.send_appointment_reminders(db=db, now=now + timedelta(minutes=5)) == 1


# ── Audit Log ────────────────────────────────────────────────────────────────

def test_audit_record_truncation_and_failure_tolerance():
    db = Store()
    user = {"uid": "h1", "role": "therapist", "name": "Dr. Sana", "centerId": "c1"}
    audit.record_audit(db, user, "x" * 120, "document", "d1", "s1", "y" * 700)
    entries = [v for k, v in db.data.items() if k.startswith("auditLogs/")]
    assert len(entries) == 1
    assert entries[0]["source"] == "api"
    assert len(entries[0]["action"]) == 80
    assert len(entries[0]["summary"]) == 500

    # Failure must never raise
    broken_db = MagicMock()
    broken_db.collection.side_effect = RuntimeError("firestore down")
    audit.record_audit(broken_db, user, "doc.view", "student", "s1")
