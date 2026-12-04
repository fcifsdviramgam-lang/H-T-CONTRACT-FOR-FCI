from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.models import GangAssignment, HandlingTransaction, LabourGang, Operation, User
from app.security import enforce_operation_access, get_client_ip
from app.services.audit import write_audit_log


def release_gang_if_idle(db: Session, gang: LabourGang) -> None:
    active = db.query(GangAssignment.id).filter(GangAssignment.gang_id == gang.id,
        GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"])).first()
    if not active:
        gang.availability_status = "AVAILABLE" if gang.is_active and gang.availability_status != "INACTIVE" else "INACTIVE"


def cancel_allotment(db: Session, user: User, request: Request, assignment_id: int, reason: str):
    reason = reason.strip() if isinstance(reason, str) else ""
    if not 5 <= len(reason) <= 500:
        raise HTTPException(422, "Enter a cancellation reason between 5 and 500 characters.")
    row = db.get(GangAssignment, assignment_id)
    if not row:
        raise HTTPException(404, "Gang allotment not found.")
    op = db.query(Operation).filter_by(id=row.operation_id).populate_existing().with_for_update().one()
    enforce_operation_access(user, op, module=op.operation_kind.lower())
    row = db.query(GangAssignment).filter_by(id=assignment_id).populate_existing().with_for_update().one()
    if row.status == "CANCELLED":
        return {"id": row.id, "status": row.status, "deduplicated": True}
    if op.is_locked:
        raise HTTPException(403, "The operation is locked. Ask your administrator to return it for correction.")
    posted = db.query(HandlingTransaction.id).filter_by(idempotency_key=f"{op.operation_kind.lower()}-gang-work:{row.id}").first()
    if row.status not in ("ASSIGNED", "IN_PROGRESS") or row.actual_bags or posted:
        raise HTTPException(409, "Recorded work cannot be cancelled as an unused allotment. Use the administrator's correction workflow.")
    gang = db.query(LabourGang).filter_by(id=row.gang_id).with_for_update().first()
    previous = {"status": row.status, "actual_bags": row.actual_bags}
    row.status = "CANCELLED"
    db.flush()
    if gang:
        release_gang_if_idle(db, gang)
    write_audit_log(db, user=user, action="GANG_ALLOTMENT_CANCELLED", entity_type="GANG_ASSIGNMENT", entity_id=row.id,
        previous_value=previous, updated_value={"status": row.status, "operation_id": op.id, "gang_id": row.gang_id,
        "truck_id": row.truck_id, "wagon_id": row.wagon_id, "allotted_bags": row.planned_bags},
        reason=reason, ip_address=get_client_ip(request))
    db.commit()
    return {"id": row.id, "status": row.status, "gang_availability_status": gang.availability_status if gang else None,
            "deduplicated": False}
