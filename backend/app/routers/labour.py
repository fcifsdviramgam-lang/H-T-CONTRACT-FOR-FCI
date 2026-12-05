from datetime import datetime, date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    Labourer,
    LabourGang,
    GangMember,
    LabourAttendance,
    HandlingTransaction,
    HandlingActivityType,
    User,
)
from app.schemas import LabourerCreate, GangCreate, GangMemberTransfer, AttendanceEntry, BulkAttendanceRequest
from app.security import get_current_user, get_client_ip
from app.services.audit import write_audit_log
from app.security import get_allowed_contractor_ids, enforce_contractor_access, enforce_depot_access, get_allowed_depot_ids, require_module_permission

router = APIRouter(prefix="/api/v1/labour", tags=["Labour & Gang Management"])


@router.get("/labourers")
def list_labourers(gang_id: int | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Labourer).filter(Labourer.is_active == True)
    allowed = get_allowed_contractor_ids(db, current_user)
    if allowed is not None:
        q = q.filter(Labourer.contractor_id.in_(allowed))
    if gang_id:
        q = q.filter(Labourer.current_gang_id == gang_id)
    return [
        {
            "id": l.id,
            "labour_code": l.labour_code,
            "full_name": l.full_name,
            "contractor_id": l.contractor_id,
            "mobile_number": l.mobile_number,
            "category": l.category,
            "joining_date": l.joining_date.isoformat() if l.joining_date else None,
            "current_gang_id": l.current_gang_id,
            "is_active": l.is_active,
        }
        for l in q.order_by(Labourer.full_name).all()
    ]


@router.post("/labourers", status_code=201)
def create_labourer(payload: LabourerCreate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_module_permission('labour')(current_user)
    enforce_contractor_access(db, current_user, payload.contractor_id)
    code = payload.labour_code.strip().upper()
    if db.query(Labourer).filter(Labourer.labour_code == code).first():
        raise HTTPException(status_code=409, detail="Labour ID already exists.")
    l = Labourer(
        labour_code=code,
        full_name=payload.full_name.strip(),
        contractor_id=payload.contractor_id,
        mobile_number=payload.mobile_number,
        category=payload.category,
        joining_date=payload.joining_date,
        current_gang_id=payload.current_gang_id,
        remarks=payload.remarks,
    )
    db.add(l)
    db.flush()
    if payload.current_gang_id:
        db.add(GangMember(gang_id=payload.current_gang_id, labourer_id=l.id))
        gang = db.query(LabourGang).filter(LabourGang.id == payload.current_gang_id).first()
        if gang:
            gang.total_labour_count = (
                db.query(func.count(GangMember.id))
                .filter(GangMember.gang_id == gang.id, GangMember.effective_to.is_(None))
                .scalar()
                or 0
            )
    write_audit_log(db, user=current_user, action="LABOURER_CREATED", entity_type="LABOURER", entity_id=l.id, updated_value={"labour_code": l.labour_code, "full_name": l.full_name}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": l.id, "labour_code": l.labour_code, "full_name": l.full_name}


@router.get("/gangs")
def list_gangs(availability_status: str | None = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(LabourGang).filter(LabourGang.is_active == True)
    allowed = get_allowed_contractor_ids(db, current_user)
    depots = get_allowed_depot_ids(current_user)
    if allowed is not None:
        from sqlalchemy import or_
        q = q.filter(LabourGang.contractor_id.in_(allowed), or_(LabourGang.assigned_depot_id.is_(None), LabourGang.assigned_depot_id.in_(depots)))
    if availability_status:
        q = q.filter(LabourGang.availability_status == availability_status.upper())
    return [
        {
            "id": g.id,
            "gang_code": g.gang_code,
            "gang_name": g.gang_name,
            "gang_leader_name": g.gang_leader_name,
            "contractor_id": g.contractor_id,
            "contractor_name": g.contractor.name if g.contractor else None,
            "assigned_depot_id": g.assigned_depot_id,
            "assigned_siding_id": g.assigned_siding_id,
            "total_labour_count": g.total_labour_count,
            "availability_status": g.availability_status,
            "allow_subgroup_split": g.allow_subgroup_split,
        }
        for g in q.order_by(LabourGang.gang_code).all()
    ]


@router.post("/gangs", status_code=201)
def create_gang(payload: GangCreate, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_module_permission('labour')(current_user)
    enforce_contractor_access(db, current_user, payload.contractor_id)
    if payload.assigned_depot_id is not None:
        enforce_depot_access(current_user, payload.assigned_depot_id)
    code = payload.gang_code.strip().upper()
    if db.query(LabourGang).filter(LabourGang.gang_code == code).first():
        raise HTTPException(status_code=409, detail="Gang code already exists.")
    g = LabourGang(
        gang_code=code,
        gang_name=payload.gang_name.strip(),
        gang_leader_name=payload.gang_leader_name,
        contractor_id=payload.contractor_id,
        assigned_depot_id=payload.assigned_depot_id,
        assigned_siding_id=payload.assigned_siding_id,
        total_labour_count=payload.total_labour_count,
        allow_subgroup_split=payload.allow_subgroup_split,
    )
    db.add(g)
    db.flush()
    write_audit_log(db, user=current_user, action="GANG_CREATED", entity_type="LABOUR_GANG", entity_id=g.id, updated_value={"gang_code": g.gang_code, "gang_name": g.gang_name}, ip_address=get_client_ip(request))
    db.commit()
    return {"id": g.id, "gang_code": g.gang_code, "gang_name": g.gang_name, "availability_status": g.availability_status}


@router.post("/gangs/transfer")
def transfer_labourer_gang(payload: GangMemberTransfer, request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Transfers a labourer between gangs while preserving historical membership records."""
    lab = db.query(Labourer).filter(Labourer.id == payload.labourer_id).first()
    target = db.query(LabourGang).filter(LabourGang.id == payload.target_gang_id).first()
    if not lab or not target:
        raise HTTPException(status_code=404, detail="Labourer or target gang not found.")
    require_module_permission('labour')(current_user)
    enforce_contractor_access(db, current_user, lab.contractor_id)
    enforce_contractor_access(db, current_user, target.contractor_id)
    if lab.contractor_id != target.contractor_id:
        raise HTTPException(400, 'Gang membership must stay within the same contractor.')
    if target.assigned_depot_id is not None:
        enforce_depot_access(current_user, target.assigned_depot_id)

    now = datetime.utcnow()
    old_gang_id = lab.current_gang_id
    active_memberships = db.query(GangMember).filter(GangMember.labourer_id == lab.id, GangMember.effective_to.is_(None)).all()
    for m in active_memberships:
        m.effective_to = now

    db.add(
        GangMember(
            gang_id=target.id,
            labourer_id=lab.id,
            effective_from=now,
            is_temporary_transfer=payload.is_temporary_transfer,
            remarks=payload.remarks,
        )
    )
    lab.current_gang_id = target.id
    db.flush()

    for gid in {old_gang_id, target.id}:
        if gid:
            g = db.query(LabourGang).filter(LabourGang.id == gid).first()
            if g:
                g.total_labour_count = (
                    db.query(func.count(GangMember.id))
                    .filter(GangMember.gang_id == g.id, GangMember.effective_to.is_(None))
                    .scalar()
                    or 0
                )

    write_audit_log(
        db,
        user=current_user,
        action="LABOURER_TRANSFERRED",
        entity_type="GANG_MEMBER",
        entity_id=lab.id,
        previous_value={"gang_id": old_gang_id},
        updated_value={"gang_id": target.id, "temporary": payload.is_temporary_transfer},
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Transferred {lab.full_name} to gang {target.gang_code}."}


@router.post("/attendance", status_code=201)
def mark_attendance(payload: AttendanceEntry, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_module_permission('labour')(current_user)
    labourer = db.get(Labourer, payload.labourer_id)
    if not labourer:
        raise HTTPException(404, 'Labourer not found.')
    enforce_contractor_access(db, current_user, labourer.contractor_id)
    existing = (
        db.query(LabourAttendance)
        .filter(
            LabourAttendance.attendance_date == payload.attendance_date,
            LabourAttendance.shift == payload.shift.upper(),
            LabourAttendance.labourer_id == payload.labourer_id,
        )
        .first()
    )
    if existing:
        existing.status = payload.status.upper()
        existing.in_time = payload.in_time
        existing.out_time = payload.out_time
        existing.overtime_hours = payload.overtime_hours
        existing.remarks = payload.remarks
        db.commit()
        return {"id": existing.id, "updated": True}

    att = LabourAttendance(
        attendance_date=payload.attendance_date,
        shift=payload.shift.upper(),
        labourer_id=payload.labourer_id,
        gang_id=payload.gang_id,
        status=payload.status.upper(),
        in_time=payload.in_time,
        out_time=payload.out_time,
        overtime_hours=payload.overtime_hours,
        remarks=payload.remarks,
        marked_by_id=current_user.id,
    )
    db.add(att)
    db.commit()
    return {"id": att.id, "updated": False}


@router.post("/attendance/bulk", status_code=201)
def mark_bulk_gang_attendance(payload: BulkAttendanceRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_module_permission('labour')(current_user)
    gang = db.get(LabourGang, payload.gang_id)
    if not gang:
        raise HTTPException(404, 'Gang not found.')
    enforce_contractor_access(db, current_user, gang.contractor_id)
    if gang.assigned_depot_id is not None:
        enforce_depot_access(current_user, gang.assigned_depot_id)
    labourers = db.query(Labourer).filter(Labourer.current_gang_id == payload.gang_id, Labourer.is_active == True).all()
    count = 0
    for lab in labourers:
        existing = (
            db.query(LabourAttendance)
            .filter(
                LabourAttendance.attendance_date == payload.attendance_date,
                LabourAttendance.shift == payload.shift.upper(),
                LabourAttendance.labourer_id == lab.id,
            )
            .first()
        )
        if existing:
            existing.status = payload.status.upper()
            existing.in_time = payload.in_time
            existing.out_time = payload.out_time
        else:
            db.add(
                LabourAttendance(
                    attendance_date=payload.attendance_date,
                    shift=payload.shift.upper(),
                    labourer_id=lab.id,
                    gang_id=payload.gang_id,
                    status=payload.status.upper(),
                    in_time=payload.in_time,
                    out_time=payload.out_time,
                    remarks=payload.remarks,
                    marked_by_id=current_user.id,
                )
            )
        count += 1
    db.commit()
    return {"gang_id": payload.gang_id, "marked_count": count, "status": payload.status.upper()}


@router.get("/productivity")
def gang_productivity(
    date_from: date | None = None,
    date_to: date | None = None,
    gang_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(HandlingTransaction).filter(
        HandlingTransaction.gang_id.isnot(None),
        HandlingTransaction.approval_status != "CANCELLED",
    )
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None:
        q = q.filter(HandlingTransaction.depot_id.in_(allowed))
    if date_from:
        q = q.filter(HandlingTransaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(HandlingTransaction.transaction_date <= date_to)
    if gang_id:
        q = q.filter(HandlingTransaction.gang_id == gang_id)

    txns = q.all()
    stats: dict[int, dict] = {}
    for t in txns:
        gid = t.gang_id
        if gid not in stats:
            g = db.query(LabourGang).filter(LabourGang.id == gid).first()
            stats[gid] = {
                "gang_id": gid,
                "gang_code": g.gang_code if g else str(gid),
                "gang_name": g.gang_name if g else "",
                "default_labour_count": g.total_labour_count if g else 0,
                "total_bags_handled": 0,
                "activity_wise_bags": {},
                "wagons": set(),
                "trucks": set(),
                "total_working_hours": Decimal("0.00"),
                "max_labour_count": 0,
            }
        s = stats[gid]
        s["total_bags_handled"] += int(t.actual_bags)
        act_name = t.activity_type.name if t.activity_type else str(t.activity_type_id)
        s["activity_wise_bags"][act_name] = s["activity_wise_bags"].get(act_name, 0) + int(t.actual_bags)
        if t.wagon_id:
            s["wagons"].add(t.wagon_id)
        if t.truck_id:
            s["trucks"].add(t.truck_id)
        if t.labour_count > s["max_labour_count"]:
            s["max_labour_count"] = t.labour_count
        if t.start_time and t.end_time and t.end_time > t.start_time:
            hrs = Decimal(str((t.end_time - t.start_time).total_seconds())) / Decimal("3600")
            s["total_working_hours"] += hrs

    results = []
    for s in stats.values():
        hrs = s["total_working_hours"].quantize(Decimal("0.01"))
        bags = s["total_bags_handled"]
        l_cnt = s["max_labour_count"] or s["default_labour_count"] or 1
        bags_per_hr = (Decimal(bags) / hrs).quantize(Decimal("0.01")) if hrs > 0 else Decimal("0.00")
        avg_per_lab = (Decimal(bags) / Decimal(l_cnt)).quantize(Decimal("0.01"))
        results.append({
            "gang_id": s["gang_id"],
            "gang_code": s["gang_code"],
            "gang_name": s["gang_name"],
            "total_bags_handled": bags,
            "activity_wise_bags": s["activity_wise_bags"],
            "wagons_handled": len(s["wagons"]),
            "trucks_handled": len(s["trucks"]),
            "total_working_hours": str(hrs),
            "bags_per_hour": str(bags_per_hr),
            "avg_productivity_per_labourer": str(avg_per_lab),
            "wage_disclaimer": "Productivity metrics are for operational monitoring only and do not automatically determine statutory/contractual labour wages.",
        })
    return results
