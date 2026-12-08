"""Fill the local Firebase emulators with the demo centre, for offline development.

    firebase emulators:start --only auth,firestore      (from the repo root)
    set FIRESTORE_EMULATOR_HOST=127.0.0.1:8087
    set FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099
    set DEMO_PW=<password for the demo logins>
    python seed_local.py                 # demo data and sign-ins
    python seed_local.py --logins-only   # sign-ins only, for the saved data in emulator-data/

Runs the usual demo seed scripts against the emulator, backfills the scope fields,
then creates one sign-in per demo profile with the profile's own uid, so the logins
match their `users/{uid}` documents. Sign-ins are never committed: the emulator
stores their passwords in plain text, so each machine creates its own from DEMO_PW.
It refuses to run unless both emulator
variables point at this machine: the seed scripts write wherever the Admin SDK is
pointed, and must never write demo data into the real project.
"""
import os
import runpy
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCAL = ("127.0.0.1:", "localhost:")


def require_emulators():
    for var in ("FIRESTORE_EMULATOR_HOST", "FIREBASE_AUTH_EMULATOR_HOST"):
        if not os.environ.get(var, "").startswith(LOCAL):
            sys.exit(f"{var} must point at the local emulator (e.g. 127.0.0.1:...). Refusing to seed.")
    if not os.environ.get("DEMO_PW"):
        sys.exit("Set DEMO_PW to the password the demo logins should use.")


def run_seed_scripts():
    for script in ("seed_firestore.py", "populate_abc_data.py", "populate_daily_care.py", "populate_sara_journal.py"):
        print(f"\n== {script}")
        runpy.run_path(str(HERE / script), run_name="__main__")
    print("\n== backfill_scope_fields.py --apply")
    subprocess.run([sys.executable, str(HERE / "backfill_scope_fields.py"), "--apply"], check=True, cwd=HERE)


def seed_extras():
    """Records the demo scripts don't create but the app reads: the centre itself, and one
    achieved goal (Omar Malik) so "Generate Next Goal with AI" can be tried straight away."""
    from datetime import datetime, timezone
    from firebase_admin_init import get_db, init_firebase
    init_firebase()
    db = get_db()
    db.collection("centers").document("center-001").set(
        {"centerId": "center-001", "name": "Special Care 360 Demo Centre"}, merge=True)
    ref = db.collection("students").document("student-003").collection("carePlan").document("main")
    plan = (ref.get().to_dict() or {})
    goals, achieved = list(plan.get("goals") or []), list(plan.get("achievedGoals") or [])
    if goals and not achieved:
        goal = dict(goals.pop(0), status="Achieved", achievedAt=datetime.now(timezone.utc).isoformat())
        ref.set({"goals": goals, "achievedGoals": [goal], "version": int(plan.get("version") or 0) + 1}, merge=True)
        print(f"\n== marked achieved for Omar Malik: {goal.get('title', goal.get('id'))}")


def create_logins():
    from firebase_admin import auth
    from firebase_admin_init import get_db, init_firebase
    init_firebase()
    print("\n== sign-ins")
    for doc in get_db().collection("users").stream():
        profile = doc.to_dict() or {}
        email = profile.get("email")
        if not email:
            continue
        try:
            auth.get_user(doc.id)
            auth.update_user(doc.id, email=email, password=os.environ["DEMO_PW"])
            action = "updated"
        except auth.UserNotFoundError:
            auth.create_user(uid=doc.id, email=email, password=os.environ["DEMO_PW"],
                             display_name=profile.get("name") or None, email_verified=True)
            action = "created"
        print(f"  {action}: {email} ({profile.get('role')})")


if __name__ == "__main__":
    require_emulators()
    if "--logins-only" not in sys.argv[1:]:
        run_seed_scripts()
        seed_extras()
    create_logins()
    print("\nLocal emulators seeded.")
