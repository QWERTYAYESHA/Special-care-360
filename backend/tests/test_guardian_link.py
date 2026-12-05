"""Linking a parent to an existing student rewrites parentId on every record."""
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import rate_limit
from middleware.auth_middleware import get_current_user
from routers import guardians
from tests.fake_store import Store

ADMIN = {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin"}


def seed():
    return {
        "users/a1": dict(ADMIN),
        "users/p-new": {"uid": "p-new", "role": "parent", "status": "approved", "centerId": "c1", "name": "New Parent"},
        "users/p-old": {"uid": "p-old", "role": "parent", "status": "approved", "centerId": "c1", "name": "Old Parent"},
        "users/p-other": {"uid": "p-other", "role": "parent", "status": "approved", "centerId": "c2", "name": "Elsewhere"},
        "users/p-pending": {"uid": "p-pending", "role": "parent", "status": "pending", "centerId": "c1", "name": "Pending"},
        "users/t1": {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher"},
        "students/s1": {"name": "Sara", "centerId": "c1", "parentId": "", "teacherId": "t1", "therapistIds": []},
        "students/s2": {"name": "Other child", "centerId": "c1", "parentId": "p-old"},
        "students/s9": {"name": "Other centre", "centerId": "c2", "parentId": ""},
        "dailyCareJournals/j1": {"studentId": "s1", "centerId": "c1", "parentId": None},
        "abcIncidents/i1": {"studentId": "s1", "centerId": "c1", "parentId": ""},
        "invoices/v1": {"studentId": "s1", "centerId": "c1", "parentId": None},
        "careMessages/m1": {"studentId": "s1", "centerId": "c1", "parentId": None},
        "dailyCareJournals/j2": {"studentId": "s2", "centerId": "c1", "parentId": "p-old"},
        "notifications/n1": {"studentId": "s1", "recipientId": "t1", "parentId": None},
    }


class GuardianLinkTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset()
        self.db = Store(seed())
        self.patches = [patch.object(guardians, "get_db", return_value=self.db),
                        patch.object(guardians, "is_placeholder_mode", return_value=False),
                        patch("audit.SERVER_TIMESTAMP", "now", create=True)]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(guardians.router)
        self.user = dict(ADMIN)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app, raise_server_exceptions=False)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def link(self, student="s1", parent="p-new"):
        return self.client.put(f"/api/admin/students/{student}/parent", json={"parentId": parent})

    def test_links_parent_and_rewrites_the_childs_records(self):
        response = self.link()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["recordsUpdated"], 4)
        data = self.db.data
        self.assertEqual(data["students/s1"]["parentId"], "p-new")
        self.assertEqual(data["students/s1"]["guardianName"], "New Parent")
        for path in ("dailyCareJournals/j1", "abcIncidents/i1", "invoices/v1", "careMessages/m1"):
            self.assertEqual(data[path]["parentId"], "p-new", path)
        # Other children's records and addressed notifications are untouched.
        self.assertEqual(data["dailyCareJournals/j2"]["parentId"], "p-old")
        self.assertIsNone(data["notifications/n1"]["parentId"])
        audit = [v for k, v in data.items() if k.startswith("auditLogs/")]
        self.assertEqual(audit[0]["action"], "student.parent.link")

    def test_replacing_a_parent_moves_access_to_the_new_one(self):
        response = self.link(student="s2", parent="p-new")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.db.data["dailyCareJournals/j2"]["parentId"], "p-new")

    def test_relinking_the_same_parent_is_a_no_op(self):
        self.link()
        response = self.link()
        self.assertEqual(response.json()["recordsUpdated"], 0)

    def test_only_admins_may_link(self):
        self.user = {**ADMIN, "role": "teacher"}
        self.assertEqual(self.link().status_code, 403)
        self.assertEqual(self.db.data["students/s1"]["parentId"], "")

    def test_parent_must_be_an_approved_parent_in_the_same_centre(self):
        for bad in ("p-other", "p-pending", "t1", "missing"):
            self.assertEqual(self.link(parent=bad).status_code, 422, bad)
        self.assertEqual(self.db.data["students/s1"]["parentId"], "")

    def test_student_in_another_centre_is_not_found(self):
        self.assertEqual(self.link(student="s9").status_code, 404)
        self.assertEqual(self.link(student="nope").status_code, 404)

    def test_failed_commit_leaves_the_student_unlinked(self):
        self.db.fail_commit = True
        self.assertEqual(self.link().status_code, 503)
        self.assertEqual(self.db.data["students/s1"]["parentId"], "")
        self.db.fail_commit = False
        self.assertEqual(self.link().status_code, 200)
        self.assertEqual(self.db.data["students/s1"]["parentId"], "p-new")


if __name__ == "__main__":
    unittest.main()
