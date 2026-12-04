from datetime import datetime
from hashlib import sha256
import json
from zoneinfo import ZoneInfo
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Bill, BillItem, BillWorkslipLink, Workslip, Contract, Payment, User, WorkslipTransactionLink, HandlingTransaction
from app.schemas import BillGenerateRequest, BillStatusAction, PaymentRecordRequest
from app.security import require_admin, get_client_ip
from app.services.billing import calculate_bill_totals
from app.services.exports import generate_table_pdf, generate_table_excel
from app.services.audit import write_audit_log

from app.services.workslip_photo import MAX_PHOTO_BYTES, PhotoUnavailable, scan_photo

router = APIRouter(prefix="/api/v1/bills", tags=["Contractor Bill Management"])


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
def list_bills(status: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Bill)
    if status:
        q = q.filter(Bill.status == status.upper())
    return [_serialize_bill(b) for b in q.order_by(Bill.id.desc()).all()]


@router.post("/generate", status_code=201)
def generate_bill(
    payload: BillGenerateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return _generate_bill(payload, request, admin, db)


def _generate_bill(payload: BillGenerateRequest, request: Request, admin: User, db: Session, source: str | None = None):
    if payload.billing_period_from > payload.billing_period_to:
        raise HTTPException(400, "The billing period start must be on or before its end.")
    if payload.idempotency_key:
        existing = db.query(Bill).filter(Bill.idempotency_key == payload.idempotency_key).first()
        if existing:
            return _serialize_bill(existing)

    contract = db.query(Contract).filter(Contract.id == payload.contract_id).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")

    workslips = (db.query(Workslip).filter(Workslip.id.in_(payload.workslip_ids))
                 .order_by(Workslip.id).with_for_update().all())
    if len(workslips) != len(set(payload.workslip_ids)):
        raise HTTPException(status_code=404, detail="One or more selected workslips were not found.")

    for ws in workslips:
        if ws.depot_id != payload.depot_id:
            raise HTTPException(400, f"Workslip {ws.workslip_number} does not belong to the selected depot.")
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
        updated_value={"bill_number": bill.bill_number, "gross_amount": str(bill.gross_amount),
                       "net_payable_amount": str(bill.net_payable_amount),
                       **({"source": source, "workslip_ids": [ws.id for ws in workslips]} if source else {})},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


@router.post("/photo/scan")
def scan_workslip_photo(file: UploadFile = File(...), admin: User = Depends(require_admin)):
    try:
        if file.content_type not in ("image/jpeg", "image/png"):
            raise ValueError("Choose a JPEG or PNG photo.")
        return {"references": scan_photo(file.file.read(MAX_PHOTO_BYTES + 1))}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except PhotoUnavailable as exc:
        raise HTTPException(503, "Photo reading is temporarily unavailable. Enter the workslip number manually.") from exc


def _photo_bill_review(db: Session, number: str, *, lock: bool = False):
    number = number.strip().upper()
    q = db.query(Workslip).filter(Workslip.workslip_number == number)
    ws = (q.with_for_update() if lock else q).first()
    if not ws:
        raise HTTPException(404, "No saved workslip matches this number. Verify and approve the workslip in Workslip Management first.")
    duplicate = db.query(BillWorkslipLink.id).filter_by(workslip_id=ws.id, is_active=True).first()
    if duplicate or ws.status == "INCLUDED_IN_BILL":
        raise HTTPException(409, "This workslip already belongs to a bill. Check Bill Management.")
    if ws.status != "APPROVED":
        raise HTTPException(409, "The saved workslip must be approved before a draft bill can be generated.")
    contract_query = db.query(Contract).filter(Contract.id == ws.contract_id)
    contract = (contract_query.with_for_update() if lock else contract_query).first()
    if not ws.items or not contract or contract.contractor_id != ws.contractor_id or (
        contract.depot_id is not None and contract.depot_id != ws.depot_id
    ):
        raise HTTPException(409, "The approved workslip is missing billing lines or a matching contract. Review it in Workslip Management.")
    first, last = (db.query(func.min(HandlingTransaction.transaction_date), func.max(HandlingTransaction.transaction_date))
                   .join(WorkslipTransactionLink, WorkslipTransactionLink.handling_transaction_id == HandlingTransaction.id)
                   .filter(WorkslipTransactionLink.workslip_id == ws.id, WorkslipTransactionLink.is_active.is_(True)).one())
    period_from = (ws.period_from or first or ws.workslip_date).isoformat()
    period_to = (ws.period_to or last or ws.workslip_date).isoformat()
    if period_from > period_to:
        raise HTTPException(409, "The workslip's billing period is invalid. Correct it before billing.")
    items = [{
        "id": line.id, "description": line.description, "quantity": str(line.quantity),
        "unit": line.unit_of_measurement, "rate": str(line.applicable_rate), "amount": str(line.calculated_amount),
        "schedule_item_number": line.schedule_item_number, "bags": line.bags_count,
        "weight_mt": str(line.weight_mt),
    } for line in sorted(ws.items, key=lambda row: row.id)]
    totals = calculate_bill_totals(
        gross_amount=sum((Decimal(row["amount"]) for row in items), Decimal(0)),
        gst_percent=contract.default_gst_percent, tds_percent=contract.default_tds_percent,
        rounding_rule=contract.rounding_rule,
    )
    review = {
        "workslip_id": ws.id, "workslip_number": ws.workslip_number, "workslip_date": ws.workslip_date.isoformat(),
        "contractor_id": ws.contractor_id, "contractor_name": ws.contractor.name, "contract_id": ws.contract_id,
        "contract_number": contract.contract_number, "depot_id": ws.depot_id, "depot_name": ws.depot.name,
        "period_from": period_from, "period_to": period_to, "total_bags": ws.total_bags,
        "bill_date": datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat(),
        "gst_percent": str(contract.default_gst_percent), "tds_percent": str(contract.default_tds_percent),
        "items": items, **{key: str(val) for key, val in totals.items()},
    }
    review["review_key"] = sha256(json.dumps(review, sort_keys=True).encode("utf-8")).hexdigest()
    return review


@router.get("/photo/review")
def review_workslip_photo(
    response: Response, number: str = Query(min_length=1, max_length=60),
    admin: User = Depends(require_admin), db: Session = Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    return _photo_bill_review(db, number)


class PhotoBillConfirmation(BaseModel):
    number: str = Field(min_length=1, max_length=60)
    review_key: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: bool = Field(strict=True)


@router.post("/photo/generate", status_code=201)
def generate_reviewed_photo_bill(
    payload: PhotoBillConfirmation, request: Request,
    admin: User = Depends(require_admin), db: Session = Depends(get_db),
):
    if not payload.confirmed:
        raise HTTPException(400, "Confirm that the photo matches the approved workslip before creating a draft.")
    review = _photo_bill_review(db, payload.number, lock=True)
    if review["review_key"] != payload.review_key:
        raise HTTPException(409, "The bill details changed. Review the workslip and confirm again.")
    return _generate_bill(BillGenerateRequest(
        bill_date=review["bill_date"], contractor_id=review["contractor_id"],
        contract_id=review["contract_id"], depot_id=review["depot_id"],
        billing_period_from=review["period_from"], billing_period_to=review["period_to"],
        workslip_ids=[review["workslip_id"]], gst_percent=review["gst_percent"], tds_percent=review["tds_percent"],
    ), request, admin, db, source="WORKSLIP_PHOTO_REVIEW")


@router.post("/{bill_id}/status")
def transition_bill_status(
    bill_id: int,
    payload: BillStatusAction,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    bill = db.query(Bill).filter(Bill.id == bill_id).populate_existing().with_for_update().first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    new_status = payload.status.strip().upper()
    valid = {"DRAFT", "UNDER_VERIFICATION", "RETURNED", "APPROVED", "SUBMITTED_FOR_PAYMENT", "PARTIALLY_PAID", "PAID", "CANCELLED"}
    if new_status not in valid:
        raise HTTPException(status_code=400, detail="Invalid bill status.")
    if new_status in {"PARTIALLY_PAID", "PAID"} and new_status != bill.status:
        raise HTTPException(409, "Payment status is calculated from recorded payments. Record the payment instead.")
    if bill.status == "CANCELLED" and new_status != "CANCELLED":
        raise HTTPException(409, "A cancelled bill cannot be reopened. Generate a new bill from eligible approved workslips.")
    has_payments = Decimal(str(bill.paid_amount)) > 0 or db.query(Payment.id).filter_by(bill_id=bill.id).first() is not None
    if (has_payments or bill.status in {"PARTIALLY_PAID", "PAID"}) and new_status != bill.status:
        raise HTTPException(409, "This bill has recorded payments. Reconcile those payments before changing its status or releasing its workslips.")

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
    bill = db.query(Bill).filter(Bill.id == bill_id).populate_existing().with_for_update().first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found.")
    reference = payload.payment_reference.strip()
    if len(reference) < 2:
        raise HTTPException(422, "Enter a payment reference.")
    previous = db.query(Payment).filter(Payment.bill_id == bill.id, Payment.payment_reference == reference).first()
    if previous:
        if previous.amount != payload.amount or previous.payment_date != payload.payment_date or previous.payment_mode != payload.payment_mode:
            raise HTTPException(409, "This payment reference was already used with different payment details.")
        return {**_serialize_bill(bill), "payment_id": previous.id, "deduplicated": True}
    if bill.status in ("DRAFT", "UNDER_VERIFICATION", "RETURNED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Cannot record payment on bill with status '{bill.status}'. Approve bill first.")
    remaining = Decimal(str(bill.net_payable_amount)) - Decimal(str(bill.paid_amount))
    if payload.amount > remaining:
        raise HTTPException(status_code=400, detail=f"Payment amount ({payload.amount}) exceeds remaining payable balance ({remaining}).")
    p = Payment(
        bill_id=bill.id,
        payment_date=payload.payment_date,
        amount=payload.amount,
        payment_reference=reference,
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
        ["Contractor", b.contractor.name if b.contractor else "-", "Contract", b.contract.contract_number if b.contract else "-", "Net Payable", float(b.net_payable_amount)],
    ]
    headers = ["Sch. Item", "Activity Description", "Unit", "Quantity", "Rate (INR)", "Amount (INR)"]
    rows = [[it.schedule_item_number or "-", it.activity_description, it.unit_of_measurement, float(it.quantity), float(it.rate), float(it.amount)] for it in b.items]
    totals = ["NET", "NET PAYABLE AMOUNT", "", "", "", float(b.net_payable_amount)]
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
