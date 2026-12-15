"""Tiket sekali pakai yang membuktikan sebuah kode OTP sudah diverifikasi (tanpa menerbitkan sesi login).

Alur: /auth/verify-reset-code -> tiket -> /auth/reset-password (tiket + password baru).
Tiket ditandatangani HMAC-SHA256 dengan kunci rahasia server, berlaku 10 menit, dan hanya bisa dipakai sekali.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time

TTL_SECONDS = 10 * 60
PURPOSE = "pwreset"
_used: dict[str, float] = {}  # jti -> waktu kedaluwarsa; cukup untuk satu proses


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(key: str, body: str) -> str:
    return _b64(hmac.new(key.encode(), body.encode(), hashlib.sha256).digest())


def make(key: str, user_id: str, now: float | None = None) -> str:
    now = time.time() if now is None else now
    payload = {"u": user_id, "exp": now + TTL_SECONDS, "j": secrets.token_urlsafe(8), "p": PURPOSE}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_sign(key, body)}"


def check(key: str, token: str, now: float | None = None) -> tuple[str, str, float] | None:
    """(user_id, jti, exp) bila tiket sah, belum kedaluwarsa, dan belum dipakai; selain itu None."""
    now = time.time() if now is None else now
    try:
        body, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign(key, body)):
            return None
        data = json.loads(_unb64(body))
        if data.get("p") != PURPOSE or float(data["exp"]) < now or data["j"] in _used:
            return None
        return str(data["u"]), str(data["j"]), float(data["exp"])
    except Exception:
        return None


def mark_used(jti: str, exp: float, now: float | None = None) -> None:
    now = time.time() if now is None else now
    for old in [j for j, e in _used.items() if e < now]:
        _used.pop(old, None)
    _used[jti] = exp
