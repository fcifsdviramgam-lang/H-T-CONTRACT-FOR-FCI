from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuditLog, User
from app.security import require_admin

router = APIRouter(prefix="/api/v1/audit", tags=["Audit Trail"])


@router.get("")
def list_audit_logs(
    entity_type: str | None = None,
    action: str | None = None,
    username: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if entity_type:
        q = q.filter(AuditLog.entity_type == entity_type.upper())
    if action:
        q = q.filter(AuditLog.action.ilike(f"%{action}%"))
    if username:
        q = q.filter(AuditLog.username == username)
    rows = q.order_by(AuditLog.id.desc()).limit(min(limit, 500)).all()
    return [
        {
            "id": a.id,
            "username": a.username,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "previous_value": a.previous_value,
            "updated_value": a.updated_value,
            "reason": a.reason,
            "ip_address": a.ip_address,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]
