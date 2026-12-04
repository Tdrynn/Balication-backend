"""Pembersih baris CSV destinasi (logika murni, tanpa Streamlit/Supabase agar mudah dites).

Menerima data "apa adanya" dari spreadsheet (huruf besar/kecil beragam, angka berformat 50,000,
nama kabupaten alih-alih id, salah ketik umum) dan menghasilkan nilai yang cocok dengan database.
"""
import re
from typing import Any

KINDS = {"destination": "Destination", "activity": "Activity", "accommodation": "Accommodation", "acommodation": "Accommodation"}

# Perbaikan penulisan kategori (kunci = huruf kecil)
CATEGORY_FIX = {
    "shoopping": "Shopping",
    "shopping": "Shopping",
    "waterpark": "Water Park",
    "water park": "Water Park",
    "amusement parks": "Amusement Parks",
    "temples & culture": "Temples & Culture",
    "museum & art": "Museum & Art",
    "water sport": "Water Sport",
    "culinary": "Culinary",
}

# Kotak kasar pulau Bali + Nusa Penida/Lembongan. Di luar ini dianggap salah ketik.
LAT_RANGE = (-8.95, -8.0)
LNG_RANGE = (114.4, 115.75)


def to_slug(value: str) -> str:
    """'w_1' -> 'w-1', 'Pantai Kuta' -> 'pantai-kuta'."""
    s = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return s


def to_int(value: Any) -> int:
    """'50,000' / '1.000.000' / 'Rp 15000' -> bilangan bulat."""
    digits = re.sub(r"[^0-9]", "", str(value or ""))
    return int(digits) if digits else 0


def to_rating(value: Any) -> float:
    """'4,8' -> 4.8 ; di luar 0..5 dipotong."""
    text = str(value or "").strip().replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return 0.0
    return round(min(max(number, 0.0), 5.0), 1)


def to_bool(value: Any, default: bool = False) -> bool:
    text = str(value or "").strip().lower()
    if not text:
        return default
    return text in ("1", "true", "ya", "yes", "y")


def to_kind(value: Any) -> str:
    kind = KINDS.get(str(value or "").strip().lower())
    if not kind:
        raise ValueError(f"kind '{value}' tidak dikenal (pakai Destination, Activity, atau Accommodation)")
    return kind


def to_regency(value: Any, regencies: dict[str, str]) -> str:
    """regencies: {id: nama}. Menerima id ('badung') atau nama ('Badung', 'Kab. Badung')."""
    text = str(value or "").strip().lower()
    text = re.sub(r"^(kab\.?|kabupaten|kota)\s+", "", text)
    for rid, name in regencies.items():
        if text in (rid.lower(), name.lower()):
            return rid
    raise ValueError(f"kabupaten '{value}' tidak dikenal")


def clean_category(value: Any) -> str:
    parts = [p.strip() for p in str(value or "").split(",") if p.strip()]
    fixed = [CATEGORY_FIX.get(p.lower(), p[:1].upper() + p[1:]) for p in parts]
    return ", ".join(fixed) or "Destination"


def category_tags(category: str) -> list[str]:
    return [p.strip() for p in category.split(",") if p.strip()]


def clean_area(value: Any) -> str:
    return ", ".join(p.strip() for p in str(value or "").split(",") if p.strip())


def to_coords(lat: Any, lng: Any) -> tuple[float | None, float | None, str | None]:
    """Mengembalikan (lat, lng, peringatan). Koordinat di luar Bali dibuang (None) dan diberi peringatan."""
    try:
        la, lo = float(str(lat).replace(",", ".")), float(str(lng).replace(",", "."))
    except ValueError:
        return None, None, None
    if not (LAT_RANGE[0] <= la <= LAT_RANGE[1] and LNG_RANGE[0] <= lo <= LNG_RANGE[1]):
        return None, None, f"koordinat ({la}, {lo}) di luar Bali, diabaikan (tautan Maps tetap dipakai)"
    return la, lo, None
