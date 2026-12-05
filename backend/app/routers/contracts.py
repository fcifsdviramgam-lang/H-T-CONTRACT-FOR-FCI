from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.models import Contract, ContractRate, ContractRateRevision, Contractor, Depot, RailwaySiding, User, HandlingActivityType
from app.schemas import ContractCreate, ContractRateCreate, ContractRateRevise
from app.security import get_current_user, require_admin, get_client_ip, get_allowed_depot_ids, enforce_depot_access
from sqlalchemy import or_
from app.services.billing import compute_effective_rate
from app.services.audit import write_audit_log

router = APIRouter(prefix="/api/v1/contracts", tags=["Contracts & Rates"])


@router.get("")
def list_contracts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Contract)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(or_(Contract.depot_id.in_(allowed), Contract.depot_id.is_(None))) if allowed else q.filter(Contract.id == -1)
    rows = q.order_by(Contract.id.desc()).all()
    return [
        {
            "id": c.id,
            "contract_number": c.contract_number,
            "contractor_id": c.contractor_id,
            "contractor_name": c.contractor.name if c.contractor else None,
            "contract_type": c.contract_type,
            "depot_id": c.depot_id,
            "depot_name": c.depot.name if c.depot else None,
            "railway_siding_id": c.railway_siding_id,
            "commencement_date": c.commencement_date.isoformat(),
            "expiry_date": c.expiry_date.isoformat(),
            "tender_reference": c.tender_reference,
            "work_order_reference": c.work_order_reference,
            "sor_percentage_modifier": str(c.sor_percentage_modifier),
            "default_gst_percent": str(c.default_gst_percent),
            "default_tds_percent": str(c.default_tds_percent),
            "rounding_rule": c.rounding_rule,
            "is_active": c.is_active,
        }
        for c in rows
    ]


@router.post("", status_code=201)
def create_contract(
    payload: ContractCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    number = payload.contract_number.strip()
    if not number or len(number) > 80:
        raise HTTPException(400, "Enter a contract number of 1–80 characters.")
    if payload.expiry_date < payload.commencement_date:
        raise HTTPException(400, "Expiry date cannot be before the commencement date.")
    contractor = db.get(Contractor, payload.contractor_id)
    if not contractor or not contractor.is_active:
        raise HTTPException(400, "Select an active contractor.")
    if payload.depot_id is not None:
        depot = db.get(Depot, payload.depot_id)
        if not depot or not depot.is_active:
            raise HTTPException(400, "Select an active depot.")
    if payload.railway_siding_id is not None:
        siding = db.get(RailwaySiding, payload.railway_siding_id)
        if not siding or not siding.is_active or (
            payload.depot_id is not None and siding.depot_id not in (None, payload.depot_id)
        ):
            raise HTTPException(400, "Select an active railway siding for the contract depot.")
    if db.query(Contract).filter(Contract.contract_number == number).first():
        raise HTTPException(status_code=409, detail="Contract number already exists.")
    c = Contract(
        contract_number=number,
        contractor_id=payload.contractor_id,
        contract_type=payload.contract_type,
        depot_id=payload.depot_id,
        railway_siding_id=payload.railway_siding_id,
        commencement_date=payload.commencement_date,
        expiry_date=payload.expiry_date,
        tender_reference=payload.tender_reference,
        work_order_reference=payload.work_order_reference,
        sor_percentage_modifier=payload.sor_percentage_modifier,
        default_gst_percent=payload.default_gst_percent,
        default_tds_percent=payload.default_tds_percent,
        rounding_rule=payload.rounding_rule,
        authorized_deductions_config=payload.authorized_deductions_config,
        amendments_notes=payload.amendments_notes,
    )
    try:
        db.add(c)
        db.flush()
        write_audit_log(
            db,
            user=admin,
            action="CONTRACT_CREATED",
            entity_type="CONTRACT",
            entity_id=c.id,
            updated_value={"contract_number": c.contract_number, "contractor_id": c.contractor_id},
            ip_address=get_client_ip(request),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(Contract.id).filter(Contract.contract_number == number).first():
            raise HTTPException(409, "Contract number already exists.")
        raise HTTPException(400, "Contract could not be saved. Check the contractor and location.")
    return {"id": c.id, "contract_number": c.contract_number}


@router.get("/{contract_id}/rates")
def list_contract_rates(contract_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    contract = db.get(Contract, contract_id)
    if not contract:
        raise HTTPException(404, 'Contract not found.')
    if contract.depot_id is not None:
        enforce_depot_access(current_user, contract.depot_id)
    elif get_allowed_depot_ids(current_user) == []:
        raise HTTPException(403, 'No assigned location.')
    rates = db.query(ContractRate).filter(ContractRate.contract_id == contract_id).order_by(ContractRate.schedule_item_number).all()
    return [
        {
            "id": r.id,
            "contract_id": r.contract_id,
            "activity_type_id": r.activity_type_id,
            "activity_code": r.activity_type.code if r.activity_type else None,
            "activity_name": r.activity_type.name if r.activity_type else None,
            "schedule_item_number": r.schedule_item_number,
            "description": r.description,
            "unit_of_measurement": r.unit_of_measurement,
            "rate_mode": r.rate_mode,
            "base_rate": str(r.base_rate),
            "sor_percent_adjustment": str(r.sor_percent_adjustment),
            "effective_rate": str(r.effective_rate),
            "effective_from": r.effective_from.isoformat(),
            "effective_to": r.effective_to.isoformat() if r.effective_to else None,
            "is_billable": r.is_billable,
            "allow_with_composite": r.allow_with_composite,
            "is_active": r.is_active,
        }
        for r in rates
    ]


@router.post("/rates", status_code=201)
def create_contract_rate(
    payload: ContractRateCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    contract = db.query(Contract).filter_by(id=payload.contract_id).with_for_update().first()
    activity = db.get(HandlingActivityType, payload.activity_type_id)
    if not contract or not activity:
        raise HTTPException(400, 'Select an existing contract and activity.')
    if payload.effective_from < contract.commencement_date or payload.effective_from > contract.expiry_date or (payload.effective_to and payload.effective_to > contract.expiry_date):
        raise HTTPException(400, 'Rate period must be within the contract period.')
    overlap = db.query(ContractRate.id).filter(
        ContractRate.contract_id == contract.id, ContractRate.activity_type_id == activity.id,
        ContractRate.effective_from <= (payload.effective_to or contract.expiry_date),
        or_(ContractRate.effective_to.is_(None), ContractRate.effective_to >= payload.effective_from)).first()
    if overlap:
        raise HTTPException(409, 'A rate already covers this activity and period. Use the rate revision workflow.')
    eff = compute_effective_rate(payload.base_rate, payload.rate_mode, payload.sor_percent_adjustment)
    rate = ContractRate(
        contract_id=payload.contract_id,
        activity_type_id=payload.activity_type_id,
        schedule_item_number=payload.schedule_item_number.strip(),
        description=payload.description.strip(),
        unit_of_measurement=payload.unit_of_measurement.upper(),
        rate_mode=payload.rate_mode.upper(),
        base_rate=payload.base_rate,
        sor_percent_adjustment=payload.sor_percent_adjustment,
        effective_rate=eff,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        is_billable=payload.is_billable,
        allow_with_composite=payload.allow_with_composite,
    )
    db.add(rate)
    db.flush()
    write_audit_log(
        db,
        user=admin,
        action="CONTRACT_RATE_CREATED",
        entity_type="CONTRACT_RATE",
        entity_id=rate.id,
        updated_value={"schedule_item": rate.schedule_item_number, "effective_rate": str(eff), "unit": rate.unit_of_measurement},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": rate.id, "effective_rate": str(rate.effective_rate), "unit_of_measurement": rate.unit_of_measurement}


@router.post("/rates/{rate_id}/revise")
def revise_contract_rate(
    rate_id: int,
    payload: ContractRateRevise,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Creates a rate revision while preserving historical rates for prior transaction dates."""
    rate = db.query(ContractRate).filter(ContractRate.id == rate_id).first()
    if not rate:
        raise HTTPException(status_code=404, detail="Contract rate not found.")
    db.query(Contract).filter_by(id=rate.contract_id).with_for_update().one()
    db.refresh(rate)
    if not rate.is_active or payload.effective_from > rate.contract.expiry_date:
        raise HTTPException(409, 'Revise the current active rate within its contract period.')
    if payload.effective_from <= rate.effective_from:
        raise HTTPException(status_code=400, detail=f"Revision effective_from ({payload.effective_from}) must be strictly after existing rate effective_from ({rate.effective_from}).")

    new_eff = compute_effective_rate(payload.new_base_rate, rate.rate_mode, payload.sor_percent_adjustment)
    prev_rate = rate.effective_rate

    # Close out old rate effective_to the day before new effective_from, and insert new rate row so historical bills keep original rate
    from datetime import timedelta
    rate.effective_to = payload.effective_from - timedelta(days=1)
    rate.is_active = False

    new_rate = ContractRate(
        contract_id=rate.contract_id,
        activity_type_id=rate.activity_type_id,
        schedule_item_number=rate.schedule_item_number,
        description=rate.description,
        unit_of_measurement=rate.unit_of_measurement,
        rate_mode=rate.rate_mode,
        base_rate=payload.new_base_rate,
        sor_percent_adjustment=payload.sor_percent_adjustment,
        effective_rate=new_eff,
        effective_from=payload.effective_from,
        is_billable=rate.is_billable,
        allow_with_composite=rate.allow_with_composite,
        is_active=True,
    )
    db.add(new_rate)
    db.flush()

    db.add(
        ContractRateRevision(
            contract_rate_id=new_rate.id,
            previous_rate=prev_rate,
            new_rate=new_eff,
            effective_from=payload.effective_from,
            reason=payload.reason,
            revised_by_id=admin.id,
        )
    )
    write_audit_log(
        db,
        user=admin,
        action="CONTRACT_RATE_REVISED",
        entity_type="CONTRACT_RATE",
        entity_id=new_rate.id,
        previous_value={"effective_rate": str(prev_rate)},
        updated_value={"effective_rate": str(new_eff), "effective_from": payload.effective_from.isoformat()},
        reason=payload.reason,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"id": new_rate.id, "previous_rate": str(prev_rate), "new_effective_rate": str(new_eff)}
