from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    Bill, HandlingTransaction, LabourAttendance, LabourGang, Operation, PhysicalMovement,
    RailwayRake, RailwayWagon, Truck, TruckTrip, User, Workslip,
)
from app.security import get_allowed_depot_ids, get_current_user


router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])
COMPLETED_WAGON = ("UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED")
PENDING_WORKSLIP = ("DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED")
PENDING_BILL = ("DRAFT", "UNDER_VERIFICATION", "RETURNED")
APPROVED_BILL = ("APPROVED", "SUBMITTED_FOR_PAYMENT", "PARTIALLY_PAID", "PAID")


class DashboardFilters(BaseModel):
    target_date: date | None = None
    depot_id: int | None = Field(default=None, gt=0)
    railway_siding_id: int | None = Field(default=None, gt=0)
    contractor_id: int | None = Field(default=None, gt=0)
    commodity_id: int | None = Field(default=None, gt=0)
    rake_number: str | None = Field(default=None, max_length=80)
    user_id: int | None = Field(default=None, gt=0)
    operation_kind: str | None = Field(default=None, max_length=20)


class DrilldownFilters(DashboardFilters):
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=100, ge=1, le=200)


def _scope(db: Session, user: User, f: DashboardFilters):
    """Build identical dashboard and detail row sets from authorized operations."""
    allowed = get_allowed_depot_ids(user)
    day = f.target_date or datetime.now(ZoneInfo("Asia/Kolkata")).date()
    ops = select(Operation.id)
    if allowed is not None:
        ops = ops.where(Operation.depot_id.in_(allowed))
    if f.operation_kind and f.operation_kind.upper() not in ("RECEIPT", "ISSUE"):
        raise HTTPException(400, "Operation type must be receipt or issue.")
    for column, value in (
        (Operation.depot_id, f.depot_id), (Operation.railway_siding_id, f.railway_siding_id),
        (Operation.contractor_id, f.contractor_id), (Operation.commodity_id, f.commodity_id),
        (Operation.created_by_id, f.user_id), (Operation.operation_kind, (f.operation_kind or "").upper()),
    ):
        if value:
            ops = ops.where(column == value)

    rakes = select(RailwayRake.id)
    rake = (f.rake_number or "").strip()
    if rake:
        rake_match = func.lower(RailwayRake.rake_number).contains(rake.casefold(), autoescape=True)
        rakes = rakes.where(rake_match)
        ops = ops.where(Operation.id.in_(select(RailwayRake.operation_id).where(rake_match)))

    wagons = db.query(RailwayWagon).filter(RailwayWagon.operation_id.in_(ops))
    active_rakes = db.query(RailwayRake).filter(RailwayRake.operation_id.in_(ops), RailwayRake.status == "ACTIVE")
    if rake:
        wagons = wagons.filter(RailwayWagon.rake_id.in_(rakes))
        active_rakes = active_rakes.filter(RailwayRake.id.in_(rakes))

    # Stock totals count explicitly recorded physical movements, not handling activities.
    movement = db.query(PhysicalMovement).filter(PhysicalMovement.operation_id.in_(ops), PhysicalMovement.movement_date == day)
    approvals = db.query(HandlingTransaction).filter(
        HandlingTransaction.operation_id.in_(ops), HandlingTransaction.approval_status.in_(("PENDING", "SUBMITTED")))
    trips = db.query(TruckTrip).filter(TruckTrip.operation_id.in_(ops), TruckTrip.status == "TRIP_COMPLETED")
    if rake:
        wagon_ids = select(RailwayWagon.id).where(RailwayWagon.rake_id.in_(rakes), RailwayWagon.operation_id.in_(ops))
        movement = movement.filter(PhysicalMovement.wagon_id.in_(wagon_ids))
        approvals = approvals.filter(HandlingTransaction.wagon_id.in_(wagon_ids))
        trips = trips.filter(TruckTrip.wagon_id.in_(wagon_ids))

    # Fleet stock has a contractor but no depot or rake. Gang/attendance records have explicit location fields.
    trucks = db.query(Truck).filter(Truck.is_active.is_(True))
    gangs = db.query(LabourGang).filter(LabourGang.is_active.is_(True))
    attendance = db.query(LabourAttendance).filter(
        LabourAttendance.attendance_date == day, LabourAttendance.status.in_(("PRESENT", "HALF_DAY")))
    if allowed is not None:
        gangs = gangs.filter(LabourGang.assigned_depot_id.in_(allowed) | LabourGang.assigned_depot_id.is_(None))
    if f.contractor_id:
        trucks = trucks.filter(Truck.contractor_id == f.contractor_id)
        gangs = gangs.filter(LabourGang.contractor_id == f.contractor_id)
    if f.depot_id:
        gangs = gangs.filter(LabourGang.assigned_depot_id == f.depot_id)
    if f.railway_siding_id:
        gangs = gangs.filter(LabourGang.assigned_siding_id == f.railway_siding_id)
    if allowed is not None or f.depot_id or f.railway_siding_id or f.contractor_id:
        attendance = attendance.filter(LabourAttendance.gang_id.in_(gangs.with_entities(LabourGang.id).statement))
        if allowed is not None:
            attendance = attendance.filter(LabourAttendance.gang_id.in_(
                select(LabourGang.id).where(LabourGang.assigned_depot_id.in_(allowed))))
    if allowed == [] or (f.depot_id and allowed is not None and f.depot_id not in allowed):
        trucks = trucks.filter(Truck.id == -1)
        gangs = gangs.filter(LabourGang.id == -1)

    queries = {
        "today_receipt_bags": (PhysicalMovement, movement.filter(PhysicalMovement.movement_kind == "RECEIPT")),
        "today_issue_bags": (PhysicalMovement, movement.filter(PhysicalMovement.movement_kind == "ISSUE")),
        "total_quantity_handled_mt": (PhysicalMovement, movement),
        "active_railway_rakes": (RailwayRake, active_rakes),
        "total_wagons": (RailwayWagon, wagons),
        "completed_wagons": (RailwayWagon, wagons.filter(RailwayWagon.status.in_(COMPLETED_WAGON))),
        "pending_wagons": (RailwayWagon, wagons.filter(RailwayWagon.status.notin_(COMPLETED_WAGON))),
        "trucks_available": (Truck, trucks.filter(Truck.status == "AVAILABLE")),
        "trucks_under_loading": (Truck, trucks.filter(Truck.status.in_(("LOADING_IN_PROGRESS", "WAITING_FOR_LOADING")))),
        "trucks_under_unloading": (Truck, trucks.filter(Truck.status.in_(("UNLOADING_IN_PROGRESS", "WAITING_FOR_UNLOADING")))),
        "completed_truck_trips": (TruckTrip, trips),
        "available_labour_gangs": (LabourGang, gangs.filter(LabourGang.availability_status == "AVAILABLE")),
        "engaged_labour_gangs": (LabourGang, gangs.filter(LabourGang.availability_status.in_(("ENGAGED", "SPLIT")))),
        "total_labour_attendance": (LabourAttendance, attendance),
        "pending_operational_approvals": (HandlingTransaction, approvals),
    }
    if allowed is None:
        ws = db.query(Workslip)
        bills = db.query(Bill)
        queries.update({
            "pending_workslips": (Workslip, ws.filter(Workslip.status.in_(PENDING_WORKSLIP))),
            "generated_workslips": (Workslip, ws.filter(Workslip.status != "CANCELLED")),
            "pending_contractor_bills": (Bill, bills.filter(Bill.status.in_(PENDING_BILL))),
            "approved_contractor_bills": (Bill, bills.filter(Bill.status.in_(APPROVED_BILL))),
            "total_bill_amount": (Bill, bills.filter(Bill.status != "CANCELLED")),
        })
    return day, allowed is None, queries


_AMOUNT_FIELDS = {
    "today_receipt_bags": PhysicalMovement.physical_bags,
    "today_issue_bags": PhysicalMovement.physical_bags,
    "total_quantity_handled_mt": PhysicalMovement.physical_weight_mt,
    "total_bill_amount": Bill.net_payable_amount,
}
_FINANCE_METRICS = {
    "pending_workslips", "generated_workslips", "pending_contractor_bills", "approved_contractor_bills", "total_bill_amount",
}


@router.get("/summary")
def dashboard_summary(filters: Annotated[DashboardFilters, Query()], current_user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    day, is_admin, queries = _scope(db, current_user, filters)
    kpis = {key: 0 for key in _FINANCE_METRICS}
    kpis["total_bill_amount"] = "0.00"
    for key, (_, q) in queries.items():
        column = _AMOUNT_FIELDS.get(key)
        if column is None:
            kpis[key] = q.count()
        else:
            total = q.with_entities(func.sum(column)).scalar()
            if key in ("total_quantity_handled_mt", "total_bill_amount"):
                kpis[key] = str(total if total is not None else Decimal("0.00" if key == "total_bill_amount" else "0.0000"))
            else:
                kpis[key] = total or 0
    expenditure = {}
    if is_admin:
        expenditure = {
            kind: str(amount) for kind, amount in db.query(Workslip.operation_kind, func.sum(Workslip.total_amount))
            .filter(Workslip.status != "CANCELLED").group_by(Workslip.operation_kind).all()
        }
    return {"date": day.isoformat(), "kpis": kpis, "operation_wise_expenditure": expenditure}


def _detail(row, is_admin: bool):
    if isinstance(row, PhysicalMovement):
        return {"kind": row.movement_kind, "date": row.movement_date.isoformat(), "operation_id": row.operation_id,
                "physical_bags": row.physical_bags, "physical_weight_mt": str(row.physical_weight_mt)}
    if isinstance(row, RailwayRake):
        return {"rake_number": row.rake_number, "operation_number": row.operation.operation_number,
                "total_wagons": row.total_wagons, "status": row.status}
    if isinstance(row, RailwayWagon):
        return {"wagon_number": row.wagon_number, "operation_number": row.operation.operation_number,
                "expected_bags": row.expected_bags, "actual_bags": row.actual_bags,
                "balance_bags": row.balance_bags, "status": row.status}
    if isinstance(row, HandlingTransaction):
        return {"transaction_code": row.transaction_code, "date": row.transaction_date.isoformat(),
                "actual_bags": row.actual_bags, "status": row.approval_status}
    if isinstance(row, LabourGang):
        return {"gang_code": row.gang_code, "gang_name": row.gang_name,
                "labour_count": row.total_labour_count, "status": row.availability_status}
    if isinstance(row, LabourAttendance):
        return {"date": row.attendance_date.isoformat(), "shift": row.shift, "labour_id": row.labourer_id,
                "gang_id": row.gang_id, "status": row.status}
    if isinstance(row, Workslip):
        return {"workslip_number": row.workslip_number, "date": row.workslip_date.isoformat(),
                "total_amount": str(row.total_amount), "status": row.status}
    if isinstance(row, Bill):
        return {"bill_number": row.bill_number, "date": row.bill_date.isoformat(),
                "net_payable": str(row.net_payable_amount), "status": row.status}
    if isinstance(row, TruckTrip):
        return {"trip_number": row.trip_number, "date": row.trip_date.isoformat(),
                "truck_number": row.truck.registration_number if row.truck else None,
                "bags_loaded": row.bags_loaded, "bags_unloaded": row.bags_unloaded, "status": row.status}
    return {"registration_number": row.registration_number,
            **({"driver_name": row.driver_name} if is_admin else {}), "status": row.status}


@router.get("/drilldown/{metric}")
def dashboard_drilldown(metric: str, filters: Annotated[DrilldownFilters, Query()],
                        current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _, is_admin, queries = _scope(db, current_user, filters)
    if metric in _FINANCE_METRICS and not is_admin:
        raise HTTPException(403, "Administrator authorization required.")
    if metric not in queries:
        raise HTTPException(404, "Unknown dashboard metric.")
    model, q = queries[metric]
    # Preserve the array response for existing callers; page the rows in stable order.
    return [{"id": row.id, **_detail(row, is_admin)}
            for row in q.order_by(model.id.desc()).offset(filters.offset).limit(filters.limit).all()]
