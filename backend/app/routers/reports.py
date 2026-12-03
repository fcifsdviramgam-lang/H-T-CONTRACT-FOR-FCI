from datetime import date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload
from app.database import get_db
from app.models import (
    Operation,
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


def _build_report_data(db: Session, report_type: str, date_from: date | None, date_to: date | None, search: str | None):
    if report_type in ("daily_receipt", "daily_issue"):
        kind = "RECEIPT" if report_type == "daily_receipt" else "ISSUE"
        q = db.query(Operation).options(joinedload(Operation.depot), joinedload(Operation.contractor), joinedload(Operation.commodity)).filter(Operation.operation_kind == kind, Operation.status != "CANCELLED")
        if date_from:
            q = q.filter(Operation.operation_date >= date_from)
        if date_to:
            q = q.filter(Operation.operation_date <= date_to)
        ops = q.order_by(Operation.operation_date.desc()).all()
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
        q = db.query(RailwayWagon).join(Operation, Operation.id == RailwayWagon.operation_id).filter(Operation.status != "CANCELLED", RailwayWagon.status != "CANCELLED")
        if date_from:
            q = q.filter(Operation.operation_date >= date_from)
        if date_to:
            q = q.filter(Operation.operation_date <= date_to)
        if report_type == "pending_wagons":
            q = q.filter(RailwayWagon.status.notin_(["UNLOADING_COMPLETED", "LOADING_COMPLETED", "VERIFIED"]))
        elif report_type == "quantity_discrepancy":
            q = q.filter((RailwayWagon.shortage_bags > 0) | (RailwayWagon.excess_bags > 0))
        wagons = q.all()
        headers = ["Wagon No", "Type", "Expected Bags", "Actual Bags", "Balance", "Shortage", "Excess", "Damaged", "Status"]
        rows = [[w.wagon_number, w.wagon_type or "-", w.expected_bags, w.actual_bags, w.balance_bags, w.shortage_bags, w.excess_bags, w.damaged_bags, w.status] for w in wagons]
        totals = ["TOTAL", "", str(sum(w.expected_bags for w in wagons)), str(sum(w.actual_bags for w in wagons)), str(sum(w.balance_bags for w in wagons)), str(sum(w.shortage_bags for w in wagons)), str(sum(w.excess_bags for w in wagons)), str(sum(w.damaged_bags for w in wagons)), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type in ("truck_movement", "pending_truck_trips"):
        q = db.query(TruckTrip).options(joinedload(TruckTrip.truck)).join(Operation, Operation.id == TruckTrip.operation_id).filter(TruckTrip.status != "CANCELLED", Operation.status != "CANCELLED")
        if report_type == "pending_truck_trips":
            q = q.filter(TruckTrip.status != "TRIP_COMPLETED")
        if date_from:
            q = q.filter(TruckTrip.trip_date >= date_from)
        if date_to:
            q = q.filter(TruckTrip.trip_date <= date_to)
        trips = q.order_by(TruckTrip.trip_date.desc()).all()
        headers = ["Trip No", "Date", "Truck", "Source", "Destination", "Loaded Bags", "Unloaded Bags", "Balance", "Status"]
        rows = [[t.trip_number, t.trip_date.isoformat(), t.truck.registration_number if t.truck else "-", t.source_location, t.destination_location, t.bags_loaded, t.bags_unloaded, t.balance_bags, t.status] for t in trips]
        totals = ["TOTAL", "", "", "", "", str(sum(t.bags_loaded for t in trips)), str(sum(t.bags_unloaded for t in trips)), str(sum(t.balance_bags for t in trips)), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type == "activity_handling":
        q = db.query(HandlingTransaction).options(joinedload(HandlingTransaction.activity_type), joinedload(HandlingTransaction.wagon), joinedload(HandlingTransaction.truck), joinedload(HandlingTransaction.gang)).join(Operation, Operation.id == HandlingTransaction.operation_id).filter(HandlingTransaction.approval_status != "CANCELLED", Operation.status != "CANCELLED")
        if date_from:
            q = q.filter(HandlingTransaction.transaction_date >= date_from)
        if date_to:
            q = q.filter(HandlingTransaction.transaction_date <= date_to)
        txns = q.order_by(HandlingTransaction.transaction_date.desc()).all()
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
        atts = q.order_by(LabourAttendance.attendance_date.desc()).all()
        headers = ["Date", "Shift", "Labour ID", "Gang ID", "Status", "OT Hours", "Remarks"]
        rows = [[a.attendance_date.isoformat(), a.shift, a.labourer_id, a.gang_id or "-", a.status, str(a.overtime_hours), a.remarks or ""] for a in atts]
        return "Daily Labour Attendance Report", headers, rows, None

    if report_type in ("workslip_register", "unbilled_workslips", "approved_workslips"):
        q = db.query(Workslip).options(joinedload(Workslip.contract), joinedload(Workslip.contractor)).filter(Workslip.status != "CANCELLED")
        if date_from:
            q = q.filter(Workslip.workslip_date >= date_from)
        if date_to:
            q = q.filter(Workslip.workslip_date <= date_to)
        if report_type == "unbilled_workslips":
            q = q.filter(Workslip.status == "APPROVED")
        elif report_type == "approved_workslips":
            q = q.filter(Workslip.status.in_(["APPROVED", "INCLUDED_IN_BILL"]))
        ws_list = q.order_by(Workslip.workslip_date.desc()).all()
        headers = ["Workslip No", "Date", "Contractor", "Contract", "Kind", "Bags", "Weight (MT)", "Amount (INR)", "Status"]
        rows = [[w.workslip_number, w.workslip_date.isoformat(), w.contractor.name if w.contractor else "-", w.contract.contract_number if w.contract else "-", w.operation_kind, w.total_bags, str(w.total_weight_mt), str(w.total_amount), w.status] for w in ws_list]
        totals = ["TOTAL", "", "", "", "", str(sum(w.total_bags for w in ws_list)), str(sum((Decimal(str(w.total_weight_mt)) for w in ws_list), Decimal("0"))), str(sum((Decimal(str(w.total_amount)) for w in ws_list), Decimal("0"))), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    if report_type in ("bill_register", "payment_status"):
        q = db.query(Bill).options(joinedload(Bill.contract), joinedload(Bill.contractor)).filter(Bill.status != "CANCELLED")
        if date_from:
            q = q.filter(Bill.bill_date >= date_from)
        if date_to:
            q = q.filter(Bill.bill_date <= date_to)
        bills = q.order_by(Bill.bill_date.desc()).all()
        headers = ["Bill No", "Date", "Contractor", "Contract", "Gross (INR)", "GST", "TDS", "Net Payable", "Paid", "Status"]
        rows = [[b.bill_number, b.bill_date.isoformat(), b.contractor.name if b.contractor else "-", b.contract.contract_number if b.contract else "-", str(b.gross_amount), str(b.gst_amount), str(b.tds_amount), str(b.net_payable_amount), str(b.paid_amount), b.status] for b in bills]
        totals = ["TOTAL", "", "", "", str(sum((Decimal(str(b.gross_amount)) for b in bills), Decimal("0"))), "", "", str(sum((Decimal(str(b.net_payable_amount)) for b in bills), Decimal("0"))), str(sum((Decimal(str(b.paid_amount)) for b in bills), Decimal("0"))), ""]
        return report_type.replace("_", " ").title(), headers, rows, totals

    raise HTTPException(status_code=404, detail=f"Unknown report type '{report_type}'.")


def _filtered_report_data(db, report_type, date_from, date_to, search):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="Report start date must not be after end date.")
    title, headers, rows, totals = _build_report_data(db, report_type, date_from, date_to, None)
    if search:
        needle = search.casefold().strip()
        rows = [row for row in rows if any(needle in str(cell).casefold() for cell in row)]
    numeric = {"daily_receipt": [5, 6, 7], "daily_issue": [5, 6, 7], "wagon_handling": [2, 3, 4, 5, 6, 7],
        "pending_wagons": [2, 3, 4, 5, 6, 7], "quantity_discrepancy": [2, 3, 4, 5, 6, 7],
        "truck_movement": [5, 6, 7], "pending_truck_trips": [5, 6, 7], "activity_handling": [7, 8],
        "workslip_register": [5, 6, 7], "unbilled_workslips": [5, 6, 7], "approved_workslips": [5, 6, 7],
        "bill_register": [4, 5, 6, 7, 8], "payment_status": [4, 5, 6, 7, 8]}.get(report_type, [])
    if totals is not None:
        totals = ["TOTAL"] + [""] * (len(headers) - 1)
        for column in numeric:
            totals[column] = str(sum((Decimal(str(row[column])) for row in rows), Decimal("0")))
    return title, headers, rows, totals


@router.get("/{report_type}")
def get_report(
    report_type: str,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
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
    search: str | None = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    title, headers, rows, totals = _filtered_report_data(db, report_type, date_from, date_to, search)
    if len(rows) > 10000:
        raise HTTPException(status_code=413, detail="Narrow the report date range or search to export at most 10,000 rows per file.")
    meta = [[f"Period: {date_from.isoformat() if date_from else 'All'} to {date_to.isoformat() if date_to else 'All'}", f"Total Records: {len(rows)}"]]
    if fmt.lower() == "pdf":
        data = generate_table_pdf(title=f"H&T Contract of FCI — {title}", subtitle="Management Information System Report", metadata_rows=meta, headers=headers, rows=rows, totals_row=totals)
        return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{report_type}.pdf"'})
    if fmt.lower() == "excel":
        data = generate_table_excel(sheet_title=report_type[:30], title=f"H&T Contract of FCI - {title}", metadata_rows=meta, headers=headers, rows=rows, totals_row=totals)
        return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{report_type}.xlsx"'})
    raise HTTPException(status_code=400, detail="Format must be 'pdf' or 'excel'.")
