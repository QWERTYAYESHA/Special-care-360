"""Stage 2 pytest suite: Real Auth, Middleware, Student Access, Students, and Health.

Replaces the low-fidelity Stage 1 unit tests (BUG-05) by exercising the real
production routers (`routers/auth.py`, `routers/students.py`, `main.py`) and
middleware (`middleware/auth_middleware.py`, `middleware/student_access.py`)
without monkeypatching out `centerId` or approval checks.
"""

from datetime import date, timedelta
from unittest.mock import patch
import pytest
from fastapi import HTTPException

import middleware.auth_middleware as auth_mw
import middleware.student_access as student_access
from routers import auth as auth_router
from routers import students as students_router
from fake_store import Store, transactional


def _seed_store():
    return Store({
        "centers/c1": {"centerId": "c1", "name": "Center One"},
        "centers/c2": {"centerId": "c2", "name": "Center Two"},
        "users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin 1", "email": "a1@specialcare360.com"},
        "users/a2": {"uid": "a2", "role": "admin", "status": "approved", "centerId": "c2", "name": "Admin 2", "email": "a2@specialcare360.com"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher 1"},
        "users/t2": {"uid": "t2", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher 2"},
        "users/h1": {"uid": "h1", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist 1"},
        "users/h2": {"uid": "h2", "role": "therapist", "status": "approved", "centerId": "c1", "name": "Therapist 2"},
        "users/p1": {"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent 1"},
        "users/p2": {"uid": "p2", "role": "parent", "status": "approved", "centerId": "c1", "name": "Parent 2"},
        "users/cg1": {"uid": "cg1", "role": "caregiver", "status": "approved", "centerId": "c1", "name": "Caregiver 1"},
        "users/cg2": {"uid": "cg2", "role": "caregiver", "status": "approved", "centerId": "c1", "name": "Caregiver 2"},
        "users/pending1": {"uid": "pending1", "role": "teacher", "status": "pending", "centerId": "c1"},
        "users/disabled1": {"uid": "disabled1", "role": "teacher", "status": "disabled", "centerId": "c1"},
        "users/no_center": {"uid": "no_center", "role": "teacher", "status": "approved", "centerId": "   "},
        "users/forged_uid": {"uid": "someone_else", "role": "admin", "status": "approved", "centerId": "c1"},
        "students/s1": {
            "id": "s1", "name": "Ayesha", "dob": "2020-05-10", "diagnosis": "ASD",
            "centerId": "c1", "parentId": "p1", "teacherId": "t1",
            "therapistIds": ["h1"], "caregiverIds": ["cg1"], "archivedAt": None,
        },
        "students/s1/medicalProfile/main": {"allergies": ["Peanuts"], "medications": []},
        "students/s1/carePlan/main": {"goals": [{"id": "g1", "title": "Eye contact"}], "version": 0},
        "students/s_c2": {
            "id": "s_c2", "name": "Zain", "dob": "2019-01-01", "diagnosis": "ADHD",
            "centerId": "c2", "parentId": "p2", "teacherId": "t2", "therapistIds": [],
        },
    })


# ── Health & Root ────────────────────────────────────────────────────────────

def test_health_and_root_endpoints(api_client):
    _, client = api_client
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "healthy"}

    r_root = client.get("/")
    assert r_root.status_code == 200
    body = r_root.json()
    assert body["app"] == "Special Care 360 API"
    assert body["status"] == "running"
    assert isinstance(body["allowed_origins"], list)


# ── Real Auth Middleware (get_current_user, require_approved, require_role) ─

@pytest.mark.parametrize("header", [None, "", "Basic abc123", "Bearer"])
def test_protected_endpoint_rejects_missing_or_malformed_auth_header(api_client, header):
    _, client = api_client
    headers = {"Authorization": header} if header is not None else {}
    resp = client.get("/api/auth/me", headers=headers)
    assert resp.status_code == 401


def test_invalid_token_and_slash_uid_rejected_401(api_client):
    _, client = api_client
    with patch.object(auth_mw, "verify_token", side_effect=ValueError("revoked")):
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer bad"}).status_code == 401
    with patch.object(auth_mw, "verify_token", return_value={"uid": "bad/uid", "email": "x@y.com"}):
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer slash"}).status_code == 401


@pytest.mark.parametrize("uid", ["missing_user", "pending1", "disabled1", "no_center", "forged_uid"])
def test_get_current_user_rejects_unapproved_or_invalid_profiles(api_client, uid):
    _, client = api_client
    db = _seed_store()
    with patch.object(auth_mw, "get_db", return_value=db), \
         patch.object(auth_mw, "verify_token", return_value={"uid": uid, "email": f"{uid}@test.com"}):
        resp = client.get("/api/auth/me", headers={"Authorization": "Bearer valid"})
    assert resp.status_code == 403


def test_require_approved_and_require_role_enforce_real_center_and_status():
    with pytest.raises(HTTPException) as exc:
        auth_mw.require_approved({"uid": "t1", "role": "teacher", "status": "approved"})  # missing centerId
    assert exc.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        auth_mw.require_role({"uid": "p1", "role": "parent", "status": "approved", "centerId": "c1"}, ["admin"])
    assert exc2.value.status_code == 403

    # Should not raise for approved valid role
    auth_mw.require_role({"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"}, ["admin"])


# ── Real routers/auth.py ─────────────────────────────────────────────────────

def test_auth_register_and_profile_real_endpoints(api_client):
    _, client = api_client
    db = _seed_store()
    with patch.object(auth_router, "get_db", return_value=db), \
         patch.object(auth_mw, "verify_token", return_value={"uid": "new_u1", "email": "new@specialcare360.com"}):
        # Register valid teacher -> pending
        r1 = client.post("/api/auth/register", json={
            "name": "New Teacher", "email": "new@specialcare360.com",
            "password": "Password123!", "role": "teacher", "centerId": "c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r1.status_code == 200
        assert r1.json()["status"] == "pending"
        assert db.data["pending_registrations/new@specialcare360_com"]["status"] == "pending"

        # Unknown role -> 400
        r_bad_role = client.post("/api/auth/register", json={
            "name": "X", "email": "x@y.com", "password": "Password123!", "role": "superadmin", "centerId": "c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r_bad_role.status_code == 400

        # Unknown center -> 404
        r_no_ctr = client.post("/api/auth/register", json={
            "name": "X", "email": "x@y.com", "password": "Password123!", "role": "teacher", "centerId": "c_missing",
        }, headers={"Authorization": "Bearer tok"})
        assert r_no_ctr.status_code == 404

        # Path traversal centerId -> 400
        r_trav = client.post("/api/auth/register", json={
            "name": "X", "email": "x@y.com", "password": "Password123!", "role": "teacher", "centerId": "../c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r_trav.status_code == 400

        # Create profile forces pending even when requesting admin
        r_prof = client.post("/api/auth/profile", json={
            "uid": "new_u1", "name": "Attempt Admin", "role": "admin", "centerId": "c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r_prof.status_code == 200
        assert db.data["users/new_u1"]["status"] == "pending"

        # Duplicate profile -> 409
        r_dup = client.post("/api/auth/profile", json={
            "uid": "new_u1", "name": "Attempt Admin", "role": "admin", "centerId": "c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r_dup.status_code == 409

        # Forged body uid -> 403
        with patch.object(auth_mw, "verify_token", return_value={"uid": "new_u2", "email": "u2@test.com"}):
            r_forge = client.post("/api/auth/profile", json={
                "uid": "new_u1", "name": "Forge", "role": "parent", "centerId": "c1",
            }, headers={"Authorization": "Bearer tok"})
            assert r_forge.status_code == 403


def test_auth_caregiver_role_supported_in_register_and_profile(api_client):
    """SRS / firestore.rules support 5 roles including caregiver; verify backend auth router."""
    _, client = api_client
    db = _seed_store()
    with patch.object(auth_router, "get_db", return_value=db), \
         patch.object(auth_mw, "verify_token", return_value={"uid": "new_cg", "email": "cg@example.com"}):
        r_reg = client.post("/api/auth/register", json={
            "name": "Grandmother", "email": "cg@example.com",
            "password": "Password123!", "role": "caregiver", "centerId": "c1",
        }, headers={"Authorization": "Bearer tok"})
        assert r_reg.status_code == 200, f"Caregiver rejected by auth/register: {r_reg.text}"


def test_auth_me_and_offboard_real_endpoints(api_client):
    _, client = api_client
    db = _seed_store()
    with patch.object(auth_router, "get_db", return_value=db), \
         patch.object(auth_mw, "get_db", return_value=db), \
         patch.object(auth_mw, "verify_token", return_value={"uid": "a1", "email": "a1@specialcare360.com"}):
        me = client.get("/api/auth/me", headers={"Authorization": "Bearer tok"})
        assert me.status_code == 200
        assert me.json()["uid"] == "a1"

        # Self offboard -> 400
        assert client.post("/api/auth/offboard/a1", headers={"Authorization": "Bearer tok"}).status_code == 400

        # Cross-center offboard -> 403
        assert client.post("/api/auth/offboard/a2", headers={"Authorization": "Bearer tok"}).status_code == 403

        # Offboard same-center user with Firebase Auth failure -> 503 after DB disabled
        with patch("firebase_admin.auth.update_user", side_effect=RuntimeError("auth down")):
            r_503 = client.post("/api/auth/offboard/t1", headers={"Authorization": "Bearer tok"})
            assert r_503.status_code == 503
            assert db.data["users/t1"]["status"] == "disabled"


# ── Real middleware/student_access.py (NO require_approved patch!) ───────────

def test_real_student_access_enforces_center_and_roles():
    db = _seed_store()
    s1 = db.data["students/s1"]
    s_c2 = db.data["students/s_c2"]

    # Allowed in c1
    for uid in ("a1", "t1", "h1", "p1", "cg1"):
        student_access.authorize_student_data(db.data[f"users/{uid}"], s1)

    # Denied in c1 (unassigned / wrong family / unlinked caregiver / unapproved)
    for uid in ("t2", "h2", "p2", "cg2", "pending1", "disabled1", "no_center"):
        with pytest.raises(HTTPException) as exc:
            student_access.authorize_student_data(db.data[f"users/{uid}"], s1)
        assert exc.value.status_code == 403

    # Cross-center enforcement (admin from c2 accessing s1? Wait: c2 admin on s1 vs c1 non-demo admin)
    # Note: center-001/demo-center-001 have special exemptions in student_access.py:14, whereas c2 vs c3 is blocked
    s_c3 = dict(s_c2, centerId="c3")
    with pytest.raises(HTTPException) as exc_cross:
        student_access.authorize_student_data(db.data["users/a2"], s_c3)
    assert exc_cross.value.status_code == 403

    # Archived student denied even for admin
    archived = dict(s1, archivedAt="2026-10-01T00:00:00Z")
    with pytest.raises(HTTPException) as exc_arch:
        student_access.authorize_student_data(db.data["users/a1"], archived)
    assert exc_arch.value.status_code == 403


def test_real_valid_id_boundaries():
    assert student_access.valid_id("a" * 128) == "a" * 128
    for bad in ("", "   ", None, 123, "../etc", "a/b", "a" * 129):
        with pytest.raises(HTTPException) as exc:
            student_access.valid_id(bad)
        assert exc.value.status_code == 400


def test_validate_assignments_limits_and_center():
    db = _seed_store()
    valid_data = {"centerId": "c1", "parentId": "p1", "teacherId": "t1", "therapistIds": ["h1"]}
    student_access.validate_assignments(valid_data, "c1", db)

    # > 4 therapists rejected
    too_many = dict(valid_data, therapistIds=["h1", "h1", "h1", "h1", "h1"])
    with pytest.raises(HTTPException) as exc:
        student_access.validate_assignments(too_many, "c1", db)
    assert exc.value.status_code == 400

    # Cross-center mismatch
    with pytest.raises(HTTPException) as exc2:
        student_access.validate_assignments(dict(valid_data, centerId="c2"), "c1", db)
    assert exc2.value.status_code == 403


# ── Real routers/students.py ─────────────────────────────────────────────────

def test_students_list_empty_and_caregiver_access(api_client):
    app, client = api_client
    empty_db = Store({"users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"}})
    app.dependency_overrides[auth_mw.get_current_user] = lambda: empty_db.data["users/a1"]
    with patch.object(students_router, "get_db", return_value=empty_db):
        r_empty = client.get("/api/students?centerId=c1")
        assert r_empty.status_code == 200
        assert r_empty.json() == []

    # Caregiver access on GET /api/students
    db = _seed_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/cg1"]
    with patch.object(students_router, "get_db", return_value=db):
        r_cg = client.get("/api/students?centerId=c1")
        assert r_cg.status_code == 200, f"Caregiver denied on GET /api/students: {r_cg.text}"


@pytest.mark.parametrize("age_years,expected_code", [
    (0, 200),   # born today -> age 0 (valid)
    (16, 200),  # age 16 boundary (valid)
    (17, 400),  # age 17 boundary (too old)
    (-1, 400),  # unborn future DOB (age -1)
])
def test_create_student_age_boundaries_and_unicode(api_client, age_years, expected_code):
    app, client = api_client
    db = _seed_store()
    app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/a1"]
    today = date.today()
    if age_years == -1:
        dob = (today + timedelta(days=30)).isoformat()
    else:
        dob = date(today.year - age_years, today.month, min(today.day, 28)).isoformat()
        # Ensure exact age if month/day hasn't occurred yet isn't undercounted for 16
        if age_years == 16:
            dob = (today - timedelta(days=16 * 365 + 4)).isoformat()
        elif age_years == 17:
            dob = (today - timedelta(days=17 * 365 + 10)).isoformat()

    with patch.object(students_router, "get_db", return_value=db):
        resp = client.post("/api/students", json={
            "name": "حمزہ علی 🌟",
            "dob": dob,
            "diagnosis": "Autism Spectrum Disorder",
            "centerId": "c1",
            "parentId": "p1",
            "teacherId": "t1",
            "therapistIds": ["h1"],
            "enrollmentDate": today.isoformat(),
        })
    assert resp.status_code == expected_code, resp.text


def test_careplan_optimistic_concurrency_and_medical_rbac(api_client):
    app, client = api_client
    db = _seed_store()
    with patch.object(students_router, "get_db", return_value=db), \
         patch("firebase_admin.firestore.transactional", transactional):
        # Teacher can read medical, cannot write medical
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/t1"]
        assert client.get("/api/students/s1/medical").status_code == 200
        assert client.put("/api/students/s1/medical", json={"bloodType": "O+"}).status_code == 403

        # Therapist can update careplan with matching expectedVersion=0
        app.dependency_overrides[auth_mw.get_current_user] = lambda: db.data["users/h1"]
        ok = client.put("/api/students/s1/careplan", json={"goals": [{"id": "g2", "title": "Turn taking"}], "expectedVersion": 0})
        assert ok.status_code == 200
        assert db.data["students/s1/carePlan/main"]["version"] == 1

        # Stale expectedVersion=0 -> 409 Conflict
        stale = client.put("/api/students/s1/careplan", json={"goals": [], "expectedVersion": 0})
        assert stale.status_code == 409
