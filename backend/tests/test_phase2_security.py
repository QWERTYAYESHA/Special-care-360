"""Phase 2 security: rate limits, admin-only account creation and the mock-mode guard."""
import json
import os
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import firebase_admin_init
import rate_limit
from middleware.auth_middleware import get_current_user
from routers import accounts, ai_insights
from tests.fake_store import Store

ADMIN = {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1", "name": "Admin"}
TEACHER = {"uid": "t1", "role": "teacher", "status": "approved", "centerId": "c1", "name": "Teacher"}
NEW_USER = {"name": "Sana Malik", "email": "Sana@Example.invalid", "role": "therapist",
            "subRole": "Speech Therapist"}


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset()

    def test_minute_window_blocks_then_recovers(self):
        for _ in range(10):
            rate_limit.check("ai", "u1", now=1000.0)
        with self.assertRaises(HTTPException) as caught:
            rate_limit.check("ai", "u1", now=1000.0)
        self.assertEqual(caught.exception.status_code, 429)
        self.assertIn("Retry-After", caught.exception.headers)
        rate_limit.check("ai", "u2", now=1000.0)      # other users are unaffected
        rate_limit.check("ai", "u1", now=1061.0)      # a minute later it works again

    def test_daily_cap(self):
        for minute in range(100):
            rate_limit.check("ai", "u1", now=minute * 61.0)
        with self.assertRaises(HTTPException) as caught:
            rate_limit.check("ai", "u1", now=100 * 61.0)
        self.assertIn("Daily limit", caught.exception.detail)
        rate_limit.check("ai", "u1", now=86400.0 + 100 * 61.0)

    def test_limits_can_be_tuned_by_environment(self):
        with patch.dict(os.environ, {"RATE_LIMIT_AI": "2,5"}):
            rate_limit.check("ai", "u1", now=0.0)
            rate_limit.check("ai", "u1", now=0.0)
            with self.assertRaises(HTTPException):
                rate_limit.check("ai", "u1", now=0.0)

    def test_eleventh_ai_call_in_a_minute_returns_429(self):
        app = FastAPI()
        app.include_router(ai_insights.router)
        app.dependency_overrides[get_current_user] = lambda: TEACHER
        client = TestClient(app, raise_server_exceptions=False)
        with patch.object(ai_insights, "authorize_student", return_value={"centerId": "c1", "name": "x"}), \
                patch.object(ai_insights, "get_db", return_value=Store({})):
            codes = [client.get("/ai-insights/abc/s1").status_code for _ in range(11)]
        self.assertEqual(codes[:10], [200] * 10)
        self.assertEqual(codes[10], 429)


class AccountCreationTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset()
        self.db = Store({"users/a1": {**ADMIN}})
        self.auth = MagicMock()
        self.auth.EmailAlreadyExistsError = type("EmailAlreadyExistsError", (Exception,), {})
        self.auth.create_user.return_value = MagicMock(uid="new-uid")
        self.patches = [patch.object(accounts, "get_db", return_value=self.db),
                        patch.object(accounts, "is_placeholder_mode", return_value=False),
                        patch("firebase_admin.auth", self.auth),
                        patch("audit.SERVER_TIMESTAMP", "now", create=True)]
        for p in self.patches:
            p.start()
        self.app = FastAPI()
        self.app.include_router(accounts.router)
        self.user = ADMIN
        self.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def test_admin_creates_an_approved_account_in_their_own_centre(self):
        response = self.client.post("/api/admin/users", json={**NEW_USER, "centerId": "c2", "status": "pending"})
        self.assertEqual(response.status_code, 201, response.text)
        profile = self.db.data["users/new-uid"]
        self.assertEqual((profile["centerId"], profile["status"], profile["role"]), ("c1", "approved", "therapist"))
        self.assertEqual(profile["email"], "sana@example.invalid")
        self.assertEqual(profile["subRole"], "Speech Therapist")
        kwargs = self.auth.create_user.call_args.kwargs
        self.assertEqual((kwargs["email"], kwargs["display_name"], kwargs["email_verified"]),
                         ("sana@example.invalid", "Sana Malik", False))
        # The admin never chooses the password: it is long, random and stored nowhere.
        self.assertGreaterEqual(len(kwargs["password"]), 32)
        self.assertNotIn(kwargs["password"], json.dumps(self.db.data, default=str))
        self.assertNotIn(kwargs["password"], response.text)

    def test_caregiver_accounts_can_be_created(self):
        response = self.client.post("/api/admin/users", json={**NEW_USER, "role": "caregiver"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertNotIn("subRole", self.db.data["users/new-uid"])

    def test_only_admins_may_create_accounts(self):
        self.user = TEACHER
        self.assertEqual(self.client.post("/api/admin/users", json=NEW_USER).status_code, 403)
        self.auth.create_user.assert_not_called()

    def test_input_is_validated(self):
        for bad in ({"email": "not-an-email"}, {"role": "superuser"}, {"name": ""}):
            self.assertEqual(self.client.post("/api/admin/users", json={**NEW_USER, **bad}).status_code, 422, bad)
        self.auth.create_user.assert_not_called()

    def test_admin_supplied_password_is_ignored(self):
        response = self.client.post("/api/admin/users", json={**NEW_USER, "password": "chosen-by-admin"})
        self.assertEqual(response.status_code, 201, response.text)
        self.assertNotEqual(self.auth.create_user.call_args.kwargs["password"], "chosen-by-admin")

    def test_without_smtp_the_browser_sends_the_firebase_email(self):
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_USER": "", "SMTP_PASSWORD": ""}):
            response = self.client.post("/api/admin/users", json=NEW_USER)
        self.assertEqual(response.json()["inviteEmail"], "client")
        self.auth.generate_password_reset_link.assert_not_called()

    def test_with_smtp_the_api_emails_a_set_password_link(self):
        self.auth.generate_password_reset_link.return_value = "https://auth.example/reset?oobCode=abc"
        smtp = MagicMock()
        env = {"SMTP_HOST": "smtp.example", "SMTP_PORT": "587", "SMTP_USER": "centre@example.invalid",
               "SMTP_PASSWORD": "app-password", "SMTP_FROM": "", "FRONTEND_URL": "https://app.example"}
        with patch.dict(os.environ, env), patch("account_invite.smtplib.SMTP", return_value=smtp):
            response = self.client.post("/api/admin/users", json=NEW_USER)
        self.assertEqual(response.json()["inviteEmail"], "sent")
        self.assertEqual(self.auth.generate_password_reset_link.call_args.args[0], "sana@example.invalid")
        sender, recipients, message = smtp.sendmail.call_args.args
        self.assertEqual((sender, recipients), ("centre@example.invalid", ["sana@example.invalid"]))
        self.assertIn("oobCode=abc", message)
        self.assertIn("therapist account", message)
        self.assertNotIn("oobCode=abc", response.text)

    def test_a_failed_smtp_send_falls_back_to_the_firebase_email(self):
        env = {"SMTP_HOST": "smtp.example", "SMTP_USER": "u", "SMTP_PASSWORD": "p"}
        with patch.dict(os.environ, env), patch("account_invite.smtplib.SMTP", side_effect=OSError("down")):
            response = self.client.post("/api/admin/users", json=NEW_USER)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["inviteEmail"], "client")

    def test_duplicate_email_is_a_conflict(self):
        self.auth.create_user.side_effect = self.auth.EmailAlreadyExistsError("exists")
        self.assertEqual(self.client.post("/api/admin/users", json=NEW_USER).status_code, 409)

    def test_failed_profile_write_removes_the_new_login(self):
        self.db.data["users/new-uid"] = {"uid": "new-uid"}  # create() will fail: document exists
        response = self.client.post("/api/admin/users", json=NEW_USER)
        self.assertEqual(response.status_code, 503)
        self.auth.delete_user.assert_called_once_with("new-uid")


class MockModeGuardTests(unittest.TestCase):
    def test_mock_mode_is_refused_in_production(self):
        for env in ({"ENVIRONMENT": "production"}, {"K_SERVICE": "care360-api"}, {"RENDER": "true"}):
            with patch.dict(os.environ, env, clear=True):
                self.assertTrue(firebase_admin_init.mock_mode_forbidden(), env)
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}, clear=True):
            self.assertFalse(firebase_admin_init.mock_mode_forbidden())

    def test_startup_fails_with_mock_flag_in_production(self):
        with patch.object(firebase_admin_init, "_app", None), \
                patch.object(firebase_admin_init, "_placeholder_mode", False), \
                patch.object(firebase_admin_init.os.path, "exists", return_value=False), \
                patch.dict(os.environ, {"ALLOW_LOCAL_MOCK": "true", "ENVIRONMENT": "production"}, clear=True):
            with self.assertRaises(RuntimeError):
                firebase_admin_init.init_firebase()


if __name__ == "__main__":
    unittest.main()
