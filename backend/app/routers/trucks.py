import io
import re
from decimal import Decimal, InvalidOperation
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook
from sqlalchemy.exc import IntegrityError
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Contractor, Truck, TruckTrip, RailwayWagon, Operation, User
from app.schemas import TruckCreate, TruckTripCreate, TruckTripUpdate
from app.security import get_current_user, get_allowed_depot_ids, enforce_operation_access, enforce_operation_links, get_client_ip, require_admin
from app.services.audit import write_audit_log
from app.services.reconciliation import reconcile_wagon
from app.services.operation_validation import validate_resources, validate_trip_replay
from app.services.unfinished_work import ACTIVE_TRIP_STATUSES

router = APIRouter(prefix="/api/v1/trucks", tags=["Truck & Trip Management"])

def _refresh_truck_status(db: Session, truck: Truck):
    if not truck.is_active or truck.status == "UNAVAILABLE":
        truck.status = "UNAVAILABLE"
        return
    active = db.query(TruckTrip).filter(TruckTrip.truck_id == truck.id,
        TruckTrip.status.in_(ACTIVE_TRIP_STATUSES)).order_by(TruckTrip.id.desc()).first()
    truck.status = active.status if active else "AVAILABLE"


@router.get("")
def list_trucks(status: str | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Truck).filter(Truck.is_active == True)
    if status:
        q = q.filter(Truck.status == status.upper())
    return [
        {
            "id": t.id,
            "registration_number": t.registration_number,
            "truck_type": t.truck_type,
            "capacity_mt": str(t.capacity_mt) if t.capacity_mt else None,
            "capacity_bags": t.capacity_bags,
            "owner_transporter": t.owner_transporter,
            "driver_name": t.driver_name,
            "driver_contact": t.driver_contact,
            "contractor_id": t.contractor_id,
            "status": t.status,
            "document_validity_notes": t.document_validity_notes,
        }
        for t in q.order_by(Truck.registration_number).all()
    ]


@router.post("", status_code=201)
def create_truck(payload: TruckCreate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reg = payload.registration_number
    if db.query(Truck).filter(Truck.registration_number == reg).first():
        raise HTTPException(status_code=409, detail=f"Truck registration number '{reg}' already exists.")
    t = Truck(
        registration_number=reg,
        truck_type=payload.truck_type,
        capacity_mt=payload.capacity_mt,
        capacity_bags=payload.capacity_bags,
        owner_transporter=payload.owner_transporter,
        driver_name=payload.driver_name,
        driver_contact=payload.driver_contact,
        contractor_id=payload.contractor_id,
        document_validity_notes=payload.document_validity_notes,
        remarks=payload.remarks,
    )
    db.add(t)
    db.flush()
    write_audit_log(db, user=current_user, action="TRUCK_REGISTERED", entity_type="TRUCK", entity_id=t.id, updated_value={"registration_number": reg}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": t.id, "registration_number": t.registration_number, "status": t.status}


TRUCK_COLUMNS = ("registration_number", "truck_type", "capacity_mt", "capacity_bags", "document_validity_notes")
MAX_TRUCK_UPLOAD = 1024 * 1024
MAX_TRUCK_ROWS = 500
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/import-template")
def truck_import_template(_admin: User = Depends(require_admin)):
    book = Workbook()
    sheet = book.active
    sheet.title = "Trucks"
    sheet.append(TRUCK_COLUMNS)
    for name, width in zip("ABCDE", (24, 22, 18, 18, 44)):
        sheet.column_dimensions[name].width = width
    sheet.freeze_panes = "A2"
    output = io.BytesIO()
    book.save(output)
    book.close()
    return Response(output.getvalue(), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="fci-truck-import.xlsx"'})


def _truck_sheet_rows(content: bytes):
    try:
        with ZipFile(io.BytesIO(content)) as compressed:
            members = compressed.infolist()
            if len(members) > 100 or sum(m.file_size for m in members) > 12 * 1024 * 1024:
                raise ValueError("Oversized Excel package")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False, keep_links=False)
    except (BadZipFile, ValueError, OSError, KeyError):
        raise HTTPException(400, "Upload a valid .xlsx file using the truck template.")
    try:
        sheet = book.active
        if sheet is None or (sheet.max_column or 0) > len(TRUCK_COLUMNS) or (sheet.max_row or 0) > MAX_TRUCK_ROWS + 1:
            raise HTTPException(400, "Use the template and include no more than 500 data rows.")
        rows = sheet.iter_rows(max_col=len(TRUCK_COLUMNS), max_row=MAX_TRUCK_ROWS + 2)
        header = tuple(str(c.value or "").strip().lower() for c in next(rows, ()))
        if header != TRUCK_COLUMNS:
            raise HTTPException(400, "The column headers must match the truck template.")
        for row_no, cells in enumerate(rows, start=2):
            if not any(c.value is not None and str(c.value).strip() for c in cells):
                continue
            if row_no > MAX_TRUCK_ROWS + 1:
                raise HTTPException(400, "Include no more than 500 data rows.")
            yield row_no, cells
    finally:
        book.close()


def _truck_row_values(cells):
    if any(c.data_type in {"f", "e"} for c in cells):
        raise ValueError("Formulas and Excel errors are not allowed.")
    reg, kind, raw_mt, raw_bags, notes = (c.value for c in cells)
    if not isinstance(reg, str):
        raise ValueError("Enter registration_number as text.")
    reg = re.sub(r"[ -]+", "", reg.upper().strip())
    if not re.fullmatch(r"[A-Z0-9]{4,30}", reg):
        raise ValueError("Registration needs 4–30 letters or digits.")
    kind = str(kind).strip() if kind is not None else ""
    notes = str(notes).strip() if notes is not None else ""
    if len(kind) > 50 or len(notes) > 500:
        raise ValueError("Truck type or document notes are too long.")

    def quantity(raw, whole):
        if raw is None or raw == "":
            return None
        try:
            value = Decimal(str(raw))
            if not value.is_finite() or not 0 < value <= (Decimal("2147483647") if whole else Decimal("9999999.999")):
                raise ValueError
            if value != value.quantize(Decimal("1" if whole else "0.001")):
                raise ValueError
            return int(value) if whole else value
        except (InvalidOperation, ValueError):
            raise ValueError("Capacity must be positive: whole bags or MT to three decimal places.")

    return dict(registration_number=reg, truck_type=kind or None, capacity_mt=quantity(raw_mt, False),
                capacity_bags=quantity(raw_bags, True), document_validity_notes=notes or None)


@router.post("/import-excel")
async def import_truck_excel(
    request: Request, file: UploadFile = File(...), contractor_id: int = Form(...),
    preview: bool = Form(True), admin: User = Depends(require_admin), db: Session = Depends(get_db),
):
    if not db.query(Contractor.id).filter(Contractor.id == contractor_id, Contractor.is_active.is_(True)).first():
        raise HTTPException(400, "Choose an active contractor.")
    content = await file.read(MAX_TRUCK_UPLOAD + 1)
    if not (file.filename or "").lower().endswith(".xlsx") or len(content) > MAX_TRUCK_UPLOAD:
        raise HTTPException(400, "Upload a .xlsx file no larger than 1 MB.")
    accepted, report, seen = [], [], set()
    existing = {re.sub(r"[ -]+", "", row[0].upper()) for row in db.query(Truck.registration_number)}
    try:
        for row, cells in _truck_sheet_rows(content):
            try:
                values = _truck_row_values(cells)
                registration = values["registration_number"]
                if registration in seen or registration in existing:
                    report.append({"row": row, "status": "duplicate", "registration_number": registration,
                                   "detail": "Already registered or repeated in this file; no existing truck changed."})
                    continue
                seen.add(registration)
                report.append({"row": row, "status": "ready", "registration_number": registration})
                accepted.append(values)
            except ValueError as exc:
                report.append({"row": row, "status": "invalid", "detail": str(exc)})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Unable to read this workbook. Start with the truck template.")
    invalid = sum(row["status"] == "invalid" for row in report)
    imported = 0
    if not preview:
        if invalid or not accepted:
            raise HTTPException(400, "No trucks imported. Preview the workbook and resolve any invalid rows.")
        try:
            for values in accepted:
                truck = Truck(**values, contractor_id=contractor_id)
                db.add(truck)
                db.flush()
                write_audit_log(db, user=admin, action="TRUCK_IMPORTED", entity_type="TRUCK", entity_id=truck.id,
                                updated_value={"registration_number": truck.registration_number, "contractor_id": contractor_id},
                                ip_address=get_client_ip(request))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "The truck register changed during the import. Preview the workbook again.")
        imported = len(accepted)
    return {"imported": imported, "ready": len(accepted), "invalid": invalid, "rows": report}


@router.get("/trips")
def list_trips(operation_id: int | None = None, truck_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(TruckTrip)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.join(Operation, TruckTrip.operation_id == Operation.id).filter(Operation.depot_id.in_(allowed), Operation.created_by.has(User.role.has(code="ADMIN")))
    if operation_id:
        q = q.filter(TruckTrip.operation_id == operation_id)
    if truck_id:
        q = q.filter(TruckTrip.truck_id == truck_id)
    trips = q.order_by(TruckTrip.id.desc()).all()
    return [
        {
            "id": tr.id,
            "trip_number": tr.trip_number,
            "trip_date": tr.trip_date.isoformat(),
            "truck_id": tr.truck_id,
            "truck_number": tr.truck.registration_number if tr.truck else None,
            "operation_id": tr.operation_id,
            "wagon_id": tr.wagon_id,
            "wagon_number": tr.wagon.wagon_number if tr.wagon else None,
            "source_location": tr.source_location,
            "destination_location": tr.destination_location,
            "bags_loaded": tr.bags_loaded,
            "bags_unloaded": tr.bags_unloaded,
            "balance_bags": tr.balance_bags,
            "net_weight_mt": str(tr.net_weight_mt) if tr.net_weight_mt is not None else None,
            "trip_distance_km": str(tr.trip_distance_km) if tr.trip_distance_km is not None else None,
            "status": tr.status,
            "discrepancy_notes": tr.discrepancy_notes,
        }
        for tr in trips
    ]


@router.post("/trips", status_code=201)
def create_truck_trip(payload: TruckTripCreate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == payload.operation_id).populate_existing().with_for_update().first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_operation_access(current_user, op, module="truck")
    enforce_operation_links(db, op, wagon_ids=[payload.wagon_id] if payload.wagon_id is not None else [])

    truck = db.query(Truck).filter(Truck.id == payload.truck_id).with_for_update().first()
    if not truck:
        raise HTTPException(status_code=404, detail="Truck not found.")

    if payload.idempotency_key:
        existing = db.query(TruckTrip).filter(TruckTrip.idempotency_key == payload.idempotency_key).first()
        if existing:
            validate_trip_replay(existing, payload)
            return {"id": existing.id, "trip_number": existing.trip_number, "deduplicated": True}
    if op.is_locked:
        raise HTTPException(403, "The operation is locked. Return it for correction before adding trips.")
    validate_resources(db, op, truck_id=payload.truck_id, godown_id=payload.godown_id,
        gang_id=payload.loading_gang_id, planning=True)
    validate_resources(db, op, gang_id=payload.unloading_gang_id, planning=True)
    if payload.commodity_id != op.commodity_id:
        raise HTTPException(400, "The trip commodity must match its operation.")
    if payload.status.upper() not in ACTIVE_TRIP_STATUSES | {"TRIP_COMPLETED", "CANCELLED"}:
        raise HTTPException(400, "Select a valid truck trip status.")
    if payload.gross_weight_mt is not None and payload.tare_weight_mt is not None and payload.gross_weight_mt < payload.tare_weight_mt:
        raise HTTPException(400, "Gross weight cannot be less than tare weight.")

    # Prevent conflicting active trip for the same truck
    active_trip = (
        db.query(TruckTrip)
        .filter(TruckTrip.truck_id == truck.id, TruckTrip.status.in_(ACTIVE_TRIP_STATUSES))
        .first()
    )
    if active_trip and payload.status.upper() in ACTIVE_TRIP_STATUSES:
        raise HTTPException(
            status_code=409,
            detail=f"Truck {truck.registration_number} already has an active trip ({active_trip.trip_number}). Complete it before starting a new trip.",
        )

    count = db.query(func.count(TruckTrip.id)).scalar() or 0
    trip_no = f"TRP-{payload.trip_date.strftime('%Y%m%d')}-{count + 1:05d}"

    net_wt = payload.net_weight_mt
    if net_wt is None and payload.gross_weight_mt is not None and payload.tare_weight_mt is not None:
        net_wt = max(Decimal("0.0000"), payload.gross_weight_mt - payload.tare_weight_mt)

    bal = max(0, payload.bags_loaded - payload.bags_unloaded)
    trip = TruckTrip(
        trip_number=trip_no,
        trip_date=payload.trip_date,
        truck_id=truck.id,
        operation_id=op.id,
        wagon_id=payload.wagon_id,
        godown_id=payload.godown_id,
        commodity_id=payload.commodity_id,
        source_location=payload.source_location,
        destination_location=payload.destination_location,
        bags_loaded=payload.bags_loaded,
        bags_unloaded=payload.bags_unloaded,
        balance_bags=bal,
        gross_weight_mt=payload.gross_weight_mt,
        tare_weight_mt=payload.tare_weight_mt,
        net_weight_mt=net_wt,
        loading_gang_id=payload.loading_gang_id,
        unloading_gang_id=payload.unloading_gang_id,
        arrival_time=payload.arrival_time,
        loading_start_time=payload.loading_start_time,
        loading_completion_time=payload.loading_completion_time,
        departure_time=payload.departure_time,
        destination_arrival_time=payload.destination_arrival_time,
        unloading_completion_time=payload.unloading_completion_time,
        trip_distance_km=payload.trip_distance_km,
        status=payload.status.upper(),
        remarks=payload.remarks,
        created_by_id=current_user.id,
        idempotency_key=payload.idempotency_key,
    )
    db.add(trip)
    db.flush()
    _refresh_truck_status(db, truck)

    if payload.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == payload.wagon_id).first()
        if w:
            reconcile_wagon(db, w)

    write_audit_log(db, user=current_user, action="TRUCK_TRIP_CREATED", entity_type="TRUCK_TRIP", entity_id=trip.id, updated_value={"trip_number": trip.trip_number, "truck": truck.registration_number, "bags_loaded": trip.bags_loaded}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": trip.id, "trip_number": trip.trip_number, "balance_bags": trip.balance_bags, "status": trip.status}


@router.patch("/trips/{trip_id}")
def update_truck_trip(trip_id: int, payload: TruckTripUpdate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trip = db.query(TruckTrip).filter(TruckTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Truck trip not found.")
    if trip.operation:
        op = db.query(Operation).filter_by(id=trip.operation_id).populate_existing().with_for_update().one()
        trip = db.query(TruckTrip).filter_by(id=trip_id).populate_existing().with_for_update().one()
        enforce_operation_access(current_user, op, module="truck")
        enforce_operation_links(db, op, wagon_ids=[trip.wagon_id] if trip.wagon_id is not None else [])
        if op.is_locked:
            raise HTTPException(403, "The operation is locked. Return it for correction before editing trips.")
    if payload.status is not None and payload.status.upper() not in ACTIVE_TRIP_STATUSES | {"TRIP_COMPLETED", "CANCELLED"}:
        raise HTTPException(400, "Select a valid truck trip status.")
    gross = payload.gross_weight_mt if payload.gross_weight_mt is not None else trip.gross_weight_mt
    tare = payload.tare_weight_mt if payload.tare_weight_mt is not None else trip.tare_weight_mt
    if gross is not None and tare is not None and gross < tare:
        raise HTTPException(400, "Gross weight cannot be less than tare weight.")
    previous = {"bags_loaded": trip.bags_loaded, "bags_unloaded": trip.bags_unloaded,
                "status": trip.status, "net_weight_mt": str(trip.net_weight_mt)}

    if payload.bags_loaded is not None:
        trip.bags_loaded = payload.bags_loaded
    if payload.bags_unloaded is not None:
        trip.bags_unloaded = payload.bags_unloaded
    trip.balance_bags = max(0, trip.bags_loaded - trip.bags_unloaded)
    if payload.gross_weight_mt is not None:
        trip.gross_weight_mt = payload.gross_weight_mt
    if payload.tare_weight_mt is not None:
        trip.tare_weight_mt = payload.tare_weight_mt
    if payload.net_weight_mt is not None:
        trip.net_weight_mt = payload.net_weight_mt
    elif trip.gross_weight_mt is not None and trip.tare_weight_mt is not None:
        trip.net_weight_mt = max(Decimal("0.0000"), Decimal(str(trip.gross_weight_mt)) - Decimal(str(trip.tare_weight_mt)))
    if payload.status is not None:
        trip.status = payload.status.upper()
    if payload.discrepancy_notes is not None:
        trip.discrepancy_notes = payload.discrepancy_notes
    if payload.remarks is not None:
        trip.remarks = payload.remarks

    db.flush()
    if trip.truck:
        _refresh_truck_status(db, trip.truck)
    if trip.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == trip.wagon_id).first()
        if w:
            reconcile_wagon(db, w)
    write_audit_log(db, user=current_user, action="TRUCK_TRIP_UPDATED", entity_type="TRUCK_TRIP", entity_id=trip.id,
        previous_value=previous, updated_value={"bags_loaded": trip.bags_loaded, "bags_unloaded": trip.bags_unloaded,
        "status": trip.status, "net_weight_mt": str(trip.net_weight_mt)}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": trip.id, "trip_number": trip.trip_number, "balance_bags": trip.balance_bags, "net_weight_mt": str(trip.net_weight_mt) if trip.net_weight_mt is not None else None, "status": trip.status}


@router.get("/reconciliation")
def truck_wagon_reconciliation(operation_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(RailwayWagon)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.join(Operation, RailwayWagon.operation_id == Operation.id).filter(Operation.depot_id.in_(allowed), Operation.created_by.has(User.role.has(code="ADMIN")))
    if operation_id:
        q = q.filter(RailwayWagon.operation_id == operation_id)
    wagons = q.all()
    return [reconcile_wagon(db, w) for w in wagons]
