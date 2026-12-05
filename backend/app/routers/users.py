from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Role, UserLocation
from app.schemas import UserCreate, UserUpdate, AdminResetPasswordRequest
from app.security import require_admin, hash_password, get_client_ip
from app.services.audit import write_audit_log
from app.routers.auth import _serialize_user

router = APIRouter(prefix="/api/v1/users", tags=["User Management"])


@router.get("")
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.id.asc()).all()
    return [_serialize_user(u) for u in users]


@router.post("", status_code=201)
def create_user(
    payload: UserCreate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == payload.username.strip()).first():
        raise HTTPException(status_code=409, detail="Username already exists.")
    role = db.query(Role).filter(Role.code == payload.role_code.upper()).first()
    if not role:
        raise HTTPException(status_code=400, detail=f"Invalid role '{payload.role_code}'.")

    user = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.temporary_password),
        role_id=role.id,
        status="ACTIVE",
        must_change_password=True,
        module_permissions=payload.module_permissions,
    )
    db.add(user)
    db.flush()

    for loc in payload.locations:
        db.add(
            UserLocation(
                user_id=user.id,
                depot_id=loc.depot_id,
                railway_siding_id=loc.railway_siding_id,
                location_label=loc.location_label,
            )
        )

    write_audit_log(
        db,
        user=admin,
        action="USER_CREATED",
        entity_type="USER",
        entity_id=user.id,
        updated_value={"username": user.username, "role": role.code, "permissions": user.module_permissions},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.patch("/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    prev = {"status": user.status, "module_permissions": user.module_permissions, "full_name": user.full_name}
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.email is not None:
        user.email = payload.email
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.status is not None:
        if payload.status not in ("ACTIVE", "INACTIVE", "SUSPENDED"):
            raise HTTPException(status_code=400, detail="Invalid status.")
        user.status = payload.status
        user.session_version += 1
    if payload.module_permissions is not None:
        user.module_permissions = payload.module_permissions
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language
    location_changes = {}
    if payload.locations is not None:
        prev["locations"] = [{"depot_id": loc.depot_id, "railway_siding_id": loc.railway_siding_id}
                             for loc in user.locations]
        location_changes["locations"] = [{"depot_id": loc.depot_id, "railway_siding_id": loc.railway_siding_id}
                                         for loc in payload.locations]
        db.query(UserLocation).filter(UserLocation.user_id == user.id).delete()
        for loc in payload.locations:
            db.add(
                UserLocation(
                    user_id=user.id,
                    depot_id=loc.depot_id,
                    railway_siding_id=loc.railway_siding_id,
                    location_label=loc.location_label,
                )
            )

    write_audit_log(
        db,
        user=admin,
        action="USER_UPDATED",
        entity_type="USER",
        entity_id=user.id,
        previous_value=prev,
        updated_value={"status": user.status, "module_permissions": user.module_permissions, "full_name": user.full_name, **location_changes},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.post("/{user_id}/reset-password")
def reset_user_password(
    user_id: int,
    payload: AdminResetPasswordRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    user.password_hash = hash_password(payload.new_temporary_password)
    user.must_change_password = payload.must_change_password
    write_audit_log(
        db,
        user=admin,
        action="PASSWORD_RESET_BY_ADMIN",
        entity_type="USER",
        entity_id=user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": f"Temporary password reset for {user.username}."}
