"""Optional browser push: off by default, real push services only, no record content."""
import json
import os
import unittest
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import push
import rate_limit
from middleware.auth_middleware import get_current_user
from routers import push_subscriptions
from tests.fake_store import Store

KEYS = {"VAPID_PUBLIC_KEY": "BPublicKeyForTests", "VAPID_PRIVATE_KEY": "private-key-for-tests"}
USER = {"uid": "u1", "role": "teacher", "status": "approved", "centerId": "c1"}
FCM = "https://fcm.googleapis.com/fcm/send/abc123"
SUB = {"endpoint": FCM, "keys": {"p256dh": "p" * 40, "auth": "a" * 16}}


class EndpointTests(unittest.TestCase):
    def test_only_known_push_services_over_https(self):
        for ok in (FCM, "https://updates.push.services.mozilla.com/wpush/v2/x",
                   "https://wns2-par02p.notify.windows.com/w/?token=x", "https://web.push.apple.com/abc"):
            self.assertTrue(push.allowed_endpoint(ok), ok)
        for bad in ("http://fcm.googleapis.com/x", "https://169.254.169.254/latest", "https://localhost/x",
                    "https://fcm.googleapis.com.evil.example/x", "https://user:pw@fcm.googleapis.com/x",
                    "https://fcm.googleapis.com:8443/x", "https://evil.example/notify.windows.com", "not a url"):
            self.assertFalse(push.allowed_endpoint(bad), bad)

    def test_disabled_without_both_keys(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(push.enabled())
            self.assertEqual(push.send_to_users(MagicMock(), ["u1"], "t", "b"), 0)
        with patch.dict(os.environ, {"VAPID_PUBLIC_KEY": "x"}, clear=True):
            self.assertFalse(push.enabled())


class SubscriptionApiTests(unittest.TestCase):
    def setUp(self):
        rate_limit.reset()
        self.db = Store({})
        self.patches = [patch.object(push_subscriptions, "get_db", return_value=self.db),
                        patch.dict(os.environ, KEYS)]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(push_subscriptions.router)
        self.user = dict(USER)
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()

    def stored(self):
        return {k: v for k, v in self.db.data.items() if k.startswith("pushSubscriptions/")}

    def test_config_reports_the_public_key_only(self):
        body = self.client.get("/api/push/config").json()
        self.assertEqual(body, {"enabled": True, "publicKey": "BPublicKeyForTests"})
        self.assertNotIn("private", json.dumps(body))

    def test_subscribe_stores_one_document_per_browser_for_the_caller(self):
        self.assertEqual(self.client.post("/api/push/subscriptions", json=SUB).status_code, 201)
        self.user = {**USER, "uid": "u2"}  # another user signs in on the same browser
        self.client.post("/api/push/subscriptions", json=SUB)
        stored = self.stored()
        self.assertEqual(len(stored), 1)
        self.assertEqual(next(iter(stored.values()))["uid"], "u2")

    def test_rejects_other_hosts_and_bad_input(self):
        self.assertEqual(self.client.post("/api/push/subscriptions", json={**SUB, "endpoint": "https://10.0.0.5/push"}).status_code, 422)
        self.assertEqual(self.client.post("/api/push/subscriptions", json={"endpoint": FCM}).status_code, 422)
        self.assertEqual(self.stored(), {})

    def test_disabled_server_refuses_subscriptions(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.client.post("/api/push/subscriptions", json=SUB).status_code, 404)
            self.assertEqual(self.client.get("/api/push/config").json(), {"enabled": False, "publicKey": None})

    def test_only_the_owner_can_remove_a_subscription(self):
        self.client.post("/api/push/subscriptions", json=SUB)
        self.user = {**USER, "uid": "intruder"}
        self.client.post("/api/push/subscriptions/remove", json={"endpoint": FCM})
        self.assertEqual(len(self.stored()), 1)
        self.user = dict(USER)
        self.client.post("/api/push/subscriptions/remove", json={"endpoint": FCM})
        self.assertEqual(self.stored(), {})


class SendTests(unittest.TestCase):
    def setUp(self):
        self.db = Store({
            f"pushSubscriptions/{push.subscription_id(FCM)}": {"uid": "u1", **SUB},
            "pushSubscriptions/gone": {"uid": "u1", "endpoint": "https://fcm.googleapis.com/fcm/send/gone", "keys": SUB["keys"]},
            "pushSubscriptions/forged": {"uid": "u1", "endpoint": "https://10.0.0.5/x", "keys": SUB["keys"]},
        })

    def test_sends_to_each_browser_and_drops_expired_ones(self):
        from pywebpush import WebPushException
        calls = []

        def fake_webpush(subscription, data, **kwargs):
            calls.append((subscription["endpoint"], json.loads(data), kwargs["vapid_claims"]))
            if subscription["endpoint"].endswith("/gone"):
                raise WebPushException("gone", response=MagicMock(status_code=410))

        with patch.dict(os.environ, KEYS), patch("pywebpush.webpush", fake_webpush):
            sent = push.send_to_users(self.db, ["u1", "u1", None], "Emergency alert", "Assistance requested in Room 2.")
        self.assertEqual(sent, 1)
        self.assertEqual(sorted(c[0] for c in calls), [FCM, "https://fcm.googleapis.com/fcm/send/gone"])  # never the forged host
        self.assertNotIn("pushSubscriptions/gone", self.db.data)
        self.assertIn("pushSubscriptions/forged", self.db.data)
        self.assertEqual(calls[0][1]["title"], "Emergency alert")

    def test_a_failing_push_service_does_not_raise(self):
        with patch.dict(os.environ, KEYS), patch("pywebpush.webpush", side_effect=ConnectionError("down")):
            self.assertEqual(push.send_to_users(self.db, ["u1"], "t", "b"), 0)


class HookTests(unittest.TestCase):
    def test_missed_dose_push_names_no_child_or_medication(self):
        from datetime import datetime, timedelta, timezone
        import medication_monitor
        from fake_store import transactional
        medication_monitor.reset_cache()
        db = Store({"users/a1": {"uid": "a1", "role": "admin", "status": "approved", "centerId": "c1"},
                    "students/s1": {"name": "Synthetic Child", "centerId": "c1", "parentId": "p1"},
                    "students/s1/medicalProfile/main": {"medications": [{"id": "m1", "name": "Secretmed", "times": ["08:00"]}]},
                    "systemState/medicationMonitor": {"checkedThrough": "2026-10-06T00:00:00+05:00"}})
        sent = []
        with patch("firebase_admin.firestore.transactional", transactional), \
                patch("medication_monitor.get_db", return_value=db), \
                patch("medication_monitor.is_placeholder_mode", return_value=False), \
                patch("push.notify_async", side_effect=lambda *a, **k: sent.append(a)):
            medication_monitor.check_missed_medication_doses(datetime(2026, 10, 6, 12, 0, tzinfo=timezone(timedelta(hours=5))))
        medication_monitor.reset_cache()
        self.assertEqual(len(sent), 1)
        _, uids, title, body, *_ = sent[0]
        self.assertEqual(sorted(uids), ["a1", "p1"])
        self.assertNotIn("Synthetic", title + body)
        self.assertNotIn("Secretmed", title + body)


if __name__ == "__main__":
    unittest.main()
