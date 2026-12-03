"""Validate related records before any operational write is flushed."""
from fastapi import HTTPException
from app.models import Contract, Depot, RailwaySiding, Commodity, Contractor, RailwayWagon, RailwayRake, Truck, TruckTrip, LabourGang, Godown, HandlingActivityType


def active_record(db, model, record_id, label):
    row = db.get(model, record_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"{label} not found.")
    if hasattr(row, "is_active") and not row.is_active:
        raise HTTPException(status_code=400, detail=f"{label} is inactive.")
    return row


def validate_contract_context(db, contract_id, contractor_id, depot_id, operation_date):
    contract = active_record(db, Contract, contract_id, "Contract")
    active_record(db, Contractor, contractor_id, "Contractor")
    active_record(db, Depot, depot_id, "Depot")
    if contract.contractor_id != contractor_id or (contract.depot_id is not None and contract.depot_id != depot_id):
        raise HTTPException(status_code=400, detail="Contract does not belong to the selected contractor/depot.")
    if not contract.commencement_date <= operation_date <= contract.expiry_date:
        raise HTTPException(status_code=400, detail="Operation date is outside the contract validity period.")
    return contract


def validate_operation_context(db, payload):
    contract = validate_contract_context(db, payload.contract_id, payload.contractor_id, payload.depot_id, payload.operation_date)
    active_record(db, Commodity, payload.commodity_id, "Commodity")
    if payload.railway_siding_id:
        siding = active_record(db, RailwaySiding, payload.railway_siding_id, "Siding")
        if siding.depot_id not in (None, payload.depot_id):
            raise HTTPException(status_code=400, detail="Siding belongs to a different depot.")
        if contract.railway_siding_id not in (None, siding.id):
            raise HTTPException(status_code=400, detail="Siding is outside the contract scope.")


def validate_activity(db, operation, activity_type_id):
    activity = active_record(db, HandlingActivityType, activity_type_id, "Handling activity")
    if activity.category not in ("BOTH", operation.operation_kind):
        raise HTTPException(status_code=400, detail="Handling activity is not configured for this operation category.")
    return activity


def validate_references(db, operation, payload):
    """Never accept a valid ID belonging to an unrelated operation or contractor."""
    for attr, model, label in [("wagon_id", RailwayWagon, "Wagon"), ("truck_trip_id", TruckTrip, "Truck trip"), ("rake_id", RailwayRake, "Rake")]:
        value = getattr(payload, attr, None)
        if value:
            row = active_record(db, model, value, label)
            if row.operation_id != operation.id:
                raise HTTPException(status_code=400, detail=f"{label} belongs to a different operation.")
            if attr == "truck_trip_id" and getattr(payload, "truck_id", None) not in (None, row.truck_id):
                raise HTTPException(status_code=400, detail="Truck trip belongs to a different truck.")
            if attr == "truck_trip_id" and getattr(payload, "wagon_id", None) not in (None, row.wagon_id):
                raise HTTPException(status_code=400, detail="Truck trip belongs to a different wagon.")
    for attr, model, label in [("truck_id", Truck, "Truck"), ("gang_id", LabourGang, "Labour gang"), ("loading_gang_id", LabourGang, "Loading gang"), ("unloading_gang_id", LabourGang, "Unloading gang")]:
        value = getattr(payload, attr, None)
        if value:
            row = active_record(db, model, value, label)
            if row.contractor_id != operation.contractor_id:
                raise HTTPException(status_code=400, detail=f"{label} belongs to a different contractor.")
            if model is LabourGang and row.assigned_depot_id not in (None, operation.depot_id):
                raise HTTPException(status_code=400, detail="Labour gang belongs to a different depot.")
    if getattr(payload, "godown_id", None):
        godown = active_record(db, Godown, payload.godown_id, "Godown")
        if godown.depot_id != operation.depot_id:
            raise HTTPException(status_code=400, detail="Godown belongs to a different depot.")
    if getattr(payload, "commodity_id", operation.commodity_id) != operation.commodity_id:
        raise HTTPException(status_code=400, detail="Commodity does not match the operation.")


def ensure_operation_editable(operation):
    if operation.is_locked or operation.status == "CANCELLED":
        raise HTTPException(status_code=403, detail="Operation is locked or cancelled.")


def check_version(record, expected_version):
    if expected_version is None:
        raise HTTPException(status_code=428, detail="Refresh this record and provide expected_version before editing.")
    if expected_version is not None and expected_version != record.version:
        raise HTTPException(status_code=409, detail=f"Concurrent update conflict: current version is {record.version}. Refresh before retrying.")


def check_timestamp(record, expected):
    if expected is None:
        raise HTTPException(status_code=428, detail="Refresh this record and provide expected_updated_at before editing.")
    if expected is not None:
        from datetime import timezone
        actual = record.updated_at
        if expected.tzinfo is not None:
            expected = expected.astimezone(timezone.utc).replace(tzinfo=None)
        if actual.tzinfo is not None:
            actual = actual.astimezone(timezone.utc).replace(tzinfo=None)
        if expected != actual:
            raise HTTPException(status_code=409, detail="Concurrent update conflict. Refresh before retrying.")
