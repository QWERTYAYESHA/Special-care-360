import os
import json
import logging
import uuid
import firebase_admin
from firebase_admin import credentials, firestore, auth as firebase_auth

# Global app instance
_app = None
_placeholder_mode = False
_mock_db = None

# ─── Mock Firestore implementation ─────────────────────────────────────────────

class MockDocument:
    def __init__(self, doc_id, data):
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return self._data

    def get(self, transaction=None):
        return self

class MockDocumentReference:
    def __init__(self, collection_name, doc_id, db_instance):
        self.collection_name = collection_name
        self.id = doc_id
        self.db = db_instance

    def set(self, data):
        if self.collection_name not in self.db.data:
            self.db.data[self.collection_name] = {}
        self.db.data[self.collection_name][self.id] = data
        self.db.save()

    def update(self, updates):
        if self.collection_name not in self.db.data:
            self.db.data[self.collection_name] = {}
        if self.id not in self.db.data[self.collection_name]:
            self.db.data[self.collection_name][self.id] = {}
        self.db.data[self.collection_name][self.id].update(updates)
        self.db.save()

    def get(self, transaction=None):
        col_data = self.db.data.get(self.collection_name, {})
        doc_data = col_data.get(self.id)
        return MockDocument(self.id, doc_data)

    def collection(self, sub_collection_name):
        full_collection = f"{self.collection_name}/{self.id}/{sub_collection_name}"
        return MockCollection(full_collection, self.db)

class MockQuery:
    def __init__(self, collection_name, db_instance, filters=None):
        self.collection_name = collection_name
        self.db = db_instance
        self.filters = filters or []
        self._order_by = None

    def where(self, field, op, value):
        new_filters = list(self.filters)
        new_filters.append((field, op, value))
        return MockQuery(self.collection_name, self.db, new_filters)

    def order_by(self, field, direction="ASCENDING"):
        self._order_by = (field, direction)
        return self

    def stream(self):
        col_data = self.db.data.get(self.collection_name, {})
        results = []
        for doc_id, doc_data in col_data.items():
            match = True
            for field, op, value in self.filters:
                val = doc_data.get(field)
                if op == "==":
                    if val != value:
                        match = False
                        break
                elif op == ">":
                    if not val or val <= value:
                        match = False
                        break
                elif op == "<":
                    if not val or val >= value:
                        match = False
                        break
            if match:
                results.append(MockDocument(doc_id, doc_data))

        if self._order_by:
            field, direction = self._order_by
            reverse = (direction == "DESCENDING")
            results.sort(key=lambda d: str(d.to_dict().get(field, "")), reverse=reverse)

        return results

class MockCollection:
    def __init__(self, name, db_instance):
        self.name = name
        self.db = db_instance

    def document(self, doc_id=None):
        if not doc_id:
            doc_id = str(uuid.uuid4())
        return MockDocumentReference(self.name, doc_id, self.db)

    def add(self, data):
        doc_id = str(uuid.uuid4())
        ref = MockDocumentReference(self.name, doc_id, self.db)
        ref.set(data)
        return ref

    def where(self, field, op, value):
        return MockQuery(self.name, self.db, [(field, op, value)])

    def stream(self):
        return MockQuery(self.name, self.db).stream()

    def order_by(self, field, direction="ASCENDING"):
        return MockQuery(self.name, self.db).order_by(field, direction)

class MockTransaction:
    def __init__(self, db_instance):
        self.db = db_instance

    def get(self, ref):
        return ref.get()

    def set(self, ref, data):
        ref.set(data)

    def create(self, ref, data):
        ref.set(data)

    def update(self, ref, updates):
        ref.update(updates)

    def delete(self, ref):
        col_data = self.db.data.get(ref.collection_name, {})
        col_data.pop(ref.id, None)
        self.db.save()

class MockBatch(MockTransaction):
    def commit(self):
        self.db.save()

class MockFirestoreClient:
    def __init__(self):
        self.filepath = os.path.join(os.path.dirname(__file__), "mock_db.json")
        self.data = {}
        self.load()

    def load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except Exception as e:
                self.data = {}
        else:
            self.data = {
                "centers": {
                    "demo-center-001": {
                        "name": "Demo Center",
                        "centerId": "demo-center-001",
                        "createdAt": "2026-06-13T00:00:00Z"
                    }
                },
                "users": {
                    "placeholder-uid": {
                        "uid": "placeholder-uid",
                        "name": "Demo Admin",
                        "email": "admin@demo.com",
                        "role": "admin",
                        "centerId": "demo-center-001",
                        "status": "approved"
                    },
                    "teacher-uid": {
                        "uid": "teacher-uid",
                        "name": "Demo Teacher",
                        "email": "teacher@demo.com",
                        "role": "teacher",
                        "centerId": "demo-center-001",
                        "status": "approved"
                    },
                    "therapist-uid": {
                        "uid": "therapist-uid",
                        "name": "Demo Therapist",
                        "email": "therapist@demo.com",
                        "role": "therapist",
                        "centerId": "demo-center-001",
                        "status": "approved"
                    }
                }
            }
            self.save()

    def save(self):
        try:
            with open(self.filepath, "w") as f:
                json.dump(self.data, f, indent=2)
        except Exception:
            pass

    def transaction(self):
        return MockTransaction(self)

    def batch(self):
        return MockBatch(self)

    def collection(self, name):
        return MockCollection(name, self)

# ─── Firebase Init & Auth helper ───────────────────────────────────────────────

def mock_mode_forbidden() -> bool:
    """True when the process looks like a deployment rather than a developer machine:
    ENVIRONMENT=production, or running on Cloud Run (K_SERVICE), Render or Railway."""
    if os.getenv("ENVIRONMENT", "").strip().lower() in ("production", "prod"):
        return True
    return any(os.getenv(name) for name in ("K_SERVICE", "RENDER", "RAILWAY_ENVIRONMENT"))


_uses_adc = False


_LOCAL_HOSTS = ("127.0.0.1:", "localhost:")


def using_local_emulators() -> bool:
    """True when both Firestore and Auth point at emulators on this machine (run-local.sh)."""
    return all(os.getenv(name, "").strip().startswith(_LOCAL_HOSTS)
               for name in ("FIRESTORE_EMULATOR_HOST", "FIREBASE_AUTH_EMULATOR_HOST"))


class _EmulatorCredential(credentials.Base):
    """No real identity: the emulators accept any caller, and nothing can reach the live project."""

    def get_credential(self):
        from google.auth.credentials import AnonymousCredentials
        return AnonymousCredentials()


def uses_application_default_credentials() -> bool:
    """True when running on the platform's identity (no key file), e.g. Cloud Run."""
    return _uses_adc


def init_firebase():
    """
    Initialize the Firebase Admin SDK.

    Credentials, in order: the local emulators when FIRESTORE_EMULATOR_HOST and
    FIREBASE_AUTH_EMULATOR_HOST both point at this machine (no credentials at all);
    FIREBASE_CREDENTIALS=adc (the platform's service
    identity, recommended on Cloud Run: no key file to leak); the key file at
    FIREBASE_SERVICE_ACCOUNT_PATH or backend/serviceAccountKey.json; otherwise
    the local mock database, only with ALLOW_LOCAL_MOCK=true off-production.
    """
    global _app, _placeholder_mode, _mock_db, _uses_adc

    if _app is not None or _placeholder_mode:
        return _app

    if using_local_emulators():
        if mock_mode_forbidden():
            raise RuntimeError("Firebase emulator settings are set in a production environment. Remove them.")
        project = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT") or "special-care-360"
        _app = firebase_admin.initialize_app(_EmulatorCredential(), {"projectId": project})
        logging.warning("[Firebase] Using the LOCAL emulators (project %s); no real credentials loaded.", project)
        return _app

    if os.getenv("FIREBASE_CREDENTIALS", "").strip().lower() == "adc":
        try:
            project = os.getenv("FIREBASE_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
            _app = firebase_admin.initialize_app(credentials.ApplicationDefault(),
                                                 {"projectId": project} if project else None)
            _uses_adc = True
            logging.info("[Firebase] Initialized with application default credentials.")
            return _app
        except Exception as e:
            raise RuntimeError("Firebase application default credentials failed") from e

    key_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH", "").strip() or os.path.join(
        os.path.dirname(__file__),
        "serviceAccountKey.json"
    )

    if not os.path.exists(key_path):
        if os.getenv("ALLOW_LOCAL_MOCK", "").lower() != "true":
            raise RuntimeError("Firebase credentials missing. Production cannot use mock mode.")
        if mock_mode_forbidden():
            # Mock mode accepts unsigned tokens; it must never serve real users.
            raise RuntimeError("ALLOW_LOCAL_MOCK is set in a production environment. Remove it and provide credentials.")
        logging.warning("\n"
            "┌──────────────────────────────────────────────────────────────┐\n"
            "│ [Firebase] serviceAccountKey.json NOT found!                 │\n"
            "│ Backend is starting in -> PLACEHOLDER / MOCK DATABASE MODE   │\n"
            "│ To use real Firebase, save your key under:                   │\n"
            "│ backend/serviceAccountKey.json                               │\n"
            "└──────────────────────────────────────────────────────────────┘\n"
        )
        _placeholder_mode = True
        _mock_db = MockFirestoreClient()
        return None

    try:
        cred = credentials.Certificate(key_path)
        _app = firebase_admin.initialize_app(cred)
        logging.info("[Firebase] Initialized successfully with Service Account Key.")
        return _app
    except Exception as e:
        raise RuntimeError("Firebase credential initialization failed") from e

def get_app():
    """Ensure Firebase app or placeholder mode is initialized and return it"""
    if _app is None and not _placeholder_mode:
        init_firebase()
    return _app

def is_placeholder_mode():
    """Return whether the backend is using its local mock database."""
    if _app is None and not _placeholder_mode:
        init_firebase()
    return _placeholder_mode

def get_db():
    """Returns Firestore client or MockFirestore client depending on configuration"""
    global _mock_db
    if _app is None and not _placeholder_mode:
        init_firebase()

    if _placeholder_mode:
        if _mock_db is None:
            _mock_db = MockFirestoreClient()
        return _mock_db

    return firestore.client(app=_app, database_id=database_id())


def database_id() -> str:
    """The Firestore database the API uses: FIRESTORE_DATABASE, or "(default)".

    The live data is in the named database `care360-doha` (me-central1, Doha);
    `(default)` in nam5 is the pre-migration copy. Must match the frontend's
    NEXT_PUBLIC_FIRESTORE_DATABASE, or the API and the app read different data.
    """
    return os.getenv("FIRESTORE_DATABASE", "").strip() or "(default)"

def verify_token(token: str) -> dict:
    """Verify Firebase ID token and return decoded claims (with mock support)"""
    if _app is None and not _placeholder_mode:
        init_firebase()

    if _placeholder_mode:
        try:
            import jwt
            decoded = jwt.decode(token, options={"verify_signature": False})
            uid = decoded.get("user_id") or decoded.get("sub") or decoded.get("uid")
            return {
                "uid": uid,
                "email": decoded.get("email", ""),
                **decoded
            }
        except Exception as err:
            logging.error(f"[Mock Mode] Failed to decode token: {err}")
            raise ValueError(f"Invalid token format: {err}")

    try:
        return firebase_auth.verify_id_token(token, check_revoked=True)
    except Exception as e:
        logging.error(f"[Firebase] Token verification failed: {e}")
        raise

