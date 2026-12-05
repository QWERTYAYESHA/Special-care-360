import { expect, test } from "@playwright/test";
import { writeFile } from "node:fs/promises";
import path from "node:path";

/**
 * BUG-12 probe (Stage 4a) - cross-centre regression alert access.
 *
 * What this does (real request, no mocking):
 * 1. Signs in as a seeded parent from centre-001 via the Firebase Auth emulator REST API.
 * 2. Calls the running backend directly (default http://127.0.0.1:8014) with that ID token:
 *      GET /api/regression/alerts?centerId=center-002&unresolvedOnly=true
 *    (centre-002 alert is seeded by e2e/seed.mjs as alert-c2 / student s2)
 * 3. Reports the REAL HTTP status code and response body (console + attached artifact).
 *
 * IMPORTANT precondition (source-verified; agent did not verify runtime):
 * - The backend must be able to verify Firebase Auth emulator tokens and read the same
 *   emulator/seeded user profile. From source:
 *   - backend/firebase_admin_init.py: in placeholder mode it decodes JWT without signature
 *     BUT reads users from local mock_db.json (won't contain emulator-seeded users).
 *   - In real Firebase Admin mode it calls firebase_auth.verify_id_token(..., check_revoked=True),
 *     which will reject emulator tokens unless FIREBASE_AUTH_EMULATOR_HOST is set and the
 *     Admin SDK/project is configured for the emulator project (demo-special-care-360).
 * - Therefore the backend under test should be started with emulator env vars, e.g.:
 *     FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099
 *     FIRESTORE_EMULATOR_HOST=127.0.0.1:8087
 *     GCLOUD_PROJECT=demo-special-care-360
 *     (and a service account / ADC compatible with emulator use as required by your setup)
 *   If the backend returns 401 "Invalid or revoked token", it likely cannot verify emulator tokens.
 */

const AUTH_EMULATOR = process.env.AUTH_EMULATOR_URL ?? "http://127.0.0.1:9099";
const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8014";
const PROJECT = "demo-special-care-360";
const PARENT_EMAIL = "parent@e2e.test";
const PASSWORD = "E2e-Pass-123!";

async function signInEmulator(email: string, password: string): Promise<{ idToken: string; localId: string }> {
  const res = await fetch(
    `${AUTH_EMULATOR}/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=fake-api-key`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, returnSecureToken: true }),
    }
  );
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`Auth emulator sign-in failed: HTTP ${res.status} body=${text}`);
  }
  const json = JSON.parse(text) as { idToken?: string; localId?: string };
  if (!json.idToken || !json.localId) {
    throw new Error(`Auth emulator sign-in missing idToken/localId: ${text}`);
  }
  return { idToken: json.idToken, localId: json.localId };
}

test("BUG-12 probe: parent from center-001 requests center-002 regression alerts", async () => {
  test.setTimeout(30_000);

  // 1) Sign in as centre-001 parent via Auth emulator.
  const { idToken, localId } = await signInEmulator(PARENT_EMAIL, PASSWORD);
  console.log(`[BUG-12] signed in as ${PARENT_EMAIL} localId=${localId} (token length=${idToken.length})`);

  // 2) Call backend directly for OTHER centre's alerts.
  const target = `${BACKEND_URL}/api/regression/alerts?centerId=center-002&unresolvedOnly=true`;
  const res = await fetch(target, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${idToken}`,
      Accept: "application/json",
    },
  });

  const bodyText = await res.text();
  let bodyJson: unknown = null;
  try {
    bodyJson = JSON.parse(bodyText);
  } catch {
    // leave as text
  }

  // 3) Report real status/body (this is the evidence; no fabricated pass/fail claim).
  const report = {
    bug: "BUG-12",
    description:
      "Parent from center-001 requested regression alerts for center-002 via backend /api/regression/alerts",
    request: {
      method: "GET",
      url: target,
      actorEmail: PARENT_EMAIL,
      actorLocalId: localId,
      actorCenterExpected: "center-001",
      requestedCenterId: "center-002",
    },
    response: {
      status: res.status,
      ok: res.ok,
      bodyText,
      bodyJson,
    },
    interpretation: {
      note:
        "BUG-12 is open when this returns 200 with center-002 alert data for a center-001 parent. A 401 may indicate the backend cannot verify emulator tokens (see file header). A 403/empty authorized result would be the expected secure behavior.",
    },
  };

  console.log("[BUG-12] REAL RESPONSE STATUS:", res.status);
  console.log("[BUG-12] REAL RESPONSE BODY:", bodyText);

  const outPath = path.join(process.cwd(), "screenshots", "bug12-response.json");
  await writeFile(outPath, JSON.stringify(report, null, 2), "utf8");
  console.log(`[BUG-12] wrote ${outPath}`);

  await test.info().attach("bug12-response.json", {
    body: JSON.stringify(report, null, 2),
    contentType: "application/json",
  });

  // Minimal factual assertion: we actually got an HTTP response. The status/body is reported above.
  expect(typeof res.status).toBe("number");
  expect(res.status).toBeGreaterThanOrEqual(100);
});
