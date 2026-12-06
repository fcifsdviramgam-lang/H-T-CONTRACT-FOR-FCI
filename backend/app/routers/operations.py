import io
from datetime import datetime, date, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from openpyxl import Workbook
from app.database import get_db
from app.models import (
    Operation,
    RailwayRake,
    RailwayWagon,
    HandlingTransaction,
    HandlingTransactionRevision,
    PhysicalMovement,
    BagTransfer,
    GangAssignment,
    OperationApproval,
    LabourGang,
    HandlingActivityType,
    Truck,
    Contract,
    Depot,
    RailwaySiding,
    Commodity,
    Godown,
    TruckTrip,
    WorkslipTransactionLink,
    User,
)
from app.schemas import (
    OperationCreate,
    WagonCreate,
    WagonUpdate,
    GangAllocationCreate,
    HandlingTransactionCreate,
    HandlingTransactionUpdate,
    AuthorizedCorrectionRequest,
    ApprovalActionRequest,
)
from app.security import get_current_user, require_admin, enforce_depot_access, enforce_operation_access, enforce_operation_links, get_allowed_depot_ids, get_client_ip
from app.services.audit import write_audit_log
from app.services.reconciliation import reconcile_wagon, reconcile_operation
from app.services.dispatch_sheet import read_dispatch_sheet, UPLOAD_LIMIT
from app.services.references import document_reference

router = APIRouter(prefix="/api/v1/operations", tags=["Operations (Receipt & Issue)"])
LEDGER_BOUNDARY_ACTIVITIES = {
    "DIRECT_WAGON_TO_TRUCK", "WAGON_TO_PLATFORM_PILLING", "PLATFORM_TO_TRUCK",
    "WAGON_UNLOADING", "PILLING", "DE_PILLING",
}


def _bag_ledger(db: Session, wagon: RailwayWagon) -> dict:
    """Expected bags are the transfer ceiling, not a verified opening count."""
    rows = (db.query(BagTransfer, HandlingTransaction.approval_status)
            .join(HandlingTransaction, HandlingTransaction.id == BagTransfer.handling_transaction_id)
            .filter(BagTransfer.wagon_id == wagon.id).order_by(BagTransfer.id).all())
    active = [row for row, status in rows if status != "CANCELLED"]
    direct = sum(r.bags for r in active if r.source == "WAGON" and r.destination == "TRUCK")
    platform_in = sum(r.bags for r in active if r.source == "WAGON" and r.destination == "PLATFORM")
    platform_out = sum(r.bags for r in active if r.source == "PLATFORM")
    trucks: dict[int, int] = {}
    for row in active:
        if row.destination == "TRUCK":
            trucks[row.truck_id] = trucks.get(row.truck_id, 0) + row.bags
    return {
        "wagon_id": wagon.id, "wagon_number": wagon.wagon_number,
        "planned_wagon_bags": wagon.expected_bags,
        "unique_bags_moved_from_wagon": direct + platform_in,
        "direct_to_truck_bags": direct,
        "wagon_to_platform_bags": platform_in,
        "platform_to_truck_bags": platform_out,
        "planned_wagon_balance_bags": wagon.expected_bags - direct - platform_in,
        "platform_balance_bags": platform_in - platform_out,
        "truck_received_bags": sum(trucks.values()),
        "trucks": [{"truck_id": truck_id, "bags": bags} for truck_id, bags in sorted(trucks.items())],
        "transfers": [{"id": r.id, "handling_transaction_id": r.handling_transaction_id,
                       "source": r.source, "destination": r.destination, "truck_id": r.truck_id,
                       "bags": r.bags, "status": status} for r, status in rows],
    }


def _next_op_number(db: Session, kind: str, op_date: date) -> str:
    prefix = "RCP" if kind == "RECEIPT" else "ISS"
    return document_reference(prefix, op_date)


def _next_txn_code(db: Session, txn_date: date) -> str:
    return document_reference('HTX', txn_date)


def _serialize_op(op: Operation) -> dict:
    return {
        "id": op.id,
        "operation_number": op.operation_number,
        "operation_kind": op.operation_kind,
        "operation_subtype": op.operation_subtype,
        "operation_date": op.operation_date.isoformat(),
        "expiry_date": op.expiry_date.isoformat() if op.expiry_date else None,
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
                "placement_datetime": r.placement_datetime.isoformat() if r.placement_datetime else None,
                "total_wagons": r.total_wagons,
                "status": r.status,
            }
            for r in (op.rakes or [])
        ],
    }


@router.get("")
def list_operations(
    operation_kind: str | None = None,
    operation_date: date | None = None,
    depot_id: int | None = None,
    status: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Operation)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(Operation.depot_id.in_(allowed), Operation.created_by.has(User.role.has(code="ADMIN")))
        q = q.filter(Operation.operation_kind.in_([code.upper() for code in (current_user.module_permissions or []) if code in ('receipt', 'issue')]))
    if operation_kind:
        q = q.filter(Operation.operation_kind == operation_kind.upper())
    if operation_date:
        q = q.filter(Operation.operation_date == operation_date)
    if depot_id:
        q = q.filter(Operation.depot_id == depot_id)
    if status:
        q = q.filter(Operation.status == status.upper())
    return [_serialize_op(o) for o in q.order_by(Operation.id.desc()).all()]


@router.post("", status_code=201)
def create_operation(
    payload: OperationCreate,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    op = _create_operation_record(payload, request, current_user, db)
    db.commit()
    db.refresh(op)
    return _serialize_op(op)


def _create_operation_record(payload: OperationCreate, request: Request, current_user: User, db: Session):
    require_admin(current_user)
    kind = payload.operation_kind.upper()
    subtype = payload.operation_subtype.upper()
    subtypes = {
        "RECEIPT": {"RAILWAY_RECEIPT", "ROAD_RECEIPT", "DEPOT_TO_DEPOT_RECEIPT", "OTHER_AUTHORIZED_RECEIPT"},
        "ISSUE": {"RAILWAY_DISPATCH", "ROAD_DISPATCH", "DEPOT_TO_DEPOT_TRANSFER", "OTHER_AUTHORIZED_ISSUE"},
    }
    if kind not in subtypes or subtype not in subtypes[kind]:
        raise HTTPException(400, "Select a valid receipt or issue type.")
    enforce_depot_access(current_user, payload.depot_id)
    if payload.idempotency_key:
        existing = db.query(Operation).filter(Operation.idempotency_key == payload.idempotency_key).first()
        if existing:
            enforce_depot_access(current_user, existing.depot_id)
            if existing.depot_id != payload.depot_id or existing.operation_kind != kind:
                raise HTTPException(409, "This request was already used for a different operation.")
            return existing

    depot = db.get(Depot, payload.depot_id)
    commodity = db.get(Commodity, payload.commodity_id)
    if not depot or not depot.is_active or not commodity or not commodity.is_active:
        raise HTTPException(400, "Select an active depot and commodity.")
    contract = db.get(Contract, payload.contract_id)
    if not contract or not contract.is_active or not contract.contractor.is_active or contract.contractor_id != payload.contractor_id or (
        contract.depot_id not in (None, payload.depot_id)
    ) or not contract.commencement_date <= payload.operation_date <= contract.expiry_date:
        raise HTTPException(400, "Select an active contract for this contractor, depot and operation date.")
    if payload.railway_siding_id is not None:
        siding = db.get(RailwaySiding, payload.railway_siding_id)
        if not siding or not siding.is_active or siding.depot_id != payload.depot_id:
            raise HTTPException(400, "Select an active railway siding for this depot.")
        if contract.railway_siding_id not in (None, siding.id):
            raise HTTPException(400, "This contract is for a different railway siding.")
    if (payload.railway_station or payload.placement_datetime) and not (payload.rake_number or "").strip():
        raise HTTPException(400, "Enter the rake number before saving station or placement time.")
    placement = payload.placement_datetime
    if placement is not None and placement.tzinfo is not None:
        placement = placement.astimezone(timezone.utc).replace(tzinfo=None)

    op = Operation(
        operation_number=_next_op_number(db, kind, payload.operation_date),
        operation_kind=kind,
        operation_subtype=subtype,
        operation_date=payload.operation_date,
        expiry_date=payload.expiry_date,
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

    if (payload.rake_number or "").strip():
        db.add(
            RailwayRake(
                operation_id=op.id,
                rake_number=payload.rake_number.strip().upper(),
                railway_station=payload.railway_station,
                railway_receipt_number=payload.railway_receipt_number,
                placement_datetime=placement,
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
    db.flush()
    return op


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
    db.commit()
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
    if op.is_locked:
        raise HTTPException(status_code=403, detail="Operation is locked.")

    wno = payload.wagon_number.strip().upper()
    enforce_operation_links(db, op, rake_id=payload.rake_id)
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


WAGON_HEADERS = ("wagon_number", "wagon_type", "expected_bags", "expected_weight_mt", "remarks")
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _check_wagon_import_access(user: User, op: Operation):
    enforce_operation_access(user, op)
    allowed = get_allowed_depot_ids(user)
    if allowed is not None and (op.depot_id not in allowed
        or op.operation_kind.lower() not in (user.module_permissions or [])):
        raise HTTPException(403, "Wagon import requires permission for this operation and assigned depot.")
    if op.operation_kind != "RECEIPT":
        raise HTTPException(400, "Sheet uploads are available for Receipt operations only. Use daily Issue loading entries.")


@router.get("/{operation_id}/wagons/import-template")
def wagon_template(operation_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.get(Operation, operation_id)
    if not op:
        raise HTTPException(404, "Operation not found.")
    _check_wagon_import_access(current_user, op)
    book = Workbook()
    sheet = book.active
    sheet.title = "Wagons"
    sheet.append(WAGON_HEADERS)
    sheet.column_dimensions["A"].number_format = "@"
    for column, size in zip("ABCDE", (27, 18, 20, 23, 40)):
        sheet.column_dimensions[column].width = size
    sheet.freeze_panes = "A2"
    output = io.BytesIO()
    book.save(output)
    book.close()
    return Response(output.getvalue(), media_type=XLSX_MEDIA, headers={
        "Content-Disposition": 'attachment; filename="fci-wagon-import.xlsx"'
    })


def _check_dispatch_access(user: User):
    if get_allowed_depot_ids(user) is not None and "receipt" not in (user.module_permissions or []):
        raise HTTPException(403, "Receipt access is required to upload a dispatch sheet.")


@router.get("/dispatch-sheet/template")
def dispatch_sheet_template(current_user: User = Depends(get_current_user)):
    _check_dispatch_access(current_user)
    book = Workbook()
    sheet = book.active
    sheet.title = "Dispatch"
    sheet.append(("Wagon Number", "Bags", "Weight MT", "Wagon Type", "Remarks"))
    sheet.column_dimensions["A"].number_format = "@"
    for column, size in zip("ABCDE", (27, 20, 23, 18, 40)):
        sheet.column_dimensions[column].width = size
    sheet.freeze_panes = "A2"
    output = io.BytesIO()
    book.save(output)
    book.close()
    return Response(output.getvalue(), media_type=XLSX_MEDIA, headers={
        "Content-Disposition": 'attachment; filename="fci-dispatch-sheet.xlsx"'
    })


@router.post("/dispatch-sheet/preview")
async def preview_dispatch_sheet(file: UploadFile = File(...), current_user: User = Depends(get_current_user)):
    _check_dispatch_access(current_user)
    _, report = read_dispatch_sheet(await file.read(UPLOAD_LIMIT + 1), file.filename or "")
    return report


@router.post("/receipt-with-dispatch-sheet", status_code=201)
async def create_receipt_with_dispatch_sheet(
    request: Request, payload: str = Form(...), file: UploadFile = File(...),
    current_user: User = Depends(require_admin), db: Session = Depends(get_db),
):
    _check_dispatch_access(current_user)
    try:
        details = OperationCreate.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(422, "Enter valid receipt details before uploading the dispatch sheet.")
    if details.operation_kind.upper() != "RECEIPT" or details.operation_subtype.upper() != "RAILWAY_RECEIPT":
        raise HTTPException(400, "Dispatch sheets can create railway receipt operations only.")
    # Check scope before looking up a previous request or creating any records.
    enforce_depot_access(current_user, details.depot_id)
    if not details.idempotency_key or len(details.idempotency_key) > 100:
        raise HTTPException(400, "A receipt request key is required. Refresh the form and try again.")
    previous = db.query(Operation).filter_by(idempotency_key=details.idempotency_key).first()
    if previous:
        if (previous.depot_id != details.depot_id or previous.operation_kind != "RECEIPT"
            or previous.operation_subtype != "RAILWAY_RECEIPT"):
            raise HTTPException(409, "This request was already used for a different operation.")
        return _serialize_op(previous)
    wagons, report = read_dispatch_sheet(await file.read(UPLOAD_LIMIT + 1), file.filename or "")
    if report["invalid"] or not wagons:
        raise HTTPException(400, "Receipt was not created. Preview the dispatch sheet and correct all invalid rows.")
    details = details.model_copy(update={"planned_wagons": len(wagons), "expected_bags": report["total_bags"],
                                         "expected_weight_mt": Decimal(report["total_weight_mt"])})
    try:
        op = _create_operation_record(details, request, current_user, db)
        rake_id = op.rakes[0].id if op.rakes else None
        for values in wagons:
            wagon = RailwayWagon(**values, operation_id=op.id, commodity_id=op.commodity_id, rake_id=rake_id)
            db.add(wagon)
            db.flush()
            write_audit_log(db, user=current_user, action="WAGON_DISPATCH_IMPORTED", entity_type="WAGON", entity_id=wagon.id,
                            updated_value={"wagon_number": wagon.wagon_number, "operation_id": op.id},
                            ip_address=get_client_ip(request))
        db.commit()
        db.refresh(op)
    except IntegrityError:
        db.rollback()
        # A retry racing with the original request must not create another receipt.
        previous = db.query(Operation).filter_by(idempotency_key=details.idempotency_key).first()
        if previous and previous.depot_id == details.depot_id and previous.operation_kind == "RECEIPT":
            return _serialize_op(previous)
        raise HTTPException(409, "Receipt was not created. Refresh and try again.")
    except Exception:
        db.rollback()
        raise
    return _serialize_op(op)


@router.post("/{operation_id}/wagons/import-excel")
async def import_wagons_excel(
    operation_id: int, request: Request, file: UploadFile = File(...), preview: bool = Form(False),
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    _check_wagon_import_access(current_user, op)
    if op.is_locked:
        raise HTTPException(403, "Operation is locked.")
    if len(op.rakes) > 1:
        raise HTTPException(400, "This operation has multiple rakes. Import requires a single rake.")
    content = await file.read(UPLOAD_LIMIT + 1)
    parsed, source = read_dispatch_sheet(content, file.filename or "", skip_duplicates=True)
    report = source["rows"]
    existing = db.query(RailwayWagon).filter(RailwayWagon.operation_id == operation_id).all()
    by_number = {w.wagon_number.strip().upper(): w for w in existing}
    parsed_by_number = {w["wagon_number"]: w for w in parsed}
    fci = source.get("source_format") == "FCI consolidated wagon statement"
    for row in report:
        if row["status"] != "ready" or row["wagon_number"] not in by_number:
            continue
        prior = by_number[row["wagon_number"]]
        values = parsed_by_number[row["wagon_number"]]
        if fci and (prior.expected_bags != values["expected_bags"] or prior.expected_weight_mt != values["expected_weight_mt"]):
            row.update(status="invalid", detail="This wagon already exists with different bags or weight. Check its existing record before importing.")
        else:
            row.update(status="duplicate", detail="Duplicate wagon; existing records are unchanged.")
    ready_numbers = {r["wagon_number"] for r in report if r["status"] == "ready"}
    accepted = [w for w in parsed if w["wagon_number"] in ready_numbers]
    skipped = [f"Row {r['row']}: {r['detail']}" for r in report if r["status"] == "duplicate"]
    invalid = sum(row["status"] == "invalid" for row in report)
    # A dispatch statement supplies planned totals; actual stock and existing wagons stay unchanged.
    refresh_totals = fci and op.operation_kind == "RECEIPT"
    total_bags = sum(w.expected_bags for w in existing) + sum(w["expected_bags"] for w in accepted)
    total_weight = sum((w.expected_weight_mt for w in existing), Decimal(0)) + sum((w["expected_weight_mt"] for w in accepted), Decimal(0))
    if refresh_totals and (total_bags > 2147483647 or total_weight > Decimal("9999999999.9999")):
        raise HTTPException(400, "The combined wagon totals exceed the supported receipt limits.")
    if not preview:
        if invalid or not accepted:
            raise HTTPException(400, "No wagons imported. Preview the workbook and correct invalid rows before importing.")
        try:
            for values in accepted:
                wagon = RailwayWagon(**values, operation_id=op.id, commodity_id=op.commodity_id,
                                     rake_id=op.rakes[0].id if op.rakes else None)
                db.add(wagon)
                db.flush()
                write_audit_log(db, user=current_user, action="WAGON_EXCEL_IMPORTED", entity_type="WAGON", entity_id=wagon.id,
                                updated_value={"wagon_number": wagon.wagon_number, "operation_id": op.id},
                                ip_address=get_client_ip(request))
            if refresh_totals:
                previous = {"expected_bags": op.expected_bags, "expected_weight_mt": str(op.expected_weight_mt), "planned_wagons": op.planned_wagons}
                op.expected_bags, op.expected_weight_mt = total_bags, total_weight
                op.planned_wagons = len(existing) + len(accepted)
                op.version += 1
                if op.rakes:
                    op.rakes[0].total_wagons = op.planned_wagons
                write_audit_log(db, user=current_user, action="DISPATCH_TOTALS_UPDATED", entity_type="OPERATION", entity_id=op.id,
                    previous_value=previous, updated_value={"expected_bags": total_bags, "expected_weight_mt": str(total_weight),
                    "planned_wagons": op.planned_wagons}, ip_address=get_client_ip(request))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "The wagon list changed. Preview the workbook again.")
        except Exception:
            db.rollback()
            raise
    return {**source, "imported": 0 if preview else len(accepted), "skipped": skipped,
            "ready": len(accepted), "invalid": invalid, "rows": report, "receipt_totals_updated": refresh_totals and not preview}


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
    if db.query(BagTransfer.id).filter_by(wagon_id=w.id).first() and (
        payload.actual_bags is not None or payload.actual_weight_mt is not None
    ):
        raise HTTPException(409, "Wagon physical quantities are derived from its bag transfers.")
    if w.operation.is_locked or w.status == "VERIFIED":
        if not (current_user.role and current_user.role.code == "ADMIN"):
            raise HTTPException(status_code=403, detail="Verified/locked wagon cannot be modified by field user.")

    if payload.expected_version != w.version:
        raise HTTPException(
            status_code=409,
            detail=f"Concurrent update conflict on wagon {w.wagon_number}: expected version {payload.expected_version}, current version is {w.version}. Refresh before retrying.",
        )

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
    db.commit()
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
    enforce_operation_links(db, op, wagon_ids=payload.wagon_ids)
    if op.is_locked:
        raise HTTPException(status_code=403, detail="Operation is locked.")

    gang = db.query(LabourGang).filter(LabourGang.id == payload.gang_id).first()
    if not gang:
        raise HTTPException(status_code=404, detail="Labour gang not found.")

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
                planned_bags=payload.planned_bags,
                actual_bags=payload.actual_bags,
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

    gang.availability_status = "SPLIT" if payload.subgroup_label else "ENGAGED"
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


class ReceiptWagonAssignment(BaseModel):
    wagon_id: int = Field(gt=0)
    gang_id: int = Field(gt=0)
    activity_type_id: int = Field(gt=0)
    truck_id: int | None = Field(default=None, gt=0)
    planned_bags: int = Field(gt=0, le=2147483647)


RECEIPT_TRUCK_WORK = {"DIRECT_WAGON_TO_TRUCK", "PLATFORM_TO_TRUCK", "TRUCK_UNLOADING_DEPOT", "TRANSPORTATION"}


@router.post("/{operation_id}/receipt-wagon-assignments", status_code=201)
def assign_receipt_wagon(
    operation_id: int, payload: ReceiptWagonAssignment, request: Request,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    enforce_operation_access(current_user, op)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None and (op.depot_id not in allowed or "receipt" not in (current_user.module_permissions or [])):
        raise HTTPException(403, "Receipt access is required for this depot.")
    if op.operation_kind != "RECEIPT":
        raise HTTPException(400, "This assignment is only available for a Receipt operation.")
    if op.is_locked:
        raise HTTPException(403, "Operation is locked.")
    wagon = db.get(RailwayWagon, payload.wagon_id)
    if not wagon or wagon.operation_id != operation_id:
        raise HTTPException(400, "Select a wagon from this receipt.")
    gang = db.query(LabourGang).filter(LabourGang.id == payload.gang_id).with_for_update().first()
    if (not gang or not gang.is_active or gang.availability_status == "INACTIVE"
        or gang.contractor_id != op.contractor_id or gang.assigned_depot_id not in (None, op.depot_id)):
        raise HTTPException(400, "Select an active gang for this contractor and depot.")
    activity = db.get(HandlingActivityType, payload.activity_type_id)
    if not activity or not activity.is_active or activity.category not in ("RECEIPT", "BOTH"):
        raise HTTPException(400, "Choose an active Receipt work activity.")
    if activity.code in RECEIPT_TRUCK_WORK:
        truck = db.get(Truck, payload.truck_id) if payload.truck_id else None
        if not truck or not truck.is_active or truck.status == "UNAVAILABLE" or truck.contractor_id != op.contractor_id:
            raise HTTPException(400, "Select an active truck for this contractor for truck work.")
    elif payload.truck_id is not None:
        raise HTTPException(400, "Select truck work to allot a truck with this gang.")
    duplicate = db.query(GangAssignment.id).filter(
        GangAssignment.operation_id == operation_id, GangAssignment.wagon_id == wagon.id,
        GangAssignment.gang_id == gang.id, GangAssignment.activity_type_id == activity.id,
        GangAssignment.truck_id == payload.truck_id,
        GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"]),
    ).first()
    if duplicate:
        raise HTTPException(409, "This gang already has that active assignment. Check the live monitor.")
    return create_gang_allocation(GangAllocationCreate(
        operation_id=operation_id, gang_id=gang.id, activity_type_id=activity.id,
        wagon_ids=[wagon.id], truck_ids=[payload.truck_id] if payload.truck_id else [],
        planned_bags=payload.planned_bags,
    ), request, current_user, db)


ISSUE_WAGON_WORK = {"DIRECT_TRUCK_TO_WAGON", "PLATFORM_TO_WAGON", "WAGON_LOADING"}


class IssueTruckAssignment(BaseModel):
    truck_id: int = Field(gt=0)
    gang_id: int = Field(gt=0)
    activity_type_id: int = Field(gt=0)
    wagon_id: int | None = Field(default=None, gt=0)
    planned_bags: int = Field(strict=True, gt=0, le=2147483647)


@router.post("/{operation_id}/issue-truck-assignments", status_code=201)
def assign_issue_truck(
    operation_id: int, payload: IssueTruckAssignment, request: Request,
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    op = db.query(Operation).filter(Operation.id == operation_id).with_for_update().first()
    if not op:
        raise HTTPException(404, "Operation not found.")
    enforce_operation_access(current_user, op)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None and (op.depot_id not in allowed or "issue" not in (current_user.module_permissions or [])):
        raise HTTPException(403, "Issue access is required for this depot.")
    if op.operation_kind != "ISSUE":
        raise HTTPException(400, "This assignment is only available for an Issue operation.")
    if op.is_locked:
        raise HTTPException(403, "Operation is locked.")
    gang = db.query(LabourGang).filter(LabourGang.id == payload.gang_id).with_for_update().first()
    if (not gang or not gang.is_active or gang.availability_status == "INACTIVE"
        or gang.contractor_id != op.contractor_id or gang.assigned_depot_id not in (None, op.depot_id)):
        raise HTTPException(400, "Select an active gang for this contractor and depot.")
    truck = db.get(Truck, payload.truck_id)
    if not truck or not truck.is_active or truck.status == "UNAVAILABLE" or truck.contractor_id != op.contractor_id:
        raise HTTPException(400, "Select an active truck for this contractor.")
    activity = db.get(HandlingActivityType, payload.activity_type_id)
    if not activity or not activity.is_active or activity.category not in ("ISSUE", "BOTH"):
        raise HTTPException(400, "Select an active Issue handling activity.")
    wagon = db.get(RailwayWagon, payload.wagon_id) if payload.wagon_id else None
    if (payload.wagon_id is not None and (not wagon or wagon.operation_id != op.id)
        or activity.code in ISSUE_WAGON_WORK and not wagon):
        raise HTTPException(400, "Select a wagon from this issue for wagon loading.")
    duplicate = db.query(GangAssignment.id).filter(
        GangAssignment.operation_id == op.id, GangAssignment.truck_id == truck.id,
        GangAssignment.gang_id == gang.id, GangAssignment.activity_type_id == activity.id,
        GangAssignment.wagon_id == payload.wagon_id,
        GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"]),
    ).first()
    if duplicate:
        raise HTTPException(409, "This truck and gang already have that active assignment. Check the Live Monitor.")
    return create_gang_allocation(GangAllocationCreate(
        operation_id=op.id, gang_id=gang.id, truck_ids=[truck.id],
        wagon_ids=[wagon.id] if wagon else [], activity_type_id=activity.id,
        planned_bags=payload.planned_bags,
    ), request, current_user, db)


@router.patch("/allocations/{assignment_id}")
def update_gang_allocation(
    assignment_id: int,
    payload: dict,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Updates actual bags/status on a gang assignment and automatically releases the gang to AVAILABLE when all assignments complete."""
    ga = db.query(GangAssignment).filter(GangAssignment.id == assignment_id).first()
    if not ga:
        raise HTTPException(status_code=404, detail="Gang assignment not found.")
    op = db.query(Operation).filter(Operation.id == ga.operation_id).with_for_update().first()
    if op:
        enforce_operation_access(current_user, op)
        ga = db.query(GangAssignment).filter_by(id=assignment_id).populate_existing().with_for_update().one()
        if get_allowed_depot_ids(current_user) is not None and op.operation_kind.lower() not in (current_user.module_permissions or []):
            raise HTTPException(403, "Access to this operation's work module is required.")
        if op.is_locked:
            raise HTTPException(403, "Operation is locked.")
        recorded = db.query(HandlingTransaction.id).filter_by(idempotency_key=f"{op.operation_kind.lower()}-gang-work:{ga.id}").first()
        if recorded and (("actual_bags" in payload and payload["actual_bags"] != ga.actual_bags)
            or (payload.get("status") and str(payload["status"]).upper() != ga.status)):
            raise HTTPException(409, "This work has been recorded. Use the administrator's transaction correction workflow.")
        if "actual_bags" in payload and (type(payload["actual_bags"]) is not int or not 0 <= payload["actual_bags"] <= 2147483647):
            raise HTTPException(400, "Enter actual bags as a whole number between 0 and 2147483647.")
        if op.operation_kind == "ISSUE":
            if get_allowed_depot_ids(current_user) is not None and "issue" not in (current_user.module_permissions or []):
                raise HTTPException(403, "Issue access is required for this depot.")
            if op.is_locked:
                raise HTTPException(403, "Operation is locked.")
            actual = payload.get("actual_bags")
            if (actual is not None or str(payload.get("status", "")).upper() == "COMPLETED") and (
                type(actual) is not int or not 0 <= actual <= 2147483647
            ):
                raise HTTPException(400, "Enter actual bags as a whole number between 0 and 2147483647.")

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
        updated_value={"status": ga.status, "actual_bags": ga.actual_bags, "gang_status": gang.availability_status if gang else None},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": ga.id, "status": ga.status, "actual_bags": ga.actual_bags, "gang_availability_status": gang.availability_status if gang else None}


@router.get("/{operation_id}/live-monitor")
def live_operation_monitor(operation_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)

    assignments = db.query(GangAssignment).filter(GangAssignment.operation_id == operation_id).order_by(GangAssignment.id.desc()).all()
    work_records = {txn.idempotency_key: txn for txn in db.query(HandlingTransaction).filter(
        HandlingTransaction.operation_id == operation_id, HandlingTransaction.idempotency_key.like(f"{op.operation_kind.lower()}-gang-work:%")).all()}
    rows = []
    for a in assignments:
        work_record = work_records.get(f"{op.operation_kind.lower()}-gang-work:{a.id}")
        actual_bags = work_record.actual_bags if work_record else a.actual_bags
        w = db.query(RailwayWagon).filter(RailwayWagon.id == a.wagon_id).first() if a.wagon_id else None
        g = db.query(LabourGang).filter(LabourGang.id == a.gang_id).first()
        from app.models import Truck, HandlingActivityType
        t = db.query(Truck).filter(Truck.id == a.truck_id).first() if a.truck_id else None
        act = db.query(HandlingActivityType).filter(HandlingActivityType.id == a.activity_type_id).first()
        rows.append({
            "id": a.id,
            "wagon_number": w.wagon_number if w else "-",
            "truck_number": t.registration_number if t else "-",
            "gang_code": g.gang_code if g else "-",
            "subgroup_label": a.subgroup_label,
            "labour_count": a.labour_count,
            "handling_activity": act.name if act else "-",
            "activity_code": act.code if act else "",
            "planned_bags": a.planned_bags,
            "actual_bags": actual_bags,
            "balance_bags": max(0, a.planned_bags - actual_bags),
            "start_time": a.start_time.isoformat() if a.start_time else None,
            "completion_time": a.completion_time.isoformat() if a.completion_time else None,
            "status": a.status,
        })
    return rows


# ---- Universal Handling Transactions ----
@router.get("/wagons/{wagon_id}/bag-ledger")
def get_wagon_bag_ledger(wagon_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wagon = db.get(RailwayWagon, wagon_id)
    if not wagon:
        raise HTTPException(404, "Wagon not found.")
    enforce_operation_access(current_user, wagon.operation)
    return _bag_ledger(db, wagon)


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
            "bag_transfer": (
                {"source": transfer.source, "destination": transfer.destination, "truck_id": transfer.truck_id}
                if (transfer := db.query(BagTransfer).filter_by(handling_transaction_id=t.id).one_or_none()) else None
            ),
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
    op = db.query(Operation).filter(Operation.id == payload.operation_id).with_for_update().first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)
    enforce_operation_links(db, op, wagon_ids=[payload.wagon_id] if payload.wagon_id is not None else [], truck_trip_id=payload.truck_trip_id)
    if op.is_locked:
        raise HTTPException(status_code=403, detail="Operation is locked.")

    if payload.idempotency_key:
        existing = db.query(HandlingTransaction).filter(HandlingTransaction.idempotency_key == payload.idempotency_key).first()
        if existing:
            transfer = db.query(BagTransfer).filter_by(handling_transaction_id=existing.id).one_or_none()
            if (existing.operation_id != op.id or existing.actual_bags != payload.actual_bags
                or existing.activity_type_id != payload.activity_type_id or existing.wagon_id != payload.wagon_id
                or existing.truck_id != payload.truck_id or existing.source_location != payload.source_location
                or existing.destination_location != payload.destination_location
                or bool(transfer) != bool(payload.movement_source)
                or (transfer and (transfer.source != payload.movement_source or transfer.destination != payload.movement_destination))):
                raise HTTPException(409, 'This request key was already used for different handling details.')
            return {"id": existing.id, "transaction_code": existing.transaction_code, "deduplicated": True}

    ledger_mode = payload.movement_source is not None or payload.movement_destination is not None
    ledger_wagon = None
    if ledger_mode:
        if op.operation_kind != "RECEIPT":
            raise HTTPException(400, "Bag transfers currently support receipt operations only.")
        if not payload.idempotency_key:
            raise HTTPException(400, "A request key is required for a bag transfer.")
        if not payload.wagon_id or payload.actual_bags <= 0:
            raise HTTPException(400, "Select a wagon and enter a positive bag count for the transfer.")
        if (payload.movement_source, payload.movement_destination) not in {
            ("WAGON", "TRUCK"), ("WAGON", "PLATFORM"), ("PLATFORM", "TRUCK")
        }:
            raise HTTPException(400, "Choose wagon to truck, wagon to platform, or platform to truck.")
        if (payload.source_location.strip().upper() != payload.movement_source
                or payload.destination_location.strip().upper() != payload.movement_destination):
            raise HTTPException(400, "Location names must match the selected bag transfer.")
        if payload.movement_destination == "TRUCK" and not payload.truck_id:
            raise HTTPException(400, "Select a truck for a truck transfer.")
        if payload.movement_destination == "PLATFORM" and payload.truck_id:
            raise HTTPException(400, "A platform transfer cannot include a truck.")
        if payload.truck_trip_id or payload.godown_id or payload.stack_number:
            raise HTTPException(400, "This receipt ledger supports only wagon, platform, and truck locations.")
        ledger_wagon = db.get(RailwayWagon, payload.wagon_id)
        if ledger_wagon.commodity_id != op.commodity_id:
            raise HTTPException(400, "Wagon commodity differs from the operation commodity.")
        existing_ledger = db.query(BagTransfer.id).filter_by(wagon_id=payload.wagon_id).first()
        if not existing_ledger and ledger_wagon.actual_bags:
            raise HTTPException(409, "This wagon has a manually recorded actual count; reconcile it before starting a bag ledger.")
        if not existing_ledger and db.query(PhysicalMovement.id).filter_by(wagon_id=payload.wagon_id).first():
            raise HTTPException(409, "This wagon has legacy physical entries; reconcile them before starting a bag ledger.")
        if not existing_ledger and (db.query(HandlingTransaction.id)
            .join(HandlingActivityType, HandlingActivityType.id == HandlingTransaction.activity_type_id)
            .filter(HandlingTransaction.wagon_id == payload.wagon_id,
                    HandlingTransaction.approval_status != "CANCELLED",
                    HandlingActivityType.code.in_(LEDGER_BOUNDARY_ACTIVITIES))
            .first()):
            raise HTTPException(409, "This wagon already has legacy boundary handling; reconcile it before starting a bag ledger.")
        balances = _bag_ledger(db, ledger_wagon)
        available = (balances["planned_wagon_balance_bags"] if payload.movement_source == "WAGON"
                     else balances["platform_balance_bags"])
        if payload.actual_bags > available:
            raise HTTPException(409, f"Transfer exceeds available {payload.movement_source.lower()} bags ({available}).")
        if payload.movement_source == "PLATFORM" and payload.record_physical_movement:
            raise HTTPException(400, "Platform to truck does not record another physical receipt.")
    elif payload.wagon_id and payload.record_physical_movement and db.query(BagTransfer.id).filter_by(wagon_id=payload.wagon_id).first():
        raise HTTPException(409, "Use the bag ledger for this wagon; another physical receipt would double count stock.")

    activity = db.get(HandlingActivityType, payload.activity_type_id)
    if not activity or not activity.is_active or activity.category not in (op.operation_kind, 'BOTH'):
        raise HTTPException(400, 'Select an active activity for this operation kind.')
    if ledger_mode:
        required_activity = {
            ("WAGON", "TRUCK"): "DIRECT_WAGON_TO_TRUCK",
            ("WAGON", "PLATFORM"): "WAGON_TO_PLATFORM_PILLING",
            ("PLATFORM", "TRUCK"): "PLATFORM_TO_TRUCK",
        }[(payload.movement_source, payload.movement_destination)]
        if activity.code != required_activity:
            raise HTTPException(400, f"Select {required_activity} for this bag transfer.")
    elif payload.wagon_id and db.query(BagTransfer.id).filter_by(wagon_id=payload.wagon_id).first() and activity.code in LEDGER_BOUNDARY_ACTIVITIES:
        raise HTTPException(409, "Record this boundary work through the bag ledger to avoid counting it twice.")
    for model, identifier in ((Truck, payload.truck_id), (LabourGang, payload.gang_id)):
        if identifier is not None:
            record = db.get(model, identifier)
            if not record or not record.is_active or record.contractor_id != op.contractor_id:
                raise HTTPException(400, 'Select an active truck or gang belonging to the operation contractor.')
    if payload.godown_id is not None:
        godown = db.get(Godown, payload.godown_id)
        if not godown or not godown.is_active or godown.depot_id != op.depot_id:
            raise HTTPException(400, 'Select an active godown at this depot.')
    if payload.truck_trip_id is not None and payload.truck_id is not None:
        trip = db.get(TruckTrip, payload.truck_trip_id)
        if trip.truck_id != payload.truck_id:
            raise HTTPException(400, 'Truck and trip must identify the same vehicle.')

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
        is_physical_stock_event=(payload.movement_source == "WAGON" if ledger_mode else payload.record_physical_movement),
        remarks=payload.remarks,
        entered_by_id=current_user.id,
        approval_status="SUBMITTED",
        idempotency_key=payload.idempotency_key,
    )
    db.add(txn)
    db.flush()

    if ledger_mode:
        db.add(BagTransfer(
            handling_transaction_id=txn.id, operation_id=op.id, wagon_id=payload.wagon_id,
            commodity_id=op.commodity_id, source=payload.movement_source,
            destination=payload.movement_destination, truck_id=payload.truck_id,
            bags=payload.actual_bags,
        ))
        db.flush()

    if txn.is_physical_stock_event:
        pm = PhysicalMovement(
            handling_transaction_id=txn.id,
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


def _locked_transaction(db: Session, txn_id: int):
    operation_id = db.query(HandlingTransaction.operation_id).filter_by(id=txn_id).scalar()
    if operation_id is None:
        raise HTTPException(404, 'Transaction not found.')
    db.query(Operation).filter_by(id=operation_id).with_for_update().one()
    return db.query(HandlingTransaction).filter_by(id=txn_id).populate_existing().with_for_update().one()


def _sync_transaction_movement(db: Session, txn: HandlingTransaction):
    if not txn.is_physical_stock_event:
        return
    movement = db.query(PhysicalMovement).filter_by(handling_transaction_id=txn.id).one_or_none()
    if not movement:
        raise HTTPException(409, 'This historical physical entry has no verified movement link. Reconcile its source records before correction.')
    movement.physical_bags = 0 if txn.approval_status == 'CANCELLED' else txn.actual_bags
    movement.physical_weight_mt = Decimal(0) if txn.approval_status == 'CANCELLED' else txn.weight_mt
    db.flush()
    if txn.wagon_id:
        reconcile_wagon(db, db.get(RailwayWagon, txn.wagon_id))
    reconcile_operation(db, txn.operation)


@router.patch("/transactions/{txn_id}")
def update_handling_transaction(
    txn_id: int,
    payload: HandlingTransactionUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    txn = _locked_transaction(db, txn_id)
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    enforce_operation_access(current_user, txn.operation)
    if db.query(BagTransfer.id).filter_by(handling_transaction_id=txn.id).first():
        raise HTTPException(409, "Bag transfer entries are immutable while balances depend on them.")

    if txn.operation.is_locked or txn.is_locked or txn.approval_status in ("VERIFIED", "APPROVED", "CANCELLED"):
        raise HTTPException(
            status_code=403,
            detail="Approved or locked handling transactions cannot be modified directly. Administrator must use the authorized correction workflow with a recorded reason.",
        )
    if payload.expected_version != txn.version:
        raise HTTPException(409, 'This handling entry changed. Refresh it before editing.')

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
    _sync_transaction_movement(db, txn)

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
    txn = _locked_transaction(db, txn_id)
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    act = payload.action.upper()
    if act not in ("VERIFIED", "APPROVED", "RETURNED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Invalid verification action.")
    if txn.approval_status == 'CANCELLED':
        raise HTTPException(409, 'Cancelled entries cannot be reactivated.')
    transfer = db.query(BagTransfer).filter_by(handling_transaction_id=txn.id).one_or_none()
    if act == 'CANCELLED' and transfer:
        if not payload.remarks or len(payload.remarks.strip()) < 5:
            raise HTTPException(400, "Give a reason of at least five characters when reversing a bag transfer.")
        if transfer.destination == "PLATFORM":
            balance = _bag_ledger(db, db.get(RailwayWagon, transfer.wagon_id))["platform_balance_bags"]
            if balance < transfer.bags:
                raise HTTPException(409, "Reverse downstream platform-to-truck transfers first.")
    if act == 'RETURNED' and db.query(WorkslipTransactionLink.id).filter_by(handling_transaction_id=txn.id, is_active=True).first():
        raise HTTPException(409, 'Cancel the active workslip before returning its source entry.')
    prev = {"approval_status": txn.approval_status, "is_locked": txn.is_locked}
    txn.approval_status = act
    if act in ("VERIFIED", "APPROVED"):
        txn.verified_by_id = admin.id
        txn.verified_at = datetime.utcnow()
        txn.is_locked = True
    elif act == "RETURNED":
        txn.is_locked = False
        txn.return_reason = payload.remarks
    elif act == 'CANCELLED':
        if db.query(WorkslipTransactionLink.id).filter_by(handling_transaction_id=txn.id, is_active=True).first():
            raise HTTPException(409, 'Cancel the active workslip before cancelling its source entry.')
        txn.is_locked = True
    if act == 'CANCELLED':
        _sync_transaction_movement(db, txn)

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
    txn = _locked_transaction(db, txn_id)
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    if db.query(BagTransfer.id).filter_by(handling_transaction_id=txn.id).first():
        raise HTTPException(409, "Bag transfer entries are immutable while balances depend on them.")

    already_workslipped = (
        db.query(func.coalesce(func.sum(WorkslipTransactionLink.included_bags), 0))
        .filter(WorkslipTransactionLink.handling_transaction_id == txn.id, WorkslipTransactionLink.is_active == True)
        .scalar()
    ) or 0
    if int(already_workslipped) > 0:
        raise HTTPException(
            status_code=409,
            detail=f"{already_workslipped} bags are included in an active workslip. Cancel or revise the linked workslip before changing bags or weight.",
        )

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

    _sync_transaction_movement(db, txn)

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
        raise HTTPException(404, "Transaction not found.")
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
    op = db.query(Operation).filter(Operation.id == operation_id).with_for_update().first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op)

    act = payload.action.upper()
    is_admin = bool(current_user.role and current_user.role.code == "ADMIN")
    if act not in ('SUBMITTED', 'VERIFIED', 'APPROVED', 'RETURNED', 'LOCKED'):
        raise HTTPException(400, 'Invalid operation workflow action.')
    if act == 'RETURNED' and not (payload.remarks or '').strip():
        raise HTTPException(400, 'A reason is required to return an operation.')
    if act in ("VERIFIED", "APPROVED", "RETURNED", "LOCKED") and not is_admin:
        raise HTTPException(status_code=403, detail="Only Administrator can verify, approve, return, or lock operations.")
    if op.is_locked and not is_admin:
        raise HTTPException(status_code=403, detail="Operation is already locked/approved and cannot be modified by a field user.")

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
    elif act == "RETURNED":
        op.is_locked = False
        for t in db.query(HandlingTransaction).filter(HandlingTransaction.operation_id == op.id).all():
            in_ws = db.query(WorkslipTransactionLink).filter(WorkslipTransactionLink.handling_transaction_id == t.id, WorkslipTransactionLink.is_active == True).first()
            if not in_ws:
                t.approval_status = "RETURNED"
                t.is_locked = False
                t.return_reason = payload.remarks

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
