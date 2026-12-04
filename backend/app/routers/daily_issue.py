from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Contract, GangAssignment, HandlingActivityType, HandlingTransaction, LabourGang, Operation, Truck, User
from app.routers.operations import _create_operation_record, _serialize_op, create_handling_transaction
from app.schemas import HandlingTransactionCreate, OperationCreate
from app.security import enforce_depot_access, enforce_operation_access, get_allowed_depot_ids, get_client_ip, get_current_user, require_admin
from app.services.audit import write_audit_log

router = APIRouter(prefix="/api/v1/operations", tags=["Daily Issue"])


def _issue_access(user: User, depot_id: int):
    enforce_depot_access(user, depot_id)
    if get_allowed_depot_ids(user) is not None and "issue" not in (user.module_permissions or []):
        raise HTTPException(403, "Issue permission is required for this depot.")


class DailyIssueCreate(BaseModel):
    operation_date: date
    depot_id: int = Field(gt=0)
    contract_id: int = Field(gt=0)
    commodity_id: int = Field(gt=0)


@router.post("/daily-issue", status_code=201)
def create_daily_issue(payload: DailyIssueCreate, request: Request, response: Response,
                       current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    _issue_access(current_user, payload.depot_id)
    key = f"daily-issue:{payload.operation_date}:{payload.depot_id}:{payload.contract_id}:{payload.commodity_id}"
    existing = db.query(Operation).filter_by(idempotency_key=key).first()
    if existing and (not existing.created_by or not existing.created_by.role or existing.created_by.role.code != "ADMIN"):
        # Keep a legacy field-created movement intact while allowing an administrator
        # to create an operation that users are now permitted to work on.
        key += ":admin"
        existing = db.query(Operation).filter_by(idempotency_key=key).first()
    if existing:
        response.status_code = 200
        return {**_serialize_op(existing), "reused": True}
    contract = db.get(Contract, payload.contract_id)
    if not contract:
        raise HTTPException(400, "Select an active contract for this depot and date.")
    try:
        op = _create_operation_record(OperationCreate(
            operation_kind="ISSUE", operation_subtype="ROAD_DISPATCH", operation_date=payload.operation_date,
            depot_id=payload.depot_id, contractor_id=contract.contractor_id, contract_id=contract.id,
            commodity_id=payload.commodity_id, idempotency_key=key,
        ), request, current_user, db)
        db.commit()
        db.refresh(op)
    except IntegrityError:
        db.rollback()
        existing = db.query(Operation).filter_by(idempotency_key=key).first()
        if existing:
            response.status_code = 200
            return {**_serialize_op(existing), "reused": True}
        raise HTTPException(409, "The operation list changed. Try opening the daily issue again.")
    except Exception:
        db.rollback()
        raise
    return {**_serialize_op(op), "reused": False}


class IssueLoadCreate(BaseModel):
    gang_id: int = Field(gt=0)
    truck_id: int = Field(gt=0)
    bags_loaded: int = Field(strict=True, gt=0, le=2147483647)
    remarks: str | None = Field(default=None, max_length=500)
    idempotency_key: str = Field(min_length=8, max_length=100)


def _previous_load(db: Session, payload: IssueLoadCreate, operation_id: int):
    previous = db.query(HandlingTransaction).filter_by(idempotency_key=payload.idempotency_key).first()
    if previous:
        if (previous.operation_id != operation_id or previous.gang_id != payload.gang_id
            or previous.truck_id != payload.truck_id or previous.actual_bags != payload.bags_loaded
            or not previous.is_physical_stock_event or previous.activity_type.code != "GODOWN_TO_TRUCK_LOADING"):
            raise HTTPException(409, "This request key was already used for different loading details.")
        return {"id": previous.id, "transaction_code": previous.transaction_code,
                "bags_loaded": previous.actual_bags, "deduplicated": True}


@router.post("/{operation_id}/issue-loads", status_code=201)
def record_issue_load(operation_id: int, payload: IssueLoadCreate, request: Request,
                      current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter_by(id=operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    enforce_operation_access(current_user, op)
    _issue_access(current_user, op.depot_id)
    if op.operation_kind != "ISSUE":
        raise HTTPException(400, "Loading entries require an Issue operation.")
    previous = _previous_load(db, payload, operation_id)
    if previous:
        return previous
    if op.is_locked:
        raise HTTPException(403, "This daily issue is locked. Ask your administrator to return it for correction.")
    gang = db.get(LabourGang, payload.gang_id)
    if (not gang or not gang.is_active or gang.availability_status == "INACTIVE"
        or gang.contractor_id != op.contractor_id or gang.assigned_depot_id not in (None, op.depot_id)):
        raise HTTPException(400, "Select an active gang for this contractor and depot.")
    truck = db.get(Truck, payload.truck_id)
    if not truck or not truck.is_active or truck.status == "UNAVAILABLE" or truck.contractor_id != op.contractor_id:
        raise HTTPException(400, "Select an active truck for this contractor.")
    activity = db.query(HandlingActivityType).filter_by(code="GODOWN_TO_TRUCK_LOADING", is_active=True).first()
    if not activity or activity.category not in ("ISSUE", "BOTH"):
        raise HTTPException(400, "Truck loading activity is unavailable. Contact your administrator.")
    if (op.actual_physical_bags or 0) + payload.bags_loaded > 2147483647:
        raise HTTPException(400, "The daily loaded-bag total exceeds the supported limit.")
    try:
        assignment = GangAssignment(operation_id=op.id, gang_id=gang.id, truck_id=truck.id,
            activity_type_id=activity.id, labour_count=gang.total_labour_count, planned_bags=payload.bags_loaded,
            actual_bags=payload.bags_loaded, status="COMPLETED", completion_time=datetime.utcnow(),
            remarks=payload.remarks, assigned_by_id=current_user.id)
        db.add(assignment)
        db.flush()
        write_audit_log(db, user=current_user, action="ISSUE_LOADING_RECORDED", entity_type="GANG_ASSIGNMENT",
            entity_id=assignment.id, updated_value={"operation_id": op.id, "gang_id": gang.id,
            "truck_id": truck.id, "bags_loaded": payload.bags_loaded}, ip_address=get_client_ip(request))
        # Commit the completed assignment, actual handling and one physical issue together.
        result = create_handling_transaction(HandlingTransactionCreate(
            operation_id=op.id, transaction_date=op.operation_date, source_location=op.depot.name,
            destination_location=truck.registration_number, truck_id=truck.id, gang_id=gang.id,
            activity_type_id=activity.id, labour_count=gang.total_labour_count, planned_bags=payload.bags_loaded,
            actual_bags=payload.bags_loaded, record_physical_movement=True, remarks=payload.remarks,
            idempotency_key=payload.idempotency_key,
        ), request, current_user, db)
        if result.get("deduplicated"):
            db.rollback()
            previous = _previous_load(db, payload, operation_id)
            if previous:
                return previous
            raise HTTPException(409, "The loading request changed. Refresh the day and check its entries.")
    except IntegrityError:
        db.rollback()
        previous = _previous_load(db, payload, operation_id)
        if previous:
            return previous
        raise HTTPException(409, "Loading was not saved. Retry with the same entry.")
    except Exception:
        db.rollback()
        raise
    return {**result, "bags_loaded": payload.bags_loaded}
