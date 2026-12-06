"""Background missed-dose detection for scheduled medication administrations."""

import logging
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from firebase_admin import firestore

import push
from firebase_admin_init import get_db, is_placeholder_mode
from medication_schedule import (
    dose_id,
    dose_is_overdue,
    notification_id,
    scheduled_times,
)

logger = logging.getLogger(__name__)
GRACE_MINUTES = 60


def _commit_missed_dose(
    db, dose_ref, notification_targets, dose_data, student_name, medication_name
):
    transaction = db.transaction()

    @firestore.transactional
    def commit(transaction):
        dose_snapshot = dose_ref.get(transaction=transaction)
        should_alert = not dose_snapshot.exists
        if dose_snapshot.exists:
            existing = dose_snapshot.to_dict() or {}
            should_alert = (
                existing.get("status") in ("not_administered", "missed")
                and not existing.get("alertSent", False)
                and bool(notification_targets)
            )

        notification_snapshots = []
        if should_alert:
            notification_snapshots = [
                reference.get(transaction=transaction)
                for _, reference in notification_targets
            ]

        if not dose_snapshot.exists:
            transaction.create(dose_ref, {
                **dose_data,
                "status": "missed",
                "alertSent": bool(notification_targets),
                "createdAt": firestore.SERVER_TIMESTAMP,
                "updatedAt": firestore.SERVER_TIMESTAMP,
            })
        elif should_alert:
            transaction.update(dose_ref, {
                "alertSent": True,
                "updatedAt": firestore.SERVER_TIMESTAMP,
            })

        if should_alert:
            for (recipient_id, reference), snapshot in zip(
                notification_targets, notification_snapshots
            ):
                if not snapshot.exists:
                    transaction.create(reference, {
                        "recipientId": recipient_id,
                        "senderId": "system",
                        "type": "missed_medication",
                        "title": "Missed medication dose",
                        "message": (
                            f"{student_name} has a missed dose of {medication_name} "
                            f"scheduled for {dose_data['scheduledTime']}."
                        ),
                        "studentId": dose_data["studentId"],
                        "medicationId": dose_data["medicationId"],
                        "doseId": dose_ref.id,
                        "read": False,
                        "createdAt": firestore.SERVER_TIMESTAMP,
                    })
        return should_alert

    return commit(transaction)


# The schedule (who takes what, when) changes rarely, so it is cached and
# rebuilt every MEDICATION_SCHEDULE_TTL_SECONDS instead of re-reading every
# student and medical profile each minute. A new or changed medication is
# picked up within that time, well inside the 60-minute grace period.
SCHEDULE_TTL_SECONDS = max(30, int(os.getenv("MEDICATION_SCHEDULE_TTL_SECONDS", "300")))
_cache = {"db": None, "built": 0.0, "schedule": [], "admins": {}, "settled": set()}


def reset_cache():
    _cache.update(db=None, built=0.0, schedule=[], admins={}, settled=set())


def _load_schedule(db):
    """Students on medication, with what the scan needs from each.

    Reads every medical profile once (one collection-group query) and only the
    student documents of children who have medications.
    """
    medications_by_student = {}
    for snapshot in db.collection_group("medicalProfile").stream():
        parts = snapshot.reference.path.split("/")
        if len(parts) != 4 or parts[0] != "students" or parts[3] != "main":
            continue
        medications = (snapshot.to_dict() or {}).get("medications") or []
        if isinstance(medications, list) and any(isinstance(m, dict) for m in medications):
            medications_by_student[parts[1]] = medications

    schedule = []
    ids = sorted(medications_by_student)
    for i in range(0, len(ids), 100):
        refs = [db.collection("students").document(student_id) for student_id in ids[i:i + 100]]
        for snapshot in db.get_all(refs):
            student = snapshot.to_dict() if snapshot.exists else None
            if not student or student.get("archivedAt"):
                continue
            student_id = snapshot.reference.path.split("/")[1]
            schedule.append((student_id, student, medications_by_student[student_id]))

    admins = {}
    for snapshot in db.collection("users").where("role", "==", "admin").stream():
        user = snapshot.to_dict() or {}
        if user.get("status") == "approved":
            admins.setdefault(user.get("centerId"), set()).add(snapshot.id)
    return schedule, admins


def _schedule(db):
    stale = time.monotonic() - _cache["built"] >= SCHEDULE_TTL_SECONDS
    if _cache["db"] is not db or stale:
        schedule, admins = _load_schedule(db)
        # Doses already settled are re-checked once per rebuild, so a record
        # corrected later (administered -> not administered) is still caught.
        _cache.update(db=db, built=time.monotonic(), schedule=schedule, admins=admins, settled=set())
    return _cache["schedule"], _cache["admins"], _cache["settled"]


def _needs_action(snapshot):
    """A dose needs a transaction if it has no record yet, or was recorded as
    not given and nobody has been alerted."""
    if not snapshot.exists:
        return True
    data = snapshot.to_dict() or {}
    return data.get("status") in ("not_administered", "missed") and not data.get("alertSent", False)


def check_missed_medication_doses(now=None):
    """Create missed records and recipient notifications once their grace expires."""
    if is_placeholder_mode():
        logger.info("Skipping medication monitor while using placeholder Firestore.")
        return 0

    timezone = ZoneInfo("Asia/Karachi")
    now = now or datetime.now(timezone)
    now = now.astimezone(timezone)
    db = get_db()
    checkpoint_ref = db.collection("systemState").document("medicationMonitor")
    checkpoint = checkpoint_ref.get().to_dict() or {}
    previous = checkpoint.get("checkedThrough")
    first_day = datetime.fromisoformat(previous).astimezone(timezone).date() if previous else now.date() - timedelta(days=1)
    # Bound each scan, but persist the cursor so arbitrarily long outages catch up.
    last_day = min(now.date(), first_day + timedelta(days=6))
    days = [(first_day + timedelta(days=offset)).isoformat()
            for offset in range((last_day - first_day).days + 1)]
    failed = False
    schedule, admins, settled = _schedule(db)

    # 1. Every overdue dose in the window not already known to be settled.
    candidates = []
    for student_id, student, medications in schedule:
        for index, medication in enumerate(medications):
            if not isinstance(medication, dict):
                continue
            medication_id = str(medication.get("id") or f"legacy-{index}")
            for day in days:
                if medication.get("startDate") and day < medication["startDate"][:10]:
                    continue
                if medication.get("endDate") and day > medication["endDate"][:10]:
                    continue
                for scheduled_time in scheduled_times(medication):
                    due_at = datetime.strptime(f"{day} {scheduled_time}", "%Y-%m-%d %H:%M").replace(tzinfo=timezone)
                    if not dose_is_overdue(now, due_at, GRACE_MINUTES):
                        continue
                    dose_document_id = dose_id(student_id, medication_id, day, scheduled_time)
                    if dose_document_id not in settled:
                        candidates.append((student_id, student, medication, medication_id,
                                           day, scheduled_time, dose_document_id))

    # 2. Read their records in batches; only doses that need action get a transaction.
    created_or_alerted = 0
    for i in range(0, len(candidates), 100):
        chunk = candidates[i:i + 100]
        refs = [db.collection("students").document(c[0]).collection("medicationAdministrations").document(c[6])
                for c in chunk]
        try:
            snapshots = {snapshot.reference.path: snapshot for snapshot in db.get_all(refs)}
        except Exception:
            failed = True
            logger.exception("Could not read medication administration records")
            continue
        for (student_id, student, medication, medication_id, day, scheduled_time,
             dose_document_id), dose_ref in zip(chunk, refs):
            snapshot = snapshots.get(dose_ref.path)
            if snapshot is not None and not _needs_action(snapshot):
                settled.add(dose_document_id)
                continue
            center_id = student.get("centerId")
            parent_id = student.get("parentId")
            recipients = set(admins.get(center_id, set()))
            if parent_id:
                recipients.add(parent_id)
            medication_name = str(medication.get("name") or "Medication")
            dose_data = {
                "studentId": student_id,
                "studentName": str(student.get("name") or "Student"),
                "centerId": center_id,
                "parentId": parent_id,
                "medicationId": medication_id,
                "medicationName": medication_name,
                "dosage": str(medication.get("dosage") or ""),
                "date": day,
                "scheduledTime": scheduled_time,
            }
            notification_targets = [
                (recipient_id, db.collection("notifications").document(notification_id(recipient_id, dose_document_id)))
                for recipient_id in sorted(recipients)
            ]
            try:
                if _commit_missed_dose(db, dose_ref, notification_targets, dose_data,
                                       dose_data["studentName"], medication_name):
                    created_or_alerted += 1
                    # Lock-screen text carries no child or medication name.
                    push.notify_async(db, [uid for uid, _ in notification_targets], "Missed medication dose",
                                      "A scheduled dose was not recorded as given. Open Special Care 360 for details.",
                                      "/dashboard", f"dose-{dose_document_id}")
                if notification_targets:
                    settled.add(dose_document_id)
            except Exception:
                failed = True
                logger.exception("Failed to process missed dose %s for student %s", dose_document_id, student_id)
    if not failed:
        through = now if last_day == now.date() else datetime.combine(last_day + timedelta(days=1), datetime.min.time(), timezone)
        checkpoint_ref.set({"checkedThrough": through.isoformat()})
    return created_or_alerted
