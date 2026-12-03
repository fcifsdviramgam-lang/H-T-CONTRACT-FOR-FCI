from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    Commodity,
    Depot,
    Godown,
    HandlingActivityType,
    Operation,
    RailwayRake,
    RailwayWagon,
    TruckTrip,
    HandlingTransaction,
    LabourAttendance,
    Workslip,
    Bill,
    User,
)
from app.security import require_admin
from app.services.exports import generate_table_pdf, generate_table_excel

router = APIRouter(prefix="/api/v1/reports", tags=["Reports & MIS"])


def _date_range(q, column, date_from, date_to):
    if date_from:
        q = q.filter(column >= date_from)
    if date_to:
        q = q.filter(column <= date_to)
    return q


_VERIFIED_VARIANTS = {
    "rake_handling": ("Rake-Wise Verified Handling", "Rake"),
    "commodity_handling": ("Commodity-Wise Verified Handling", "Commodity"),
    "godown_activity": ("Godown-Wise Verified Activity", "Godown"),
}


def _verified_handling_report(db, report_type, date_from, date_to):
    """Summarize verified/approved handling; never infer a physical stock movement."""
    t = HandlingTransaction
    rollup = db.query(t).join(Operation, Operation.id == t.operation_id).join(Depot, Depot.id == t.depot_id)
    rollup = _date_range(rollup.filter(t.approval_status.in_(("VERIFIED", "APPROVED"))),
                         t.transaction_date, date_from, date_to)
    extra_columns = ()
    extra_group = ()
    if report_type == "rake_handling":
        # A receipt may have several rakes. Only the wagon's recorded rake is attributable.
        rollup = (rollup.filter(select(RailwayRake.id).where(RailwayRake.operation_id == Operation.id).correlate(Operation).exists())
                  .outerjoin(RailwayWagon, (RailwayWagon.id == t.wagon_id) & (RailwayWagon.operation_id == t.operation_id))
                  .outerjoin(RailwayRake, (RailwayRake.id == RailwayWagon.rake_id) & (RailwayRake.operation_id == t.operation_id)))
        dimension = func.coalesce(RailwayRake.rake_number, "No linked rake")
        identity = RailwayRake.id
    elif report_type == "commodity_handling":
        rollup = rollup.join(Commodity, Commodity.id == t.commodity_id)
        dimension = Commodity.name
        identity = Commodity.id
    else:
        rollup = rollup.outerjoin(Godown, (Godown.id == t.godown_id) & (Godown.depot_id == t.depot_id))
        dimension = func.coalesce(Godown.godown_number, "No linked godown")
        identity = Godown.id
        rollup = rollup.join(HandlingActivityType, HandlingActivityType.id == t.activity_type_id)
        extra_columns = (HandlingActivityType.name,)
        extra_group = (HandlingActivityType.id, *extra_columns)

    grouped = (rollup.with_entities(t.transaction_date, Depot.name, t.operation_kind, dimension, *extra_columns,
                                   func.count(t.id), func.sum(t.actual_bags), func.sum(t.weight_mt))
               .group_by(t.transaction_date, Depot.id, Depot.name, t.operation_kind, dimension, identity, *extra_group)
               .order_by(t.transaction_date.desc(), Depot.name, Depot.id, t.operation_kind, dimension, *extra_columns,
                         func.min(t.id)).all())
    rows = [[d.isoformat(), depot, kind, label, *dimensions, count, bags, str(weight)]
            for d, depot, kind, label, *dimensions, count, bags, weight in grouped]
    title, dimension_label = _VERIFIED_VARIANTS[report_type]
    headers = ["Date", "Depot", "Operation", dimension_label, *(["Activity"] if extra_columns else []),
               "Transactions", "Bag-handlings", "Handling weight (MT)"]
    totals = ["TOTAL", "", "", "", *([""] if extra_columns else []),
              str(sum(row[-3] for row in rows)), str(sum(row[-2] for row in rows)),
              str(sum((Decimal(row[-1]) for row in rows), Decimal(0)))]
    return title, headers, rows, totals


def _build_report_data(db: Session, report_type: str, date_from: date | None, date_to: date | None):
    if report_type in _VERIFIED_VARIANTS:
        return _verified_handling_report(db, report_type, date_from, date_to)

    if report_type in ("daily_receipt", "daily_issue"):
        kind = "RECEIPT" if report_type == "daily_receipt" else "ISSUE"
        q = db.query(Operation).filter(Operation.operation_kind == kind)
        if date_from:
            q = q.filter(Operation.operation_date >= date_from)
        if date_to:
            q = q.filter(Operation.operation_date <= date_to)
        ops = q.order_by(Operation.operation_date.desc(), Operation.id.desc()).all()
        headers = ["Op No", "Date", "Depot", "Contractor", "Commodity", "Expected Bags", "Physical Bags", "Physical MT", "Status"]
        rows = [
            [
                o.operation_number,
                o.operation_date.isoformat(),
                o.depot.name if o.depot else "-",
                o.contractor.name if o.contractor else "-",
                o.commodity.name if o.commodity else "-",
                o.expected_bags,
                o.actual_physical_bags,
                str(o.actual_physical_weight_mt),
                o.status,
            ]
            for o in ops
        ]
        totals = ["TOTAL", "", "", "", "", str(sum(o.expected_bags for o in ops)), str(sum(o.actual_physical_bags for o in ops)), str(sum((Decimal(str(o.actual_physical_weight_mt)) for o in ops), Decimal("0"))), ""]
        return f"Daily {kind.title()} Report", headers, rows, totals

    if report_type in ("wagon_handling", "pending_wagons", "quantity_discrepancy"):
        q = db.query(RailwayWagon)
        if date_from or date_to:
            q = _date_range(q.join(Operation, RailwayWagon.operation_id == Operation.id),
                            Operation.operation_date, date_from, date_to)
        if report_type == "pending_wagons":
            q = q.filter(RailwayWagon.status.notin_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"]))
        elif report_type == "quantity_discrepancy":
            q = q.filter((RailwayWagon.shortage_bags > 0) | (RailwayWagon.excess_bags > 0))
        wagons = q.order_by(RailwayWagon.id.desc()).all()
        headers = ["Wagon No", "Type", "Expected Bags", "Actual Bags", "Balance", "Shortage", "Excess", "Damaged", "Status"]
        rows = [[w.wagon_number, w.wagon_type or "-", w.expected_bags, w.actual_bags, w.balance_bags, w.shortage_bags, w.excess_bags, w.damaged_bags, w.status] for w in wagons]
        totals = ["TOTAL", "", str(sum(w.expected_bags for w in wagons)), str(sum(w.actual_bags for w in wagons)), str(sum(w.balance_bags for w in wagons)), str(sum(w.shortage_bags for w in wagons)), str(sum(w.excess_bags for w in wagons)), str(sum(w.damaged_bags for w in wagons)), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type in ("truck_movement", "pending_truck_trips"):
        q = db.query(TruckTrip)
        if report_type == "pending_truck_trips":
            q = q.filter(TruckTrip.status != "TRIP_COMPLETED")
        if date_from:
            q = q.filter(TruckTrip.trip_date >= date_from)
        if date_to:
            q = q.filter(TruckTrip.trip_date <= date_to)
        trips = q.order_by(TruckTrip.trip_date.desc(), TruckTrip.id.desc()).all()
        headers = ["Trip No", "Date", "Truck", "Source", "Destination", "Loaded Bags", "Unloaded Bags", "Balance", "Status"]
        rows = [[t.trip_number, t.trip_date.isoformat(), t.truck.registration_number if t.truck else "-", t.source_location, t.destination_location, t.bags_loaded, t.bags_unloaded, t.balance_bags, t.status] for t in trips]
        totals = ["TOTAL", "", "", "", "", str(sum(t.bags_loaded for t in trips)), str(sum(t.bags_unloaded for t in trips)), str(sum(t.balance_bags for t in trips)), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type == "activity_handling":
        q = db.query(HandlingTransaction).filter(HandlingTransaction.approval_status != "CANCELLED")
        if date_from:
            q = q.filter(HandlingTransaction.transaction_date >= date_from)
        if date_to:
            q = q.filter(HandlingTransaction.transaction_date <= date_to)
        txns = q.order_by(HandlingTransaction.transaction_date.desc(), HandlingTransaction.id.desc()).all()
        headers = ["Txn Code", "Date", "Kind", "Activity", "Wagon", "Truck", "Gang", "Bags", "MT", "Status"]
        rows = [
            [
                t.transaction_code,
                t.transaction_date.isoformat(),
                t.operation_kind,
                t.activity_type.name if t.activity_type else "-",
                t.wagon.wagon_number if t.wagon else "-",
                t.truck.registration_number if t.truck else "-",
                t.gang.gang_code if t.gang else "-",
                t.actual_bags,
                str(t.weight_mt),
                t.approval_status,
            ]
            for t in txns
        ]
        totals = ["TOTAL", "", "", "", "", "", "", str(sum(t.actual_bags for t in txns)), str(sum((Decimal(str(t.weight_mt)) for t in txns), Decimal("0"))), ""]
        return "Activity-Wise Bag Handling Report", headers, rows, totals

    if report_type == "labour_attendance":
        q = db.query(LabourAttendance)
        if date_from:
            q = q.filter(LabourAttendance.attendance_date >= date_from)
        if date_to:
            q = q.filter(LabourAttendance.attendance_date <= date_to)
        atts = q.order_by(LabourAttendance.attendance_date.desc(), LabourAttendance.id.desc()).all()
        headers = ["Date", "Shift", "Labour ID", "Gang ID", "Status", "OT Hours", "Remarks"]
        rows = [[a.attendance_date.isoformat(), a.shift, a.labourer_id, a.gang_id or "-", a.status, str(a.overtime_hours), a.remarks or ""] for a in atts]
        return "Daily Labour Attendance Report", headers, rows, None

    if report_type in ("workslip_register", "unbilled_workslips", "approved_workslips"):
        q = _date_range(db.query(Workslip), Workslip.workslip_date, date_from, date_to)
        if report_type == "unbilled_workslips":
            q = q.filter(Workslip.status == "APPROVED")
        elif report_type == "approved_workslips":
            q = q.filter(Workslip.status.in_(["APPROVED", "INCLUDED_IN_BILL"]))
        ws_list = q.order_by(Workslip.workslip_date.desc(), Workslip.id.desc()).all()
        headers = ["Workslip No", "Date", "Contractor", "Contract", "Kind", "Bags", "Weight (MT)", "Amount (INR)", "Status"]
        rows = [[w.workslip_number, w.workslip_date.isoformat(), w.contractor.name if w.contractor else "-", w.contract.contract_number if w.contract else "-", w.operation_kind, w.total_bags, str(w.total_weight_mt), str(w.total_amount), w.status] for w in ws_list]
        totals = ["TOTAL", "", "", "", "", str(sum(w.total_bags for w in ws_list)), str(sum((Decimal(str(w.total_weight_mt)) for w in ws_list), Decimal("0"))), str(sum((Decimal(str(w.total_amount)) for w in ws_list), Decimal("0"))), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type in ("bill_register", "payment_status"):
        bills = _date_range(db.query(Bill), Bill.bill_date, date_from, date_to).order_by(Bill.bill_date.desc(), Bill.id.desc()).all()
        headers = ["Bill No", "Date", "Contractor", "Contract", "Gross (INR)", "GST", "TDS", "Net Payable", "Paid", "Status"]
        rows = [[b.bill_number, b.bill_date.isoformat(), b.contractor.name if b.contractor else "-", b.contract.contract_number if b.contract else "-", str(b.gross_amount), str(b.gst_amount), str(b.tds_amount), str(b.net_payable_amount), str(b.paid_amount), b.status] for b in bills]
        totals = ["TOTAL", "", "", "", str(sum((Decimal(str(b.gross_amount)) for b in bills), Decimal("0"))), "", "", str(sum((Decimal(str(b.net_payable_amount)) for b in bills), Decimal("0"))), str(sum((Decimal(str(b.paid_amount)) for b in bills), Decimal("0"))), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    raise HTTPException(status_code=404, detail=f"Unknown report type '{report_type}'.")


def _filtered_report_data(db, report_type, date_from, date_to, search):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(400, "Start date cannot be after end date.")
    title, headers, rows, totals = _build_report_data(db, report_type, date_from, date_to)
    term = (search or "").strip().casefold()
    if not term:
        return title, headers, rows, totals
    rows = [row for row in rows if any(term in str(cell).casefold() for cell in row)]
    if totals:
        totals = [str(sum((Decimal(str(row[i])) for row in rows), Decimal(0)))
                  if i > 0 and value not in (None, "") else value for i, value in enumerate(totals)]
    return title, headers, rows, totals


@router.get("/{report_type}")
def get_report(
    report_type: str,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(default=None, max_length=160),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    title, headers, rows, totals = _filtered_report_data(db, report_type, date_from, date_to, search)
    total_count = len(rows)
    start = max(0, (page - 1) * page_size)
    paged = rows[start : start + page_size]
    return {"title": title, "headers": headers, "rows": paged, "totals": totals, "total_count": total_count, "page": page, "page_size": page_size}


@router.get("/{report_type}/export/{fmt}")
def export_report(
    report_type: str,
    fmt: str,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = Query(default=None, max_length=160),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    title, headers, rows, totals = _filtered_report_data(db, report_type, date_from, date_to, search)
    meta = [[f"Period: {date_from.isoformat() if date_from else 'All'} to {date_to.isoformat() if date_to else 'All'}", f"Total Records: {len(rows)}"]]
    if report_type in _VERIFIED_VARIANTS:
        meta.append(["Verified/approved handling only", "Bag-handlings are not physical stock"])
    if fmt.lower() == "pdf":
        data = generate_table_pdf(title=f"H&T Contract of FCI — {title}", subtitle="Management Information System Report", metadata_rows=meta, headers=headers, rows=rows, totals_row=totals)
        return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{report_type}.pdf"'})
    if fmt.lower() == "excel":
        data = generate_table_excel(sheet_title=report_type[:30], title=f"H&T Contract of FCI - {title}", metadata_rows=meta, headers=headers, rows=rows, totals_row=totals)
        return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{report_type}.xlsx"'})
    raise HTTPException(status_code=400, detail="Format must be 'pdf' or 'excel'.")
