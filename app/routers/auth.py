"""POST /auth/register, /auth/login, /auth/refresh, /auth/logout (memakai Supabase Auth)."""
from typing import Any

from fastapi import APIRouter, Response

from app.db import admin_db, anon_client
from app.errors import ApiError
from app.schemas import LoginIn, RefreshIn, RegisterIn

router = APIRouter(prefix="/auth", tags=["auth"])


def _message(exc: Exception) -> str:
    return (getattr(exc, "message", None) or str(exc)).lower()


def _map_auth_error(exc: Exception) -> ApiError:
    import traceback; traceback.print_exception(exc)
    msg = _message(exc)
    if "already registered" in msg or "already been registered" in msg or "user_already_exists" in msg:
        return ApiError(409, "EMAIL_TAKEN", "Email sudah terdaftar.")
    if "invalid login" in msg or "invalid credentials" in msg:
        return ApiError(401, "INVALID_CREDENTIALS", "Email atau password salah.")
    if "not confirmed" in msg:
        return ApiError(403, "EMAIL_NOT_CONFIRMED", "Email belum dikonfirmasi. Cek kotak masuk Anda.")
    if "rate limit" in msg or "too many" in msg:
        return ApiError(429, "RATE_LIMITED", "Terlalu banyak percobaan. Coba lagi nanti.")
    if "password" in msg:
        return ApiError(422, "VALIDATION", "Password tidak memenuhi syarat.")
    if "refresh token" in msg or "jwt" in msg:
        return ApiError(401, "UNAUTHORIZED", "Sesi sudah berakhir. Silakan masuk lagi.")
    return ApiError(400, "AUTH_ERROR", "Permintaan autentikasi gagal.")


def _profile(user_id: str) -> dict[str, Any]:
    rows = admin_db().table("profiles").select("name, avatar").eq("id", user_id).limit(1).execute().data
    return rows[0] if rows else {"name": "", "avatar": None}


def _payload(session: Any, user: Any) -> dict[str, Any]:
    profile = _profile(str(user.id))
    return {
        "user": {
            "id": str(user.id),
            "name": profile["name"],
            "email": user.email,
            "avatar": profile["avatar"],
        },
        "accessToken": session.access_token,
        "refreshToken": session.refresh_token,
    }


@router.post("/register", status_code=201)
def register(body: RegisterIn):
    sb = anon_client()  # klien baru: lihat catatan di app/db.py
    try:
        res = sb.auth.sign_up(
            {"email": body.email, "password": body.password, "options": {"data": {"name": body.name}}}
        )
    except Exception as exc:
        raise _map_auth_error(exc) from exc

    if res.user is None:
        raise ApiError(400, "REGISTER_FAILED", "Pendaftaran gagal.")
    # Jika "Confirm email" aktif, email yang sudah terdaftar dikembalikan tanpa identitas
    if getattr(res.user, "identities", None) is not None and len(res.user.identities) == 0:
        raise ApiError(409, "EMAIL_TAKEN", "Email sudah terdaftar.")
    if res.session is None:
        raise ApiError(
            403,
            "EMAIL_CONFIRMATION_REQUIRED",
            "Akun dibuat. Konfirmasi email Anda, lalu masuk. (Matikan 'Confirm email' di Supabase saat pengembangan.)",
        )
    return _payload(res.session, res.user)


@router.post("/login")
def login(body: LoginIn):
    sb = anon_client()
    try:
        res = sb.auth.sign_in_with_password({"email": body.email, "password": body.password})
    except Exception as exc:
        raise _map_auth_error(exc) from exc
    if res.session is None or res.user is None:
        raise ApiError(401, "INVALID_CREDENTIALS", "Email atau password salah.")
    return _payload(res.session, res.user)


@router.post("/refresh")
def refresh(body: RefreshIn):
    sb = anon_client()
    try:
        res = sb.auth.refresh_session(body.refreshToken)
    except Exception as exc:
        raise _map_auth_error(exc) from exc
    if res.session is None or res.user is None:
        raise ApiError(401, "UNAUTHORIZED", "Sesi sudah berakhir. Silakan masuk lagi.")
    return _payload(res.session, res.user)


@router.post("/logout", status_code=204)
def logout():
    # Token dibuang oleh aplikasi. Access token tetap berlaku sampai kedaluwarsa (default 1 jam).
    return Response(status_code=204)
