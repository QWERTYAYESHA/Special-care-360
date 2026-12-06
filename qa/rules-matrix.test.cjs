const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { initializeTestEnvironment, assertFails, assertSucceeds } = require('@firebase/rules-unit-testing');
const {
  doc, getDoc, setDoc, updateDoc, deleteDoc, writeBatch, serverTimestamp,
} = require('firebase/firestore');
const { ref, getBytes, uploadString, deleteObject } = require('firebase/storage');

let env;

const linked = { studentId: 's1', centerId: 'c1', parentId: 'p1' };
const seededPaths = {
  'students/s1': {
    name: 'Ayaan', centerId: 'c1', parentId: 'p1', teacherId: 't1',
    therapistIds: ['h1'], caregiverIds: ['cg1'],
  },
  'students/s1/medicalProfile/main': { allergies: ['peanuts'], medications: [] },
  'students/s1/carePlan/main': { goals: [{ id: 'g1', title: 'Speak' }], version: 1 },
  'students/s1/iepRecords/iep1': { studentId: 's1', centerId: 'c1', goals: [] },
  'students/s1/medicationAdministrations/dose1': {
    ...linked, medicationId: 'm1', date: '2026-12-04', scheduledTime: '09:00',
    status: 'administered', administeredBy: 't1',
  },
  'dailyCareJournals/j1': { ...linked, date: '2026-12-04', submittedBy: 't1', notes: 'Good' },
  'abcIncidents/abc1': { ...linked, loggedBy: 't1', behavior: 'flapping' },
  'panicAlerts/pa1': {
    id: 'pa1', ...linked, reportedBy: { uid: 't1' }, emergencyType: 'elopement',
    description: 'Left room', location: 'Room 1', timestamp: '2026-12-04T09:00:00Z',
    status: 'active', resolvedAt: null, resolvedBy: null, deliveryStatus: 'pending',
  },
  'notifications/n1': {
    ...linked, senderId: 't1', recipientId: 'cg1', type: 'daily_journal', read: false,
  },
  'staff/st1': { centerId: 'c1', name: 'Teacher One', role: 'teacher' },
  'invoices/inv1': { ...linked, amount: 5000, status: 'pending' },
  'payments/pay1': { ...linked, invoiceId: 'inv1', amount: 5000 },
  'teletherapySessions/ts1': { ...linked, therapistId: 'h1', status: 'scheduled' },
  'homePlanActivities/hpa1': { ...linked, assignedBy: 'h1', title: 'Practice' },
  'homePlanLogs/hpl1': { ...linked, activityId: 'hpa1', completed: true },
  'homePlanMessages/hpm1': { ...linked, activityId: 'hpa1', senderId: 'p1', senderRole: 'parent', text: 'Done' },
  'regressionAlerts/ra1': { ...linked, goalId: 'g1', resolved: false },
  'milestoneObservations/mo1': { ...linked, goalId: 'g1', mastery: 75 },
  'studentDocuments/doc1': { ...linked, filename: 'report.pdf' },
  'onlinePayments/op1': { ...linked, tracker: 'trk_1', invoiceId: 'inv1' },
  'appointmentReminders/ar1': { ...linked, sessionId: 'sess1', window: '24h' },
  'careMessages/cm1': {
    ...linked, senderId: 'h1', senderName: 'Therapist', senderRole: 'therapist', text: 'Update',
  },
  'auditLogs/al1': {
    centerId: 'c1', actorUid: 'a1', actorName: 'Admin', actorRole: 'admin',
    action: 'approve_user', targetType: 'user', targetId: 't1', studentId: '', summary: 'Approved', source: 'web',
  },
  'regressionState/rs1': { ...linked, consecutiveDrops: 1 },
  'therapySessions/sess1': {
    ...linked, therapistId: 'h1', createdBy: 'h1', title: 'Speech', status: 'scheduled',
  },
};

const ALL_ACTORS = ['a1', 't1', 'h1', 'p1', 'cg1', 'pending', 'unauth'];

function dbFor(actor) {
  return actor === 'unauth'
    ? env.unauthenticatedContext().firestore()
    : env.authenticatedContext(actor).firestore();
}

function storageFor(actor) {
  return actor === 'unauth'
    ? env.unauthenticatedContext().storage()
    : env.authenticatedContext(actor).storage();
}

before(async () => {
  env = await initializeTestEnvironment({
    projectId: 'demo-special-care-matrix',
    firestore: {
      host: '127.0.0.1',
      port: 8087,
      rules: readFileSync('../firestore.rules', 'utf8'),
    },
    storage: {
      host: '127.0.0.1',
      port: 9199,
      rules: readFileSync('../storage.rules', 'utf8'),
    },
  });
  await env.clearFirestore();
  await env.withSecurityRulesDisabled(async (ctx) => {
    const db = ctx.firestore();
    const batch = writeBatch(db);
    batch.set(doc(db, 'centers/c1'), { centerId: 'c1', name: 'Center 1' });
    batch.set(doc(db, 'centers/c2'), { centerId: 'c2', name: 'Center 2' });
    const users = [
      ['a1', 'admin', 'c1', 'approved'],
      ['a2', 'admin', 'c2', 'approved'],
      ['t1', 'teacher', 'c1', 'approved'],
      ['t2', 'teacher', 'c1', 'approved'],
      ['h1', 'therapist', 'c1', 'approved'],
      ['h2', 'therapist', 'c1', 'approved'],
      ['p1', 'parent', 'c1', 'approved'],
      ['p2', 'parent', 'c1', 'approved'],
      ['cg1', 'caregiver', 'c1', 'approved'],
      ['pending', 'teacher', 'c1', 'pending'],
    ];
    for (const [uid, role, centerId, status] of users) {
      batch.set(doc(db, 'users', uid), { uid, role, centerId, status, name: uid });
    }
    for (const [path, data] of Object.entries(seededPaths)) {
      batch.set(doc(db, path), data);
    }
    await batch.commit();
  });
});

after(async () => {
  if (env) await env.cleanup();
});

test('Firestore Matrix: READ permissions across all collections and all 7 actor types + cross-scope', async () => {
  // Expected read matrix: [collectionDocPath, array of actors allowed to read]
  const readExpectations = [
    ['users/t1', ['a1', 't1']],
    ['centers/c1', ['a1', 't1', 'h1', 'p1', 'cg1', 'pending']],
    ['students/s1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['students/s1/medicalProfile/main', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['students/s1/carePlan/main', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['students/s1/iepRecords/iep1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['students/s1/medicationAdministrations/dose1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['dailyCareJournals/j1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['abcIncidents/abc1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['panicAlerts/pa1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['notifications/n1', ['cg1']], // recipientId == cg1
    ['staff/st1', ['a1', 't1', 'h1']],
    ['invoices/inv1', ['a1', 'p1']], // caregiver excluded on invoices
    ['payments/pay1', ['a1', 'p1']], // caregiver excluded on payments
    ['teletherapySessions/ts1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['homePlanActivities/hpa1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['homePlanLogs/hpl1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['homePlanMessages/hpm1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['regressionAlerts/ra1', ['a1', 't1', 'h1']], // guardians excluded
    ['milestoneObservations/mo1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['studentDocuments/doc1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['onlinePayments/op1', []],
    ['appointmentReminders/ar1', []],
    ['careMessages/cm1', ['a1', 't1', 'h1', 'p1', 'cg1']],
    ['auditLogs/al1', ['a1']],
    ['regressionState/rs1', []],
    ['therapySessions/sess1', ['a1', 't1', 'h1', 'p1']], // caregiver excluded on therapySessions
  ];

  for (const [docPath, allowedActors] of readExpectations) {
    for (const actor of ALL_ACTORS) {
      const refDoc = doc(dbFor(actor), docPath);
      if (allowedActors.includes(actor)) {
        await assertSucceeds(getDoc(refDoc));
      } else {
        await assertFails(getDoc(refDoc));
      }
    }
  }

  // Cross-scope denials: other parent p2, unassigned teacher t2, unassigned therapist h2, other center admin a2
  await assertFails(getDoc(doc(dbFor('p2'), 'students/s1')));
  await assertFails(getDoc(doc(dbFor('p2'), 'students/s1/medicalProfile/main')));
  await assertFails(getDoc(doc(dbFor('p2'), 'invoices/inv1')));
  await assertFails(getDoc(doc(dbFor('t2'), 'students/s1')));
  await assertFails(getDoc(doc(dbFor('h2'), 'students/s1/carePlan/main')));
  await assertFails(getDoc(doc(dbFor('a2'), 'students/s1')));
  await assertFails(getDoc(doc(dbFor('a2'), 'auditLogs/al1')));
});

test('Firestore Matrix: CREATE, UPDATE, DELETE across clinical, operational, and server-only collections', async () => {
  // Server-only / API-owned collections cannot be written by ANY client role including admin
  const serverOnlyDocs = [
    ['studentDocuments/doc_new', { ...linked, filename: 'x.pdf' }],
    ['onlinePayments/op_new', { ...linked, tracker: 't2' }],
    ['appointmentReminders/ar_new', { ...linked, window: '24h' }],
    ['regressionState/rs_new', { ...linked }],
    ['regressionAlerts/ra_new', { ...linked, resolved: false }],
    ['milestoneObservations/mo_new', { ...linked, mastery: 80 }],
  ];
  for (const actor of ALL_ACTORS) {
    const db = dbFor(actor);
    for (const [p, payload] of serverOnlyDocs) {
      await assertFails(setDoc(doc(db, p), payload));
    }
    // Delete never allowed on users, centers, students, medical, carePlan, iep, medAdmin, panic, payments, invoices, teletherapy, logs, messages, auditLogs
    for (const protectedPath of [
      'users/t1', 'centers/c1', 'students/s1', 'students/s1/medicalProfile/main',
      'students/s1/carePlan/main', 'students/s1/iepRecords/iep1',
      'students/s1/medicationAdministrations/dose1', 'panicAlerts/pa1',
      'payments/pay1', 'invoices/inv1', 'teletherapySessions/ts1',
      'homePlanLogs/hpl1', 'homePlanMessages/hpm1', 'careMessages/cm1', 'auditLogs/al1',
    ]) {
      await assertFails(deleteDoc(doc(db, protectedPath)));
    }
  }

  // Daily care journal: only admin & assigned teacher can create/update; admin only delete
  for (const denied of ['h1', 'p1', 'p2', 'cg1', 'pending', 'unauth', 't2', 'a2']) {
    await assertFails(setDoc(doc(dbFor(denied), 'dailyCareJournals/j_denied'), {
      ...linked, submittedBy: denied === 'unauth' ? 'x' : denied, date: '2026-12-05',
    }));
  }
  await assertSucceeds(setDoc(doc(dbFor('t1'), 'dailyCareJournals/j_t1'), {
    ...linked, submittedBy: 't1', date: '2026-12-05',
  }));
  await assertFails(deleteDoc(doc(dbFor('t1'), 'dailyCareJournals/j_t1')));
  await assertSucceeds(deleteDoc(doc(dbFor('a1'), 'dailyCareJournals/j_t1')));

  // ABC incidents: staff create, admin-only update/delete
  for (const denied of ['p1', 'cg1', 'pending', 'unauth', 't2']) {
    await assertFails(setDoc(doc(dbFor(denied), 'abcIncidents/abc_d'), {
      ...linked, loggedBy: denied === 'unauth' ? 'x' : denied,
    }));
  }
  await assertSucceeds(setDoc(doc(dbFor('h1'), 'abcIncidents/abc_h1'), { ...linked, loggedBy: 'h1' }));
  await assertFails(updateDoc(doc(dbFor('h1'), 'abcIncidents/abc_h1'), { behavior: 'updated' }));
  await assertSucceeds(updateDoc(doc(dbFor('a1'), 'abcIncidents/abc_h1'), { behavior: 'admin-updated' }));

  // Invoices & payments: admin create only; parent can ONLY submit transferSubmission once on pending invoice
  for (const actor of ['t1', 'h1', 'p1', 'cg1', 'pending', 'unauth']) {
    await assertFails(setDoc(doc(dbFor(actor), 'invoices/inv_x'), { ...linked, amount: 100 }));
    await assertFails(setDoc(doc(dbFor(actor), 'payments/pay_x'), { ...linked, amount: 100 }));
  }
  await assertSucceeds(setDoc(doc(dbFor('a1'), 'invoices/inv_a1'), { ...linked, amount: 100, status: 'pending' }));
  await assertFails(updateDoc(doc(dbFor('p1'), 'invoices/inv_a1'), { status: 'paid' }));
  await assertSucceeds(updateDoc(doc(dbFor('p1'), 'invoices/inv_a1'), {
    transferSubmission: { reference: 'TXN-1234', submittedBy: 'p1', submittedAt: serverTimestamp(), status: 'pending' },
  }));

  // Therapy sessions: staff create, therapist/admin update/delete, parent & caregiver denied write
  for (const actor of ['p1', 'cg1', 'pending', 'unauth']) {
    await assertFails(setDoc(doc(dbFor(actor), 'therapySessions/sess_x'), {
      ...linked, therapistId: 'h1', createdBy: actor,
    }));
  }
  await assertSucceeds(setDoc(doc(dbFor('t1'), 'therapySessions/sess_t1'), {
    ...linked, therapistId: 'h1', createdBy: 't1',
  }));
  await assertFails(deleteDoc(doc(dbFor('t1'), 'therapySessions/sess_t1')));
  await assertSucceeds(deleteDoc(doc(dbFor('a1'), 'therapySessions/sess_t1')));
});

test('Firestore Matrix: Self-service role/status escalation denied & Caregiver read-only checks', async () => {
  // Nobody can escalate or alter their own role, status, centerId, or uid
  for (const actor of ['t1', 'h1', 'p1', 'cg1', 'pending']) {
    const db = dbFor(actor);
    const statusChange = actor === 'pending' ? { status: 'approved' } : { status: 'pending' };
    for (const forbidden of [{ role: 'admin' }, statusChange, { status: 'disabled' }, { centerId: 'c2' }, { uid: 'a1' }]) {
      await assertFails(updateDoc(doc(db, 'users', actor), forbidden));
    }
  }
  // Only name / photoUrl allowed on own profile
  await assertSucceeds(updateDoc(doc(dbFor('cg1'), 'users/cg1'), { name: 'Grandmother Updated' }));

  // Self-registration must enforce status=='pending' and uid==auth.uid
  await assertFails(setDoc(doc(dbFor('new_approved'), 'users/new_approved'), {
    uid: 'new_approved', role: 'caregiver', centerId: 'c1', status: 'approved',
  }));
  await assertSucceeds(setDoc(doc(dbFor('new_pending'), 'users/new_pending'), {
    uid: 'new_pending', role: 'caregiver', centerId: 'c1', status: 'pending',
  }));

  // Caregiver read-only enforcement across all non-messaging collections
  const cgDb = dbFor('cg1');
  const caregiverDeniedWrites = [
    setDoc(doc(cgDb, 'students/s_cg'), { name: 'X', centerId: 'c1', parentId: 'p1', teacherId: 't1', therapistIds: ['h1'] }),
    setDoc(doc(cgDb, 'students/s1/medicalProfile/m2'), { allergies: [] }),
    setDoc(doc(cgDb, 'students/s1/carePlan/cp2'), { goals: [] }),
    setDoc(doc(cgDb, 'students/s1/iepRecords/i2'), { ...linked }),
    setDoc(doc(cgDb, 'students/s1/medicationAdministrations/d2'), { ...linked, administeredBy: 'cg1', status: 'administered' }),
    setDoc(doc(cgDb, 'dailyCareJournals/j_cg'), { ...linked, submittedBy: 'cg1' }),
    setDoc(doc(cgDb, 'abcIncidents/a_cg'), { ...linked, loggedBy: 'cg1' }),
    setDoc(doc(cgDb, 'panicAlerts/p_cg'), {
      id: 'p_cg', ...linked, reportedBy: { uid: 'cg1' }, emergencyType: 'x', description: 'x',
      location: 'x', timestamp: 'x', status: 'active', resolvedAt: null, resolvedBy: null, deliveryStatus: 'pending',
    }),
    setDoc(doc(cgDb, 'homePlanActivities/h_cg'), { ...linked, assignedBy: 'cg1' }),
    setDoc(doc(cgDb, 'homePlanLogs/hl_cg'), { ...linked, activityId: 'hpa1' }),
    setDoc(doc(cgDb, 'invoices/inv_cg'), { ...linked, amount: 1 }),
    setDoc(doc(cgDb, 'therapySessions/ts_cg'), { ...linked, createdBy: 'cg1' }),
  ];
  for (const op of caregiverDeniedWrites) {
    await assertFails(op);
  }
  // Note per firestore.rules: caregivers CAN send careMessages and homePlanMessages (comment line 46: "sees the child read-only and may message")
  await assertSucceeds(setDoc(doc(cgDb, 'careMessages/cm_cg'), {
    ...linked, senderId: 'cg1', senderName: 'Caregiver', senderRole: 'caregiver',
    text: 'Checking in', createdAt: serverTimestamp(),
  }));
});

test('Firestore Matrix: auditLogs are append-only, web-only, and cannot be forged/edited/deleted', async () => {
  // Non-admins cannot read auditLogs
  for (const actor of ['t1', 'h1', 'p1', 'cg1', 'pending', 'unauth', 'a2']) {
    await assertFails(getDoc(doc(dbFor(actor), 'auditLogs/al1')));
  }
  // Admin can read own center
  await assertSucceeds(getDoc(doc(dbFor('a1'), 'auditLogs/al1')));

  // Forged actorUid / forged actorRole / non-'web' source rejected even for admin
  await assertFails(setDoc(doc(dbFor('a1'), 'auditLogs/forged1'), {
    centerId: 'c1', actorUid: 't1', actorName: 'Admin', actorRole: 'admin',
    action: 'x', targetType: 't', targetId: '1', studentId: 's1', summary: 's', source: 'web', at: serverTimestamp(),
  }));
  await assertFails(setDoc(doc(dbFor('t1'), 'auditLogs/forged2'), {
    centerId: 'c1', actorUid: 't1', actorName: 'T', actorRole: 'teacher',
    action: 'x', targetType: 't', targetId: '1', studentId: 's1', summary: 's', source: 'api', at: serverTimestamp(),
  }));
  // Valid web entry by approved user succeeds; update/delete always fail
  await assertSucceeds(setDoc(doc(dbFor('t1'), 'auditLogs/valid_t1'), {
    centerId: 'c1', actorUid: 't1', actorName: 'T', actorRole: 'teacher',
    action: 'view', targetType: 'student', targetId: 's1', studentId: 's1', summary: 'Opened chart', source: 'web', at: serverTimestamp(),
  }));
  await assertFails(updateDoc(doc(dbFor('a1'), 'auditLogs/valid_t1'), { summary: 'tampered' }));
  await assertFails(deleteDoc(doc(dbFor('a1'), 'auditLogs/valid_t1')));
});

test('Storage Rules: browser access strictly denied (allow read, write: if false) for ALL roles + unauth', async () => {
  const paths = [
    'students/s1/documents/report.pdf',
    'progress-videos/c1/s1/vid.mp4',
    'users/a1/avatar.png',
  ];
  for (const actor of ALL_ACTORS) {
    const storage = storageFor(actor);
    for (const p of paths) {
      const objRef = ref(storage, p);
      await assertFails(uploadString(objRef, 'synthetic-payload'));
      await assertFails(getBytes(objRef));
      await assertFails(deleteObject(objRef));
    }
  }
});
