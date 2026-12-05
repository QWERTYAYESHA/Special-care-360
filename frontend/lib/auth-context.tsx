"use client";

import { resetAuditActor } from "./audit";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  ReactNode,
} from "react";
import {
  User,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut,
  GoogleAuthProvider,
  signInWithPopup,
} from "firebase/auth";
import { doc, getDoc, onSnapshot } from "firebase/firestore";
import { auth, db } from "./firebase";
import { UserProfile } from "@/types";

interface AuthContextType {
  user: User | null;
  profile: UserProfile | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<UserProfile>;
  loginWithGoogle: () => Promise<UserProfile>;
  logout: () => Promise<void>;
  getIdToken: () => Promise<string | null>;
}

export const DEFAULT_CENTER_ID = "center-001";

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser]       = useState<User | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);

  // ── Auth state listener ────────────────────────────────────────────────────
  useEffect(() => {
    let stopProfile: (() => void) | undefined;
    const unsubscribe = onAuthStateChanged(auth, async (firebaseUser) => {
      stopProfile?.();
      stopProfile = undefined;
      setUser(firebaseUser);
      if (firebaseUser) {
        // Stay loading until the profile arrives: otherwise the dashboard guard
        // sees "signed in, no profile" for a moment and bounces a page refresh
        // or deep link back to the login screen.
        setLoading(true);
        stopProfile = onSnapshot(doc(db, "users", firebaseUser.uid), snap => {
          const profile = snap.exists() ? { ...snap.data(), uid: firebaseUser.uid } as UserProfile : null;
          setProfile(profile);
          setLoading(false);
          if (profile?.status === "disabled") void signOut(auth);
        }, () => { setProfile(null); setLoading(false); });
      } else {
        setProfile(null);
        setLoading(false);
      }
    });
    return () => { stopProfile?.(); unsubscribe(); };
  }, []);

  // ── Login ──────────────────────────────────────────────────────────────────
  const login = async (email: string, password: string): Promise<UserProfile> => {
    const cred = await signInWithEmailAndPassword(auth, email, password);
    const snap = await getDoc(doc(db, "users", cred.user.uid));
    if (!snap.exists()) {
      await signOut(auth);
      setUser(null);
      setProfile(null);
      throw new Error(
        "This Firebase account has no matching Special Care 360 profile. Ask an administrator to link your account."
      );
    }

    const resolvedProfile = snap.data() as UserProfile;
    setProfile(resolvedProfile);
    return resolvedProfile;
  };

  // ── Login with Google ──────────────────────────────────────────────────────
  const loginWithGoogle = async (): Promise<UserProfile> => {
    const provider = new GoogleAuthProvider();
    const cred = await signInWithPopup(auth, provider);
    const userRef = doc(db, "users", cred.user.uid);
    const snap = await getDoc(userRef);

    if (snap.exists()) {
      const existingProfile = snap.data() as UserProfile;
      setProfile(existingProfile);
      return existingProfile;
    }

    // Accounts are created only by the centre administrator (Staff section for
    // teachers/therapists, Students section for parents). A Google sign-in with
    // no matching profile is refused instead of creating a new account.
    await signOut(auth);
    setUser(null);
    setProfile(null);
    throw new Error(
      "No Special Care 360 account was found for this Google email. Ask your centre administrator to create your account."
    );
  };

  // Accounts are created by an admin (POST /api/admin/users); there is no sign-up here.

  // ── Logout ─────────────────────────────────────────────────────────────────
  const logout = async (): Promise<void> => {
    resetAuditActor();
    // Stop device alerts for this user on this (possibly shared) device. Best
    // effort and time-boxed: signing out must never wait on the network.
    await Promise.race([
      import("./push").then(m => m.disablePush()).catch(() => undefined),
      new Promise(resolve => setTimeout(resolve, 3000)),
    ]);
    await signOut(auth);
    setUser(null);
    setProfile(null);
  };

  // ── Get ID token ───────────────────────────────────────────────────────────
  const getIdToken = async (): Promise<string | null> => {
    if (user) {
      return await user.getIdToken();
    }
    return null;
  };

  return (
    <AuthContext.Provider value={{ user, profile, loading, login, loginWithGoogle, logout, getIdToken }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextType {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
