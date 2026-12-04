from sqlalchemy.orm import Session
from app.models import GangAssignment, TruckTrip

ACTIVE_TRIP_STATUSES = {"ASSIGNED", "WAITING_FOR_LOADING", "LOADING_IN_PROGRESS", "LOADED",
                        "IN_TRANSIT", "WAITING_FOR_UNLOADING", "UNLOADING_IN_PROGRESS"}


def unfinished_work(db: Session, operation_id: int):
    return {
        "gang_allotments": db.query(GangAssignment.id).filter(GangAssignment.operation_id == operation_id,
            GangAssignment.status.in_(["ASSIGNED", "IN_PROGRESS"])).count(),
        "truck_trips": db.query(TruckTrip.id).filter(TruckTrip.operation_id == operation_id,
            TruckTrip.status.in_(ACTIVE_TRIP_STATUSES)).count(),
    }
