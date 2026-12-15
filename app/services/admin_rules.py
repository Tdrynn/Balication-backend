"""Aturan data admin (murni, tanpa jaringan agar mudah dites): slug, tautan Maps, dan impor baris CSV."""
import re
from typing import Any
from urllib.parse import urlparse

from app.services.csv_clean import (
    category_tags, clean_area, clean_category, to_bool, to_coords, to_int, to_kind, to_rating, to_regency, to_slug,
)

SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAPS_HOSTS = ("www.google.com", "google.com", "maps.google.com", "maps.app.goo.gl", "goo.gl")


def slugify(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


def valid_maps_url(value: str | None) -> bool:
    """Kosong boleh. Jika diisi: https dan host Google Maps (cegah tautan sembarangan)."""
    value = (value or "").strip()
    if not value:
        return True
    p = urlparse(value)
    if p.scheme != "https" or p.hostname not in MAPS_HOSTS:
        return False
    if p.hostname in ("www.google.com", "google.com", "goo.gl") and not p.path.startswith("/maps"):
        return False
    return True


def clean_import_row(
    row: dict[str, Any], regencies: dict[str, str], existing_ids: set[str]
) -> tuple[dict[str, Any], list[str] | None, list[str] | None, list[str]]:
    """Satu baris CSV mentah -> (kolom destinations, tags|None, images|None, peringatan).
    Melempar ValueError berisi pesan yang bisa ditampilkan ke admin. None = biarkan data lama."""
    g = lambda k: str(row.get(k) or "")  # noqa: E731
    name = g("name").strip()
    if not name:
        raise ValueError("name kosong")
    dest_id = to_slug(g("id")) or to_slug(name)
    if not SLUG.match(dest_id):
        raise ValueError(f"id '{dest_id}' tidak valid")
    maps_url = g("maps_url").strip()
    if not valid_maps_url(maps_url):
        raise ValueError("maps_url harus tautan https Google Maps")

    warnings: list[str] = []
    lat, lng, warn = to_coords(g("latitude"), g("longitude"))
    if warn:
        warnings.append(warn)

    category = clean_category(g("category"))
    unit = (g("price_unit") or "person").strip().lower()
    tags_raw = [t.strip() for t in g("tags").split("|") if t.strip()]
    images_raw = [u.strip() for u in g("images").split("|") if u.strip()]
    tags = tags_raw or (category_tags(category) if dest_id not in existing_ids else None)

    data = {
        "id": dest_id, "kind": to_kind(g("kind")), "name": name, "category": category,
        "area": clean_area(g("area")), "regency_id": to_regency(g("regency_id"), regencies),
        "price": to_int(g("price")), "price_unit": "night" if unit == "night" else "person",
        "hours": g("hours").strip() or "-", "description": g("description").strip(),
        "description_id": g("description_id").strip() or None,
        "rating": to_rating(g("rating")), "reviews": to_int(g("reviews")),
        "latitude": lat, "longitude": lng, "maps_url": maps_url or None,
        "is_popular": to_bool(g("is_popular")), "is_active": to_bool(g("is_active"), default=True),
    }
    return data, tags, (images_raw or None), warnings
