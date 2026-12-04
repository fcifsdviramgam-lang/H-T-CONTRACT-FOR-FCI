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

router = APIRouter(prefix="/api/v1/operations", tags=["Receipt Gang Work"])
RECEIPT_BOUNDARY_WORK = {"WAGON_UNLOADING", "DIRECT_WAGON_TO_TRUCK", "WAGON_TO_PLATFORM_PILLING"}


class ReceiptWorkDone(BaseModel):
    actual_bags: int = Field(strict=True, gt=0, le=2147483647)
    work_date: date
    record_physical_movement: bool = False
    remarks: str | None = Field(default=None, max_length=500)


@router.post("/allocations/{assignment_id}/receipt-work", status_code=201)
def record_receipt_work(assignment_id: int, payload: ReceiptWorkDone, request: Request,
                        current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    assignment = db.get(GangAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Gang assignment not found.")
    op = db.query(Operation).filter_by(id=assignment.operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    enforce_operation_access(current_user, op)
    if get_allowed_depot_ids(current_user) is not None and "receipt" not in (current_user.module_permissions or []):
        raise HTTPException(403, "Receipt access is required for this depot.")
    if op.operation_kind != "RECEIPT":
        raise HTTPException(400, "Select a Receipt gang assignment.")
    assignment = db.query(GangAssignment).filter_by(id=assignment_id).populate_existing().with_for_update().one()
    key = f"receipt-gang-work:{assignment.id}"
    previous = db.query(HandlingTransaction).filter_by(idempotency_key=key).first()
    if previous:
        if (assignment.status != "COMPLETED" or previous.operation_id != op.id
            or previous.gang_id != assignment.gang_id or previous.wagon_id != assignment.wagon_id
            or previous.truck_id != assignment.truck_id or previous.activity_type_id != assignment.activity_type_id
            or previous.actual_bags != payload.actual_bags or previous.transaction_date != payload.work_date
            or previous.is_physical_stock_event != payload.record_physical_movement):
            raise HTTPException(409, "Work has already been recorded with different details. Check the gang work table.")
        return {"id": previous.id, "assignment_id": assignment.id, "transaction_code": previous.transaction_code,
                "actual_bags": previous.actual_bags, "deduplicated": True}
    if op.is_locked:
        raise HTTPException(403, "This receipt is locked. Ask your administrator to return it for correction.")
    if assignment.status not in ("ASSIGNED", "IN_PROGRESS"):
        raise HTTPException(409, "This assignment is already completed or cancelled. Check its recorded work.")
    if not assignment.wagon_id:
        raise HTTPException(400, "Select an assignment with a wagon.")
    enforce_operation_links(db, op, wagon_ids=[assignment.wagon_id])
    activity = db.get(HandlingActivityType, assignment.activity_type_id)
    if not activity or activity.category not in ("RECEIPT", "BOTH"):
        raise HTTPException(400, "This assignment does not have a Receipt work activity.")
    if payload.record_physical_movement and activity.code not in RECEIPT_BOUNDARY_WORK:
        raise HTTPException(400, "Internal gang work must not be counted again as physical receipt.")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if not op.operation_date <= payload.work_date <= today:
        raise HTTPException(400, "Work date must be between the receipt date and today (IST).")
    if payload.record_physical_movement and (op.actual_physical_bags or 0) + payload.actual_bags > 2147483647:
        raise HTTPException(400, "The receipt bag total exceeds the supported limit.")
    gang = db.query(LabourGang).filter_by(id=assignment.gang_id).with_for_update().first()
    if not gang or gang.contractor_id != op.contractor_id:
        raise HTTPException(400, "The assigned gang does not belong to this receipt's contractor.")
    truck = db.get(Truck, assignment.truck_id) if assignment.truck_id else None
    if assignment.truck_id and (not truck or truck.contractor_id != op.contractor_id):
        raise HTTPException(400, "The assigned truck does not belong to this receipt's contractor.")
    try:
        assignment.actual_bags = payload.actual_bags
        assignment.status = "COMPLETED"
        assignment.completion_time = datetime.utcnow()
        if payload.remarks is not None:
            assignment.remarks = payload.remarks
        db.flush()
        active = db.query(GangAssignment.id).filter(GangAssignment.gang_id == gang.id,
            GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"])).first()
        if not active:
            gang.availability_status = "AVAILABLE"
        write_audit_log(db, user=current_user, action="RECEIPT_GANG_WORK_RECORDED", entity_type="GANG_ASSIGNMENT",
            entity_id=assignment.id, updated_value={"operation_id": op.id, "wagon_id": assignment.wagon_id,
            "gang_id": gang.id, "activity_type_id": activity.id, "allotted_bags": assignment.planned_bags,
            "actual_bags": payload.actual_bags, "work_date": payload.work_date.isoformat()}, ip_address=get_client_ip(request))
        # The existing handler commits the assignment, work transaction and optional stock receipt together.
        result = create_handling_transaction(HandlingTransactionCreate(operation_id=op.id,
            transaction_date=payload.work_date, source_location=op.railway_siding.name if op.railway_siding else op.depot.name,
            destination_location=truck.registration_number if truck else activity.name, wagon_id=assignment.wagon_id,
            truck_id=assignment.truck_id, gang_id=gang.id, labour_count=assignment.labour_count,
            activity_type_id=activity.id, planned_bags=assignment.planned_bags, actual_bags=payload.actual_bags,
            record_physical_movement=payload.record_physical_movement, remarks=assignment.remarks, idempotency_key=key),
            request, current_user, db)
        if result.get("deduplicated"):
            db.rollback()
            raise HTTPException(409, "Work changed during saving. Refresh the receipt and check its entries.")
    except Exception:
        db.rollback()
        raise
    return {**result, "assignment_id": assignment.id, "deduplicated": False}
