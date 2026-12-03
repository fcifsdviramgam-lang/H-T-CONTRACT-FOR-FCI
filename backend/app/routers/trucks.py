from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from app.database import get_db, protect_writes
from app.models import Truck, TruckTrip, RailwayWagon, Operation, User
from app.schemas import TruckCreate, TruckTripCreate, TruckTripUpdate
from app.security import get_current_user, require_module_permission, require_any_module_permission, enforce_depot_access, get_client_ip
from app.services.audit import write_audit_log
from app.services.idempotency import validate_replay
from app.services.access import contractor_ids, enforce_contractor_access, operation_scope
from app.services.validation import validate_references, ensure_operation_editable, check_timestamp
from app.services.reconciliation import reconcile_wagon

router = APIRouter(dependencies=[Depends(protect_writes)], prefix="/api/v1/trucks", tags=["Truck & Trip Management"])

ACTIVE_TRIP_STATUSES = {
    "ASSIGNED",
    "WAITING_FOR_LOADING",
    "LOADING_IN_PROGRESS",
    "LOADED",
    "IN_TRANSIT",
    "WAITING_FOR_UNLOADING",
    "UNLOADING_IN_PROGRESS",
}


def validate_weights(gross, tare, net):
    if gross is not None and tare is not None:
        calculated = Decimal(str(gross)) - Decimal(str(tare))
        if calculated < 0:
            raise HTTPException(status_code=400, detail="Gross weight cannot be below tare weight.")
        if net is not None and abs(Decimal(str(net)) - calculated) > Decimal("0.0001"):
            raise HTTPException(status_code=400, detail="Net weight does not match gross minus tare.")
        return calculated
    return net


def refresh_truck_status(db, truck):
    active = db.query(TruckTrip).filter(TruckTrip.truck_id == truck.id, TruckTrip.status.in_(ACTIVE_TRIP_STATUSES)).order_by(TruckTrip.id.desc()).first()
    truck.status = active.status if active else "AVAILABLE"


def capacity_warnings(trip, truck):
    warnings = []
    if truck.capacity_bags is not None and trip.bags_loaded > truck.capacity_bags:
        warnings.append("Loaded bags exceed the recorded truck bag capacity.")
    if truck.capacity_mt is not None and trip.net_weight_mt is not None and trip.net_weight_mt > truck.capacity_mt:
        warnings.append("Net weight exceeds the recorded truck weight capacity.")
    if trip.bags_unloaded > trip.bags_loaded:
        warnings.append("Unloaded bags exceed loaded bags; reconciliation is required.")
    return warnings


@router.get("")
def list_trucks(status: str | None = None, current_user: User = Depends(require_any_module_permission("truck", "receipt", "issue")), db: Session = Depends(get_db)):
    q = db.query(Truck).filter(Truck.is_active == True)
    allowed = contractor_ids(db, current_user)
    if allowed is not None:
        q = q.filter(Truck.contractor_id.in_(allowed))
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
def create_truck(payload: TruckCreate, request: Request, current_user: User = Depends(require_module_permission("truck")), db: Session = Depends(get_db)):
    enforce_contractor_access(db, current_user, payload.contractor_id)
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


@router.get("/trips")
def list_trips(operation_id: int | None = None, truck_id: int | None = None, current_user: User = Depends(require_module_permission("truck")), db: Session = Depends(get_db)):
    q = db.query(TruckTrip).options(joinedload(TruckTrip.truck), joinedload(TruckTrip.wagon)).filter(TruckTrip.operation_id.in_(operation_scope(db, current_user).with_entities(Operation.id)))
    if operation_id:
        q = q.filter(TruckTrip.operation_id == operation_id)
    if truck_id:
        q = q.filter(TruckTrip.truck_id == truck_id)
    trips = q.order_by(TruckTrip.id.desc()).all()
    return [
        {
            "id": tr.id,
            "updated_at": tr.updated_at.isoformat(),
            "capacity_warnings": capacity_warnings(tr, tr.truck) if tr.truck else [],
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
def create_truck_trip(payload: TruckTripCreate, request: Request, current_user: User = Depends(require_module_permission("truck")), db: Session = Depends(get_db)):
    op = db.query(Operation).filter(Operation.id == payload.operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_depot_access(current_user, op.depot_id)

    ensure_operation_editable(op)
    if payload.status not in ACTIVE_TRIP_STATUSES | {"TRIP_COMPLETED", "CANCELLED"}:
        raise HTTPException(status_code=400, detail="Invalid truck trip status.")
    validate_references(db, op, payload)
    truck = db.query(Truck).filter(Truck.id == payload.truck_id).first()
    if not truck:
        raise HTTPException(status_code=404, detail="Truck not found.")

    if payload.idempotency_key:
        existing = db.query(TruckTrip).filter(TruckTrip.idempotency_key == payload.idempotency_key).first()
        if existing:
            validate_replay(existing, current_user.id, "created_by_id", {"operation_id": payload.operation_id, "trip_date": payload.trip_date, "truck_id": payload.truck_id, "wagon_id": payload.wagon_id, "bags_loaded": payload.bags_loaded, "bags_unloaded": payload.bags_unloaded})
            return {"id": existing.id, "trip_number": existing.trip_number, "deduplicated": True}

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

    net_wt = validate_weights(payload.gross_weight_mt, payload.tare_weight_mt, payload.net_weight_mt)

    bal = payload.bags_loaded - payload.bags_unloaded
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
    refresh_truck_status(db, truck)

    if payload.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == payload.wagon_id).first()
        if w:
            reconcile_wagon(db, w)

    write_audit_log(db, user=current_user, action="TRUCK_TRIP_CREATED", entity_type="TRUCK_TRIP", entity_id=trip.id, updated_value={"trip_number": trip.trip_number, "truck": truck.registration_number, "bags_loaded": trip.bags_loaded}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": trip.id, "trip_number": trip.trip_number, "balance_bags": trip.balance_bags, "status": trip.status, "updated_at": trip.updated_at.isoformat(), "capacity_warnings": capacity_warnings(trip, truck)}


@router.patch("/trips/{trip_id}")
def update_truck_trip(trip_id: int, payload: TruckTripUpdate, request: Request, current_user: User = Depends(require_module_permission("truck")), db: Session = Depends(get_db)):
    trip = db.query(TruckTrip).filter(TruckTrip.id == trip_id).first()
    if not trip:
        raise HTTPException(status_code=404, detail="Truck trip not found.")
    if trip.operation:
        enforce_depot_access(current_user, trip.operation.depot_id)

    ensure_operation_editable(trip.operation)
    if trip.status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled trips cannot be reopened silently.")
    check_timestamp(trip, payload.expected_updated_at)
    if payload.status is not None and payload.status not in ACTIVE_TRIP_STATUSES | {"TRIP_COMPLETED", "CANCELLED"}:
        raise HTTPException(status_code=400, detail="Invalid truck trip status.")
    previous = {"bags_loaded": trip.bags_loaded, "bags_unloaded": trip.bags_unloaded, "status": trip.status, "net_weight_mt": str(trip.net_weight_mt)}
    if payload.bags_loaded is not None:
        trip.bags_loaded = payload.bags_loaded
    if payload.bags_unloaded is not None:
        trip.bags_unloaded = payload.bags_unloaded
    trip.balance_bags = trip.bags_loaded - trip.bags_unloaded
    if payload.gross_weight_mt is not None:
        trip.gross_weight_mt = payload.gross_weight_mt
    if payload.tare_weight_mt is not None:
        trip.tare_weight_mt = payload.tare_weight_mt
    if payload.net_weight_mt is not None:
        trip.net_weight_mt = payload.net_weight_mt
    elif trip.gross_weight_mt is not None and trip.tare_weight_mt is not None:
        trip.net_weight_mt = validate_weights(trip.gross_weight_mt, trip.tare_weight_mt, None)
    validate_weights(trip.gross_weight_mt, trip.tare_weight_mt, trip.net_weight_mt)
    if payload.status is not None:
        trip.status = payload.status.upper()
    if payload.discrepancy_notes is not None:
        trip.discrepancy_notes = payload.discrepancy_notes
    if payload.remarks is not None:
        trip.remarks = payload.remarks

    db.flush()
    refresh_truck_status(db, trip.truck)
    if trip.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == trip.wagon_id).first()
        if w:
            reconcile_wagon(db, w)
    write_audit_log(db, user=current_user, action="TRUCK_TRIP_UPDATED", entity_type="TRUCK_TRIP", entity_id=trip.id, previous_value=previous,
        updated_value={"bags_loaded": trip.bags_loaded, "bags_unloaded": trip.bags_unloaded, "status": trip.status, "net_weight_mt": str(trip.net_weight_mt)}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": trip.id, "trip_number": trip.trip_number, "balance_bags": trip.balance_bags, "net_weight_mt": str(trip.net_weight_mt) if trip.net_weight_mt is not None else None, "status": trip.status, "updated_at": trip.updated_at.isoformat(), "capacity_warnings": capacity_warnings(trip, trip.truck)}


@router.get("/reconciliation")
def truck_wagon_reconciliation(operation_id: int | None = None, current_user: User = Depends(require_module_permission("truck")), db: Session = Depends(get_db)):
    q = db.query(RailwayWagon).filter(RailwayWagon.operation_id.in_(operation_scope(db, current_user).with_entities(Operation.id)))
    if operation_id:
        q = q.filter(RailwayWagon.operation_id == operation_id)
    wagons = q.all()
    return [reconcile_wagon(db, w) for w in wagons]
