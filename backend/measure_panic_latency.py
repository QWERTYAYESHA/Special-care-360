"""Measure panic-alert latency end to end: raise alert -> admin's live listener receives it.

NFR target (SRS NFR-2): every alert reaches staff in under 5 seconds.

Two modes, neither of which can touch a real child's record:

  Emulator (default). Needs the Firestore emulator on 127.0.0.1:8087, e.g. from qa/:
      firebase emulators:exec --project demo-special-care-360 --only firestore \
          --config ../firebase.json "python ../backend/measure_panic_latency.py"
  It seeds a synthetic centre, calls the real POST /api/panic/alert route in-process and
  listens as the admin would.

  Staging. Calls a hosted API with a real staff ID token and listens with the Admin SDK:
      PANIC_TEST_TOKEN=<staff id token> python measure_panic_latency.py --staging \
          --api https://api-staging.example --student <id> --admin <uid>
  Refuses unless the student document has `synthetic: true`. Never point this at a centre
  with real children: every trial is a real emergency alert to every staff member there.

Each alert is resolved straight after its trial. Prints p50/p95/max and exits non-zero if
any trial was 5 s or slower or never arrived.
"""
import argparse
import os
import statistics
import sys
import threading
import time
import uuid
from datetime import datetime, timezone

TARGET_MS = 5000
EMULATOR = "127.0.0.1:8087"


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(pct / 100 * (len(ordered) - 1)))]


class Arrivals:
    """Live listener on the admin's notifications, like the TopBar bell."""

    def __init__(self, db, admin_uid):
        self.seen = {}
        self.cond = threading.Condition()
        query = db.collection("notifications").where("recipientId", "==", admin_uid)
        self.watch = query.on_snapshot(self._on)

    def _on(self, snapshots, changes, read_time):
        now = time.perf_counter()
        with self.cond:
            for change in changes:
                alert_id = (change.document.to_dict() or {}).get("alertId")
                if alert_id and alert_id not in self.seen:
                    self.seen[alert_id] = now
            self.cond.notify_all()

    def wait(self, alert_id, timeout):
        with self.cond:
            self.cond.wait_for(lambda: alert_id in self.seen, timeout)
            return self.seen.get(alert_id)

    def close(self):
        self.watch.unsubscribe()


def emulator_setup():
    if os.getenv("FIRESTORE_EMULATOR_HOST") != EMULATOR:
        sys.exit(f"Emulator mode needs FIRESTORE_EMULATOR_HOST={EMULATOR}. Use --staging for a hosted run.")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from google.auth.credentials import AnonymousCredentials
    from google.cloud.firestore import Client
    from unittest.mock import patch
    from middleware.auth_middleware import get_current_user
    from routers import panic

    db = Client(project="demo-special-care-360", credentials=AnonymousCredentials())
    batch = db.batch()
    batch.set(db.collection("students").document("latency-s1"),
              {"name": "Synthetic Child", "centerId": "latency-c1", "parentId": "latency-p1",
               "teacherId": "latency-t1", "therapistIds": [], "synthetic": True})
    for uid, role in [("latency-t1", "teacher"), ("latency-a1", "admin"), ("latency-p1", "parent")]:
        batch.set(db.collection("users").document(uid), {"uid": uid, "role": role, "status": "approved", "centerId": "latency-c1", "name": role})
    batch.commit()

    patches = [patch.object(panic, "get_db", return_value=db), patch("panic_delivery.get_db", return_value=db)]
    for p in patches:
        p.start()
    app = FastAPI()
    app.include_router(panic.router)
    app.dependency_overrides[get_current_user] = lambda: {"uid": "latency-t1", "role": "teacher", "status": "approved", "centerId": "latency-c1", "name": "teacher"}
    client = TestClient(app)

    def raise_alert(alert_id):
        response = client.post("/api/panic/alert", json={"alertId": alert_id, "studentId": "latency-s1", "centerId": "latency-c1", "reportedBy": {"uid": "latency-t1", "name": "teacher"}, "emergencyType": "medical",
                                                         "description": "Latency trial (synthetic)", "location": "Test room"})
        response.raise_for_status()

    return db, "latency-a1", raise_alert, lambda: [p.stop() for p in patches]


def staging_setup(args):
    import requests
    from firebase_admin_init import get_db, is_placeholder_mode
    token = os.environ.get("PANIC_TEST_TOKEN")
    if not (token and args.api and args.student and args.admin):
        sys.exit("--staging needs --api, --student, --admin and PANIC_TEST_TOKEN.")
    if is_placeholder_mode():
        sys.exit("No Firestore credentials: staging mode listens with the Admin SDK.")
    db = get_db()
    student = db.collection("students").document(args.student).get().to_dict() or {}
    if student.get("synthetic") is not True:
        sys.exit("Refusing: the student is not marked synthetic. Latency trials raise real emergency alerts.")

    def raise_alert(alert_id):
        response = requests.post(f"{args.api.rstrip('/')}/api/panic/alert", timeout=30,
                                 headers={"Authorization": f"Bearer {token}"},
                                 json={"alertId": alert_id, "studentId": args.student, "centerId": student.get("centerId"),
                                       "reportedBy": {"name": "Latency trial"}, "emergencyType": "medical",
                                       "description": "Latency trial (synthetic)", "location": "Test room"})
        response.raise_for_status()

    return db, args.admin, raise_alert, lambda: None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trials", type=int, default=20)
    parser.add_argument("--staging", action="store_true")
    parser.add_argument("--api")
    parser.add_argument("--student")
    parser.add_argument("--admin")
    args = parser.parse_args()

    db, admin_uid, raise_alert, teardown = staging_setup(args) if args.staging else emulator_setup()
    arrivals = Arrivals(db, admin_uid)
    time.sleep(1.0)  # let the listener attach before the first trial
    results = []
    try:
        for trial in range(1, args.trials + 1):
            alert_id = f"latency-{uuid.uuid4().hex[:12]}"
            started = time.perf_counter()
            raise_alert(alert_id)
            arrived = arrivals.wait(alert_id, timeout=15)
            ms = None if arrived is None else (arrived - started) * 1000
            results.append(ms)
            print(f"trial {trial:2}: " + ("NOT RECEIVED in 15 s" if ms is None else f"{ms:7.0f} ms"))
            db.collection("panicAlerts").document(alert_id).update(
                {"status": "resolved", "resolvedAt": datetime.now(timezone.utc).isoformat(), "resolvedBy": "latency-trial"})
    finally:
        arrivals.close()
        teardown()

    received = [ms for ms in results if ms is not None]
    if received:
        print(f"\n{len(received)}/{len(results)} received   p50 {statistics.median(received):.0f} ms   "
              f"p95 {percentile(received, 95):.0f} ms   max {max(received):.0f} ms   target < {TARGET_MS} ms")
    passed = len(received) == len(results) and all(ms < TARGET_MS for ms in received)
    print("PASS" if passed else "FAIL")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    main()
