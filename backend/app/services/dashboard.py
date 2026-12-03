from datetime import date
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload
from app.models import Operation, RailwayRake, RailwayWagon, Truck, TruckTrip, LabourGang, LabourAttendance, PhysicalMovement, HandlingTransaction, Workslip, Bill, Labourer, WorkslipTransactionLink, BillWorkslipLink
from app.services.access import operation_scope, contractor_ids, gang_scope
from app.services.physical import active_physical_movements


def scoped_operations(db, user, **filters):
    query = operation_scope(db, user).filter(Operation.status != "CANCELLED")
    fields = {"depot_id": Operation.depot_id, "railway_siding_id": Operation.railway_siding_id, "contractor_id": Operation.contractor_id,
        "commodity_id": Operation.commodity_id, "user_id": Operation.created_by_id, "operation_kind": Operation.operation_kind}
    for key, column in fields.items():
        value = filters.get(key)
        if value is not None:
            query = query.filter(column == (value.upper() if key == "operation_kind" else value))
    if filters.get("rake_number"):
        query = query.filter(Operation.id.in_(db.query(RailwayRake.operation_id).filter(RailwayRake.rake_number.ilike(f"%{filters['rake_number']}%"))))
    return query


def scoped_resources(db, user, filters):
    allowed = contractor_ids(db, user)
    trucks = db.query(Truck).filter(Truck.is_active == True)
    gangs = gang_scope(db, user).filter(LabourGang.is_active == True)
    attendance = db.query(LabourAttendance).join(Labourer, Labourer.id == LabourAttendance.labourer_id)
    if allowed is not None:
        trucks = trucks.filter(Truck.contractor_id.in_(allowed))
        attendance = attendance.filter(Labourer.contractor_id.in_(allowed))
    if filters.get("contractor_id"):
        trucks = trucks.filter(Truck.contractor_id == filters["contractor_id"])
        gangs = gangs.filter(LabourGang.contractor_id == filters["contractor_id"])
        attendance = attendance.filter(Labourer.contractor_id == filters["contractor_id"])
    if filters.get("depot_id"):
        gangs = gangs.filter(or_(LabourGang.assigned_depot_id == filters["depot_id"], LabourGang.assigned_depot_id.is_(None)))
    attendance = attendance.filter(or_(LabourAttendance.gang_id.in_(gangs.with_entities(LabourGang.id)), LabourAttendance.gang_id.is_(None)))
    return trucks, gangs, attendance


def scoped_finance(db, model, filters):
    query = db.query(model)
    for key in ("depot_id", "contractor_id"):
        if filters.get(key) is not None:
            query = query.filter(getattr(model, key) == filters[key])
    if model is Workslip:
        if filters.get("commodity_id"):
            query = query.filter(Workslip.commodity_id == filters["commodity_id"])
        if filters.get("operation_kind"):
            query = query.filter(Workslip.operation_kind.in_([filters["operation_kind"].upper(), "COMBINED"]))
        operation_filters = {key: column for key,column in {
            'commodity_id':Operation.commodity_id, 'operation_kind':Operation.operation_kind,
            'railway_siding_id':Operation.railway_siding_id, 'user_id':Operation.created_by_id,
        }.items() if filters.get(key) is not None}
        if operation_filters or filters.get('rake_number'):
            source_operations = db.query(Operation.id).filter(Operation.status != 'CANCELLED')
            for key,column in operation_filters.items():
                value=filters[key].upper() if key=='operation_kind' else filters[key]
                source_operations=source_operations.filter(column==value)
            if filters.get('rake_number'):
                source_operations=source_operations.filter(Operation.id.in_(db.query(RailwayRake.operation_id).filter(RailwayRake.rake_number.ilike(f"%{filters['rake_number']}%"))))
            linked_slips=db.query(WorkslipTransactionLink.workslip_id).join(HandlingTransaction, HandlingTransaction.id==WorkslipTransactionLink.handling_transaction_id).filter(
                WorkslipTransactionLink.is_active==True, HandlingTransaction.operation_id.in_(source_operations))
            query=query.filter(or_(Workslip.operation_id.in_(source_operations),Workslip.id.in_(linked_slips)))
    elif model is Bill and any(filters.get(key) is not None for key in ('commodity_id','operation_kind','railway_siding_id','user_id','rake_number')):
        slips=scoped_finance(db,Workslip,filters).with_entities(Workslip.id)
        query=query.filter(Bill.id.in_(db.query(BillWorkslipLink.bill_id).filter(BillWorkslipLink.is_active==True,BillWorkslipLink.workslip_id.in_(slips))))
    return query


def dashboard_summary_data(db, user, target_date=None, **filters):
    day = target_date or date.today()
    op_ids = scoped_operations(db, user, **filters).with_entities(Operation.id)
    physical = active_physical_movements(db).filter(PhysicalMovement.operation_id.in_(op_ids), PhysicalMovement.movement_date == day)
    physical_rows = physical.with_entities(PhysicalMovement.movement_kind, func.sum(PhysicalMovement.physical_bags), func.sum(PhysicalMovement.physical_weight_mt)).group_by(PhysicalMovement.movement_kind).all()
    quantities = {kind: (int(bags or 0), Decimal(weight or 0)) for kind, bags, weight in physical_rows}
    wagons = db.query(RailwayWagon).filter(RailwayWagon.operation_id.in_(op_ids), RailwayWagon.status != 'CANCELLED')
    trucks, gangs, attendance = scoped_resources(db, user, filters)
    transactions = db.query(HandlingTransaction).filter(HandlingTransaction.operation_id.in_(op_ids), HandlingTransaction.approval_status != "CANCELLED")
    total_wagons = wagons.count()
    complete = wagons.filter(RailwayWagon.status.in_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"])).count()
    kpis = {
        "today_receipt_bags": quantities.get("RECEIPT", (0, 0))[0],
        "today_issue_bags": quantities.get("ISSUE", (0, 0))[0],
        "total_quantity_handled_mt": str(sum((value[1] for value in quantities.values()), Decimal("0.0000"))),
        "handling_activity_bags": int(transactions.filter(HandlingTransaction.transaction_date == day).with_entities(func.coalesce(func.sum(HandlingTransaction.actual_bags), 0)).scalar()),
        "active_railway_rakes": db.query(RailwayRake).filter(RailwayRake.operation_id.in_(op_ids), RailwayRake.status == "ACTIVE").count(),
        "total_wagons": total_wagons, "completed_wagons": complete, "pending_wagons": total_wagons - complete,
        "trucks_available": trucks.filter(Truck.status == "AVAILABLE").count(),
        "trucks_under_loading": trucks.filter(Truck.status.in_(["LOADING_IN_PROGRESS", "WAITING_FOR_LOADING"])).count(),
        "trucks_under_unloading": trucks.filter(Truck.status.in_(["UNLOADING_IN_PROGRESS", "WAITING_FOR_UNLOADING"])).count(),
        "completed_truck_trips": db.query(TruckTrip).filter(TruckTrip.operation_id.in_(op_ids), TruckTrip.status == "TRIP_COMPLETED").count(),
        "available_labour_gangs": gangs.filter(LabourGang.availability_status == "AVAILABLE").count(),
        "engaged_labour_gangs": gangs.filter(LabourGang.availability_status.in_(["ENGAGED", "SPLIT"])).count(),
        "total_labour_attendance": attendance.filter(LabourAttendance.attendance_date == day, LabourAttendance.status.in_(["PRESENT", "HALF_DAY"])).count(),
        "pending_operational_approvals": transactions.filter(HandlingTransaction.approval_status.in_(["PENDING", "SUBMITTED"])).count(),
        "pending_workslips": 0, "generated_workslips": 0, "pending_contractor_bills": 0, "approved_contractor_bills": 0, "total_bill_amount": "0.00",
    }
    expenditure = {}
    if user.role and user.role.code == "ADMIN":
        slips = scoped_finance(db, Workslip, filters).filter(Workslip.status != "CANCELLED")
        bills = scoped_finance(db, Bill, filters).filter(Bill.status != "CANCELLED")
        kpis.update({
            "pending_workslips": slips.filter(Workslip.status.in_(["DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED"])).count(),
            "generated_workslips": slips.count(),
            "pending_contractor_bills": bills.filter(Bill.status.in_(["DRAFT", "UNDER_VERIFICATION", "RETURNED"])).count(),
            "approved_contractor_bills": bills.filter(Bill.status.in_(["APPROVED", "SUBMITTED_FOR_PAYMENT", "PARTIALLY_PAID", "PAID"])).count(),
            "total_bill_amount": str(bills.with_entities(func.coalesce(func.sum(Bill.net_payable_amount), Decimal("0.00"))).scalar()),
        })
        expenditure = {kind: str(amount) for kind, amount in slips.with_entities(Workslip.operation_kind, func.sum(Workslip.total_amount)).group_by(Workslip.operation_kind)}
    return {"date": day.isoformat(), "kpis": kpis, "operation_wise_expenditure": expenditure}


def dashboard_drilldown_data(db, user, metric, **filters):
    if metric in ("pending_workslips", "pending_contractor_bills") and not (user.role and user.role.code == "ADMIN"):
        raise HTTPException(status_code=403, detail="Administrator authorization required.")
    op_ids = scoped_operations(db, user, **filters).with_entities(Operation.id)
    if metric in ("pending_wagons", "completed_wagons"):
        query = db.query(RailwayWagon).filter(RailwayWagon.operation_id.in_(op_ids), RailwayWagon.status != 'CANCELLED')
        completed = RailwayWagon.status.in_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"])
        rows = query.filter(completed if metric == "completed_wagons" else ~completed).limit(1000).all()
        return [{"id": w.id, "wagon_number": w.wagon_number, "expected_bags": w.expected_bags, "actual_bags": w.actual_bags, "balance_bags": w.balance_bags, "status": w.status} for w in rows]
    if metric == "pending_operational_approvals":
        rows = db.query(HandlingTransaction).filter(HandlingTransaction.operation_id.in_(op_ids), HandlingTransaction.approval_status.in_(["PENDING", "SUBMITTED"])).order_by(HandlingTransaction.id).limit(1000)
        return [{"id": t.id, "transaction_code": t.transaction_code, "date": t.transaction_date.isoformat(), "actual_bags": t.actual_bags, "status": t.approval_status} for t in rows]
    trucks, gangs, _ = scoped_resources(db, user, filters)
    if metric in ("available_labour_gangs", "engaged_labour_gangs"):
        states = ["AVAILABLE"] if metric == "available_labour_gangs" else ["ENGAGED", "SPLIT"]
        return [{"id": g.id, "gang_code": g.gang_code, "gang_name": g.gang_name, "labour_count": g.total_labour_count, "status": g.availability_status} for g in gangs.filter(LabourGang.availability_status.in_(states)).limit(1000)]
    if metric == "trucks_available":
        return [{"id": t.id, "registration_number": t.registration_number, "driver_name": t.driver_name, "status": t.status} for t in trucks.filter(Truck.status == "AVAILABLE").limit(1000)]
    if metric == "pending_workslips":
        return [{"id": w.id, "workslip_number": w.workslip_number, "date": w.workslip_date.isoformat(), "total_amount": str(w.total_amount), "status": w.status} for w in scoped_finance(db, Workslip, filters).filter(Workslip.status.in_(["DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED"])).limit(1000)]
    if metric == "pending_contractor_bills":
        return [{"id": b.id, "bill_number": b.bill_number, "date": b.bill_date.isoformat(), "net_payable": str(b.net_payable_amount), "status": b.status} for b in scoped_finance(db, Bill, filters).filter(Bill.status.in_(["DRAFT", "UNDER_VERIFICATION", "RETURNED"])).limit(1000)]
    raise HTTPException(status_code=404, detail="Unknown dashboard metric.")
