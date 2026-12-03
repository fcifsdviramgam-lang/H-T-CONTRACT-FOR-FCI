from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    Operation,
    RailwayRake,
    RailwayWagon,
    Truck,
    TruckTrip,
    LabourGang,
    LabourAttendance,
    PhysicalMovement,
    HandlingTransaction,
    Workslip,
    Bill,
    User,
)
from app.security import get_current_user, get_allowed_depot_ids

router = APIRouter(prefix="/api/v1/dashboard", tags=["Dashboard"])


@router.get("/summary")
def dashboard_summary(
    target_date: date | None = None,
    depot_id: int | None = None,
    railway_siding_id: int | None = None,
    contractor_id: int | None = None,
    commodity_id: int | None = None,
    rake_number: str | None = None,
    user_id: int | None = None,
    operation_kind: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    day = target_date or date.today()
    allowed_depots = get_allowed_depot_ids(current_user)
    is_admin = bool(current_user.role and current_user.role.code == "ADMIN")

    has_op_filter = any([
        allowed_depots is not None,
        depot_id is not None,
        railway_siding_id is not None,
        contractor_id is not None,
        commodity_id is not None,
        user_id is not None,
        operation_kind is not None,
        rake_number is not None,
    ])

    op_q = db.query(Operation)
    if allowed_depots is not None:
        op_q = op_q.filter(Operation.depot_id.in_(allowed_depots))
    if depot_id:
        op_q = op_q.filter(Operation.depot_id == depot_id)
    if railway_siding_id:
        op_q = op_q.filter(Operation.railway_siding_id == railway_siding_id)
    if contractor_id:
        op_q = op_q.filter(Operation.contractor_id == contractor_id)
    if commodity_id:
        op_q = op_q.filter(Operation.commodity_id == commodity_id)
    if user_id:
        op_q = op_q.filter(Operation.created_by_id == user_id)
    if operation_kind:
        op_q = op_q.filter(Operation.operation_kind == operation_kind.upper())
    if rake_number:
        op_q = op_q.join(RailwayRake, RailwayRake.operation_id == Operation.id).filter(
            RailwayRake.rake_number.ilike(f"%{rake_number}%")
        )

    op_ids = [o.id for o in op_q.all()]

    pm_q = db.query(PhysicalMovement).filter(PhysicalMovement.movement_date == day)
    if has_op_filter:
        pm_q = pm_q.filter(PhysicalMovement.operation_id.in_(op_ids)) if op_ids else pm_q.filter(PhysicalMovement.id == -1)

    pm_rows = pm_q.all()
    today_receipt_bags = sum(p.physical_bags for p in pm_rows if p.movement_kind == "RECEIPT")
    today_issue_bags = sum(p.physical_bags for p in pm_rows if p.movement_kind == "ISSUE")
    total_mt = sum((Decimal(str(p.physical_weight_mt)) for p in pm_rows), Decimal("0.0000"))

    rake_q = db.query(RailwayRake).filter(RailwayRake.status == "ACTIVE")
    if has_op_filter:
        rake_q = rake_q.filter(RailwayRake.operation_id.in_(op_ids)) if op_ids else rake_q.filter(RailwayRake.id == -1)
    active_rakes = rake_q.count()

    wagon_q = db.query(RailwayWagon)
    if has_op_filter:
        wagon_q = wagon_q.filter(RailwayWagon.operation_id.in_(op_ids)) if op_ids else wagon_q.filter(RailwayWagon.id == -1)
    total_wagons = wagon_q.count()
    completed_wagons = wagon_q.filter(RailwayWagon.status.in_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"])).count()
    pending_wagons = max(0, total_wagons - completed_wagons)

    trucks_available = db.query(Truck).filter(Truck.is_active == True, Truck.status == "AVAILABLE").count()
    trucks_loading = db.query(Truck).filter(Truck.status.in_(["LOADING_IN_PROGRESS", "WAITING_FOR_LOADING"])).count()
    trucks_unloading = db.query(Truck).filter(Truck.status.in_(["UNLOADING_IN_PROGRESS", "WAITING_FOR_UNLOADING"])).count()
    trip_q = db.query(TruckTrip).filter(TruckTrip.status == "TRIP_COMPLETED")
    if has_op_filter:
        trip_q = trip_q.filter(TruckTrip.operation_id.in_(op_ids)) if op_ids else trip_q.filter(TruckTrip.id == -1)
    completed_trips = trip_q.count()

    gangs = db.query(LabourGang).filter(LabourGang.is_active.is_(True))
    attendance = db.query(LabourAttendance).filter(LabourAttendance.attendance_date == day,
                                                   LabourAttendance.status.in_(["PRESENT", "HALF_DAY"]))
    if allowed_depots is not None:
        gangs = gangs.filter(LabourGang.assigned_depot_id.in_(allowed_depots) | LabourGang.assigned_depot_id.is_(None))
        attendance = attendance.join(LabourGang, LabourAttendance.gang_id == LabourGang.id).filter(
            LabourGang.assigned_depot_id.in_(allowed_depots))
    if depot_id:
        gangs = gangs.filter(LabourGang.assigned_depot_id == depot_id)
        attendance = (attendance.join(LabourGang, LabourAttendance.gang_id == LabourGang.id)
                      if allowed_depots is None else attendance).filter(LabourGang.assigned_depot_id == depot_id)
    available_gangs = gangs.filter(LabourGang.availability_status == "AVAILABLE").count()
    engaged_gangs = gangs.filter(LabourGang.availability_status.in_(["ENGAGED", "SPLIT"])).count()
    today_attendance = attendance.count()
    if allowed_depots == []:
        trucks_available = trucks_loading = trucks_unloading = available_gangs = engaged_gangs = 0

    ht_q = db.query(HandlingTransaction).filter(HandlingTransaction.approval_status.in_(["PENDING", "SUBMITTED"]))
    if has_op_filter:
        ht_q = ht_q.filter(HandlingTransaction.operation_id.in_(op_ids)) if op_ids else ht_q.filter(HandlingTransaction.id == -1)
    pending_approvals = ht_q.count()

    if is_admin:
        pending_workslips = db.query(Workslip).filter(Workslip.status.in_(["DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED"])).count()
        generated_workslips = db.query(Workslip).filter(Workslip.status != "CANCELLED").count()
        pending_bills = db.query(Bill).filter(Bill.status.in_(["DRAFT", "UNDER_VERIFICATION", "RETURNED"])).count()
        approved_bills = db.query(Bill).filter(Bill.status.in_(["APPROVED", "SUBMITTED_FOR_PAYMENT", "PARTIALLY_PAID", "PAID"])).count()
        total_bill_amt = (
            db.query(func.coalesce(func.sum(Bill.net_payable_amount), Decimal("0.00")))
            .filter(Bill.status != "CANCELLED")
            .scalar()
        ) or Decimal("0.00")
        op_exp_rows = (
            db.query(Workslip.operation_kind, func.coalesce(func.sum(Workslip.total_amount), Decimal("0.00")))
            .filter(Workslip.status != "CANCELLED")
            .group_by(Workslip.operation_kind)
            .all()
        )
        operation_expenditure = {row[0]: str(row[1]) for row in op_exp_rows}
    else:
        pending_workslips = 0
        generated_workslips = 0
        pending_bills = 0
        approved_bills = 0
        total_bill_amt = Decimal("0.00")
        operation_expenditure = {}

    return {
        "date": day.isoformat(),
        "kpis": {
            "today_receipt_bags": today_receipt_bags,
            "today_issue_bags": today_issue_bags,
            "total_quantity_handled_mt": str(total_mt),
            "active_railway_rakes": active_rakes,
            "total_wagons": total_wagons,
            "completed_wagons": completed_wagons,
            "pending_wagons": pending_wagons,
            "trucks_available": trucks_available,
            "trucks_under_loading": trucks_loading,
            "trucks_under_unloading": trucks_unloading,
            "completed_truck_trips": completed_trips,
            "available_labour_gangs": available_gangs,
            "engaged_labour_gangs": engaged_gangs,
            "total_labour_attendance": today_attendance,
            "pending_operational_approvals": pending_approvals,
            "pending_workslips": pending_workslips,
            "generated_workslips": generated_workslips,
            "pending_contractor_bills": pending_bills,
            "approved_contractor_bills": approved_bills,
            "total_bill_amount": str(total_bill_amt),
        },
        "operation_wise_expenditure": operation_expenditure,
    }


@router.get("/drilldown/{metric}")
def dashboard_drilldown(metric: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    is_admin = bool(current_user.role and current_user.role.code == "ADMIN")
    if metric in ("pending_workslips", "pending_contractor_bills") and not is_admin:
        raise HTTPException(status_code=403, detail="Administrator authorization required.")

    allowed = get_allowed_depot_ids(current_user)
    if allowed == []:
        return []
    wagons = db.query(RailwayWagon)
    approvals = db.query(HandlingTransaction)
    gangs = db.query(LabourGang).filter(LabourGang.is_active.is_(True))
    if allowed is not None:
        wagons = wagons.join(Operation, RailwayWagon.operation_id == Operation.id).filter(Operation.depot_id.in_(allowed))
        approvals = approvals.filter(HandlingTransaction.depot_id.in_(allowed))
        gangs = gangs.filter(LabourGang.assigned_depot_id.in_(allowed) | LabourGang.assigned_depot_id.is_(None))

    if metric == "pending_wagons":
        rows = wagons.filter(RailwayWagon.status.notin_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"])).all()
        return [{"id": w.id, "wagon_number": w.wagon_number, "expected_bags": w.expected_bags, "actual_bags": w.actual_bags, "balance_bags": w.balance_bags, "status": w.status} for w in rows]
    if metric == "completed_wagons":
        rows = wagons.filter(RailwayWagon.status.in_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"])).all()
        return [{"id": w.id, "wagon_number": w.wagon_number, "expected_bags": w.expected_bags, "actual_bags": w.actual_bags, "status": w.status} for w in rows]
    if metric == "pending_operational_approvals":
        rows = approvals.filter(HandlingTransaction.approval_status.in_(["PENDING", "SUBMITTED"])).all()
        return [{"id": t.id, "transaction_code": t.transaction_code, "date": t.transaction_date.isoformat(), "actual_bags": t.actual_bags, "status": t.approval_status} for t in rows]
    if metric == "available_labour_gangs":
        rows = gangs.filter(LabourGang.availability_status == "AVAILABLE").all()
        return [{"id": g.id, "gang_code": g.gang_code, "gang_name": g.gang_name, "labour_count": g.total_labour_count} for g in rows]
    if metric == "engaged_labour_gangs":
        rows = gangs.filter(LabourGang.availability_status.in_(["ENGAGED", "SPLIT"])).all()
        return [{"id": g.id, "gang_code": g.gang_code, "gang_name": g.gang_name, "status": g.availability_status} for g in rows]
    if metric == "pending_workslips":
        rows = db.query(Workslip).filter(Workslip.status.in_(["DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED"])).all()
        return [{"id": w.id, "workslip_number": w.workslip_number, "date": w.workslip_date.isoformat(), "total_amount": str(w.total_amount), "status": w.status} for w in rows]
    if metric == "pending_contractor_bills":
        rows = db.query(Bill).filter(Bill.status.in_(["DRAFT", "UNDER_VERIFICATION", "RETURNED"])).all()
        return [{"id": b.id, "bill_number": b.bill_number, "date": b.bill_date.isoformat(), "net_payable": str(b.net_payable_amount), "status": b.status} for b in rows]
    if metric == "trucks_available":
        rows = db.query(Truck).filter(Truck.is_active == True, Truck.status == "AVAILABLE").all()
        return [{"id": t.id, "registration_number": t.registration_number, "driver_name": t.driver_name if is_admin else None, "status": t.status} for t in rows]
    raise HTTPException(status_code=404, detail=f"Unknown drilldown metric '{metric}'.")
