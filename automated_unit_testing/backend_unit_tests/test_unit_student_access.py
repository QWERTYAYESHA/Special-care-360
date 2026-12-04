"""
Unit Tests for Student Access Control and Scope Management (middleware/student_access.py).
Tests include Positive, Negative, and Edge Cases without multi-center / centerId scoping.
"""

import unittest
from unittest.mock import patch
from fastapi import HTTPException
import middleware.student_access as student_access
from middleware.student_access import valid_id, authorize_student_data


def _require_approved_single_center(user: dict):
    """Approval check for single-center model without requiring centerId."""
    if (
        user.get("status") != "approved"
        or not user.get("uid")
        or user.get("role") not in ("admin", "teacher", "therapist", "parent", "caregiver")
    ):
        raise HTTPException(403, "An approved account is required")


class StudentAccessUnitTests(unittest.TestCase):
    def setUp(self):
        self.patch_approved = patch.object(
            student_access, "require_approved", side_effect=_require_approved_single_center
        )
        self.patch_approved.start()
        self.addCleanup(self.patch_approved.stop)

        self.student = {
            "id": "student-100",
            "name": "Alex Mercer",
            "parentId": "parent-100",
            "teacherId": "teacher-100",
            "therapistIds": ["therapist-100", "therapist-speech"],
            "archivedAt": None,
        }

    # ----------------- POSITIVE TEST CASES -----------------

    def test_admin_access_allowed(self):
        """TC-ACCESS-01: Approved admin has access to active student profile."""
        admin = {"uid": "admin-1", "role": "admin", "status": "approved"}
        try:
            authorize_student_data(admin, self.student)
        except HTTPException:
            self.fail("Admin should be authorized to access student data")

    def test_assigned_parent_access_allowed(self):
        """TC-ACCESS-02: Parent assigned to student has access to their child profile."""
        parent = {"uid": "parent-100", "role": "parent", "status": "approved"}
        try:
            authorize_student_data(parent, self.student)
        except HTTPException:
            self.fail("Assigned parent should be authorized to access their child's data")

    def test_assigned_teacher_access_allowed(self):
        """TC-ACCESS-03: Assigned teacher has access to student profile."""
        teacher = {"uid": "teacher-100", "role": "teacher", "status": "approved"}
        try:
            authorize_student_data(teacher, self.student)
        except HTTPException:
            self.fail("Assigned teacher should be authorized")

    def test_assigned_therapist_access_allowed(self):
        """TC-ACCESS-04: Assigned clinical therapist has access to student profile."""
        therapist = {"uid": "therapist-100", "role": "therapist", "status": "approved"}
        try:
            authorize_student_data(therapist, self.student)
        except HTTPException:
            self.fail("Assigned therapist should be authorized")

    def test_linked_caregiver_allowed_unlinked_denied(self):
        """TC-ACCESS-05: Caregiver sees only a child an admin linked them to via caregiverIds."""
        student = dict(self.student, caregiverIds=["caregiver-1"])
        linked = {"uid": "caregiver-1", "role": "caregiver", "status": "approved"}
        authorize_student_data(linked, student)
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(dict(linked, uid="caregiver-2"), student)
        self.assertEqual(cm.exception.status_code, 403)

    # ----------------- NEGATIVE TEST CASES -----------------

    def test_unassigned_parent_denied(self):
        """TC-ACCESS-06: Parent not assigned to student must be denied with 403 Forbidden."""
        unrelated_parent = {"uid": "parent-other", "role": "parent", "status": "approved"}
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(unrelated_parent, self.student)
        self.assertEqual(cm.exception.status_code, 403)
        self.assertEqual(cm.exception.detail, "Student access denied")

    def test_unassigned_teacher_denied(self):
        """TC-ACCESS-07: Teacher not assigned to student must be denied with 403 Forbidden (BUG-01 regression)."""
        unassigned_teacher = {"uid": "teacher-unassigned", "role": "teacher", "status": "approved"}
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(unassigned_teacher, self.student)
        self.assertEqual(cm.exception.status_code, 403)
        self.assertEqual(cm.exception.detail, "Student access denied")

    def test_unassigned_therapist_denied(self):
        """TC-ACCESS-08: Therapist not assigned to student must be denied with 403 Forbidden."""
        unassigned_therapist = {"uid": "therapist-unassigned", "role": "therapist", "status": "approved"}
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(unassigned_therapist, self.student)
        self.assertEqual(cm.exception.status_code, 403)

    def test_unapproved_account_denied(self):
        """TC-ACCESS-09: Pending or unapproved user must be denied access with 403 Forbidden."""
        pending_teacher = {"uid": "teacher-100", "role": "teacher", "status": "pending"}
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(pending_teacher, self.student)
        self.assertEqual(cm.exception.status_code, 403)

    def test_archived_student_access_denied(self):
        """TC-ACCESS-10: Access to archived student is blocked (403 Forbidden)."""
        archived_student = dict(self.student)
        archived_student["archivedAt"] = "2026-01-01T00:00:00Z"
        admin = {"uid": "admin-1", "role": "admin", "status": "approved"}
        with self.assertRaises(HTTPException) as cm:
            authorize_student_data(admin, archived_student)
        self.assertEqual(cm.exception.status_code, 403)

    # ----------------- EDGE CASES -----------------

    def test_valid_id_accepts_clean_alphanumeric_and_dash(self):
        """TC-ACCESS-11: valid_id helper accepts clean string identifiers."""
        self.assertEqual(valid_id("valid-id-123_abc"), "valid-id-123_abc")

    def test_valid_id_rejects_empty_or_whitespace(self):
        """TC-ACCESS-12: valid_id helper rejects empty or whitespace-only strings."""
        for bad in ["", "   ", None, 12345]:
            with self.assertRaises(HTTPException) as cm:
                valid_id(bad)
            self.assertEqual(cm.exception.status_code, 400)

    def test_valid_id_rejects_path_traversal_and_slashes(self):
        """TC-ACCESS-13: valid_id helper rejects forward slashes and long identifiers."""
        with self.assertRaises(HTTPException):
            valid_id("../etc/secret")
        with self.assertRaises(HTTPException):
            valid_id("collection/doc")
        with self.assertRaises(HTTPException):
            valid_id("a" * 150)


if __name__ == "__main__":
    unittest.main()
