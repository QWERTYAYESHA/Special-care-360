"""Link a parent account to an existing student.

The rules authorise a guardian by the `parentId` denormalised onto the student
and onto each of the child's records, and `linked()` requires a record's
`parentId` to equal the student's. Changing a child's parent therefore has to
rewrite every such record, which the browser cannot do (most are append-only to
clients), so it happens here with the Admin SDK.

Records are updated first and the student last: until the final write the new
parent sees nothing, and a failed run is repaired by running it again.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from audit import record_audit
from firebase_admin_init import get_db, is_placeholder_mode
from middleware.auth_middleware import require_role
from rate_limit import rate_limited

router = APIRouter(prefix="/api/admin/students", tags=["guardians"])
logger = logging.getLogger(__name__)

# Every collection whose documents carry studentId + parentId. Notifications are
# addressed to a recipient and keep their original addressee; the audit log is
# history and is never rewritten.
LINKED_COLLECTIONS = (
    "abcIncidents", "careMessages", "dailyCareJournals", "homePlanActivities",
    "homePlanLogs", "homePlanMessages", "invoices", "milestoneObservations",
    "panicAlerts", "payments", "regressionAlerts", "regressionState",
    "studentDocuments", "teletherapySessions", "therapySessions",
)
BATCH = 400


class ParentLink(BaseModel):
    parentId: str = Field(min_length=1, max_length=128)


@router.put("/{student_id}/parent")
def link_parent(student_id: str, body: ParentLink, current_user: dict = Depends(rate_limited("account"))):
    require_role(current_user, ["admin"])
    if is_placeholder_mode():
        raise HTTPException(503, "Linking a parent requires the Firebase service account.")
    db = get_db()
    centre = current_user["centerId"]

    student_ref = db.collection("students").document(student_id)
    student = student_ref.get()
    data = student.to_dict() if student.exists else None
    if not data or data.get("centerId") != centre:
        raise HTTPException(404, "Student not found.")

    parent = db.collection("users").document(body.parentId).get()
    profile = parent.to_dict() if parent.exists else None
    if not profile or profile.get("role") != "parent" or profile.get("status") != "approved" \
            or profile.get("centerId") != centre:
        raise HTTPException(422, "Choose an approved parent account in your centre.")

    previous = data.get("parentId") or None
    if previous == body.parentId:
        return {"studentId": student_id, "parentId": body.parentId, "recordsUpdated": 0}

    updated = 0
    try:
        batch, pending = db.batch(), 0
        for name in LINKED_COLLECTIONS:
            for doc in db.collection(name).where("studentId", "==", student_id).stream():
                record = doc.to_dict() or {}
                if record.get("centerId") not in (None, centre) or record.get("parentId") == body.parentId:
                    continue
                batch.update(doc.reference, {"parentId": body.parentId})
                pending += 1
                if pending == BATCH:
                    batch.commit()
                    updated += pending
                    batch, pending = db.batch(), 0
        if pending:
            batch.commit()
            updated += pending
        student_ref.update({"parentId": body.parentId, "guardianName": profile.get("name", "")})
    except Exception as err:
        logger.exception("Linking parent %s to student %s stopped after %d records", body.parentId, student_id, updated)
        raise HTTPException(503, "Could not finish linking the parent. Try again; it resumes safely.") from err

    # Names in the readable summary; the ids stay in the structured fields of the entry.
    was = (data.get("guardianName") or "a previous parent") if previous else "none"
    record_audit(db, current_user, "student.parent.link", "student", student_id,
                 summary=f"Linked {profile.get('name') or 'a parent'} to {data.get('name') or 'the student'} "
                         f"(was {was}); {updated} records updated")
    return {"studentId": student_id, "parentId": body.parentId, "recordsUpdated": updated}
