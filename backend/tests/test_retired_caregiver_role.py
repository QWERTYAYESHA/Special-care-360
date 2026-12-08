"""The caregiver role was removed. A leftover caregiver profile, or a stale
caregiverIds entry on a student, must never grant access to a child."""
import unittest

from fastapi import HTTPException

from middleware.auth_middleware import require_approved
from middleware.student_access import authorize_student_data


def caregiver(uid="cg-1"):
    return {"uid": uid, "role": "caregiver", "status": "approved", "centerId": "center-9"}


STUDENT = {"centerId": "center-9", "parentId": "p-1", "teacherId": "t-1", "therapistIds": [], "caregiverIds": ["cg-1"]}


class RetiredCaregiverRoleTests(unittest.TestCase):
    def test_caregiver_profile_is_not_an_approved_account(self):
        with self.assertRaises(HTTPException) as caught:
            require_approved(caregiver())
        self.assertEqual(caught.exception.status_code, 403)

    def test_stale_caregiver_link_grants_nothing(self):
        with self.assertRaises(HTTPException) as caught:
            authorize_student_data(caregiver(), dict(STUDENT))
        self.assertEqual(caught.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
