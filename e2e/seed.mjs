// Synthetic seed for the Firebase emulators. Never run against a real project.
// ASSUMPTION: regressionAlerts field names below are guesses. Verify them against
// backend/routers/regression.py and frontend/lib/firestore-api.ts before trusting BUG-12 results.
import { mkdir, writeFile } from "node:fs/promises";

const PROJECT = "demo-special-care-360";
const FS = `http://127.0.0.1:8087`;
const AUTH = `http://127.0.0.1:9099`;
const PASSWORD = "E2e-Pass-123!";
const OWNER = { Authorization: "Bearer owner", "Content-Type": "application/json" };

function toValue(v) {
  if (v === null) return { nullValue: null };
  if (typeof v === "string") return { stringValue: v };
  if (typeof v === "boolean") return { booleanValue: v };
  if (typeof v === "number") return Number.isInteger(v) ? { integerValue: String(v) } : { doubleValue: v };
  if (v instanceof Date) return { timestampValue: v.toISOString() };
  if (Array.isArray(v)) return { arrayValue: { values: v.map(toValue) } };
  return { mapValue: { fields: Object.fromEntries(Object.entries(v).map(([k, x]) => [k, toValue(x)])) } };
}

async function check(url, label) {
  try {
    await fetch(url);
  } catch {
    console.error(`${label} emulator not reachable at ${url}. Start the emulators first.`);
    process.exit(1);
  }
}

async function setDoc(path, data) {
  const fields = Object.fromEntries(Object.entries(data).map(([k, v]) => [k, toValue(v)]));
  const res = await fetch(`${FS}/v1/projects/${PROJECT}/databases/(default)/documents/${path}`, {
    method: "PATCH",
    headers: OWNER,
    body: JSON.stringify({ fields }),
  });
  if (!res.ok) throw new Error(`setDoc ${path} failed: ${res.status} ${await res.text()}`);
}

async function createUser(email, name) {
  const res = await fetch(`${AUTH}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=fake-api-key`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password: PASSWORD, displayName: name, returnSecureToken: true }),
  });
  if (!res.ok) throw new Error(`signUp ${email} failed: ${res.status} ${await res.text()}`);
  return (await res.json()).localId;
}

async function main() {
  await check(`${AUTH}/`, "Auth");
  await check(`${FS}/`, "Firestore");

  // Clear previous synthetic data so every run starts clean.
  await fetch(`${FS}/emulator/v1/projects/${PROJECT}/databases/(default)/documents`, { method: "DELETE" });
  await fetch(`${AUTH}/emulator/v1/projects/${PROJECT}/accounts`, { method: "DELETE" });

  const now = new Date();
  const C1 = "center-001";
  const C2 = "center-002";

  await setDoc(`centers/${C1}`, { centerId: C1, name: "E2E Centre One", createdAt: now });
  await setDoc(`centers/${C2}`, { centerId: C2, name: "E2E Centre Two", createdAt: now });

  const people = [
    { key: "admin", email: "admin@e2e.test", name: "E2E Admin", role: "admin", centerId: C1 },
    { key: "teacher", email: "teacher@e2e.test", name: "E2E Teacher", role: "teacher", centerId: C1 },
    { key: "therapist", email: "therapist@e2e.test", name: "E2E Therapist", role: "therapist", centerId: C1 },
    { key: "parent", email: "parent@e2e.test", name: "E2E Parent", role: "parent", centerId: C1 },
    { key: "caregiver", email: "caregiver@e2e.test", name: "E2E Caregiver", role: "caregiver", centerId: C1 },
    { key: "parent2", email: "parent2@e2e.test", name: "E2E Parent Two", role: "parent", centerId: C2 },
  ];

  const uids = {};
  for (const p of people) {
    uids[p.key] = await createUser(p.email, p.name);
    await setDoc(`users/${uids[p.key]}`, {
      uid: uids[p.key], name: p.name, email: p.email, role: p.role,
      centerId: p.centerId, status: "approved", createdAt: now,
    });
  }

  // Student 1 (centre one), linked to every role.
  await setDoc("students/s1", {
    name: "E2E Student One", centerId: C1, parentId: uids.parent, teacherId: uids.teacher,
    teacherIds: [uids.teacher], therapistIds: [uids.therapist], caregiverIds: [uids.caregiver], createdAt: now,
  });
  await setDoc("students/s1/medicalProfile/main", { allergies: [] });
  await setDoc("students/s1/carePlan/main", { goals: [] });

  // Student 2 (centre two), only parent2 is linked.
  await setDoc("students/s2", {
    name: "E2E Student Two", centerId: C2, parentId: uids.parent2, teacherId: "",
    teacherIds: [], therapistIds: [], caregiverIds: [], createdAt: now,
  });
  await setDoc("students/s2/medicalProfile/main", { allergies: [] });
  await setDoc("students/s2/carePlan/main", { goals: [] });

  // Centre two private regression alert, used for the BUG-12 cross-centre test.
  await setDoc("regressionAlerts/alert-c2", {
    centerId: C2, studentId: "s2", studentName: "E2E Student Two", parentId: uids.parent2,
    goalName: "Private goal (centre two)", status: "unresolved",
    previousMastery: 85, currentMastery: 60, createdAt: now,
  });

  await mkdir(".auth", { recursive: true });
  await writeFile(".auth/seed.json", JSON.stringify({ password: PASSWORD, uids, people }, null, 2));
  console.log("Seed complete. UIDs saved to .auth/seed.json (gitignored).");
}

main().catch((e) => { console.error(e); process.exit(1); });