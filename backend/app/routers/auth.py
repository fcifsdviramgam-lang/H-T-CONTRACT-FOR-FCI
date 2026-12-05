from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, ChangePasswordRequest
from app.security import (
    verify_password,
    hash_password,
    create_access_token,
    get_current_user,
    check_login_rate_limit,
    record_failed_login,
    clear_login_attempts,
    get_client_ip,
)
from app.services.audit import write_audit_log

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role.code if user.role else "FIELD_USER",
        "role_name": user.role.name if user.role else "Field User",
        "status": user.status,
        "must_change_password": user.must_change_password,
        "module_permissions": user.module_permissions or [],
        "preferred_language": user.preferred_language,
        "locations": [
            {
                "id": loc.id,
                "depot_id": loc.depot_id,
                "depot_name": loc.depot.name if loc.depot else None,
                "railway_siding_id": loc.railway_siding_id,
                "siding_name": loc.railway_siding.name if loc.railway_siding else None,
                "location_label": loc.location_label,
            }
            for loc in (user.locations or [])
        ],
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = get_client_ip(request)
    rate_key = f"{ip}:{payload.username.strip().lower()}"
    check_login_rate_limit(rate_key)

    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        write_audit_log(
            db,
            user=user,
            action="LOGIN_FAILED",
            entity_type="AUTH",
            entity_id=payload.username,
            reason="Invalid credentials",
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    if user.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"User account is {user.status.lower()}. Contact Administrator.",
        )

    clear_login_attempts(rate_key)
    user.last_login_at = datetime.utcnow()
    token = create_access_token(user)
    write_audit_log(
        db,
        user=user,
        action="USER_LOGIN",
        entity_type="AUTH",
        entity_id=user.id,
        ip_address=ip,
    )
    db.commit()
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(user)}


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.post('/logout')
def logout(request: Request, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    current_user.session_version += 1
    write_audit_log(db, user=current_user, action='USER_LOGOUT', entity_type='AUTH', entity_id=current_user.id,
                    ip_address=get_client_ip(request))
    db.commit()
    return {'message': 'All sessions signed out.'}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    write_audit_log(
        db,
        user=current_user,
        action="PASSWORD_CHANGED",
        entity_type="USER",
        entity_id=current_user.id,
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"message": "Password updated successfully.", "access_token": create_access_token(current_user), "token_type": "bearer"}
