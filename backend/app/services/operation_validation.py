from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Godown, HandlingActivityType, LabourGang, Operation, RailwaySiding, Truck


def validate_resources(db: Session, operation: Operation, *, gang_id=None, truck_id=None,
                       godown_id=None, activity_type_id=None, planning=False):
    if gang_id is not None:
        gang = db.get(LabourGang, gang_id)
        if not gang or gang.contractor_id != operation.contractor_id:
            raise HTTPException(400, "Select a gang belonging to this operation's contractor.")
        if planning:
            depot_id = gang.assigned_depot_id
            if depot_id is None and gang.assigned_siding_id is not None:
                siding = db.get(RailwaySiding, gang.assigned_siding_id)
                depot_id = siding.depot_id if siding else -1
            if not gang.is_active or gang.availability_status == "INACTIVE" or depot_id not in (None, operation.depot_id):
                raise HTTPException(400, "Select an active gang assigned to this depot or siding.")
    if truck_id is not None:
        truck = db.get(Truck, truck_id)
        if not truck or truck.contractor_id != operation.contractor_id:
            raise HTTPException(400, "Select a truck belonging to this operation's contractor.")
        if planning and (not truck.is_active or truck.status == "UNAVAILABLE"):
            raise HTTPException(400, "Select an active, available truck.")
    if godown_id is not None:
        godown = db.get(Godown, godown_id)
        if not godown or godown.depot_id != operation.depot_id:
            raise HTTPException(400, "Select a godown belonging to this operation's depot.")
    if activity_type_id is not None:
        activity = db.get(HandlingActivityType, activity_type_id)
        if not activity or activity.category not in (operation.operation_kind, "BOTH") or planning and not activity.is_active:
            raise HTTPException(400, "Select a valid work activity for this operation.")


def validate_handling_replay(previous, payload):
    fields = ("operation_id", "transaction_date", "activity_type_id", "actual_bags", "planned_bags",
              "wagon_id", "truck_id", "truck_trip_id", "godown_id", "gang_id", "stack_number",
              "source_location", "destination_location", "shift", "labour_count", "distance_km", "remarks")
    if (any(getattr(previous, key) != getattr(payload, key) for key in fields)
        or previous.is_physical_stock_event != payload.record_physical_movement
        or payload.weight_mt is not None and previous.weight_mt != payload.weight_mt
        or previous.physical_movement is not None and previous.physical_movement.damaged_bags != payload.damaged_bags):
        raise HTTPException(409, "This request was already saved with different work details. Refresh the operation and review its transactions.")


def validate_trip_replay(previous, payload):
    fields = ("operation_id", "truck_id", "trip_date", "commodity_id", "wagon_id", "godown_id",
              "source_location", "destination_location", "bags_loaded", "bags_unloaded",
              "loading_gang_id", "unloading_gang_id")
    if any(getattr(previous, key) != getattr(payload, key) for key in fields):
        raise HTTPException(409, "This request was already saved with different trip details. Refresh the trip list.")
