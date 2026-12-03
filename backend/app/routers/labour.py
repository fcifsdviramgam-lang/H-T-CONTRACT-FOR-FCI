from datetime import datetime, date
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database import get_db, protect_writes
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
from app.security import get_current_user, require_module_permission, require_any_module_permission, get_client_ip, enforce_depot_access, get_allowed_depot_ids
from app.services.audit import write_audit_log
from app.services.access import gang_scope, require_gang_access, enforce_contractor_access, contractor_ids, operation_scope
from app.models import Operation

router = APIRouter(dependencies=[Depends(protect_writes)], prefix="/api/v1/labour", tags=["Labour & Gang Management"])


@router.get("/labourers")
def list_labourers(gang_id: int | None = None, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    q = db.query(Labourer).filter(Labourer.is_active == True)
    allowed = contractor_ids(db, current_user)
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
def create_labourer(payload: LabourerCreate, request: Request, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    enforce_contractor_access(db, current_user, payload.contractor_id)
    if payload.current_gang_id:
        gang = require_gang_access(db, current_user, payload.current_gang_id)
        if gang.contractor_id != payload.contractor_id:
            raise HTTPException(status_code=400, detail="Labourer and gang contractors do not match.")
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
def list_gangs(availability_status: str | None = None, current_user: User = Depends(require_any_module_permission("labour", "receipt", "issue")), db: Session = Depends(get_db)):
    q = gang_scope(db, current_user).filter(LabourGang.is_active == True)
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
def create_gang(payload: GangCreate, request: Request, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    enforce_contractor_access(db, current_user, payload.contractor_id)
    allowed = get_allowed_depot_ids(current_user)
    if allowed is not None and payload.assigned_depot_id is None:
        if len(allowed) != 1:
            raise HTTPException(status_code=400, detail="Select an assigned depot for this gang.")
        payload.assigned_depot_id = allowed[0]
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
def transfer_labourer_gang(payload: GangMemberTransfer, request: Request, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    """Transfers a labourer between gangs while preserving historical membership records."""
    lab = db.query(Labourer).filter(Labourer.id == payload.labourer_id).first()
    target = db.query(LabourGang).filter(LabourGang.id == payload.target_gang_id).first()
    if not lab or not target:
        raise HTTPException(status_code=404, detail="Labourer or target gang not found.")

    enforce_contractor_access(db, current_user, lab.contractor_id)
    require_gang_access(db, current_user, target.id)
    if lab.current_gang_id:
        require_gang_access(db, current_user, lab.current_gang_id)
    if lab.contractor_id != target.contractor_id:
        raise HTTPException(status_code=400, detail="Labourer and target gang contractors do not match.")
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
def mark_attendance(payload: AttendanceEntry, request: Request, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    lab = db.get(Labourer, payload.labourer_id)
    if not lab or not lab.is_active:
        raise HTTPException(status_code=404, detail="Active labourer not found.")
    enforce_contractor_access(db, current_user, lab.contractor_id)
    if payload.gang_id:
        gang = require_gang_access(db, current_user, payload.gang_id)
        if lab.current_gang_id != gang.id:
            raise HTTPException(status_code=400, detail="Labourer is not a member of the selected gang.")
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
        previous = {"status": existing.status, "in_time": existing.in_time, "out_time": existing.out_time, "overtime_hours": existing.overtime_hours}
        existing.status = payload.status.upper()
        existing.in_time = payload.in_time
        existing.out_time = payload.out_time
        existing.overtime_hours = payload.overtime_hours
        existing.remarks = payload.remarks
        existing.marked_by_id = current_user.id
        write_audit_log(db, user=current_user, action="ATTENDANCE_UPDATED", entity_type="LABOUR_ATTENDANCE", entity_id=existing.id, previous_value=previous, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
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
    db.flush()
    write_audit_log(db, user=current_user, action="ATTENDANCE_CREATED", entity_type="LABOUR_ATTENDANCE", entity_id=att.id, updated_value=payload.model_dump(), ip_address=get_client_ip(request))
    db.commit()
    return {"id": att.id, "updated": False}


@router.post("/attendance/bulk", status_code=201)
def mark_bulk_gang_attendance(payload: BulkAttendanceRequest, request: Request, current_user: User = Depends(require_module_permission("labour")), db: Session = Depends(get_db)):
    require_gang_access(db, current_user, payload.gang_id)
    labourers = db.query(Labourer).filter(Labourer.current_gang_id == payload.gang_id, Labourer.is_active == True).all()
    previous = []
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
            previous.append({"labourer_id": lab.id, "status": existing.status, "in_time": existing.in_time, "out_time": existing.out_time})
            existing.status = payload.status.upper()
            existing.in_time = payload.in_time
            existing.out_time = payload.out_time
            existing.remarks = payload.remarks
            existing.marked_by_id = current_user.id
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
    write_audit_log(db, user=current_user, action="GANG_ATTENDANCE_MARKED", entity_type="LABOUR_GANG", entity_id=payload.gang_id, previous_value={"entries": previous}, updated_value={**payload.model_dump(), "marked_count": count}, ip_address=get_client_ip(request))
    db.commit()
    return {"gang_id": payload.gang_id, "marked_count": count, "status": payload.status.upper()}


@router.get("/productivity")
def gang_productivity(
    date_from: date | None = None,
    date_to: date | None = None,
    gang_id: int | None = None,
    current_user: User = Depends(require_module_permission("labour")),
    db: Session = Depends(get_db),
):
    q = db.query(HandlingTransaction).filter(
        HandlingTransaction.gang_id.isnot(None),
        HandlingTransaction.approval_status != "CANCELLED",
    )
    q = q.filter(HandlingTransaction.operation_id.in_(operation_scope(db, current_user).filter(Operation.status != "CANCELLED").with_entities(Operation.id)))
    if date_from:
        q = q.filter(HandlingTransaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(HandlingTransaction.transaction_date <= date_to)
    if gang_id:
        q = q.filter(HandlingTransaction.gang_id == gang_id)

    # Aggregate quantities in SQL instead of materializing every transaction and
    # fetching its gang/activity separately. Shared time intervals count once.
    summaries = q.with_entities(HandlingTransaction.gang_id, func.sum(HandlingTransaction.actual_bags),
        func.count(func.distinct(HandlingTransaction.wagon_id)), func.count(func.distinct(HandlingTransaction.truck_id)),
        func.max(HandlingTransaction.labour_count)).group_by(HandlingTransaction.gang_id).all()
    if not summaries:
        return []
    gangs = {g.id: g for g in db.query(LabourGang).filter(LabourGang.id.in_([s[0] for s in summaries])).all()}
    activities = {}
    for gid, name, bags in q.join(HandlingActivityType, HandlingActivityType.id == HandlingTransaction.activity_type_id).with_entities(
        HandlingTransaction.gang_id, HandlingActivityType.name, func.sum(HandlingTransaction.actual_bags)
    ).group_by(HandlingTransaction.gang_id, HandlingActivityType.name).all():
        activities.setdefault(gid, {})[name] = int(bags)
    intervals = {}
    for gid, start, end in q.filter(HandlingTransaction.start_time.isnot(None), HandlingTransaction.end_time > HandlingTransaction.start_time).with_entities(
        HandlingTransaction.gang_id, HandlingTransaction.start_time, HandlingTransaction.end_time
    ).distinct().order_by(HandlingTransaction.gang_id, HandlingTransaction.start_time).all():
        merged = intervals.setdefault(gid, [])
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    results = []
    for gid, bags, wagons, trucks, labour_count in summaries:
        g = gangs.get(gid)
        elapsed = sum((Decimal(str((end-start).total_seconds())) for start,end in intervals.get(gid, [])), Decimal(0)) / Decimal(3600)
        hrs = elapsed.quantize(Decimal('0.01'))
        l_cnt = labour_count or (g.total_labour_count if g else 0) or 1
        results.append({
            'gang_id': gid, 'gang_code': g.gang_code if g else str(gid), 'gang_name': g.gang_name if g else '',
            'total_bags_handled': int(bags), 'activity_wise_bags': activities.get(gid, {}),
            'wagons_handled': wagons, 'trucks_handled': trucks, 'total_working_hours': str(hrs),
            'bags_per_hour': str((Decimal(bags)/elapsed).quantize(Decimal('0.01')) if elapsed > 0 else Decimal('0.00')),
            'avg_productivity_per_labourer': str((Decimal(bags)/Decimal(l_cnt)).quantize(Decimal('0.01'))),
            'wage_disclaimer': 'Productivity metrics are for operational monitoring only and do not automatically determine statutory/contractual labour wages.',
        })
    return results
