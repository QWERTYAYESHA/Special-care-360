// Synthetic medication seed for the Firebase emulators. Never run against a real project.
// Run AFTER e2e/seed.mjs (which creates the base users/students and clears emulator data).
//
// What this adds (for E2E Student One / students/s1, center-001):
// - A scheduled medication in students/s1/medicalProfile/main.medications
//   so the Daily Care -> Medication Administration section renders a dose card.
// - No medicationAdministrations record is created for today, so the dose starts as "pending"
//   and the teacher can record it (or see the "not given requires a note" validation).
//
// Notes:
// - medicationTimes() (frontend/lib/medication-api.ts) accepts 24h "HH:MM" or 12h "H:MM AM/PM".
// - dose ID is derived as: `${studentId}__${safeMedicationId}__${date}__${timeHHMM}`.
// - Recording is only allowed by teacher/admin for today's date (per component + firestore.rules).
// - This script sets the medication time to 09:00 (Asia/Karachi care timezone used by the app).

import { mkdir, writeFile } from "node:fs/promises";

const PROJECT = "demo-special-care-360";
const FS = `http://127.0.0.1:8087`;
const AUTH = `http://127.0.0.1:9099`;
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

async function getDoc(path) {
  const res = await fetch(`${FS}/v1/projects/${PROJECT}/databases/(default)/documents/${path}`, {
    headers: { Authorization: "Bearer owner" },
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`getDoc ${path} failed: ${res.status} ${await res.text()}`);
  return await res.json();
}

function fromValue(v) {
  if (!v || typeof v !== "object") return null;
  if ("stringValue" in v) return v.stringValue;
  if ("booleanValue" in v) return v.booleanValue;
  if ("integerValue" in v) return Number(v.integerValue);
  if ("doubleValue" in v) return v.doubleValue;
  if ("nullValue" in v) return null;
  if ("timestampValue" in v) return v.timestampValue;
  if ("arrayValue" in v) return (v.arrayValue.values ?? []).map(fromValue);
  if ("mapValue" in v) {
    const out = {};
    for (const [k, val] of Object.entries(v.mapValue.fields ?? {})) out[k] = fromValue(val);
    return out;
  }
  return null;
}

function decodeDoc(doc) {
  if (!doc?.fields) return {};
  const out = {};
  for (const [k, v] of Object.entries(doc.fields)) out[k] = fromValue(v);
  return out;
}

async function main() {
  await check(`${AUTH}/`, "Auth");
  await check(`${FS}/`, "Firestore");

  // Sanity: ensure base seed was run (s1 exists).
  const s1 = await getDoc("students/s1");
  if (!s1) {
    console.error("students/s1 not found. Run e2e/seed.mjs first, then run this script.");
    process.exit(1);
  }

  // Preserve existing medicalProfile fields where possible; ensure medications is present.
  const existingMedical = decodeDoc(await getDoc("students/s1/medicalProfile/main"));
  const medication = {
    id: "med-e2e-1",
    name: "E2E Test Med",
    dosage: "5 mg",
    frequency: "Once daily",
    time: "09:00",
    times: ["09:00"],
    administeredBy: "Teacher",
  };

  const nextMedical = {
    ...existingMedical,
    allergies: Array.isArray(existingMedical.allergies) ? existingMedical.allergies : [],
    medications: [medication],
  };

  await setDoc("students/s1/medicalProfile/main", nextMedical);

  await mkdir(".auth", { recursive: true });
  await writeFile(
    ".auth/seed-medication.json",
    JSON.stringify(
      {
        studentId: "s1",
        medication,
        note: "Run after e2e/seed.mjs. Creates a pending dose for today (no administration record).",
      },
      null,
      2
    )
  );

  console.log("Medication seed complete for students/s1 (E2E Student One).");
  console.log("- Added medication: E2E Test Med 5 mg at 09:00 (id=med-e2e-1)");
  console.log("- No medicationAdministrations record created (dose should appear as pending for today).");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
