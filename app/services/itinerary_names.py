"""Nama itinerary buatan user (MURNI, mudah diuji)."""
import re

MAX_NAME = 60
_CTRL = re.compile(r"[\x00-\x1f\x7f]")
_SPACES = re.compile(r"\s+")


def clean_name(raw: str) -> str:
    """Rapikan nama: buang karakter kontrol, rapatkan spasi, wajib 1..60 karakter."""
    name = _SPACES.sub(" ", _CTRL.sub(" ", raw or "")).strip()
    if not name:
        raise ValueError("Nama itinerary tidak boleh kosong.")
    if len(name) > MAX_NAME:
        raise ValueError(f"Nama itinerary maksimal {MAX_NAME} karakter.")
    return name
