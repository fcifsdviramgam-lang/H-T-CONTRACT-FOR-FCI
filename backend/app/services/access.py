from fastapi import HTTPException
from sqlalchemy import or_, false
from app.models import Operation, Contract, LabourGang
from app.security import get_allowed_depot_ids


def operation_scope(db, user):
    query = db.query(Operation)
    allowed = get_allowed_depot_ids(user)
    if allowed is not None:
        query = query.filter(Operation.depot_id.in_(allowed))
    return query


def contractor_ids(db, user):
    allowed = get_allowed_depot_ids(user)
    if allowed is None:
        return None
    if not allowed:
        return []
    return [row[0] for row in db.query(Contract.contractor_id).filter(or_(Contract.depot_id.in_(allowed), Contract.depot_id.is_(None))).distinct()]


def enforce_contractor_access(db, user, contractor_id):
    allowed = contractor_ids(db, user)
    if allowed is not None and contractor_id not in allowed:
        raise HTTPException(status_code=403, detail="Contractor is outside your assigned operational locations.")


def gang_scope(db, user):
    query = db.query(LabourGang)
    allowed = get_allowed_depot_ids(user)
    if allowed is not None:
        query = query.filter(LabourGang.contractor_id.in_(contractor_ids(db, user)),
            or_(LabourGang.assigned_depot_id.in_(allowed), LabourGang.assigned_depot_id.is_(None)) if allowed else false())
    return query


def require_gang_access(db, user, gang_id):
    gang = gang_scope(db, user).filter(LabourGang.id == gang_id).first()
    if not gang:
        raise HTTPException(status_code=403, detail="Labour gang is outside your assigned location.")
    if not gang.is_active:
        raise HTTPException(status_code=400, detail="Labour gang is inactive.")
    return gang
