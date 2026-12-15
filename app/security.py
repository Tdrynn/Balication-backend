import time
from dataclasses import dataclass
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.db import admin_db
from app.errors import ApiError

_bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str

_TTL_SECONDS = 30
_cache: dict[str, tuple[float, CurrentUser]] = {}

def current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> CurrentUser:
    if creds is None or not creds.credentials:
        raise ApiError(401, "UNAUTHORIZED", "Silakan masuk terlebih dahulu.")

    token = creds.credentials
    now = time.monotonic()
    hit = _cache.get(token)
    if hit and hit[0] > now:
        return hit[1]

    try:
        res = admin_db().auth.get_user(token)
        user = res.user if res else None
    except Exception:
        user = None
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "Sesi tidak valid atau sudah berakhir.")

    who = CurrentUser(id=str(user.id), email=user.email or "")
    if len(_cache) > 2000:
        _cache.clear()
    _cache[token] = (now + _TTL_SECONDS, who)
    return who

_admin_cache: dict[str, float] = {}

def require_admin(user: CurrentUser = Depends(current_user)) -> CurrentUser:
    now = time.monotonic()
    if _admin_cache.get(user.id, 0) > now:
        return user
    rows = admin_db().table("profiles").select("role").eq("id", user.id).limit(1).execute().data
    if not rows or rows[0]["role"] != "admin":
        _admin_cache.pop(user.id, None)
        raise ApiError(403, "FORBIDDEN", "Hanya admin yang boleh mengakses ini.")
    _admin_cache[user.id] = now + _TTL_SECONDS
    return user

def forget_admin(user_id: str) -> None:
    _admin_cache.pop(user_id, None)
