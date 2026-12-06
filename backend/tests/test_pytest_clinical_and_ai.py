"""Stage 2 pytest suite: Daily Care, ABC Tracker, AI Insights (incl. BUG-07), Regression, Therapy."""

import json
import os
import uuid
from unittest.mock import AsyncMock, patch
import httpx
import pytest

import middleware.auth_middleware as auth_mw
from routers import abc_tracker, ai_insights, daily_care, regression, therapy_sessions, therapy_timeline
from fake_store import Collection, Store, transactional


def _clinical_store():
    return Store({
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher"},
        "users/h1": {"uid": "h1", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent"},
        "students/s1": {
            "id": "s1", "name": "Bilal", "dob": "2019-06-15", "diagnosis": "ASD",
            "centerId": "c1", "parentId": "p1", "teacherId": "t1", "therapistIds": ["h1"],
        },
        "students/s1/medicalProfile/main": {"allergies": [], "medications": []},
        "students/s1/carePlan/main": {
            "goals": [{"id": "g_active", "title": "Request water"}],
            "achievedGoals": [{"id": "g_mastered", "title": "Eye contact", "achievedAt": "2026-06-01"}],
            "version": 1,
        },
        "students/s_empty": {
            "id": "s_empty", "name": "Empty Child", "dob": "2020-01-01", "diagnosis": "",
            "centerId": "c1", "parentId": "p1", "teacherId": "t1", "therapistIds": ["h1"],
        },
        "students/s_empty/carePlan/main": {"goals": [], "achievedGoals": []},
    })


# ── Daily Care Journal ───────────────────────────────────────────────────────

@pytest.mark.parametrize("date_str", ["2025-01-15", "2026-12-04", "2027-03-01"])
def test_daily_care_past_today_future_urdu_emoji_and_duplicate_overwrite(api_client, date_str):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
    payload = {
        "studentId": "s1",
        "date": date_str,
        "meals": {"lunch": {"ate": "Full", "notes": "آج کھانا اچھا کھایا 🍲"}},
        "hygiene": {"handsWashed": True},
        "moodTimeline": [{"slot": "10:00", "mood": "Happy 😊"}],
        "physicalActivity": "Moderate",
        "teacherNotes": "بہت اچھی کارکردگی " + ("x" * 2000),
        "submittedBy": "spoofed_uid",
    }
    with patch.object(daily_care, "get_db", return_value=db):
        r1 = client.post("/api/daily-care", json=payload)
        assert r1.status_code == 200
        # Duplicate same date overwrites cleanly & stamps real actor uid
        payload["teacherNotes"] = "Updated note"
        r2 = client.post("/api/daily-care", json=payload)
        assert r2.status_code == 200
        saved = db.data[f"dailyCareJournals/{date_str}_s1"]
        assert saved["submittedBy"] == "t1"
        assert saved["teacherNotes"] == "Updated note"
        assert client.get(f"/api/daily-care/s1/journal/{date_str}").status_code == 200
        assert client.get(f"/api/daily-care/s1/{date_str}").status_code == 200


def test_daily_care_no_history_missing_date_and_notification_failure_tolerant(api_client):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
    with patch.object(daily_care, "get_db", return_value=db):
        assert client.get("/api/daily-care/s_empty/history").json() == []
        assert client.get("/api/daily-care/s1/journal/2099-01-01").status_code == 404

        # Notification failure must not block journal submission
        orig_collection = db.collection
        def fail_notif(name):
            col = orig_collection(name)
            if name == "notifications":
                col.add = lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("notif down"))
            return col
        with patch.object(db, "collection", side_effect=fail_notif):
            resp = client.post("/api/daily-care", json={
                "studentId": "s1", "date": "2026-12-04", "meals": {}, "hygiene": {},
                "moodTimeline": [], "physicalActivity": "High", "submittedBy": "t1",
            })
            assert resp.status_code == 200


# ── ABC Tracker & AI Insights (including BUG-07) ─────────────────────────────

def _seed_abc(db, count: int):
    for i in range(count):
        db.data[f"abcIncidents/inc_{i}"] = {
            "id": f"inc_{i}", "studentId": "s1", "centerId": "c1", "parentId": "p1",
            "loggedBy": "t1", "timestamp": f"2026-12-01T0{9 + (i % 3)}:15:00Z",
            "antecedent": {"text": "Loud noise", "tags": ["noise", "noise"]},
            "behavior": {"text": "Covering ears", "tags": ["ear-cover"]},
            "consequence": {"text": "Quiet break", "tags": ["break"]},
            "severity": 4, "durationMinutes": 5, "location": "Classroom 1",
            "sensoryFactors": ["Auditory"],
        }


def test_abc_patterns_heatmap_empty_and_populated(api_client):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
    with patch.object(abc_tracker, "get_db", return_value=db):
        empty_pat = client.get("/api/abc/patterns/s_empty").json()
        assert empty_pat["totalIncidents"] == 0
        assert empty_pat["avgSeverity"] == 0

        _seed_abc(db, 5)
        pat = client.get("/api/abc/patterns/s1").json()
        assert pat["totalIncidents"] == 5
        assert pat["topAntecedents"][0] == {"tag": "noise", "count": 5}  # unique per incident
        assert pat["avgSeverity"] == 4.0

        heatmap = client.get("/api/abc/heatmap/s1").json()
        assert len(heatmap) == 35


def test_ai_abc_under_5_incidents_and_bug07_missing_gemini_key(api_client):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
    _seed_abc(db, 4)
    with patch.object(ai_insights, "get_db", return_value=db):
        r4 = client.get("/ai-insights/abc/s1")
        assert r4.status_code == 200
        assert "at least 5 logged ABC incidents" in r4.json()["report"]

    # BUG-07: >=5 incidents with COHERE_API_KEY set but GEMINI_API_KEY missing used to return 503
    # even though the endpoint calls Cohere, never Gemini. Fixed on main: a Cohere-only setup is
    # accepted. Updated at merge to assert the fix (and the provider call is mocked, so no network).
    _seed_abc(db, 5)
    with patch.object(ai_insights, "get_db", return_value=db), \
         patch.dict(os.environ, {"COHERE_API_KEY": "cohere-only"}, clear=True), \
         patch.object(ai_insights, "request_cohere", new_callable=AsyncMock,
                      side_effect=httpx.ConnectError("offline in test")) as cohere:
        r_bug07 = client.get("/ai-insights/abc/s1")
        assert r_bug07.status_code != 503, "BUG-07 regressed: Cohere-only configuration refused"
        assert r_bug07.status_code == 200
        assert cohere.await_count >= 1


def test_ai_abc_and_iep_mocked_provider_failures_and_empty_student(api_client):
    app, client = api_client
    db = _clinical_store()
    _seed_abc(db, 5)
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]

    with patch.object(ai_insights, "get_db", return_value=db), \
         patch.dict(os.environ, {"GEMINI_API_KEY": "g-key", "COHERE_API_KEY": "c-key"}, clear=True):
        # Timeout / 429 quota error on ABC -> factual recorded summary fallback
        with patch.object(ai_insights, "request_cohere", new_callable=AsyncMock, side_effect=httpx.HTTPStatusError("429", request=None, response=httpx.Response(429))):
            r_abc_fb = client.get("/ai-insights/abc/s1")
            assert r_abc_fb.status_code == 200
            assert "5" in r_abc_fb.json()["report"]

        # Empty student on IEP -> sufficientData=False
        r_empty_iep = client.post("/ai-insights/iep/s_empty")
        assert r_empty_iep.status_code == 200
        assert r_empty_iep.json()["sufficientData"] is False
        assert r_empty_iep.json()["goals"] == []

        # Malformed JSON from Cohere on IEP. Updated at merge: main deliberately discards output that
        # fails its safety checks (502) instead of substituting baseline goals the AI did not write.
        with patch.object(ai_insights, "request_cohere", new_callable=AsyncMock, return_value={"text": "NOT VALID JSON {{{"}):
            r_malformed = client.post("/ai-insights/iep/s1")
            assert r_malformed.status_code == 502
            assert "goals" not in r_malformed.json()

        # Next-goal with empty achieved_goal + Cohere timeout -> expect graceful fallback or 502/503 (not raw 500)
        with patch.object(ai_insights, "request_cohere", new_callable=AsyncMock, side_effect=RuntimeError("timeout")):
            # Updated at merge: main identifies the achieved goal by id (goalId) instead of a free-form
            # body, so the empty-goal case is a 422 and the outage case uses the seeded achieved goal.
            r_empty_goal = client.post("/ai-insights/iep/s1/next-goal", json={"achieved_goal": {}})
            assert r_empty_goal.status_code == 422
            r_next = client.post("/ai-insights/iep/s1/next-goal", json={"goalId": "g_mastered"})
            assert r_next.status_code in (200, 502, 503), f"Raw 500 on AI outage: {r_next.text}"


# ── Progress & Regression Mastery Boundaries ─────────────────────────────────

@pytest.mark.parametrize("percent,status,expected_code,expect_alert", [
    (-1, "Failed/Declined", 422, False),
    (101, "Achieved", 422, False),
    (0, "Failed/Declined", 200, True),
    (39, "Failed/Declined", 200, True),
    (39, "In Progress", 422, False),
    (40, "In Progress", 200, True),
    (40, "Failed/Declined", 422, False),
    (79, "In Progress", 200, True),
    (79, "Achieved", 422, False),
    (80, "Achieved", 200, False),
    (81, "Achieved", 200, False),
    (100, "Achieved", 200, False),
])
def test_regression_mastery_percentage_boundaries(api_client, percent, status, expected_code, expect_alert):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
    with patch.object(regression, "get_db", return_value=db), \
         patch("firebase_admin.firestore.transactional", transactional):
        resp = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_mastered", "centerId": "c1",
            "requestId": uuid.uuid4().hex, "observedStatus": status, "masteryPercent": percent,
            "notes": "بچہ کوشش کر رہا ہے 📊",
        })
    assert resp.status_code == expected_code, resp.text
    if expected_code == 200:
        assert resp.json()["alertCreated"] is expect_alert


def test_regression_consecutive_escalation_recovery_and_post_resolve_episode(api_client):
    app, client = api_client
    db = _clinical_store()
    with patch.object(regression, "get_db", return_value=db), \
         patch("firebase_admin.firestore.transactional", transactional):
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
        req1 = uuid.uuid4().hex
        r1 = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_mastered", "centerId": "c1",
            "requestId": req1, "observedStatus": "In Progress", "masteryPercent": 79,
        })
        assert r1.status_code == 200
        assert r1.json()["alertLevel"] == "Monitoring"

        # Retry identical requestId with changed payload -> 409
        r1_conflict = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_mastered", "centerId": "c1",
            "requestId": req1, "observedStatus": "In Progress", "masteryPercent": 60,
        })
        assert r1_conflict.status_code == 409

        # Second consecutive drop -> Regression Warning + therapist notification
        r2 = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_mastered", "centerId": "c1",
            "requestId": uuid.uuid4().hex, "observedStatus": "Failed/Declined", "masteryPercent": 39,
        })
        assert r2.status_code == 200
        assert r2.json()["alertLevel"] == "Regression Warning"
        alert_id = r2.json()["alert"]["id"]

        # Resolve alert as therapist, then drop again -> fresh episode (Monitoring)
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
        res = client.post("/api/regression/resolve", json={"alertId": alert_id})
        assert res.status_code == 200

        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
        r3 = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_mastered", "centerId": "c1",
            "requestId": uuid.uuid4().hex, "observedStatus": "In Progress", "masteryPercent": 70,
        })
        assert r3.status_code == 200
        assert r3.json()["alertLevel"] == "Monitoring"
        assert r3.json()["alert"]["id"] != alert_id

        # Active (unmastered) goal never raises regression alert
        r_active = client.post("/api/regression/observations", json={
            "studentId": "s1", "goalId": "g_active", "centerId": "c1",
            "requestId": uuid.uuid4().hex, "observedStatus": "Failed/Declined", "masteryPercent": 10,
        })
        assert r_active.status_code == 200
        assert r_active.json()["alertCreated"] is False


# ── Therapy Sessions & Timeline Boundaries ───────────────────────────────────

@pytest.mark.parametrize("duration,expected_code", [(0, 422), (1, 201), (240, 201), (241, 422)])
def test_therapy_session_duration_boundaries(api_client, duration, expected_code):
    app, client = api_client
    db = _clinical_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
    with patch.object(therapy_sessions, "get_db", return_value=db), \
         patch("google.cloud.firestore.SERVER_TIMESTAMP", "now", create=True):
        resp = client.post("/api/therapy-sessions", json={
            "studentId": "s1", "studentName": "Bilal", "therapistId": "h1", "therapistName": "Therapist",
            "title": "Speech", "sessionType": "in-person", "scheduledAt": "2026-12-10T10:00:00Z",
            "durationMinutes": duration, "centerId": "c1", "parentId": "p1",
        })
    assert resp.status_code == expected_code, resp.text


def test_therapy_session_update_zero_duration_rejected(api_client):
    """Boundary check: updating durationMinutes to 0 should return 422, not silently default to 45."""
    app, client = api_client
    db = _clinical_store()
    db.data["therapySessions/sess1"] = {
        "id": "sess1", "studentId": "s1", "therapistId": "h1", "centerId": "c1",
        "scheduledAt": "2026-12-10T10:00:00Z", "durationMinutes": 60, "status": "scheduled",
    }
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
    with patch.object(therapy_sessions, "get_db", return_value=db), \
         patch("google.cloud.firestore.SERVER_TIMESTAMP", "now", create=True):
        resp = client.put("/api/therapy-sessions/sess1", json={"durationMinutes": 0})
    assert resp.status_code == 422, f"Expected 422 for durationMinutes=0, got {resp.status_code}: {resp.text}"


def test_therapy_timeline_conflict_and_invalid_time_order(api_client):
    app, client = api_client
    db = _clinical_store()
    db.data["therapySessions/existing"] = {
        "id": "existing", "studentId": "s1", "therapistId": "h1", "centerId": "c1",
        "date": "2026-12-15", "startTime": "10:00", "endTime": "11:00", "status": "Scheduled",
    }
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
    with patch.object(therapy_timeline, "get_db", return_value=db), \
         patch.object(Collection, "get", Collection.stream, create=True):
        # End <= Start -> 422
        bad = client.post("/api/therapy-timeline/check-conflict", json={
            "centerId": "c1", "therapistId": "h1", "studentId": "s1",
            "date": "2026-12-15", "startTime": "12:00", "endTime": "12:00",
        })
        assert bad.status_code == 422

        # Adjacent 11:00-12:00 -> no conflict
        adj = client.post("/api/therapy-timeline/check-conflict", json={
            "centerId": "c1", "therapistId": "h1", "studentId": "s1",
            "date": "2026-12-15", "startTime": "11:00", "endTime": "12:00",
        })
        assert adj.status_code == 200
        assert adj.json()["hasConflict"] is False

        # Overlapping 10:59-11:30 -> conflict
        ov = client.post("/api/therapy-timeline/check-conflict", json={
            "centerId": "c1", "therapistId": "h1", "studentId": "s1",
            "date": "2026-12-15", "startTime": "10:59", "endTime": "11:30",
        })
        assert ov.status_code == 200
        assert ov.json()["hasConflict"] is True
