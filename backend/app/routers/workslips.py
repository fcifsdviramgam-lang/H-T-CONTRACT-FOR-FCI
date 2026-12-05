from datetime import datetime, date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    Workslip,
    WorkslipItem,
    WorkslipTransactionLink,
    HandlingTransaction,
    Contract,
    ContractRate,
    Operation,
    User,
)
from app.schemas import WorkslipGenerateRequest, WorkslipStatusAction
from app.security import require_admin, get_client_ip
from app.services.billing import calculate_line_amount
from app.services.exports import generate_table_pdf, generate_table_excel
from app.services.audit import write_audit_log
from app.services.references import document_reference

router = APIRouter(prefix="/api/v1/workslips", tags=["Workslip Management"])


def _find_applicable_rate(db: Session, contract_id: int, activity_type_id: int, txn_date: date) -> ContractRate | None:
    rates = (
        db.query(ContractRate)
        .filter(
            ContractRate.contract_id == contract_id,
            ContractRate.activity_type_id == activity_type_id,
            ContractRate.is_billable == True,
            ContractRate.effective_from <= txn_date,
            or_(ContractRate.effective_to.is_(None), ContractRate.effective_to >= txn_date),
        )
        .order_by(ContractRate.effective_from.desc())
        .all()
    )
    if len(rates) > 1:
        raise HTTPException(409, 'More than one rate applies to this activity and date. Review the contract schedule before billing.')
    return rates[0] if rates else None


def _remaining_eligible_bags(db: Session, txn: HandlingTransaction) -> int:
    used = (
        db.query(func.coalesce(func.sum(WorkslipTransactionLink.included_bags), 0))
        .filter(
            WorkslipTransactionLink.handling_transaction_id == txn.id,
            WorkslipTransactionLink.is_active == True,
        )
        .scalar()
    ) or 0
    return max(0, int(txn.actual_bags) - int(used))


def _serialize_workslip(w: Workslip) -> dict:
    return {
        "id": w.id,
        "workslip_number": w.workslip_number,
        "workslip_date": w.workslip_date.isoformat(),
        "contractor_id": w.contractor_id,
        "contractor_name": w.contractor.name if w.contractor else None,
        "contract_id": w.contract_id,
        "contract_number": w.contract.contract_number if w.contract else None,
        "depot_id": w.depot_id,
        "depot_name": w.depot.name if w.depot else None,
        "operation_id": w.operation_id,
        "operation_kind": w.operation_kind,
        "rake_number": w.rake_number,
        "railway_receipt_number": w.railway_receipt_number,
        "total_bags": w.total_bags,
        "total_weight_mt": str(w.total_weight_mt),
        "total_amount": str(w.total_amount),
        "status": w.status,
        "is_locked": w.is_locked,
        "remarks": w.remarks,
        "items": [
            {
                "id": it.id,
                "activity_type_id": it.activity_type_id,
                "activity_name": it.activity_type.name if it.activity_type else None,
                "schedule_item_number": it.schedule_item_number,
                "description": it.description,
                "unit_of_measurement": it.unit_of_measurement,
                "quantity": str(it.quantity),
                "bags_count": it.bags_count,
                "weight_mt": str(it.weight_mt),
                "applicable_rate": str(it.applicable_rate),
                "calculated_amount": str(it.calculated_amount),
                "wagon_summary": it.wagon_summary,
                "truck_summary": it.truck_summary,
            }
            for it in (w.items or [])
        ],
    }


@router.get("")
def list_workslips(status: str | None = None, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(Workslip)
    if status:
        q = q.filter(Workslip.status == status.upper())
    return [_serialize_workslip(w) for w in q.order_by(Workslip.id.desc()).all()]


@router.post("/generate", status_code=201)
def generate_workslip(
    payload: WorkslipGenerateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if payload.idempotency_key:
        existing = db.query(Workslip).filter(Workslip.idempotency_key == payload.idempotency_key).first()
        if existing:
            return _serialize_workslip(existing)

    # Serialize competing workslip generation for the same contract before checking availability.
    contract = db.query(Contract).filter(Contract.id == payload.contract_id).with_for_update().first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found.")
    if contract.contractor_id != payload.contractor_id or contract.depot_id not in (None, payload.depot_id):
        raise HTTPException(400, 'Select the contractor and depot covered by this contract.')
    kind = payload.operation_kind.upper()
    if kind not in ('RECEIPT', 'ISSUE', 'COMBINED'):
        raise HTTPException(400, 'Select a valid workslip operation kind.')
    if payload.period_from and payload.period_to and payload.period_from > payload.period_to:
        raise HTTPException(400, 'Workslip period is reversed.')
    if payload.idempotency_key:
        existing = db.query(Workslip).filter(Workslip.idempotency_key == payload.idempotency_key).first()
        if existing:
            return _serialize_workslip(existing)
    if payload.operation_id:
        operation = db.get(Operation, payload.operation_id)
        if not operation or operation.contract_id != contract.id or operation.depot_id != payload.depot_id or (kind != 'COMBINED' and operation.operation_kind != kind):
            raise HTTPException(400, 'Select an operation matching this contract, depot and kind.')

    q = db.query(HandlingTransaction).filter(
        HandlingTransaction.contractor_id == payload.contractor_id,
        HandlingTransaction.depot_id == payload.depot_id,
        HandlingTransaction.approval_status.in_(["VERIFIED", "APPROVED"]),
    )
    q = q.join(Operation, HandlingTransaction.operation_id == Operation.id).filter(Operation.contract_id == contract.id)
    if kind != 'COMBINED':
        q = q.filter(HandlingTransaction.operation_kind == kind)
    if payload.operation_id:
        q = q.filter(HandlingTransaction.operation_id == payload.operation_id)
    if payload.period_from:
        q = q.filter(HandlingTransaction.transaction_date >= payload.period_from)
    if payload.period_to:
        q = q.filter(HandlingTransaction.transaction_date <= payload.period_to)
    if payload.transaction_ids:
        q = q.filter(HandlingTransaction.id.in_(payload.transaction_ids))

    txns = q.order_by(HandlingTransaction.id.asc()).with_for_update(of=HandlingTransaction).all()
    if not txns:
        raise HTTPException(status_code=400, detail="No verified/approved handling transactions found for selection.")

    # Check duplicate inclusion & composite double-billing protection scoped per (operation_id, wagon_id)
    eligible_entries = []
    composite_excludes_by_scope: dict[tuple[int, int | None], set[str]] = {}
    for t in txns:
        if t.operation and t.operation.contract_id != contract.id:
            continue
        if t.activity_type and t.activity_type.is_composite:
            scope = (t.operation_id, t.wagon_id)
            composite_excludes_by_scope.setdefault(scope, set()).update(t.activity_type.excludes_activity_codes or [])

    for t in txns:
        if t.operation and t.operation.contract_id != contract.id:
            continue
        rem = _remaining_eligible_bags(db, t)
        if rem <= 0:
            if payload.transaction_ids and t.id in payload.transaction_ids:
                raise HTTPException(
                    status_code=409,
                    detail=f"Duplicate billing prevented: handling transaction {t.transaction_code} has already been fully included in an active workslip.",
                )
            continue

        requested_bags = rem
        if payload.partial_quantities and t.id in payload.partial_quantities:
            requested_bags = int(payload.partial_quantities[t.id])
            if requested_bags <= 0 or requested_bags > rem:
                raise HTTPException(
                    status_code=400,
                    detail=f"Partial quantity {requested_bags} exceeds remaining eligible quantity ({rem}) for {t.transaction_code}.",
                )

        rate = _find_applicable_rate(db, contract.id, t.activity_type_id, t.transaction_date)
        if not rate:
            # Activity is not separately billable under this contract
            continue

        if t.activity_type and t.activity_type.code in composite_excludes_by_scope.get((t.operation_id, t.wagon_id), set()) and not rate.allow_with_composite:
            # Prevent double billing of composite + individual sub-activity
            continue

        eligible_entries.append((t, requested_bags, rate))

    if not eligible_entries:
        raise HTTPException(
            status_code=409,
            detail="No eligible unbilled handling quantities remain (either already included in active workslips or not separately billable under contract rates).",
        )

    ws_num = document_reference('WS', payload.workslip_date)

    op = db.query(Operation).filter(Operation.id == payload.operation_id).first() if payload.operation_id else None
    rake_num = op.rakes[0].rake_number if (op and op.rakes) else None
    rr_num = op.railway_receipt_number if op else None

    ws = Workslip(
        workslip_number=ws_num,
        workslip_date=payload.workslip_date,
        contractor_id=payload.contractor_id,
        contract_id=payload.contract_id,
        depot_id=payload.depot_id,
        railway_siding_id=payload.railway_siding_id,
        operation_id=payload.operation_id,
        operation_kind=payload.operation_kind.upper(),
        rake_number=rake_num,
        railway_receipt_number=rr_num,
        commodity_id=txns[0].commodity_id,
        period_from=payload.period_from,
        period_to=payload.period_to,
        remarks=payload.remarks,
        prepared_by_id=admin.id,
        status="DRAFT",
        idempotency_key=payload.idempotency_key,
    )
    db.add(ws)
    db.flush()

    # Group eligible entries by (activity_type_id, contract_rate_id)
    grouped: dict[tuple, list] = {}
    for t, inc_bags, rate in eligible_entries:
        units = {'PER_TRIP': 'truck_trip_id', 'PER_TRUCK': 'truck_id', 'PER_WAGON': 'wagon_id'}
        if rate.unit_of_measurement == 'CUSTOM':
            raise HTTPException(409, 'Custom billing requires a verified quantity rule. Select a supported configured unit.')
        if rate.unit_of_measurement in units:
            field = units[rate.unit_of_measurement]
            identifier = getattr(t, field)
            if not identifier or inc_bags != t.actual_bags:
                raise HTTPException(400, 'Count-based billing requires a linked complete trip, truck or wagon; partial bag quantities cannot create another unit charge.')
            already_charged = (db.query(WorkslipTransactionLink.id)
                .join(HandlingTransaction, HandlingTransaction.id == WorkslipTransactionLink.handling_transaction_id)
                .join(WorkslipItem, WorkslipItem.id == WorkslipTransactionLink.workslip_item_id)
                .filter(WorkslipTransactionLink.is_active.is_(True), HandlingTransaction.operation_id == t.operation_id,
                        getattr(HandlingTransaction, field) == identifier, WorkslipItem.contract_rate_id == rate.id).first())
            if already_charged:
                raise HTTPException(409, 'This trip, truck or wagon unit is already charged in an active workslip.')
        # Different distances must never share an amount calculation.
        distance = Decimal(str(t.distance_km or 0)) if rate.unit_of_measurement == 'PER_MT_KM' else None
        if rate.unit_of_measurement == 'PER_MT_KM' and (distance is None or distance <= 0):
            raise HTTPException(400, 'A positive verified distance is required for transportation billing.')
        scope = t.operation_id if rate.unit_of_measurement in units else None
        grouped.setdefault((t.activity_type_id, rate.id, distance, scope), []).append((t, inc_bags, rate))

    total_bags = 0
    total_wt = Decimal("0.0000")
    total_amt = Decimal("0.00")

    for (_act_id, _rate_id, _distance, _scope), group in grouped.items():
        rate: ContractRate = group[0][2]
        grp_bags = 0
        grp_wt = Decimal("0.0000")
        grp_dist = Decimal("0.000")
        wagons, trucks = set(), set()

        for t, inc_bags, _ in group:
            ratio = Decimal(inc_bags) / Decimal(max(1, t.actual_bags))
            inc_wt = (Decimal(str(t.weight_mt)) * ratio).quantize(Decimal("0.0001"))
            grp_bags += inc_bags
            grp_wt += inc_wt
            if t.distance_km:
                grp_dist = Decimal(str(t.distance_km))
            if t.wagon:
                wagons.add(t.wagon.wagon_number)
            if t.truck:
                trucks.add(t.truck.registration_number)

        qty, amt = calculate_line_amount(
            unit_of_measurement=rate.unit_of_measurement,
            bags=grp_bags,
            weight_mt=grp_wt,
            rate=rate.effective_rate,
            distance_km=grp_dist if grp_dist > 0 else None,
            count_units=Decimal(len({getattr(t, units[rate.unit_of_measurement]) for t, _, _ in group})) if rate.unit_of_measurement in units else Decimal(len(group)),
            rounding_rule=contract.rounding_rule,
        )

        item = WorkslipItem(
            workslip_id=ws.id,
            activity_type_id=rate.activity_type_id,
            contract_rate_id=rate.id,
            schedule_item_number=rate.schedule_item_number,
            description=rate.description,
            unit_of_measurement=rate.unit_of_measurement,
            quantity=qty,
            bags_count=grp_bags,
            weight_mt=grp_wt,
            distance_km=grp_dist if grp_dist > 0 else None,
            applicable_rate=rate.effective_rate,
            calculated_amount=amt,
            wagon_summary=", ".join(sorted(wagons)) if wagons else "-",
            truck_summary=", ".join(sorted(trucks)) if trucks else "-",
        )
        db.add(item)
        db.flush()

        for t, inc_bags, _ in group:
            ratio = Decimal(inc_bags) / Decimal(max(1, t.actual_bags))
            inc_wt = (Decimal(str(t.weight_mt)) * ratio).quantize(Decimal("0.0001"))
            db.add(
                WorkslipTransactionLink(
                    workslip_id=ws.id,
                    workslip_item_id=item.id,
                    handling_transaction_id=t.id,
                    original_bags=t.actual_bags,
                    included_bags=inc_bags,
                    included_weight_mt=inc_wt,
                    is_active=True,
                )
            )

        total_bags += grp_bags
        total_wt += grp_wt
        total_amt += amt

    ws.total_bags = total_bags
    ws.total_weight_mt = total_wt
    ws.total_amount = total_amt

    write_audit_log(
        db,
        user=admin,
        action="WORKSLIP_GENERATED",
        entity_type="WORKSLIP",
        entity_id=ws.id,
        updated_value={"workslip_number": ws.workslip_number, "total_bags": ws.total_bags, "total_amount": str(ws.total_amount)},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(ws)
    return _serialize_workslip(ws)


@router.post("/{workslip_id}/status")
def transition_workslip_status(
    workslip_id: int,
    payload: WorkslipStatusAction,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ws = db.query(Workslip).filter(Workslip.id == workslip_id).with_for_update().first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workslip not found.")

    new_status = payload.status.upper()
    valid = {"DRAFT", "SUBMITTED", "UNDER_VERIFICATION", "RETURNED", "VERIFIED", "APPROVED", "CANCELLED"}
    if new_status not in valid:
        raise HTTPException(status_code=400, detail="Invalid workslip status.")
    if ws.status == 'CANCELLED':
        raise HTTPException(409, 'Cancelled workslips are final. Generate a new workslip from eligible entries.')

    if ws.status == "INCLUDED_IN_BILL":
        raise HTTPException(status_code=409, detail="Workslip is already included in a contractor bill and cannot be altered.")

    if ws.is_locked and new_status != "CANCELLED" and not payload.reason:
        raise HTTPException(status_code=400, detail="Approved/locked workslip changes require an explicit recorded reason.")

    prev = {"status": ws.status, "is_locked": ws.is_locked}
    ws.status = new_status
    if new_status == "VERIFIED":
        ws.verified_by_id = admin.id
    elif new_status == "APPROVED":
        ws.approved_by_id = admin.id
        ws.approved_at = datetime.utcnow()
        ws.is_locked = True
    elif new_status == "CANCELLED":
        ws.is_locked = True
        # Release transaction links so cancelled workslip transactions can be re-included
        db.query(WorkslipTransactionLink).filter(WorkslipTransactionLink.workslip_id == ws.id).update({"is_active": False})
    if payload.reason:
        ws.revision_notes = payload.reason
    ws.version += 1

    write_audit_log(
        db,
        user=admin,
        action=f"WORKSLIP_{new_status}",
        entity_type="WORKSLIP",
        entity_id=ws.id,
        previous_value=prev,
        updated_value={"status": ws.status, "is_locked": ws.is_locked},
        reason=payload.reason,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return _serialize_workslip(ws)


@router.get("/{workslip_id}/export/pdf")
def export_workslip_pdf(workslip_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ws = db.query(Workslip).filter(Workslip.id == workslip_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workslip not found.")
    meta = [
        [f"Workslip No: {ws.workslip_number}", f"Date: {ws.workslip_date.isoformat()}", f"Status: {ws.status}"],
        [f"Contractor: {ws.contractor.name if ws.contractor else '-'}", f"Contract: {ws.contract.contract_number if ws.contract else '-'}", f"Depot: {ws.depot.name if ws.depot else '-'}"],
        [f"Rake No: {ws.rake_number or '-'}", f"RR No: {ws.railway_receipt_number or '-'}", f"Kind: {ws.operation_kind}"],
    ]
    headers = ["Sch. Item", "Work Description", "Unit", "Bags", "Weight (MT)", "Rate (INR)", "Amount (INR)", "Wagons / Trucks"]
    rows = [
        [
            it.schedule_item_number or "-",
            it.description,
            it.unit_of_measurement,
            it.bags_count,
            str(it.weight_mt),
            str(it.applicable_rate),
            str(it.calculated_amount),
            f"W: {it.wagon_summary or '-'} | T: {it.truck_summary or '-'}",
        ]
        for it in ws.items
    ]
    totals = ["TOTAL", "", "", str(ws.total_bags), str(ws.total_weight_mt), "", str(ws.total_amount), ""]
    pdf_bytes = generate_table_pdf(
        title="FOOD CORPORATION OF INDIA — HANDLING & TRANSPORT WORKSLIP",
        subtitle=f"Workslip Reference: {ws.workslip_number}",
        metadata_rows=meta,
        headers=headers,
        rows=rows,
        totals_row=totals,
        include_signatures=True,
    )
    return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{ws.workslip_number}.pdf"'})


@router.get("/{workslip_id}/export/excel")
def export_workslip_excel(workslip_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    ws = db.query(Workslip).filter(Workslip.id == workslip_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workslip not found.")
    meta = [
        ["Workslip No", ws.workslip_number, "Date", ws.workslip_date.isoformat(), "Status", ws.status],
        ["Contractor", ws.contractor.name if ws.contractor else "-", "Contract", ws.contract.contract_number if ws.contract else "-", "Depot", ws.depot.name if ws.depot else "-"],
    ]
    headers = ["Sch. Item", "Work Description", "Unit", "Bags", "Weight (MT)", "Rate (INR)", "Amount (INR)", "Wagons", "Trucks"]
    rows = [
        [
            it.schedule_item_number or "-",
            it.description,
            it.unit_of_measurement,
            it.bags_count,
            float(it.weight_mt),
            float(it.applicable_rate),
            float(it.calculated_amount),
            it.wagon_summary or "-",
            it.truck_summary or "-",
        ]
        for it in ws.items
    ]
    totals = ["TOTAL", "", "", ws.total_bags, float(ws.total_weight_mt), "", float(ws.total_amount), "", ""]
    xlsx_bytes = generate_table_excel(
        sheet_title="Workslip",
        title=f"FCI H&T Workslip - {ws.workslip_number}",
        metadata_rows=meta,
        headers=headers,
        rows=rows,
        totals_row=totals,
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{ws.workslip_number}.xlsx"'},
    )
