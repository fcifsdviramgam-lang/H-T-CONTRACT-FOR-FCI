import time
import hashlib
import hmac
from threading import Lock
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Optional, List
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.models import Contract, Operation, RailwayRake, RailwayWagon, TruckTrip, User
from sqlalchemy import or_

bearer_scheme = HTTPBearer(auto_error=False)

# In-memory sliding window rate limiter keyed by (ip, username)
_login_attempts: dict[str, deque] = defaultdict(deque)
_login_lock = Lock()


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def check_login_rate_limit(key: str) -> None:
    settings = get_settings()
    now = time.time()
    window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    with _login_lock:
        dq = _login_attempts[key]
        while dq and now - dq[0] > window:
            dq.popleft()
        if len(dq) >= settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Please wait before trying again.",
            )
        # Reserve the attempt before hashing so parallel requests cannot all pass the check.
        dq.append(now)
        while len(_login_attempts) > 10000:
            _login_attempts.pop(next(iter(_login_attempts)))


def record_failed_login(key: str) -> None:
    _login_attempts[key].append(time.time())


def clear_login_attempts(key: str) -> None:
    with _login_lock:
        _login_attempts.pop(key, None)


def create_access_token(user: User) -> str:
    settings = get_settings()
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role.code if user.role else "FIELD_USER",
        "exp": expire,
        "iat": datetime.utcnow(),
        # Changing/resetting the stored password immediately invalidates older sessions.
        # Do not put the password hash itself in a publicly readable JWT payload.
        "pwd": hmac.new(settings.SECRET_KEY.encode(), user.password_hash.encode(), hashlib.sha256).hexdigest(),
        "sv": user.session_version,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        user_id = int(payload.get("sub", "0"))
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    if user.status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {user.status.lower()}. Contact Administrator.",
        )
    fingerprint = hmac.new(settings.SECRET_KEY.encode(), user.password_hash.encode(), hashlib.sha256).hexdigest()
    if payload.get('sv') != user.session_version or not isinstance(payload.get("pwd"), str) or not hmac.compare_digest(payload["pwd"], fingerprint):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    if user.must_change_password and request.url.path not in ('/api/v1/auth/me', '/api/v1/auth/change-password', '/api/v1/auth/logout'):
        raise HTTPException(403, 'Change your temporary password before using the application.')
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.role or current_user.role.code != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator authorization required.",
        )
    return current_user


def require_module_permission(module_code: str):
    def _dep(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role and current_user.role.code == "ADMIN":
            return current_user
        perms: List[str] = current_user.module_permissions or []
        if module_code not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You do not have permission for module '{module_code}'.",
            )
        return current_user

    return _dep


def get_allowed_depot_ids(user: User) -> Optional[List[int]]:
    """Returns None for Admin (unrestricted), or list of assigned depot IDs for Field User."""
    if user.role and user.role.code == "ADMIN":
        return None
    depot_ids = set()
    for loc in user.locations or []:
        if loc.depot_id is not None:
            depot_ids.add(loc.depot_id)
        elif loc.railway_siding and loc.railway_siding.depot_id is not None:
            depot_ids.add(loc.railway_siding.depot_id)
    return sorted(depot_ids)


def enforce_depot_access(user: User, depot_id: int) -> None:
    allowed = get_allowed_depot_ids(user)
    if allowed is not None and depot_id not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not assigned to this depot/location.",
        )


def get_allowed_contractor_ids(db: Session, user: User):
    depots = get_allowed_depot_ids(user)
    if depots is None:
        return None
    if not depots:
        return []
    return [row[0] for row in db.query(Contract.contractor_id).filter(
        or_(Contract.depot_id.in_(depots), Contract.depot_id.is_(None))).distinct()]


def enforce_contractor_access(db: Session, user: User, contractor_id: int):
    allowed = get_allowed_contractor_ids(db, user)
    if allowed is not None and contractor_id not in allowed:
        raise HTTPException(403, 'This contractor is outside your assigned locations.')


def get_client_ip(request: Request) -> str:
    # Uvicorn resolves trusted proxy headers. Raw client-supplied headers are not proof of identity.
    return request.client.host if request.client else "unknown"


def enforce_operation_access(user: User, operation: Operation) -> None:
    enforce_depot_access(user, operation.depot_id)
    if get_allowed_depot_ids(user) is not None:
        if operation.operation_kind.lower() not in (user.module_permissions or []):
            raise HTTPException(403, "You do not have permission for this operation module.")
        creator = operation.created_by
        if not creator or not creator.role or creator.role.code != "ADMIN":
            raise HTTPException(403, "Field users can work only on operations created by an administrator.")


def enforce_operation_links(db: Session, operation: Operation, *, wagon_ids=(), rake_id=None, truck_trip_id=None) -> None:
    """A permitted operation must not be used to change another movement's records."""
    links = [(RailwayWagon, wagon_id, "wagon") for wagon_id in set(wagon_ids)]
    if rake_id is not None:
        links.append((RailwayRake, rake_id, "rake"))
    if truck_trip_id is not None:
        links.append((TruckTrip, truck_trip_id, "truck trip"))
    for model, record_id, label in links:
        record = db.get(model, record_id)
        if not record or record.operation_id != operation.id:
            raise HTTPException(400, f"Select a {label} belonging to this operation.")
