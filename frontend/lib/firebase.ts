import { initializeApp, getApps, getApp } from "firebase/app";
import { getAuth } from "firebase/auth";
import { getFirestore } from "firebase/firestore";
import { firebaseConfig } from "./firebase-config";

// Prevent duplicate initialization in Next.js hot-reload
const app = getApps().length === 0 ? initializeApp(firebaseConfig) : getApp();

export const auth = getAuth(app);
// Named database (care360-doha, Doha) when set; "(default)" otherwise. Must match
// the API's FIRESTORE_DATABASE so both read the same data.
const databaseId = process.env.NEXT_PUBLIC_FIRESTORE_DATABASE?.trim();
export const db = databaseId ? getFirestore(app, databaseId) : getFirestore(app);
export default app;
