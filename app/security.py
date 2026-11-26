"""Verifikasi token Supabase dari header Authorization: Bearer <accessToken>."""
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


# Cache singkat agar tidak menghubungi Supabase Auth di setiap permintaan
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
    except Exception:  # token tidak valid / kedaluwarsa / Supabase tidak terjangkau
        user = None
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "Sesi tidak valid atau sudah berakhir.")

    who = CurrentUser(id=str(user.id), email=user.email or "")
    if len(_cache) > 2000:
        _cache.clear()
    _cache[token] = (now + _TTL_SECONDS, who)
    return who
