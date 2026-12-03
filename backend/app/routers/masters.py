from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db, protect_writes
from app.models import Depot, RailwaySiding, Godown, Commodity, Contractor, HandlingActivityType, AppSetting, User
from app.schemas import (
    DepotCreate,
    RailwaySidingCreate,
    GodownCreate,
    CommodityCreate,
    ContractorCreate,
    ActivityTypeCreate,
)
from app.security import get_current_user, require_admin, get_allowed_depot_ids, get_client_ip
from app.services.audit import write_audit_log
from app.services.access import contractor_ids

router = APIRouter(dependencies=[Depends(protect_writes)], prefix="/api/v1/masters", tags=["Master Data"])


@router.get("/depots")
def list_depots(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Depot).filter(Depot.is_active == True)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(Depot.id.in_(allowed))
    return [
        {"id": d.id, "code": d.code, "name": d.name, "district": d.district, "state": d.state, "address": d.address}
        for d in q.order_by(Depot.name).all()
    ]


@router.post("/depots", status_code=201)
def create_depot(payload: DepotCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Depot).filter(Depot.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Depot code already exists.")
    depot = Depot(
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        district=payload.district,
        state=payload.state,
        address=payload.address,
    )
    db.add(depot)
    db.flush()
    write_audit_log(db, user=admin, action="DEPOT_CREATED", entity_type="DEPOT", entity_id=depot.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": depot.id, "code": depot.code, "name": depot.name}


@router.get("/sidings")
def list_sidings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(RailwaySiding).filter(RailwaySiding.is_active == True)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(RailwaySiding.depot_id.in_(allowed))
    rows = q.order_by(RailwaySiding.name).all()
    return [{"id": s.id, "code": s.code, "name": s.name, "station_name": s.station_name, "depot_id": s.depot_id} for s in rows]


@router.post("/sidings", status_code=201)
def create_siding(payload: RailwaySidingCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(RailwaySiding).filter(RailwaySiding.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Siding code already exists.")
    s = RailwaySiding(code=payload.code.strip().upper(), name=payload.name.strip(), station_name=payload.station_name.strip(), depot_id=payload.depot_id)
    db.add(s)
    db.flush()
    write_audit_log(db, user=admin, action="SIDING_CREATED", entity_type="RAILWAY_SIDING", entity_id=s.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": s.id, "code": s.code, "name": s.name, "station_name": s.station_name}


@router.get("/godowns")
def list_godowns(depot_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Godown).filter(Godown.is_active == True)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(Godown.depot_id.in_(allowed))
    if depot_id:
        q = q.filter(Godown.depot_id == depot_id)
    return [{"id": g.id, "depot_id": g.depot_id, "godown_number": g.godown_number, "capacity_mt": str(g.capacity_mt) if g.capacity_mt else None} for g in q.all()]


@router.post("/godowns", status_code=201)
def create_godown(payload: GodownCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not db.query(Depot.id).filter(Depot.id == payload.depot_id, Depot.is_active == True).first():
        raise HTTPException(status_code=400, detail="Select an active depot.")
    g = Godown(depot_id=payload.depot_id, godown_number=payload.godown_number.strip(), capacity_mt=payload.capacity_mt)
    db.add(g)
    db.flush()
    write_audit_log(db, user=admin, action="GODOWN_CREATED", entity_type="GODOWN", entity_id=g.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": g.id, "depot_id": g.depot_id, "godown_number": g.godown_number}


@router.get("/commodities")
def list_commodities(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Commodity).filter(Commodity.is_active == True).order_by(Commodity.name).all()
    return [{"id": c.id, "code": c.code, "name": c.name, "default_bag_weight_kg": str(c.default_bag_weight_kg)} for c in rows]


@router.post("/commodities", status_code=201)
def create_commodity(payload: CommodityCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Commodity).filter(Commodity.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Commodity code already exists.")
    c = Commodity(code=payload.code.strip().upper(), name=payload.name.strip(), default_bag_weight_kg=payload.default_bag_weight_kg)
    db.add(c)
    db.flush()
    write_audit_log(db, user=admin, action="COMMODITY_CREATED", entity_type="COMMODITY", entity_id=c.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": c.id, "code": c.code, "name": c.name, "default_bag_weight_kg": str(c.default_bag_weight_kg)}


@router.get("/contractors")
def list_contractors(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Contractor).filter(Contractor.is_active == True)
    allowed = contractor_ids(db, current_user)
    if allowed is not None:
        q = q.filter(Contractor.id.in_(allowed))
    rows = q.order_by(Contractor.name).all()
    return [
        {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "gstin": c.gstin,
            "pan": c.pan,
            "contact_person": c.contact_person,
            "contact_phone": c.contact_phone,
        }
        for c in rows
    ]


@router.post("/contractors", status_code=201)
def create_contractor(payload: ContractorCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.query(Contractor).filter(Contractor.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=409, detail="Contractor code already exists.")
    c = Contractor(
        code=payload.code.strip().upper(),
        name=payload.name.strip(),
        gstin=payload.gstin,
        pan=payload.pan,
        contact_person=payload.contact_person,
        contact_phone=payload.contact_phone,
        address=payload.address,
    )
    db.add(c)
    db.flush()
    write_audit_log(db, user=admin, action="CONTRACTOR_CREATED", entity_type="CONTRACTOR", entity_id=c.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": c.id, "code": c.code, "name": c.name}


@router.get("/activity-types")
def list_activity_types(category: str | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(HandlingActivityType).filter(HandlingActivityType.is_active == True)
    if category:
        q = q.filter(HandlingActivityType.category.in_([category.upper(), "BOTH"]))
    return [
        {
            "id": a.id,
            "code": a.code,
            "name": a.name,
            "name_hi": a.name_hi,
            "category": a.category,
            "is_composite": a.is_composite,
            "excludes_activity_codes": a.excludes_activity_codes or [],
            "default_billable": a.default_billable,
        }
        for a in q.order_by(HandlingActivityType.id).all()
    ]


@router.post("/activity-types", status_code=201)
def create_activity_type(payload: ActivityTypeCreate, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    code = payload.code.strip().upper()
    if db.query(HandlingActivityType).filter(HandlingActivityType.code == code).first():
        raise HTTPException(status_code=409, detail="Activity type code already exists.")
    a = HandlingActivityType(
        code=code,
        name=payload.name.strip(),
        name_hi=payload.name_hi,
        category=payload.category.upper(),
        is_composite=payload.is_composite,
        excludes_activity_codes=payload.excludes_activity_codes,
        default_billable=payload.default_billable,
    )
    db.add(a)
    db.flush()
    write_audit_log(db, user=admin, action="ACTIVITY_CREATED", entity_type="HANDLING_ACTIVITY", entity_id=a.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": a.id, "code": a.code, "name": a.name}


@router.get("/settings")
def list_settings(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [{"key": s.key, "value": s.value, "description": s.description} for s in db.query(AppSetting).all()]


@router.put("/settings/{key}")
def update_setting(key: str, payload: dict, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    s = db.query(AppSetting).filter(AppSetting.key == key).first()
    val = str(payload.get("value", ""))
    previous = {"value": s.value} if s else None
    if not s:
        s = AppSetting(key=key, value=val, description=payload.get("description"), updated_by_id=admin.id)
        db.add(s)
    else:
        s.value = val
        s.updated_by_id = admin.id
    write_audit_log(db, user=admin, action="SETTING_UPDATED", entity_type="SETTING", entity_id=key, previous_value=previous, updated_value={"value": val}, ip_address=get_client_ip(request))
    db.commit()
    return {"key": s.key, "value": s.value}
