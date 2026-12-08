"""Read-only: full staff + users + per-teacher student counts (local emulator)."""
import os
os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "127.0.0.1:8087")

import firebase_admin
from firebase_admin import firestore
from google.auth.credentials import AnonymousCredentials

app = firebase_admin.initialize_app(AnonymousCredentials(), options={"projectId": "special-care-360"})
db = firestore.client(app=app)

print("== staff ==")
for d in db.collection("staff").stream():
    print(d.id, d.to_dict())

print("\n== users ==")
for d in db.collection("users").stream():
    x = d.to_dict() or {}
    print(d.id, x.get("name"), x.get("role"), x.get("status"), x.get("centerId"))

print("\n== students ==")
for d in db.collection("students").stream():
    x = d.to_dict() or {}
    print(d.id, x.get("name"), "teacher=", x.get("teacherId"), "therapists=", x.get("therapistIds"), "center=", x.get("centerId"), "archived=", x.get("archivedAt"))
