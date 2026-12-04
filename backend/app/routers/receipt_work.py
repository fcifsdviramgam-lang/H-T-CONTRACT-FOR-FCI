from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GangAssignment, HandlingActivityType, HandlingTransaction, LabourGang, Operation, Truck, User
from app.routers.operations import create_handling_transaction
from app.schemas import HandlingTransactionCreate
from app.security import enforce_operation_access, enforce_operation_links, get_allowed_depot_ids, get_client_ip, get_current_user
from app.services.audit import write_audit_log
from app.services.gang_work import cancel_allotment, release_gang_if_idle

router = APIRouter(prefix="/api/v1/operations", tags=["Gang Work"])
RECEIPT_BOUNDARY_WORK = {"WAGON_UNLOADING", "DIRECT_WAGON_TO_TRUCK", "WAGON_TO_PLATFORM_PILLING"}


class IssueWorkDone(BaseModel):
    actual_bags: int = Field(strict=True, gt=0, le=2147483647)
    work_date: date
    remarks: str | None = Field(default=None, max_length=500)


class ReceiptWorkDone(IssueWorkDone):
    record_physical_movement: bool = False


class CancelAllotmentRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/allocations/{assignment_id}/cancel")
def cancel_gang_allotment(assignment_id: int, payload: CancelAllotmentRequest, request: Request,
                          current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return cancel_allotment(db, current_user, request, assignment_id, payload.reason)


@router.post("/allocations/{assignment_id}/receipt-work", status_code=201)
def record_receipt_work(assignment_id: int, payload: ReceiptWorkDone, request: Request,
                        current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _record_assigned_work(assignment_id, payload, request, current_user, db, "RECEIPT")


@router.post("/allocations/{assignment_id}/issue-work", status_code=201)
def record_issue_work(assignment_id: int, payload: IssueWorkDone, request: Request,
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _record_assigned_work(assignment_id, payload, request, current_user, db, "ISSUE")


def _record_assigned_work(assignment_id: int, payload: IssueWorkDone, request: Request,
                          current_user: User, db: Session, kind: str):
    label = kind.lower()
    physical = True if kind == "ISSUE" else payload.record_physical_movement
    assignment = db.get(GangAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Gang assignment not found.")
    op = db.query(Operation).filter_by(id=assignment.operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    enforce_operation_access(current_user, op)
    if get_allowed_depot_ids(current_user) is not None and label not in (current_user.module_permissions or []):
        raise HTTPException(403, f"{kind.title()} access is required for this depot.")
    if op.operation_kind != kind:
        raise HTTPException(400, f"Select a gang assignment from this {label}.")
    assignment = db.query(GangAssignment).filter_by(id=assignment_id).populate_existing().with_for_update().one()
    key = f"{label}-gang-work:{assignment.id}"
    previous = db.query(HandlingTransaction).filter_by(idempotency_key=key).first()
    if previous:
        if (assignment.status != "COMPLETED" or previous.operation_id != op.id
            or previous.gang_id != assignment.gang_id or previous.wagon_id != assignment.wagon_id
            or previous.truck_id != assignment.truck_id or previous.activity_type_id != assignment.activity_type_id
            or previous.actual_bags != payload.actual_bags or previous.transaction_date != payload.work_date
            or previous.is_physical_stock_event != physical):
            raise HTTPException(409, "Work has already been recorded with different details. Check the gang work table.")
        return {"id": previous.id, "assignment_id": assignment.id, "transaction_code": previous.transaction_code,
                "actual_bags": previous.actual_bags, "deduplicated": True}
    if op.is_locked:
        raise HTTPException(403, f"This {label} is locked. Ask your administrator to return it for correction.")
    if assignment.status not in ("ASSIGNED", "IN_PROGRESS"):
        raise HTTPException(409, "This assignment is already completed or cancelled. Check its recorded work.")
    if kind == "RECEIPT" and not assignment.wagon_id:
        raise HTTPException(400, "Select an assignment with a wagon.")
    if kind == "ISSUE" and not assignment.truck_id:
        raise HTTPException(400, "Select an allotment with a truck.")
    enforce_operation_links(db, op, wagon_ids=[assignment.wagon_id] if assignment.wagon_id else [])
    activity = db.get(HandlingActivityType, assignment.activity_type_id)
    if not activity or activity.category not in (kind, "BOTH"):
        raise HTTPException(400, f"This assignment does not have a work activity for {label}.")
    if kind == "ISSUE" and activity.code != "GODOWN_TO_TRUCK_LOADING":
        raise HTTPException(400, "Select a truck-loading allotment.")
    if kind == "RECEIPT" and physical and activity.code not in RECEIPT_BOUNDARY_WORK:
        raise HTTPException(400, "Internal gang work must not be counted again as physical receipt.")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not op.operation_date <= payload.work_date <= today:
        raise HTTPException(400, f"Work date must be between the {label} date and today (IST).")
    if physical and (op.actual_physical_bags or 0) + payload.actual_bags > 2147483647:
        raise HTTPException(400, f"The {label} bag total exceeds the supported limit.")
    gang = db.query(LabourGang).filter_by(id=assignment.gang_id).with_for_update().first()
    if not gang or gang.contractor_id != op.contractor_id:
        raise HTTPException(400, "The assigned gang does not belong to this operation's contractor.")
    truck = db.get(Truck, assignment.truck_id) if assignment.truck_id else None
    if assignment.truck_id and (not truck or truck.contractor_id != op.contractor_id):
        raise HTTPException(400, "The assigned truck does not belong to this operation's contractor.")
    try:
        assignment.actual_bags = payload.actual_bags
        assignment.status = "COMPLETED"
        assignment.completion_time = datetime.utcnow()
        if payload.remarks is not None:
            assignment.remarks = payload.remarks
        db.flush()
        release_gang_if_idle(db, gang)
        write_audit_log(db, user=current_user, action=f"{kind}_GANG_WORK_RECORDED", entity_type="GANG_ASSIGNMENT",
            entity_id=assignment.id, updated_value={"operation_id": op.id, "wagon_id": assignment.wagon_id,
            "truck_id": assignment.truck_id,
            "gang_id": gang.id, "activity_type_id": activity.id, "allotted_bags": assignment.planned_bags,
            "actual_bags": payload.actual_bags, "work_date": payload.work_date.isoformat()}, ip_address=get_client_ip(request))
        # The existing handler commits the assignment, work transaction and optional stock receipt together.
        result = create_handling_transaction(HandlingTransactionCreate(operation_id=op.id,
            transaction_date=payload.work_date, source_location=op.railway_siding.name if kind == "RECEIPT" and op.railway_siding else op.depot.name,
            destination_location=truck.registration_number if truck else activity.name, wagon_id=assignment.wagon_id,
            truck_id=assignment.truck_id, gang_id=gang.id, labour_count=assignment.labour_count,
            activity_type_id=activity.id, planned_bags=assignment.planned_bags, actual_bags=payload.actual_bags,
            record_physical_movement=physical, remarks=assignment.remarks, idempotency_key=key),
            request, current_user, db)
        if result.get("deduplicated"):
            db.rollback()
            raise HTTPException(409, f"Work changed during saving. Refresh the {label} and check its entries.")
    except Exception:
        db.rollback()
        raise
    return {**result, "assignment_id": assignment.id, "deduplicated": False}
