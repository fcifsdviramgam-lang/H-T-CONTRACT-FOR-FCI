from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload, joinedload
from app.database import get_db, protect_writes
from app.models import Bill, BillItem, BillWorkslipLink, Workslip, Contract, Payment, User, WorkslipTransactionLink, HandlingTransaction
from app.schemas import BillGenerateRequest, BillStatusAction, PaymentRecordRequest
from app.security import require_admin, get_client_ip
from app.services.billing import calculate_bill_totals
from app.services.exports import generate_table_pdf, generate_table_excel
from app.services.audit import write_audit_log
from app.services.idempotency import validate_replay

router = APIRouter(dependencies=[Depends(protect_writes)], prefix="/api/v1/bills", tags=["Contractor Bill Management"])


def _serialize_bill(b: Bill) -> dict:
    return {
        "id": b.id,
        "bill_number": b.bill_number,
        "bill_date": b.bill_date.isoformat(),
        "bill_type": b.bill_type,
        "contractor_id": b.contractor_id,
        "contractor_name": b.contractor.name if b.contractor else None,
        "contract_id": b.contract_id,
        "contract_number": b.contract.contract_number if b.contract else None,
        "depot_id": b.depot_id,
        "depot_name": b.depot.name if b.depot else None,
        "billing_period_from": b.billing_period_from.isoformat(),
        "billing_period_to": b.billing_period_to.isoformat(),
        "gross_amount": str(b.gross_amount),
        "gst_percent": str(b.gst_percent),
        "gst_amount": str(b.gst_amount),
        "tds_percent": str(b.tds_percent),
        "tds_amount": str(b.tds_amount),
        "other_statutory_deductions": str(b.other_statutory_deductions),
        "authorized_recoveries": str(b.authorized_recoveries),
        "penalties": str(b.penalties),
        "previous_adjustments": str(b.previous_adjustments),
        "net_payable_amount": str(b.net_payable_amount),
        "paid_amount": str(b.paid_amount),
        "status": b.status,
        "remarks": b.remarks,
        "workslip_numbers": [lnk.workslip.workslip_number for lnk in (b.workslip_links or []) if lnk.is_active and lnk.workslip],
        "items": [
            {
                "id": it.id,
                "schedule_item_number": it.schedule_item_number,
                "activity_description": it.activity_description,
                "unit_of_measurement": it.unit_of_measurement,
                "quantity": str(it.quantity),
                "rate": str(it.rate),
                "amount": str(it.amount),
            }
            for it in (b.items or [])
        ],
        "payments": [
            {
                "id": p.id,
                "payment_date": p.payment_date.isoformat(),
                "amount": str(p.amount),
                "payment_reference": p.payment_reference,
                "payment_mode": p.payment_mode,
            }
            for p in (b.payments or [])
        ],
    }


@router.get("")
def list_bills(status: str | None = None, limit: int = Query(default=200, ge=1, le=1000), offset: int = Query(default=0, ge=0), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Bill).options(joinedload(Bill.contractor), joinedload(Bill.contract), joinedload(Bill.depot), selectinload(Bill.items), selectinload(Bill.payments), selectinload(Bill.workslip_links).joinedload(BillWorkslipLink.workslip))
    if status:
        q = q.filter(Bill.status == status.upper())
    return [_serialize_bill(b) for b in q.order_by(Bill.id.desc()).offset(offset).limit(limit).all()]


@router.post("/generate", status_code=201)
def generate_bill(
    payload: BillGenerateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.idempotency_key:
        existing = db.query(Bill).filter(Bill.idempotency_key == payload.idempotency_key).first()
        if existing:
            validate_replay(existing, admin.id, "prepared_by_id", {"contract_id": payload.contract_id, "contractor_id": payload.contractor_id, "depot_id": payload.depot_id, "bill_date": payload.bill_date, "billing_period_from": payload.billing_period_from, "billing_period_to": payload.billing_period_to})
            return _serialize_bill(existing)

    contract = db.query(Contract).filter(Contract.id == payload.contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")
    if not contract.is_active or contract.contractor_id != payload.contractor_id or contract.depot_id not in (None, payload.depot_id):
        raise HTTPException(status_code=400, detail="Bill contractor/depot does not match the active contract.")

    workslips = db.query(Workslip).filter(Workslip.id.in_(payload.workslip_ids)).all()
    if len(workslips) != len(set(payload.workslip_ids)):
        raise HTTPException(status_code=404, detail="One or more selected workslips were not found.")

    for ws in workslips:
        if ws.depot_id != payload.depot_id:
            raise HTTPException(status_code=400, detail="Workslip belongs to a different depot.")
        if ws.contractor_id != payload.contractor_id or ws.contract_id != payload.contract_id:
            raise HTTPException(status_code=400, detail=f"Workslip {ws.workslip_number} does not belong to the selected contractor/contract.")
        if ws.status != "APPROVED":
            raise HTTPException(
                status_code=400,
                detail=f"Workslip {ws.workslip_number} has status '{ws.status}'. Only APPROVED unbilled workslips can be billed.",
            )
        already_billed = (
            db.query(BillWorkslipLink)
            .filter(BillWorkslipLink.workslip_id == ws.id, BillWorkslipLink.is_active == True)
            .first()
        )
        if already_billed:
            raise HTTPException(
                status_code=409,
                detail=f"Duplicate billing prevented: workslip {ws.workslip_number} is already included in an active bill.",
            )
    source_dates = db.query(func.min(HandlingTransaction.transaction_date), func.max(HandlingTransaction.transaction_date)).join(WorkslipTransactionLink, WorkslipTransactionLink.handling_transaction_id == HandlingTransaction.id).filter(WorkslipTransactionLink.workslip_id.in_(payload.workslip_ids), WorkslipTransactionLink.is_active == True).one()
    if source_dates[0] is not None and (source_dates[0] < payload.billing_period_from or source_dates[1] > payload.billing_period_to):
        raise HTTPException(status_code=400, detail="Source work dates are outside the selected billing period.")

    count = db.query(func.count(Bill.id)).scalar() or 0
    bill_no = f"BILL-{payload.bill_date.strftime('%Y%m%d')}-{count + 1:04d}"

    # Aggregate items by (schedule_item_number, activity_description, unit, rate)
    agg: dict[tuple, dict] = {}
    gross = Decimal("0.00")
    for ws in workslips:
        for it in ws.items:
            key = (it.schedule_item_number or "", it.description, it.unit_of_measurement, str(it.applicable_rate))
            if key not in agg:
                agg[key] = {
                    "schedule_item_number": it.schedule_item_number,
                    "activity_description": it.description,
                    "unit_of_measurement": it.unit_of_measurement,
                    "quantity": Decimal("0.0000"),
                    "rate": it.applicable_rate,
                    "amount": Decimal("0.00"),
                }
            agg[key]["quantity"] += Decimal(str(it.quantity))
            agg[key]["amount"] += Decimal(str(it.calculated_amount))
            gross += Decimal(str(it.calculated_amount))

    gst_pct = payload.gst_percent if payload.gst_percent is not None else contract.default_gst_percent
    tds_pct = payload.tds_percent if payload.tds_percent is not None else contract.default_tds_percent

    totals = calculate_bill_totals(
        gross_amount=gross,
        gst_percent=gst_pct,
        tds_percent=tds_pct,
        other_statutory_deductions=payload.other_statutory_deductions,
        authorized_recoveries=payload.authorized_recoveries,
        penalties=payload.penalties,
        previous_adjustments=payload.previous_adjustments,
        rounding_rule=contract.rounding_rule,
    )

    bill = Bill(
        bill_number=bill_no,
        bill_date=payload.bill_date,
        bill_type=payload.bill_type.upper(),
        contractor_id=payload.contractor_id,
        contract_id=payload.contract_id,
        depot_id=payload.depot_id,
        billing_period_from=payload.billing_period_from,
        billing_period_to=payload.billing_period_to,
        gross_amount=totals["gross_amount"],
        gst_percent=gst_pct,
        gst_amount=totals["gst_amount"],
        tds_percent=tds_pct,
        tds_amount=totals["tds_amount"],
        other_statutory_deductions=totals["other_statutory_deductions"],
        authorized_recoveries=totals["authorized_recoveries"],
        penalties=totals["penalties"],
        previous_adjustments=totals["previous_adjustments"],
        net_payable_amount=totals["net_payable_amount"],
        status="DRAFT",
        remarks=payload.remarks,
        prepared_by_id=admin.id,
        idempotency_key=payload.idempotency_key,
    )
    db.add(bill)
    db.flush()

    for line in agg.values():
        db.add(
            BillItem(
                bill_id=bill.id,
                schedule_item_number=line["schedule_item_number"],
                activity_description=line["activity_description"],
                unit_of_measurement=line["unit_of_measurement"],
                quantity=line["quantity"],
                rate=line["rate"],
                amount=line["amount"],
            )
        )

    for ws in workslips:
        db.add(BillWorkslipLink(bill_id=bill.id, workslip_id=ws.id, is_active=True))
        ws.status = "INCLUDED_IN_BILL"

    write_audit_log(
        db,
        user=admin,
        action="BILL_GENERATED",
        entity_type="BILL",
        entity_id=bill.id,
        updated_value={"bill_number": bill.bill_number, "gross_amount": str(bill.gross_amount), "net_payable_amount": str(bill.net_payable_amount)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


@router.post("/{bill_id}/status")
def transition_bill_status(
    bill_id: int,
    payload: BillStatusAction,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    new_status = payload.status.upper()
    valid = {"DRAFT", "UNDER_VERIFICATION", "RETURNED", "APPROVED", "SUBMITTED_FOR_PAYMENT", "PARTIALLY_PAID", "PAID", "CANCELLED"}
    if new_status not in valid:
        raise HTTPException(status_code=400, detail="Invalid bill status.")
    if new_status in ("PAID", "PARTIALLY_PAID"):
        raise HTTPException(status_code=400, detail="Payment status is derived only from recorded payments.")
    if bill.status == "CANCELLED":
        raise HTTPException(status_code=409, detail="Cancelled bills cannot be reopened with released workslips.")
    if bill.paid_amount > 0 and new_status != bill.status:
        raise HTTPException(status_code=409, detail="A bill with recorded payments requires a reviewed reversal workflow; it cannot be cancelled or reopened.")
    if bill.status in ("APPROVED", "SUBMITTED_FOR_PAYMENT") and new_status not in (bill.status, "SUBMITTED_FOR_PAYMENT") and not payload.reason:
        raise HTTPException(status_code=400, detail="Changing an approved bill requires a recorded reason.")

    prev = {"status": bill.status}
    bill.status = new_status
    if new_status == "APPROVED":
        bill.approved_by_id = admin.id
        bill.approved_at = datetime.utcnow()
    elif new_status == "CANCELLED":
        for lnk in bill.workslip_links:
            lnk.is_active = False
            if lnk.workslip:
                lnk.workslip.status = "APPROVED"
    hist = list(bill.revision_history or [])
    hist.append({"at": datetime.utcnow().isoformat(), "from": prev["status"], "to": new_status, "reason": payload.reason, "by": admin.username})
    bill.revision_history = hist
    bill.version += 1

    write_audit_log(
        db,
        user=admin,
        action=f"BILL_{new_status}",
        entity_type="BILL",
        entity_id=bill.id,
        previous_value=prev,
        updated_value={"status": bill.status},
        reason=payload.reason,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_bill(bill)


@router.post("/{bill_id}/payments", status_code=201)
def record_payment(
    bill_id: int,
    payload: PaymentRecordRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    existing = db.query(Payment).filter(Payment.bill_id == bill.id, Payment.payment_reference == payload.payment_reference).first()
    if existing:
        if existing.amount != payload.amount or existing.payment_date != payload.payment_date:
            raise HTTPException(status_code=409, detail="Payment reference is already used for different payment details.")
        return _serialize_bill(bill)
    if bill.status in ("DRAFT", "UNDER_VERIFICATION", "RETURNED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Cannot record payment on bill with status '{bill.status}'. Approve bill first.")
    remaining = Decimal(str(bill.net_payable_amount)) - Decimal(str(bill.paid_amount))
    if payload.amount > remaining:
        raise HTTPException(status_code=400, detail=f"Payment amount ({payload.amount}) exceeds remaining payable balance ({remaining}).")
    p = Payment(
        bill_id=bill.id,
        payment_date=payload.payment_date,
        amount=payload.amount,
        payment_reference=payload.payment_reference,
        payment_mode=payload.payment_mode,
        remarks=payload.remarks,
        recorded_by_id=admin.id,
    )
    db.add(p)
    bill.paid_amount = Decimal(str(bill.paid_amount)) + payload.amount
    if bill.paid_amount >= bill.net_payable_amount:
        bill.status = "PAID"
    else:
        bill.status = "PARTIALLY_PAID"
    write_audit_log(
        db,
        user=admin,
        action="PAYMENT_RECORDED",
        entity_type="BILL",
        entity_id=bill.id,
        updated_value={"payment_amount": str(payload.amount), "reference": payload.payment_reference, "status": bill.status},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


@router.get("/{bill_id}/export/pdf")
def export_bill_pdf(bill_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.query(Bill).filter(Bill.id == bill_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Bill not found.")
    meta = [
        [f"Bill No: {b.bill_number}", f"Bill Date: {b.bill_date.isoformat()}", f"Status: {b.status}"],
        [f"Contractor: {b.contractor.name if b.contractor else '-'}", f"Contract: {b.contract.contract_number if b.contract else '-'}", f"Depot: {b.depot.name if b.depot else '-'}"],
        [f"Period: {b.billing_period_from.isoformat()} to {b.billing_period_to.isoformat()}", f"Gross: INR {b.gross_amount}", f"Net Payable: INR {b.net_payable_amount}"],
    ]
    headers = ["Sch. Item", "Activity Description", "Unit", "Quantity", "Rate (INR)", "Amount (INR)"]
    rows = [[it.schedule_item_number or "-", it.activity_description, it.unit_of_measurement, str(it.quantity), str(it.rate), str(it.amount)] for it in b.items]
    rows.append(["", "Gross Bill Amount", "", "", "", str(b.gross_amount)])
    rows.append(["", f"Add: GST ({b.gst_percent}%)", "", "", "", str(b.gst_amount)])
    rows.append(["", f"Less: TDS ({b.tds_percent}%)", "", "", "", f"-{b.tds_amount}"])
    if b.other_statutory_deductions > 0:
        rows.append(["", "Less: Other Statutory Deductions", "", "", "", f"-{b.other_statutory_deductions}"])
    if b.authorized_recoveries > 0:
        rows.append(["", "Less: Authorized Recoveries", "", "", "", f"-{b.authorized_recoveries}"])
    if b.penalties > 0:
        rows.append(["", "Less: Penalties", "", "", "", f"-{b.penalties}"])
    totals = ["NET", "NET PAYABLE AMOUNT", "", "", "", f"INR {b.net_payable_amount}"]
    pdf_bytes = generate_table_pdf(
        title="FOOD CORPORATION OF INDIA — CONTRACTOR H&T BILL",
        subtitle=f"Bill Reference: {b.bill_number}",
        metadata_rows=meta,
        headers=headers,
        rows=rows,
        totals_row=totals,
        include_signatures=True,
    )
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{b.bill_number}.pdf"'})


@router.get("/{bill_id}/export/excel")
def export_bill_excel(bill_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    b = db.query(Bill).filter(Bill.id == bill_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="Bill not found.")
    meta = [
        ["Bill No", b.bill_number, "Date", b.bill_date.isoformat(), "Status", b.status],
        ["Contractor", b.contractor.name if b.contractor else "-", "Contract", b.contract.contract_number if b.contract else "-", "Net Payable", str(b.net_payable_amount)],
    ]
    headers = ["Sch. Item", "Activity Description", "Unit", "Quantity", "Rate (INR)", "Amount (INR)"]
    rows = [[it.schedule_item_number or "-", it.activity_description, it.unit_of_measurement, str(it.quantity), str(it.rate), str(it.amount)] for it in b.items]
    totals = ["NET", "NET PAYABLE AMOUNT", "", "", "", str(b.net_payable_amount)]
    xlsx_bytes = generate_table_excel(
        sheet_title="Contractor Bill",
        title=f"FCI Contractor H&T Bill - {b.bill_number}",
        metadata_rows=meta,
        headers=headers,
        rows=rows,
        totals_row=totals,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{b.bill_number}.xlsx"'},
    )
