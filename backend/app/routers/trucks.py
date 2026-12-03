from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Truck, TruckTrip, RailwayWagon, Operation, User
from app.schemas import TruckCreate, TruckTripCreate, TruckTripUpdate
from app.security import get_current_user, enforce_depot_access, get_client_ip
from app.services.audit import write_audit_log
from app.services.reconciliation import reconcile_wagon

router = APIRouter(prefix="/api/v1/trucks", tags=["Truck & Trip Management"])

ACTIVE_TRIP_STATUSES = {
    "ASSIGNED",
    "WAITING_FOR_LOADING",
    "LOADING_IN_PROGRESS",
    "LOADED",
    "IN_TRANSIT",
    "WAITING_FOR_UNLOADING",
    "UNLOADING_IN_PROGRESS",
}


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


@router.get("/trips")
def list_trips(operation_id: int | None = None, truck_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(TruckTrip)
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
    op = db.query(Operation).filter(Operation.id == payload.operation_id).first()
    if not op:
        raise HTTPException(status_code=404, detail="Operation not found.")
    enforce_depot_access(current_user, op.depot_id)

    truck = db.query(Truck).filter(Truck.id == payload.truck_id).first()
    if not truck:
        raise HTTPException(status_code=404, detail="Truck not found.")

    if payload.idempotency_key:
        existing = db.query(TruckTrip).filter(TruckTrip.idempotency_key == payload.idempotency_key).first()
        if existing:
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
    truck.status = "AVAILABLE" if trip.status == "TRIP_COMPLETED" else trip.status
    db.flush()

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
        enforce_depot_access(current_user, trip.operation.depot_id)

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
        if trip.truck:
            trip.truck.status = "AVAILABLE" if trip.status == "TRIP_COMPLETED" else trip.status
    if payload.discrepancy_notes is not None:
        trip.discrepancy_notes = payload.discrepancy_notes
    if payload.remarks is not None:
        trip.remarks = payload.remarks

    db.flush()
    if trip.wagon_id:
        w = db.query(RailwayWagon).filter(RailwayWagon.id == trip.wagon_id).first()
        if w:
            reconcile_wagon(db, w)
    db.commit()
    return {"id": trip.id, "trip_number": trip.trip_number, "balance_bags": trip.balance_bags, "net_weight_mt": str(trip.net_weight_mt) if trip.net_weight_mt is not None else None, "status": trip.status}


@router.get("/reconciliation")
def truck_wagon_reconciliation(operation_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(RailwayWagon)
    if operation_id:
        q = q.filter(RailwayWagon.operation_id == operation_id)
    wagons = q.all()
    return [reconcile_wagon(db, w) for w in wagons]
