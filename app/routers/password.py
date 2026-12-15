"""Lupa / reset password dengan kode OTP lewat email, dalam tiga langkah:
  1. POST /auth/forgot-password    {email}                   -> Supabase mengirim kode ke email
  2. POST /auth/verify-reset-code  {email, code}             -> kode benar -> {resetToken} (sekali pakai, 10 menit)
  3. POST /auth/reset-password     {resetToken, newPassword} -> password diganti
Dipakai oleh "Lupa password" di halaman login, dan "Reset password" di Profil (email dikunci ke email akun oleh aplikasi).
Syarat: templat email "Reset Password" di Supabase harus menampilkan {{ .Token }} (lihat PANDUAN.md).
"""
import logging

from fastapi import APIRouter, Response

from app.config import get_settings
from app.db import admin_db, anon_client
from app.errors import ApiError
from app.schemas import ForgotIn, ResetPasswordIn, VerifyCodeIn
from app.services import reset_ticket
from app.services.throttle import Throttle

log = logging.getLogger("balication")
router = APIRouter(prefix="/auth", tags=["auth"])

_forgot = Throttle(limit=1, window=60)          # 1 email per menit per alamat
_attempts = Throttle(limit=5, window=15 * 60)   # 5 kode salah per 15 menit per email


def _set_password(user_id: str, password: str) -> None:
    try:
        admin_db().auth.admin.update_user_by_id(user_id, {"password": password})
    except Exception as exc:
        msg = (getattr(exc, "message", None) or str(exc)).lower()
        if "different from the old" in msg or "same" in msg:
            raise ApiError(422, "SAME_PASSWORD", "Password baru harus berbeda dari yang lama.") from exc
        if "password" in msg:
            raise ApiError(422, "VALIDATION", "Password tidak memenuhi syarat.") from exc
        raise ApiError(400, "PASSWORD_FAILED", "Gagal mengganti password.") from exc


@router.post("/forgot-password", status_code=204)
def forgot_password(body: ForgotIn):
    """Selalu 204, ada atau tidaknya akun tidak dibocorkan (mencegah penebakan email)."""
    email = body.email.lower()
    if _forgot.blocked(email):
        raise ApiError(429, "RATE_LIMITED", "Tunggu sekitar satu menit sebelum meminta kode lagi.")
    _forgot.hit(email)
    try:
        anon_client().auth.reset_password_for_email(email)
    except Exception as exc:  # termasuk "email tidak terdaftar": sengaja diabaikan
        log.info("forgot-password gagal untuk %s: %s", email, exc)
    return Response(status_code=204)


@router.post("/verify-reset-code")
def verify_reset_code(body: VerifyCodeIn):
    """Memeriksa kode. Benar -> tiket sekali pakai untuk /auth/reset-password (kode Supabase hangus setelah ini)."""
    email = body.email.lower()
    if _attempts.blocked(email):
        raise ApiError(429, "RATE_LIMITED", "Terlalu banyak percobaan. Coba lagi dalam 15 menit.")
    try:
        user = anon_client().auth.verify_otp({"email": email, "token": body.code, "type": "recovery"}).user
    except Exception:
        user = None
    if user is None:
        _attempts.hit(email)
        raise ApiError(400, "INVALID_CODE", "Kode salah atau sudah kedaluwarsa.")
    _attempts.reset(email)
    return {"resetToken": reset_ticket.make(get_settings().supabase_service_role_key, str(user.id))}


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetPasswordIn):
    ticket = reset_ticket.check(get_settings().supabase_service_role_key, body.resetToken)
    if ticket is None:
        raise ApiError(400, "INVALID_TICKET", "Verifikasi sudah kedaluwarsa. Minta kode baru.")
    user_id, jti, exp = ticket
    _set_password(user_id, body.newPassword)  # gagal (mis. password sama) tidak menghanguskan tiket
    reset_ticket.mark_used(jti, exp)
    return Response(status_code=204)
