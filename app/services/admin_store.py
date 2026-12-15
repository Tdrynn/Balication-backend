"""Penulisan data admin ke Supabase (service_role) + pemetaan error database ke ApiError."""
from typing import Any, Callable, TypeVar

from app.db import admin_db
from app.errors import ApiError
from app.services import catalog

T = TypeVar("T")

BUCKET = "destination-images"

DEST_FIELDS = {  # camelCase body -> kolom database
    "name": "name", "kind": "kind", "category": "category", "area": "area", "regencyId": "regency_id",
    "price": "price", "priceUnit": "price_unit", "hours": "hours", "description": "description",
    "descriptionId": "description_id", "rating": "rating", "reviews": "reviews", "latitude": "latitude",
    "longitude": "longitude", "mapsUrl": "maps_url", "isPopular": "is_popular", "isActive": "is_active",
}


def guard(fn: Callable[[], T]) -> T:
    """Jalankan query; ubah error Postgres umum menjadi ApiError yang ramah."""
    try:
        return fn()
    except ApiError:
        raise
    except Exception as exc:  # postgrest.APIError membawa .code
        code = str(getattr(exc, "code", "") or "")
        msg = str(getattr(exc, "message", "") or exc)
        if code == "23505":
            raise ApiError(409, "CONFLICT", "Data dengan id/nilai itu sudah ada.") from exc
        if code == "23503":
            raise ApiError(409, "IN_USE", "Data masih dipakai data lain, atau rujukannya tidak ada.") from exc
        if code in ("23502", "23514", "22P02", "22001"):
            raise ApiError(422, "VALIDATION", f"Data ditolak database: {msg}") from exc
        raise


def to_columns(body: dict[str, Any]) -> dict[str, Any]:
    return {DEST_FIELDS[k]: v for k, v in body.items() if k in DEST_FIELDS}


def replace_tags(dest_id: str, tags: list[str]) -> None:
    db = admin_db()
    clean = list(dict.fromkeys(t.strip() for t in tags if t.strip()))
    db.table("destination_tags").delete().eq("destination_id", dest_id).execute()
    if clean:
        db.table("destination_tags").insert([{"destination_id": dest_id, "tag": t} for t in clean]).execute()


def replace_images(dest_id: str, urls: list[str]) -> None:
    db = admin_db()
    clean = [u.strip() for u in urls if u.strip()]
    for u in clean:
        if not u.startswith("https://"):
            raise ApiError(422, "VALIDATION", "URL foto harus diawali https://")
    db.table("destination_images").delete().eq("destination_id", dest_id).execute()
    if clean:
        db.table("destination_images").insert(
            [{"destination_id": dest_id, "url": u, "position": i} for i, u in enumerate(clean)]
        ).execute()


def save_destination(data: dict[str, Any], tags: list[str] | None, images: list[str] | None) -> None:
    """Upsert (dipakai impor CSV). tags/images None = biarkan; list (boleh kosong) = ganti seluruhnya."""
    admin_db().table("destinations").upsert(data).execute()
    if tags is not None:
        replace_tags(data["id"], tags)
    if images is not None:
        replace_images(data["id"], images)
    catalog.invalidate()


def fetch_all(table: str, columns: str = "*", order: str | None = None, desc: bool = False) -> list[dict[str, Any]]:
    """Semua baris (Supabase membatasi 1000 per permintaan, jadi per halaman)."""
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        q = admin_db().table(table).select(columns)
        if order:
            q = q.order(order, desc=desc)
        batch = q.range(start, start + 999).execute().data
        rows += batch
        if len(batch) < 1000:
            return rows
        start += 1000


def user_emails() -> dict[str, str]:
    """id -> email dari Supabase Auth."""
    result: dict[str, str] = {}
    page = 1
    while True:
        users = admin_db().auth.admin.list_users(page=page, per_page=200)
        for u in users:
            result[str(u.id)] = u.email or ""
        if len(users) < 200:
            return result
        page += 1
