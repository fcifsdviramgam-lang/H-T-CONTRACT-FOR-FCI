import time
import hashlib
import hmac
from collections import OrderedDict, deque
from datetime import datetime, timedelta
from typing import Optional, List
import bcrypt
import jwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.config import get_settings
from app.database import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)

# In-memory sliding window rate limiter keyed by (ip, username)
_login_attempts: dict[str, deque] = OrderedDict()
_MAX_LOGIN_IDENTITIES = 10000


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
    now = time.monotonic()
    window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    dq = _login_attempts.get(key, deque())
    while dq and now - dq[0] > window:
        dq.popleft()
    if len(dq) >= settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please wait before trying again.",
        )


def record_failed_login(key: str) -> None:
    if key not in _login_attempts:
        if len(_login_attempts) >= _MAX_LOGIN_IDENTITIES:
            _login_attempts.pop(next(iter(_login_attempts)))
        _login_attempts[key] = deque()
    dq = _login_attempts[key]
    dq.append(time.monotonic())
    while len(dq) > get_settings().LOGIN_RATE_LIMIT_MAX_ATTEMPTS:
        dq.popleft()


def clear_login_attempts(key: str) -> None:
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
        "pwd": hmac.new(settings.SECRET_KEY.encode(), user.password_hash.encode(), hashlib.sha256).hexdigest(),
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
    expected = hmac.new(settings.SECRET_KEY.encode(), user.password_hash.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(str(payload.get("pwd", "")), expected):
        raise HTTPException(status_code=401, detail="Password changed. Please sign in again.")
    if user.must_change_password and request.url.path not in ("/api/v1/auth/me", "/api/v1/auth/change-password"):
        raise HTTPException(status_code=403, detail="Change your temporary password before using operational modules.")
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
        enforce_module_access(current_user, module_code)
        return current_user

    return _dep


def enforce_module_access(user: User, module_code: str) -> None:
    if user.role and user.role.code == "ADMIN":
        return
    if module_code not in (user.module_permissions or []):
        raise HTTPException(status_code=403, detail=f"You do not have permission for module '{module_code}'.")


def require_any_module_permission(*module_codes):
    def dependency(user: User = Depends(get_current_user)):
        if user.role and user.role.code == "ADMIN":
            return user
        if not set(module_codes).intersection(user.module_permissions or []):
            raise HTTPException(status_code=403, detail="Operational lookup permission is required.")
        return user
    return dependency


def enforce_operation_access(user: User, operation) -> None:
    enforce_depot_access(user, operation.depot_id)
    enforce_module_access(user, operation.operation_kind.lower())


def get_allowed_depot_ids(user: User) -> Optional[List[int]]:
    """Returns None for Admin (unrestricted), or list of assigned depot IDs for Field User."""
    if user.role and user.role.code == "ADMIN":
        return None
    depot_ids = {loc.depot_id or (loc.railway_siding.depot_id if loc.railway_siding else None) for loc in (user.locations or [])}
    return sorted(d for d in depot_ids if d is not None)


def enforce_depot_access(user: User, depot_id: int) -> None:
    allowed = get_allowed_depot_ids(user)
    if allowed is not None and depot_id not in allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not assigned to this depot/location.",
        )


def get_client_ip(request: Request) -> str:
    # Proxy headers are interpreted by the server's configured trusted proxy layer.
    # Do not let a caller choose its rate-limit identity with an arbitrary header.
    return request.client.host if request.client else "unknown"
