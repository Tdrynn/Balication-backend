"""Ubah email akun (dari Profil), dua langkah dengan kode yang dikirim ke EMAIL BARU:
  1. POST /me/email/request  {newEmail, password}  -> password diverifikasi, Supabase mengirim kode ke email baru
  2. POST /me/email/confirm  {newEmail, code}      -> kode benar -> email akun berubah
Syarat di Supabase: matikan "Secure email change" (agar cukup satu kode, ke email baru) dan pastikan templat
"Change Email Address" menampilkan {{ .Token }}. Lihat PANDUAN.md.
"""
import logging

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, EmailStr, Field

from app.db import anon_client
from app.errors import ApiError
from app.security import CurrentUser, current_user
from app.services.throttle import Throttle

log = logging.getLogger("balication")
router = APIRouter(prefix="/me/email", tags=["me"])

_request = Throttle(limit=1, window=60)
_wrong_pw = Throttle(limit=5, window=15 * 60)
_attempts = Throttle(limit=5, window=15 * 60)


class EmailRequestIn(BaseModel):
    newEmail: EmailStr
    password: str = Field(min_length=1, max_length=72)


class EmailConfirmIn(BaseModel):
    newEmail: EmailStr
    code: str = Field(pattern=r"^\d{6,8}$")


@router.post("/request", status_code=204)
def request_change(body: EmailRequestIn, user: CurrentUser = Depends(current_user)):
    new = body.newEmail.lower()
    if new == user.email.lower():
        raise ApiError(422, "SAME_EMAIL", "Email baru sama dengan email sekarang.")
    if _wrong_pw.blocked(user.id):
        raise ApiError(429, "RATE_LIMITED", "Terlalu banyak percobaan. Coba lagi dalam 15 menit.")
    if _request.blocked(user.id):
        raise ApiError(429, "RATE_LIMITED", "Tunggu sekitar satu menit sebelum meminta kode lagi.")

    sb = anon_client()  # klien baru; setelah login ia bertindak sebagai pengguna itu
    try:
        res = sb.auth.sign_in_with_password({"email": user.email, "password": body.password})
        ok = res.user is not None
    except Exception:
        ok = False
    if not ok:
        _wrong_pw.hit(user.id)
        raise ApiError(400, "WRONG_PASSWORD", "Password salah.")

    _request.hit(user.id)
    try:
        sb.auth.update_user({"email": new})
    except Exception as exc:
        msg = (getattr(exc, "message", None) or str(exc)).lower()
        log.warning("ubah email gagal untuk %s: %r", user.id, exc)
        if "already" in msg or "exists" in msg or "registered" in msg:
            raise ApiError(409, "EMAIL_TAKEN", "Email itu sudah dipakai akun lain.") from exc
        if "rate" in msg or "too many" in msg:
            raise ApiError(429, "RATE_LIMITED", "Terlalu banyak permintaan. Coba lagi nanti.") from exc
        raise ApiError(400, "EMAIL_CHANGE_FAILED", "Gagal mengirim kode ke email baru.") from exc
    return Response(status_code=204)


@router.post("/confirm", status_code=204)
def confirm_change(body: EmailConfirmIn, user: CurrentUser = Depends(current_user)):
    if _attempts.blocked(user.id):
        raise ApiError(429, "RATE_LIMITED", "Terlalu banyak percobaan. Coba lagi dalam 15 menit.")
    try:
        res = anon_client().auth.verify_otp(
            {"email": body.newEmail.lower(), "token": body.code, "type": "email_change"}
        )
        verified = res.user is not None and str(res.user.id) == user.id  # kode harus milik akun yang sedang login
    except Exception:
        verified = False
    if not verified:
        _attempts.hit(user.id)
        raise ApiError(400, "INVALID_CODE", "Kode salah atau sudah kedaluwarsa.")
    _attempts.reset(user.id)
    return Response(status_code=204)
