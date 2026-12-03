import io
import zipfile
from types import SimpleNamespace
from datetime import datetime, date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload, selectinload
from openpyxl import load_workbook
from app.database import get_db, protect_writes
from app.models import (
    Operation,
    RailwayRake,
    RailwayWagon,
    HandlingTransaction,
    HandlingTransactionRevision,
    PhysicalMovement,
    GangAssignment,
    OperationApproval,
    LabourGang,
    Commodity,
    WorkslipTransactionLink,
    User,
    Truck,
    TruckTrip,
    HandlingActivityType,
)
from app.schemas import (
    OperationCreate,
    WagonCreate,
    WagonUpdate,
    GangAllocationCreate,
    GangAllocationUpdate,
    HandlingTransactionCreate,
    HandlingTransactionUpdate,
    AuthorizedCorrectionRequest,
    ApprovalActionRequest,
)
from app.security import get_current_user, require_admin, enforce_depot_access, enforce_operation_access, enforce_module_access, get_allowed_depot_ids, get_client_ip
from app.services.audit import write_audit_log
from app.services.idempotency import validate_replay
from app.services.reconciliation import reconcile_wagon, reconcile_operation
from app.services.validation import validate_operation_context, validate_references, validate_activity, ensure_operation_editable, check_version, check_timestamp
from app.config import get_settings
from app.services.physical import require_linked_physical_source, sync_physical_source
from app.services.workslip_revisions import correction_links, refresh_draft_slips

router = APIRouter(dependencies=[Depends(protect_writes)], prefix="/api/v1/operations", tags=["Operations (Receipt & Issue)"])


def _next_op_number(db: Session, kind: str, op_date: date) -> str:
    prefix = "RCP" if kind == "RECEIPT" else "ISS"
    count = db.query(func.count(Operation.id)).filter(Operation.operation_kind == kind).scalar() or 0
    return f"{prefix}-{op_date.strftime('%Y%m%d')}-{count + 1:04d}"


def _next_txn_code(db: Session, txn_date: date) -> str:
    count = db.query(func.count(HandlingTransaction.id)).scalar() or 0
    return f"HTX-{txn_date.strftime('%Y%m%d')}-{count + 1:05d}"


def _serialize_op(op: Operation) -> dict:
    return {
        "id": op.id,
        "operation_number": op.operation_number,
        "operation_kind": op.operation_kind,
        "operation_subtype": op.operation_subtype,
        "operation_date": op.operation_date.isoformat(),
        "depot_id": op.depot_id,
        "depot_name": op.depot.name if op.depot else None,
        "railway_siding_id": op.railway_siding_id,
        "siding_name": op.railway_siding.name if op.railway_siding else None,
        "contractor_id": op.contractor_id,
        "contractor_name": op.contractor.name if op.contractor else None,
        "contract_id": op.contract_id,
        "contract_number": op.contract.contract_number if op.contract else None,
        "commodity_id": op.commodity_id,
        "commodity_name": op.commodity.name if op.commodity else None,
        "variety": op.variety,
        "crop_year": op.crop_year,
        "consignor": op.consignor,
        "consignee": op.consignee,
        "destination": op.destination,
        "railway_receipt_number": op.railway_receipt_number,
        "movement_order_number": op.movement_order_number,
        "release_order_number": op.release_order_number,
        "planned_wagons": op.planned_wagons,
        "planned_trucks": op.planned_trucks,
        "expected_bags": op.expected_bags,
        "expected_weight_mt": str(op.expected_weight_mt),
        "actual_physical_bags": op.actual_physical_bags,
        "actual_physical_weight_mt": str(op.actual_physical_weight_mt),
        "status": op.status,
        "is_locked": op.is_locked,
        "remarks": op.remarks,
        "version": op.version,
        "rakes": [
            {
                "id": r.id,
                "rake_number": r.rake_number,
                "railway_station": r.railway_station,
                "total_wagons": r.total_wagons,
                "status": r.status,
            }
            for r in (op.rakes or [])
        ],
    }


@router.get("")
def list_operations(
    operation_kind: str | None = None,
    depot_id: int | None = None,
    status: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Operation).options(joinedload(Operation.depot), joinedload(Operation.railway_siding), joinedload(Operation.contractor), joinedload(Operation.contract), joinedload(Operation.commodity), selectinload(Operation.rakes))
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(Operation.depot_id.in_(allowed))
    if not (current_user.role and current_user.role.code == "ADMIN"):
        kinds = [kind for kind in ("RECEIPT", "ISSUE") if kind.lower() in (current_user.module_permissions or [])]
        q = q.filter(Operation.operation_kind.in_(kinds))
    if operation_kind:
        enforce_module_access(current_user, operation_kind.lower())
        q = q.filter(Operation.operation_kind == operation_kind.upper())
    if depot_id:
        q = q.filter(Operation.depot_id == depot_id)
    if status:
        q = q.filter(Operation.status == status.upper())
    return [_serialize_op(o) for o in q.order_by(Operation.id.desc()).offset(offset).limit(limit).all()]


@router.post("", status_code=201)
def create_operation(
    payload: OperationCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    kind = payload.operation_kind.upper()
    if kind not in ("RECEIPT", "ISSUE"):
        raise HTTPException(status_code=400, detail="operation_kind must be RECEIPT or ISSUE.")
    enforce_depot_access(current_user, payload.depot_id)
    enforce_module_access(current_user, kind.lower())

    if payload.idempotency_key:
        existing = db.query(Operation).filter(Operation.idempotency_key == payload.idempotency_key).first()
        if existing:
            validate_replay(existing, current_user.id, "created_by_id", {"operation_kind": payload.operation_kind, "operation_date": payload.operation_date, "depot_id": payload.depot_id, "contract_id": payload.contract_id, "contractor_id": payload.contractor_id, "commodity_id": payload.commodity_id, "expected_bags": payload.expected_bags})
            return _serialize_op(existing)

    validate_operation_context(db, payload)
    op = Operation(
        operation_number=_next_op_number(db, kind, payload.operation_date),
        operation_kind=kind,
        operation_subtype=payload.operation_subtype.upper(),
        operation_date=payload.operation_date,
        depot_id=payload.depot_id,
        railway_siding_id=payload.railway_siding_id,
        contractor_id=payload.contractor_id,
        contract_id=payload.contract_id,
        commodity_id=payload.commodity_id,
        variety=payload.variety,
        crop_year=payload.crop_year,
        consignor=payload.consignor,
        consignee=payload.consignee,
        destination=payload.destination,
        railway_receipt_number=payload.railway_receipt_number,
        movement_order_number=payload.movement_order_number,
        release_order_number=payload.release_order_number,
        planned_wagons=payload.planned_wagons,
        planned_trucks=payload.planned_trucks,
        expected_bags=payload.expected_bags,
        expected_weight_mt=payload.expected_weight_mt,
        remarks=payload.remarks,
        created_by_id=current_user.id,
        idempotency_key=payload.idempotency_key,
    )
    db.add(op)
    db.flush()

    if payload.rake_number:
        db.add(
            RailwayRake(
                operation_id=op.id,
                rake_number=payload.rake_number.strip().upper(),
                railway_station=payload.railway_station,
                railway_receipt_number=payload.railway_receipt_number,
                placement_datetime=payload.placement_datetime,
                total_wagons=payload.planned_wagons,
                status="ACTIVE",
            )
        )

    write_audit_log(
        db,
        user=current_user,
        action="OPERATION_CREATED",
        entity_type="OPERATION",
        entity_id=op.id,
        updated_value={"operation_number": op.operation_number, "kind": kind, "expected_bags": op.expected_bags},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(op)
    return _serialize_op(op)


@router.get("/{operation_id}")
def get_operation_detail(
    operation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    recon = reconcile_operation(db, op)
    data = _serialize_op(op)
    data["reconciliation"] = recon
    return data


# ---- Wagons ----
@router.get("/{operation_id}/wagons")
def list_wagons(operation_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    wagons = db.query(RailwayWagon).filter(RailwayWagon.operation_id == operation_id).order_by(RailwayWagon.id).all()
    return [
        {
            "id": w.id,
            "operation_id": w.operation_id,
            "rake_id": w.rake_id,
            "wagon_number": w.wagon_number,
            "wagon_type": w.wagon_type,
            "commodity_id": w.commodity_id,
            "commodity_name": w.commodity.name if w.commodity else None,
            "expected_bags": w.expected_bags,
            "expected_weight_mt": str(w.expected_weight_mt),
            "actual_bags": w.actual_bags,
            "actual_weight_mt": str(w.actual_weight_mt),
            "damaged_bags": w.damaged_bags,
            "shortage_bags": w.shortage_bags,
            "excess_bags": w.excess_bags,
            "balance_bags": w.balance_bags,
            "status": w.status,
            "remarks": w.remarks,
            "version": w.version,
        }
        for w in wagons
    ]


@router.post("/wagons", status_code=201)
def create_wagon(
    payload: WagonCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == payload.operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    ensure_operation_editable(op)

    validate_references(db, op, payload)
    wno = payload.wagon_number.strip().upper()
    if db.query(RailwayWagon).filter(RailwayWagon.operation_id == op.id, RailwayWagon.wagon_number == wno).first():
        raise HTTPException(status_code=409, detail=f"Wagon {wno} already exists in this operation.")

    w = RailwayWagon(
        operation_id=op.id,
        rake_id=payload.rake_id or (op.rakes[0].id if op.rakes else None),
        wagon_number=wno,
        wagon_type=payload.wagon_type,
        commodity_id=payload.commodity_id,
        expected_bags=payload.expected_bags,
        expected_weight_mt=payload.expected_weight_mt,
        balance_bags=payload.expected_bags,
        remarks=payload.remarks,
    )
    db.add(w)
    db.flush()
    write_audit_log(
        db,
        user=current_user,
        action="WAGON_ADDED",
        entity_type="RAILWAY_WAGON",
        entity_id=w.id,
        updated_value={"wagon_number": w.wagon_number, "expected_bags": w.expected_bags},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(w)
    return {"id": w.id, "wagon_number": w.wagon_number, "expected_bags": w.expected_bags, "balance_bags": w.balance_bags, "version": w.version}


@router.post("/{operation_id}/wagons/import-excel")
async def import_wagons_excel(
    operation_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    ensure_operation_editable(op)

    limit = get_settings().MAX_UPLOAD_MB * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status_code=413, detail="Excel file exceeds the upload limit.")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > limit * 10:
                raise HTTPException(status_code=413, detail="Expanded workbook exceeds the import limit.")
        wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Excel (.xlsx) file.")
    ws = wb.active
    imported, skipped = 0, []
    seen_wagons = set()
    for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if idx > 10001:
            raise HTTPException(status_code=413, detail="Import at most 10,000 wagons per workbook.")
        if not row or not row[0]:
            continue
        wno = str(row[0]).strip().upper()
        wtype = str(row[1]).strip() if len(row) > 1 and row[1] else "BCN"
        try:
            raw_bags = Decimal(str(row[2] or 0)) if len(row) > 2 else Decimal("0")
            exp_wt = Decimal(str(row[3] or 0)) if len(row) > 3 else Decimal("0.0000")
            if not raw_bags.is_finite() or not exp_wt.is_finite() or raw_bags != raw_bags.to_integral_value() or exp_wt < 0:
                raise ValueError()
            exp_bags = int(raw_bags)
        except (ValueError, ArithmeticError):
            skipped.append(f"Row {idx}: bags must be whole numbers and quantities must be nonnegative finite values")
            continue
        rem = str(row[4]) if len(row) > 4 and row[4] else None
        if exp_bags < 0:
            skipped.append(f"Row {idx}: negative bags")
            continue
        if wno in seen_wagons or db.query(RailwayWagon).filter(RailwayWagon.operation_id == op.id, RailwayWagon.wagon_number == wno).first():
            skipped.append(f"Row {idx}: duplicate wagon {wno}")
            continue
        seen_wagons.add(wno)
        db.add(
            RailwayWagon(
                operation_id=op.id,
                rake_id=op.rakes[0].id if op.rakes else None,
                wagon_number=wno,
                wagon_type=wtype,
                commodity_id=op.commodity_id,
                expected_bags=exp_bags,
                expected_weight_mt=exp_wt,
                balance_bags=exp_bags,
                remarks=rem,
            )
        )
        imported += 1
    wb.close()
    db.commit()
    return {"imported": imported, "skipped": skipped}


@router.patch("/wagons/{wagon_id}")
def update_wagon(
    wagon_id: int,
    payload: WagonUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    w = db.query(RailwayWagon).filter(RailwayWagon.id == wagon_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Wagon not found.")
    enforce_operation_access(current_user, w.operation)
    if w.operation.is_locked or w.status == "VERIFIED":
        if not (current_user.role and current_user.role.code == "ADMIN"):
            raise HTTPException(status_code=403, detail="Verified/locked wagon cannot be modified by field user.")

    if payload.expected_version != w.version:
        raise HTTPException(
            status_code=409,
            detail=f"Concurrent update conflict on wagon {w.wagon_number}: expected version {payload.expected_version}, current version is {w.version}. Refresh before retrying.",
        )
    if payload.status == "VERIFIED" and not (current_user.role and current_user.role.code == "ADMIN"):
        raise HTTPException(status_code=403, detail="Only Administrator may verify a wagon.")
    if payload.actual_bags is not None and db.query(PhysicalMovement.id).filter(PhysicalMovement.wagon_id == w.id).first():
        raise HTTPException(status_code=409, detail="Wagon quantity is derived from physical source entries. Correct those entries instead.")

    prev = {"actual_bags": w.actual_bags, "damaged_bags": w.damaged_bags, "status": w.status, "version": w.version}
    if payload.actual_bags is not None:
        w.actual_bags = payload.actual_bags
    if payload.actual_weight_mt is not None:
        w.actual_weight_mt = payload.actual_weight_mt
    if payload.damaged_bags is not None:
        w.damaged_bags = payload.damaged_bags
    if payload.start_time is not None:
        w.start_time = payload.start_time
    if payload.completion_time is not None:
        w.completion_time = payload.completion_time
    if payload.status is not None:
        w.status = payload.status
    if payload.remarks is not None:
        w.remarks = payload.remarks

    w.version += 1
    recon = reconcile_wagon(db, w)
    write_audit_log(
        db,
        user=current_user,
        action="WAGON_UPDATED",
        entity_type="RAILWAY_WAGON",
        entity_id=w.id,
        previous_value=prev,
        updated_value={"actual_bags": w.actual_bags, "status": w.status, "version": w.version},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {**recon, "version": w.version, "status": w.status}


@router.get("/wagons/{wagon_id}/reconcile")
def get_wagon_reconciliation(wagon_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    w = db.query(RailwayWagon).filter(RailwayWagon.id == wagon_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Wagon not found.")
    enforce_operation_access(current_user, w.operation)
    recon = reconcile_wagon(db, w)
    return recon


# ---- Gang Allocation (Many-to-Many Wagons, Trucks, Gangs) ----
@router.post("/allocations", status_code=201)
def create_gang_allocation(
    payload: GangAllocationCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == payload.operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    ensure_operation_editable(op)

    gang = db.query(LabourGang).filter(LabourGang.id == payload.gang_id).first()
    if not gang:
        raise HTTPException(status_code=404, detail="Labour gang not found.")
    validate_activity(db, op, payload.activity_type_id)
    validate_references(db, op, payload)
    if len(payload.wagon_ids) != len(set(payload.wagon_ids)) or len(payload.truck_ids) != len(set(payload.truck_ids)):
        raise HTTPException(status_code=400, detail="Allocation targets must be unique.")
    if len(payload.wagon_ids) > 1 and len(payload.truck_ids) > 1:
        raise HTTPException(status_code=400, detail="Specify an explicit wagon/truck pairing instead of an ambiguous cross-product.")
    for wid in payload.wagon_ids:
        validate_references(db, op, SimpleNamespace(wagon_id=wid))
    for tid in payload.truck_ids:
        validate_references(db, op, SimpleNamespace(truck_id=tid))

    active_other = (
        db.query(GangAssignment)
        .filter(
            GangAssignment.gang_id == gang.id,
            GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"]),
            GangAssignment.operation_id != op.id,
        )
        .first()
    )
    if active_other and not (payload.subgroup_label or gang.allow_subgroup_split):
        raise HTTPException(
            status_code=409,
            detail=f"Gang {gang.gang_code} is already actively assigned to another operation. Divide into a subgroup to split allocation.",
        )

    wagon_targets = payload.wagon_ids if payload.wagon_ids else [None]
    truck_targets = payload.truck_ids if payload.truck_ids else [None]
    target_actuals = {}
    if payload.actual_bags and len(wagon_targets) * len(truck_targets) > 1:
        for wid in wagon_targets:
            for tid in truck_targets:
                recorded = db.query(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0)).filter(
                    HandlingTransaction.operation_id == op.id, HandlingTransaction.gang_id == gang.id,
                    HandlingTransaction.activity_type_id == payload.activity_type_id,
                    HandlingTransaction.approval_status != "CANCELLED")
                if wid is not None:
                    recorded = recorded.filter(HandlingTransaction.wagon_id == wid)
                if tid is not None:
                    recorded = recorded.filter(HandlingTransaction.truck_id == tid)
                target_actuals[(wid, tid)] = int(recorded.scalar())
        if sum(target_actuals.values()) != payload.actual_bags or payload.planned_bags != payload.actual_bags:
            raise HTTPException(status_code=400, detail="Bulk actual quantities must reconcile with recorded handling per target; otherwise submit quantities separately for each target.")
    created_ids = []

    for wid in wagon_targets:
        for tid in truck_targets:
            ga = GangAssignment(
                operation_id=op.id,
                gang_id=gang.id,
                subgroup_label=payload.subgroup_label,
                wagon_id=wid,
                truck_id=tid,
                godown_id=payload.godown_id,
                activity_type_id=payload.activity_type_id,
                labour_count=payload.labour_count or gang.total_labour_count,
                planned_bags=target_actuals.get((wid, tid), payload.planned_bags),
                actual_bags=target_actuals.get((wid, tid), payload.actual_bags),
                start_time=payload.start_time or datetime.utcnow(),
                completion_time=payload.completion_time,
                status="COMPLETED" if payload.completion_time else "IN_PROGRESS",
                remarks=payload.remarks,
                assigned_by_id=current_user.id,
            )
            db.add(ga)
            db.flush()
            created_ids.append(ga.id)

            if wid:
                w = db.query(RailwayWagon).filter(RailwayWagon.id == wid).first()
                if w and w.status == "PENDING":
                    w.status = "GANG_ALLOCATED"

    db.flush()
    has_active = db.query(GangAssignment.id).filter(GangAssignment.gang_id == gang.id, GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"])).first()
    gang.availability_status = ("SPLIT" if payload.subgroup_label else "ENGAGED") if has_active else "AVAILABLE"
    write_audit_log(
        db,
        user=current_user,
        action="GANG_ALLOCATED",
        entity_type="GANG_ASSIGNMENT",
        entity_id=",".join(map(str, created_ids)),
        updated_value={"gang_id": gang.id, "wagons": payload.wagon_ids, "trucks": payload.truck_ids, "planned_bags": payload.planned_bags},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"created_assignment_ids": created_ids, "count": len(created_ids)}


@router.patch("/allocations/{assignment_id}")
def update_gang_allocation(
    assignment_id: int,
    payload: GangAllocationUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates actual bags/status on a gang assignment and automatically releases the gang to AVAILABLE when all assignments complete."""
    ga = db.query(GangAssignment).filter(GangAssignment.id == assignment_id).first()
    if not ga:
        raise HTTPException(status_code=404, detail="Gang assignment not found.")
    op = db.query(Operation).filter(Operation.id == ga.operation_id).first()
    if op:
        enforce_operation_access(current_user, op)
        ensure_operation_editable(op)
    check_timestamp(ga, payload.expected_updated_at)
    previous = {"status": ga.status, "actual_bags": ga.actual_bags}
    payload = payload.model_dump(exclude_unset=True)

    if "actual_bags" in payload and payload["actual_bags"] is not None:
        bags = int(payload["actual_bags"])
        if bags < 0:
            raise HTTPException(status_code=400, detail="actual_bags cannot be negative.")
        ga.actual_bags = bags
    if "status" in payload and payload["status"]:
        st = str(payload["status"]).upper()
        if st not in ("ASSIGNED", "IN_PROGRESS", "COMPLETED", "CANCELLED"):
            raise HTTPException(status_code=400, detail="Invalid assignment status.")
        ga.status = st
        if st == "COMPLETED" and not ga.completion_time:
            ga.completion_time = datetime.utcnow()

    db.flush()
    remaining_active = (
        db.query(GangAssignment)
        .filter(GangAssignment.gang_id == ga.gang_id, GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"]))
        .count()
    )
    gang = db.query(LabourGang).filter(LabourGang.id == ga.gang_id).first()
    if gang and remaining_active == 0:
        gang.availability_status = "AVAILABLE"

    write_audit_log(
        db,
        user=current_user,
        action="GANG_ASSIGNMENT_UPDATED",
        entity_type="GANG_ASSIGNMENT",
        entity_id=ga.id,
        previous_value=previous,
        updated_value={"status": ga.status, "actual_bags": ga.actual_bags, "gang_status": gang.availability_status if gang else None},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": ga.id, "status": ga.status, "actual_bags": ga.actual_bags, "updated_at": ga.updated_at.isoformat(), "gang_availability_status": gang.availability_status if gang else None}


@router.get("/{operation_id}/live-monitor")
def live_operation_monitor(operation_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)

    assignments = db.query(GangAssignment).filter(GangAssignment.operation_id == operation_id).order_by(GangAssignment.id.desc()).all()
    wagon_map = {w.id: w for w in db.query(RailwayWagon).filter(RailwayWagon.id.in_([a.wagon_id for a in assignments if a.wagon_id]))}
    gang_map = {g.id: g for g in db.query(LabourGang).filter(LabourGang.id.in_([a.gang_id for a in assignments]))}
    truck_map = {t.id: t for t in db.query(Truck).filter(Truck.id.in_([a.truck_id for a in assignments if a.truck_id]))}
    activity_map = {a.id: a for a in db.query(HandlingActivityType).filter(HandlingActivityType.id.in_([a.activity_type_id for a in assignments]))}
    rows = []
    for a in assignments:
        w, g, t, act = wagon_map.get(a.wagon_id), gang_map.get(a.gang_id), truck_map.get(a.truck_id), activity_map.get(a.activity_type_id)
        rows.append({
            "id": a.id,
            "updated_at": a.updated_at.isoformat(),
            "wagon_number": w.wagon_number if w else "-",
            "truck_number": t.registration_number if t else "-",
            "gang_code": g.gang_code if g else "-",
            "subgroup_label": a.subgroup_label,
            "labour_count": a.labour_count,
            "handling_activity": act.name if act else "-",
            "planned_bags": a.planned_bags,
            "actual_bags": a.actual_bags,
            "balance_bags": max(0, a.planned_bags - a.actual_bags),
            "start_time": a.start_time.isoformat() if a.start_time else None,
            "completion_time": a.completion_time.isoformat() if a.completion_time else None,
            "status": a.status,
        })
    return rows


# ---- Universal Handling Transactions ----
@router.get("/{operation_id}/transactions")
def list_operation_transactions(operation_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    txns = db.query(HandlingTransaction).filter(HandlingTransaction.operation_id == operation_id).order_by(HandlingTransaction.id.desc()).all()
    return [
        {
            "id": t.id,
            "transaction_code": t.transaction_code,
            "operation_id": t.operation_id,
            "operation_kind": t.operation_kind,
            "transaction_date": t.transaction_date.isoformat(),
            "shift": t.shift,
            "source_location": t.source_location,
            "destination_location": t.destination_location,
            "wagon_id": t.wagon_id,
            "wagon_number": t.wagon.wagon_number if t.wagon else None,
            "truck_id": t.truck_id,
            "truck_number": t.truck.registration_number if t.truck else None,
            "gang_id": t.gang_id,
            "gang_code": t.gang.gang_code if t.gang else None,
            "labour_count": t.labour_count,
            "activity_type_id": t.activity_type_id,
            "activity_code": t.activity_type.code if t.activity_type else None,
            "activity_name": t.activity_type.name if t.activity_type else None,
            "planned_bags": t.planned_bags,
            "actual_bags": t.actual_bags,
            "weight_mt": str(t.weight_mt),
            "distance_km": str(t.distance_km) if t.distance_km is not None else None,
            "is_physical_stock_event": t.is_physical_stock_event,
            "approval_status": t.approval_status,
            "is_locked": t.is_locked,
            "version": t.version,
            "remarks": t.remarks,
        }
        for t in txns
    ]


@router.post("/transactions", status_code=201)
def create_handling_transaction(
    payload: HandlingTransactionCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == payload.operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    ensure_operation_editable(op)

    if payload.idempotency_key:
        existing = db.query(HandlingTransaction).filter(HandlingTransaction.idempotency_key == payload.idempotency_key).first()
        if existing:
            validate_replay(existing, current_user.id, "entered_by_id", {"operation_id": payload.operation_id, "transaction_date": payload.transaction_date, "activity_type_id": payload.activity_type_id, "actual_bags": payload.actual_bags, "wagon_id": payload.wagon_id, "truck_id": payload.truck_id, "truck_trip_id": payload.truck_trip_id, "gang_id": payload.gang_id, "source_location": payload.source_location, "destination_location": payload.destination_location})
            if existing.is_physical_stock_event != payload.record_physical_movement:
                raise HTTPException(status_code=409, detail="Request key was already used for a different physical-event selection.")
            return {"id": existing.id, "transaction_code": existing.transaction_code, "deduplicated": True}

    validate_references(db, op, payload)
    validate_activity(db, op, payload.activity_type_id)
    commodity = db.query(Commodity).filter(Commodity.id == op.commodity_id).first()
    bag_kg = commodity.default_bag_weight_kg if commodity else Decimal("50.000")
    weight_mt = payload.weight_mt if payload.weight_mt is not None else (Decimal(payload.actual_bags) * bag_kg / Decimal("1000")).quantize(Decimal("0.0001"))

    txn = HandlingTransaction(
        transaction_code=_next_txn_code(db, payload.transaction_date),
        operation_id=op.id,
        operation_kind=op.operation_kind,
        transaction_date=payload.transaction_date,
        shift=payload.shift,
        contractor_id=op.contractor_id,
        depot_id=op.depot_id,
        railway_siding_id=op.railway_siding_id,
        commodity_id=op.commodity_id,
        source_location=payload.source_location,
        destination_location=payload.destination_location,
        wagon_id=payload.wagon_id,
        truck_id=payload.truck_id,
        truck_trip_id=payload.truck_trip_id,
        godown_id=payload.godown_id,
        stack_number=payload.stack_number,
        gang_id=payload.gang_id,
        labour_count=payload.labour_count,
        activity_type_id=payload.activity_type_id,
        planned_bags=payload.planned_bags,
        actual_bags=payload.actual_bags,
        weight_mt=weight_mt,
        distance_km=payload.distance_km,
        start_time=payload.start_time,
        end_time=payload.end_time,
        is_physical_stock_event=payload.record_physical_movement,
        remarks=payload.remarks,
        entered_by_id=current_user.id,
        approval_status="SUBMITTED",
        idempotency_key=payload.idempotency_key,
    )
    db.add(txn)
    db.flush()

    if payload.record_physical_movement:
        pm = PhysicalMovement(
            source_handling_transaction_id=txn.id,
            operation_id=op.id,
            movement_kind=op.operation_kind,
            movement_date=payload.transaction_date,
            commodity_id=op.commodity_id,
            wagon_id=payload.wagon_id,
            truck_trip_id=payload.truck_trip_id,
            godown_id=payload.godown_id,
            stack_number=payload.stack_number,
            physical_bags=payload.actual_bags,
            physical_weight_mt=weight_mt,
            damaged_bags=payload.damaged_bags,
            remarks=payload.remarks,
            recorded_by_id=current_user.id,
        )
        db.add(pm)
        db.flush()

    if payload.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == payload.wagon_id).first()
        if w:
            reconcile_wagon(db, w)
    recon = reconcile_operation(db, op)

    write_audit_log(
        db,
        user=current_user,
        action="HANDLING_TRANSACTION_CREATED",
        entity_type="HANDLING_TRANSACTION",
        entity_id=txn.id,
        updated_value={
            "transaction_code": txn.transaction_code,
            "activity_type_id": txn.activity_type_id,
            "actual_bags": txn.actual_bags,
            "is_physical_stock_event": txn.is_physical_stock_event,
        },
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "id": txn.id,
        "transaction_code": txn.transaction_code,
        "actual_bags": txn.actual_bags,
        "weight_mt": str(txn.weight_mt),
        "reconciliation": recon,
    }


@router.patch("/transactions/{txn_id}")
def update_handling_transaction(
    txn_id: int,
    payload: HandlingTransactionUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txn = db.query(HandlingTransaction).filter(HandlingTransaction.id == txn_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    enforce_operation_access(current_user, txn.operation)

    if txn.is_locked or txn.approval_status in ("VERIFIED", "APPROVED"):
        raise HTTPException(
            status_code=403,
            detail="Approved or locked handling transactions cannot be modified directly. Administrator must use the authorized correction workflow with a recorded reason.",
        )

    ensure_operation_editable(txn.operation)
    if txn.approval_status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled handling transaction cannot be edited.")
    check_version(txn, payload.expected_version)
    require_linked_physical_source(db, txn)
    prev = {"actual_bags": txn.actual_bags, "weight_mt": str(txn.weight_mt), "remarks": txn.remarks}
    if payload.actual_bags is not None:
        txn.actual_bags = payload.actual_bags
        if payload.weight_mt is None:
            commodity = db.query(Commodity).filter(Commodity.id == txn.commodity_id).first()
            bag_kg = commodity.default_bag_weight_kg if commodity else Decimal("50.000")
            txn.weight_mt = (Decimal(payload.actual_bags) * bag_kg / Decimal("1000")).quantize(Decimal("0.0001"))
    if payload.weight_mt is not None:
        txn.weight_mt = payload.weight_mt
    if payload.remarks is not None:
        txn.remarks = payload.remarks
    txn.version += 1
    sync_physical_source(db, txn)
    db.flush()
    if txn.wagon:
        reconcile_wagon(db, txn.wagon)
    reconcile_operation(db, txn.operation)

    write_audit_log(
        db,
        user=current_user,
        action="HANDLING_TRANSACTION_UPDATED",
        entity_type="HANDLING_TRANSACTION",
        entity_id=txn.id,
        previous_value=prev,
        updated_value={"actual_bags": txn.actual_bags, "weight_mt": str(txn.weight_mt)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": txn.id, "actual_bags": txn.actual_bags, "weight_mt": str(txn.weight_mt), "version": txn.version}


@router.post("/transactions/{txn_id}/verify")
def verify_handling_transaction(
    txn_id: int,
    payload: ApprovalActionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    txn = db.query(HandlingTransaction).filter(HandlingTransaction.id == txn_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    act = payload.action.upper()
    if act not in ("VERIFIED", "APPROVED", "RETURNED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Invalid verification action.")
    if act in ("RETURNED", "CANCELLED"):
        if db.query(WorkslipTransactionLink.id).filter(WorkslipTransactionLink.handling_transaction_id == txn.id, WorkslipTransactionLink.is_active == True).first():
            raise HTTPException(status_code=409, detail="Cancel or revise the active workslip before changing source eligibility.")
    if act == "CANCELLED":
        require_linked_physical_source(db, txn)
    if txn.approval_status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled transactions cannot be reopened silently.")
    prev = {"approval_status": txn.approval_status, "is_locked": txn.is_locked}
    txn.approval_status = act
    if act in ("VERIFIED", "APPROVED"):
        txn.verified_by_id = admin.id
        txn.verified_at = datetime.utcnow()
        txn.is_locked = True
    elif act == "CANCELLED":
        txn.is_locked = True
    elif act == "RETURNED":
        txn.is_locked = False
        txn.return_reason = payload.remarks

    txn.version += 1
    db.flush()
    if txn.wagon:
        reconcile_wagon(db, txn.wagon)
    reconcile_operation(db, txn.operation)
    write_audit_log(
        db,
        user=admin,
        action=f"TRANSACTION_{act}",
        entity_type="HANDLING_TRANSACTION",
        entity_id=txn.id,
        previous_value=prev,
        updated_value={"approval_status": txn.approval_status, "is_locked": txn.is_locked},
        reason=payload.remarks,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": txn.id, "approval_status": txn.approval_status, "is_locked": txn.is_locked}


@router.post("/transactions/{txn_id}/authorize-correction")
def authorize_transaction_correction(
    txn_id: int,
    payload: AuthorizedCorrectionRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Administrator-only authorized correction workflow preserving original record, revision history, and workslip/weight consistency."""
    txn = db.query(HandlingTransaction).filter(HandlingTransaction.id == txn_id).first()
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")

    check_version(txn, payload.expected_version)
    require_linked_physical_source(db, txn)
    links = correction_links(db, txn, payload.actual_bags)
    previous_bags = txn.actual_bags
    prev_snapshot = {
        "actual_bags": txn.actual_bags,
        "weight_mt": str(txn.weight_mt),
        "remarks": txn.remarks,
        "version": txn.version,
    }
    txn.actual_bags = payload.actual_bags
    if payload.weight_mt is not None:
        txn.weight_mt = payload.weight_mt
    else:
        commodity = db.query(Commodity).filter(Commodity.id == txn.commodity_id).first()
        bag_kg = commodity.default_bag_weight_kg if commodity else Decimal("50.000")
        txn.weight_mt = (Decimal(payload.actual_bags) * bag_kg / Decimal("1000")).quantize(Decimal("0.0001"))

    if payload.remarks is not None:
        txn.remarks = payload.remarks
    txn.version += 1

    updated_snapshot = {
        "actual_bags": txn.actual_bags,
        "weight_mt": str(txn.weight_mt),
        "remarks": txn.remarks,
        "version": txn.version,
    }

    rev_num = (
        db.query(func.coalesce(func.max(HandlingTransactionRevision.revision_number), 0))
        .filter(HandlingTransactionRevision.transaction_id == txn.id)
        .scalar()
        + 1
    )
    rev = HandlingTransactionRevision(
        transaction_id=txn.id,
        revision_number=rev_num,
        previous_snapshot=prev_snapshot,
        updated_snapshot=updated_snapshot,
        reason=payload.reason,
        authorized_by_id=admin.id,
    )
    db.add(rev)

    sync_physical_source(db, txn)
    refresh_draft_slips(db, txn, links, previous_bags, admin, payload.reason)
    db.flush()
    if txn.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == txn.wagon_id).first()
        if w:
            reconcile_wagon(db, w)
    if txn.operation:
        reconcile_operation(db, txn.operation)

    write_audit_log(
        db,
        user=admin,
        action="AUTHORIZED_CORRECTION",
        entity_type="HANDLING_TRANSACTION",
        entity_id=txn.id,
        previous_value=prev_snapshot,
        updated_value=updated_snapshot,
        reason=payload.reason,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {
        "id": txn.id,
        "revision_number": rev_num,
        "previous_snapshot": prev_snapshot,
        "updated_snapshot": updated_snapshot,
        "reason": payload.reason,
    }


@router.get("/transactions/{txn_id}/revisions")
def get_transaction_revisions(txn_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    txn = db.get(HandlingTransaction, txn_id)
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    enforce_operation_access(current_user, txn.operation)
    revs = (
        db.query(HandlingTransactionRevision)
        .filter(HandlingTransactionRevision.transaction_id == txn_id)
        .order_by(HandlingTransactionRevision.revision_number.asc())
        .all()
    )
    return [
        {
            "id": r.id,
            "revision_number": r.revision_number,
            "previous_snapshot": r.previous_snapshot,
            "updated_snapshot": r.updated_snapshot,
            "reason": r.reason,
            "authorized_by_id": r.authorized_by_id,
            "authorized_at": r.authorized_at.isoformat(),
        }
        for r in revs
    ]


@router.post("/{operation_id}/workflow")
def operation_workflow_action(
    operation_id: int,
    payload: ApprovalActionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)

    act = payload.action.upper()
    if act not in {"DRAFT", "SUBMITTED", "COMPLETED", "VERIFIED", "APPROVED", "RETURNED", "LOCKED", "CANCELLED"}:
        raise HTTPException(status_code=400, detail="Invalid operation workflow action.")
    is_admin = bool(current_user.role and current_user.role.code == "ADMIN")
    if op.status == "CANCELLED" and act != "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled operations cannot be reopened silently.")
    if act in ("VERIFIED", "APPROVED", "RETURNED", "LOCKED") and not is_admin:
        raise HTTPException(status_code=403, detail="Only Administrator can verify, approve, return, or lock operations.")
    if op.is_locked and not is_admin:
        raise HTTPException(status_code=403, detail="Operation is already locked/approved and cannot be modified by a field user.")
    if act == "CANCELLED":
        if not is_admin and (op.created_by_id != current_user.id or op.status not in ("DRAFT", "IN_PROGRESS", "RETURNED")):
            raise HTTPException(status_code=403, detail="Administrator review is required to cancel this operation.")
        sources = db.query(HandlingTransaction).filter(HandlingTransaction.operation_id == op.id).all()
        if db.query(WorkslipTransactionLink.id).filter(WorkslipTransactionLink.handling_transaction_id.in_([t.id for t in sources]), WorkslipTransactionLink.is_active == True).first():
            raise HTTPException(status_code=409, detail="Cancel or revise linked workslips before cancelling this operation.")
        for source in sources:
            require_linked_physical_source(db, source)
        for source in sources:
            source.approval_status = "CANCELLED"
            source.is_locked = True
            source.version += 1
        assignments = db.query(GangAssignment).filter(GangAssignment.operation_id == op.id).all()
        for assignment in assignments:
            assignment.status = "CANCELLED"
        trips = db.query(TruckTrip).filter(TruckTrip.operation_id == op.id).all()
        for trip in trips:
            trip.status = "CANCELLED"
        for rake in op.rakes:
            rake.status = "CANCELLED"
        for wagon in db.query(RailwayWagon).filter(RailwayWagon.operation_id == op.id):
            wagon.status = "CANCELLED"
        db.flush()
        for gang_id in {a.gang_id for a in assignments}:
            active = db.query(GangAssignment.id).filter(GangAssignment.gang_id == gang_id, GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"])).first()
            if not active:
                db.get(LabourGang, gang_id).availability_status = "AVAILABLE"
        for truck_id in {t.truck_id for t in trips}:
            active = db.query(TruckTrip).filter(TruckTrip.truck_id == truck_id, TruckTrip.status.notin_(["TRIP_COMPLETED", "CANCELLED"])).first()
            db.get(Truck, truck_id).status = active.status if active else "AVAILABLE"

    prev = {"status": op.status, "is_locked": op.is_locked}
    op.status = act
    if act in ("VERIFIED", "APPROVED", "LOCKED"):
        op.verified_by_id = current_user.id
        op.verified_at = datetime.utcnow()
        op.is_locked = True
        for t in db.query(HandlingTransaction).filter(HandlingTransaction.operation_id == op.id, HandlingTransaction.approval_status.in_(["PENDING", "SUBMITTED", "RETURNED"])).all():
            t.approval_status = "APPROVED" if act in ("APPROVED", "LOCKED") else "VERIFIED"
            t.verified_by_id = current_user.id
            t.verified_at = datetime.utcnow()
            t.is_locked = True
        for rake in op.rakes:
            if rake.status != "CANCELLED":
                rake.status = "COMPLETED"
    elif act == "RETURNED":
        op.is_locked = False
        for rake in op.rakes:
            if rake.status != "CANCELLED":
                rake.status = "ACTIVE"
        for t in db.query(HandlingTransaction).filter(HandlingTransaction.operation_id == op.id).all():
            in_ws = db.query(WorkslipTransactionLink).filter(WorkslipTransactionLink.handling_transaction_id == t.id, WorkslipTransactionLink.is_active == True).first()
            if not in_ws:
                t.approval_status = "RETURNED"
                t.is_locked = False
                t.return_reason = payload.remarks
    elif act == "CANCELLED":
        op.is_locked = True
        db.flush()
        reconcile_operation(db, op)

    db.add(OperationApproval(operation_id=op.id, action=act, acted_by_id=current_user.id, remarks=payload.remarks))
    write_audit_log(
        db,
        user=current_user,
        action=f"OPERATION_{act}",
        entity_type="OPERATION",
        entity_id=op.id,
        previous_value=prev,
        updated_value={"status": op.status, "is_locked": op.is_locked},
        reason=payload.remarks,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"operation_id": op.id, "status": op.status, "is_locked": op.is_locked}
