import { initializeApp, getApps, getApp } from "firebase/app";
import { getAuth, connectAuthEmulator, type Auth } from "firebase/auth";
import { getFirestore, connectFirestoreEmulator, type Firestore } from "firebase/firestore";
import { firebaseConfig } from "./firebase-config";

// Test-only: connects to local Firebase emulators when explicitly enabled at build time.
// With the variable unset, nothing below runs and behavior is unchanged.
const USE_EMULATORS = process.env.NEXT_PUBLIC_USE_FIREBASE_EMULATORS === "true";

// Prevent duplicate initialization in Next.js hot-reload
const app = getApps().length === 0 ? initializeApp(firebaseConfig) : getApp();

export const auth = getAuth(app);
export const db = getFirestore(app);

if (USE_EMULATORS && !auth.emulatorConfig) {
  connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
  connectFirestoreEmulator(db, "127.0.0.1", 8087);
}

export function connectSecondaryEmulators(secondaryAuth: Auth, secondaryDb: Firestore): void {
  if (!USE_EMULATORS) return;
  connectAuthEmulator(secondaryAuth, "http://127.0.0.1:9099", { disableWarnings: true });
  connectFirestoreEmulator(secondaryDb, "127.0.0.1", 8087);
}

export default app;