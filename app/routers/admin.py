import re
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from app.admin_schemas import (
    CategoryIn, CategoryPatch, DestinationCreate, DestinationPatch, ImagesIn, ImportIn, NewsIn, NewsPatch, RegencyIn,
    RegencyPatch, UserPatch,
)
from app.db import admin_db
from app.errors import ApiError
from app.security import CurrentUser, forget_admin, require_admin
from app.services import catalog
from app.services.admin_rules import SLUG, clean_import_row, slugify
from app.services.admin_store import (
    BUCKET, fetch_all, guard, replace_images, replace_tags, save_destination, to_columns, user_emails,
)
from app.services.csv_clean import category_tags

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])

SELECT_FULL = "*, regencies(name), destination_images(url, position), destination_tags(tag)"
MAX_UPLOAD = 5 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}

def _no_content() -> Response:
    return Response(status_code=204)

def _safe_search(q: str) -> str:
    return "".join(c for c in q if c.isalnum() or c in " -").strip()

@router.get("/me")
def admin_me(me: CurrentUser = Depends(require_admin)):
    rows = admin_db().table("profiles").select("name, role").eq("id", me.id).limit(1).execute().data
    return {"id": me.id, "email": me.email, "name": rows[0]["name"] if rows else "", "role": "admin"}

def _per_day(rows: list[dict[str, Any]], days: int = 30) -> list[dict[str, Any]]:
    since = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date()
    counts = Counter(r["created_at"][:10] for r in rows)
    return [
        {"date": str(since + timedelta(days=i)), "count": counts.get(str(since + timedelta(days=i)), 0)}
        for i in range(days)
    ]

@router.get("/stats")
def stats():
    db = admin_db()
    count = lambda t: db.table(t).select("*", count="exact").limit(1).execute().count or 0  # noqa: E731
    dest = fetch_all("destinations", "kind, regency_id")
    top = db.table("v_wishlist_popularity").select("id, name, saves").order("saves", desc=True).limit(10).execute().data
    return {
        "counts": {
            "users": count("profiles"), "destinations": len(dest), "wishlist": count("wishlist"),
            "itineraries": count("itineraries"), "news": count("news"),
        },
        "destinationsByKind": dict(Counter(d["kind"] for d in dest)),
        "destinationsByRegency": dict(Counter(d["regency_id"] or "(kosong)" for d in dest)),
        "newUsersPerDay": _per_day(fetch_all("profiles", "created_at")),
        "topSaved": [t for t in top if t["saves"]],
    }

def _admin_destination(r: dict[str, Any]) -> dict[str, Any]:
    images = sorted(r.get("destination_images") or [], key=lambda i: i.get("position", 0))
    return {
        "id": r["id"], "kind": r["kind"], "name": r["name"], "category": r["category"], "area": r.get("area") or "",
        "regencyId": r.get("regency_id"), "regency": (r.get("regencies") or {}).get("name"),
        "price": int(r.get("price") or 0), "priceUnit": r.get("price_unit") or "person", "hours": r.get("hours") or "-",
        "description": r.get("description") or "", "descriptionId": r.get("description_id"),
        "rating": float(r.get("rating") or 0), "reviews": int(r.get("reviews") or 0),
        "latitude": r.get("latitude"), "longitude": r.get("longitude"), "mapsUrl": r.get("maps_url"),
        "isPopular": bool(r.get("is_popular")), "isActive": bool(r.get("is_active")),
        "tags": sorted(t["tag"] for t in (r.get("destination_tags") or [])),
        "images": [i["url"] for i in images],
        "createdAt": r.get("created_at"), "updatedAt": r.get("updated_at"),
    }

def _load(dest_id: str) -> dict[str, Any]:
    rows = admin_db().table("destinations").select(SELECT_FULL).eq("id", dest_id).limit(1).execute().data
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Destinasi tidak ditemukan.")
    return rows[0]

@router.get("/destinations")
def list_destinations(
    q: str | None = Query(default=None, max_length=80),
    kind: Literal["Destination", "Activity", "Accommodation"] | None = None,
    regency: str | None = None,
    active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    query = admin_db().table("destinations").select(SELECT_FULL, count="exact")
    if kind:
        query = query.eq("kind", kind)
    if regency:
        query = query.eq("regency_id", regency)
    if active is not None:
        query = query.eq("is_active", active)
    if q and _safe_search(q):
        s = _safe_search(q)
        query = query.or_(f"name.ilike.%{s}%,area.ilike.%{s}%,category.ilike.%{s}%,id.ilike.%{s}%")
    res = query.order("name").range(offset, offset + limit - 1).execute()
    return {"data": [_admin_destination(r) for r in res.data], "total": res.count}

@router.get("/destinations/{dest_id}")
def get_destination(dest_id: str):
    return _admin_destination(_load(dest_id))

@router.post("/destinations", status_code=201)
def create_destination(body: DestinationCreate):
    dest_id = body.id or slugify(body.name)
    if not SLUG.match(dest_id):
        raise ApiError(422, "VALIDATION", "id tidak valid; isi id manual (huruf kecil, angka, tanda hubung).")
    if admin_db().table("destinations").select("id").eq("id", dest_id).limit(1).execute().data:
        raise ApiError(409, "CONFLICT", f"id '{dest_id}' sudah dipakai.")
    cols = to_columns(body.model_dump(exclude={"id", "tags", "images"}))
    cols["id"] = dest_id
    cols["category"] = cols["category"].strip() or "Destination"
    cols["description_id"] = (cols.get("description_id") or "").strip() or None
    guard(lambda: admin_db().table("destinations").insert(cols).execute())
    guard(lambda: replace_tags(dest_id, body.tags or category_tags(cols["category"])))
    guard(lambda: replace_images(dest_id, body.images))
    catalog.invalidate()
    return _admin_destination(_load(dest_id))

@router.patch("/destinations/{dest_id}")
def patch_destination(dest_id: str, body: DestinationPatch):
    current = _load(dest_id)
    sent = body.model_dump(exclude_unset=True)
    tags, images = sent.pop("tags", None), sent.pop("images", None)
    for key in ("name", "kind", "category", "regencyId", "price", "priceUnit", "hours", "description",
                "rating", "reviews", "isPopular", "isActive", "area"):
        if key in sent and sent[key] is None:
            raise ApiError(422, "VALIDATION", f"{key} tidak boleh null.")
    lat = sent.get("latitude", current.get("latitude"))
    lng = sent.get("longitude", current.get("longitude"))
    if (lat is None) != (lng is None):
        raise ApiError(422, "VALIDATION", "latitude dan longitude harus diisi keduanya atau dikosongkan keduanya.")
    cols = to_columns(sent)
    if "description_id" in cols:
        cols["description_id"] = (cols["description_id"] or "").strip() or None
    if cols:
        guard(lambda: admin_db().table("destinations").update(cols).eq("id", dest_id).execute())
    if tags is not None:
        guard(lambda: replace_tags(dest_id, tags))
    if images is not None:
        guard(lambda: replace_images(dest_id, images))
    catalog.invalidate()
    return _admin_destination(_load(dest_id))

@router.delete("/destinations/{dest_id}", status_code=204)
def delete_destination(dest_id: str):
    _load(dest_id)
    guard(lambda: admin_db().table("destinations").delete().eq("id", dest_id).execute())
    catalog.invalidate()
    return _no_content()

@router.put("/destinations/{dest_id}/images")
def set_images(dest_id: str, body: ImagesIn):
    _load(dest_id)
    guard(lambda: replace_images(dest_id, body.urls))
    catalog.invalidate()
    return {"images": body.urls}

@router.post("/destinations/{dest_id}/images/upload", status_code=201)
def upload_image(dest_id: str, file: UploadFile = File(...)):
    current = _load(dest_id)
    ext = IMAGE_TYPES.get(file.content_type or "")
    if not ext:
        raise ApiError(422, "VALIDATION", "Hanya jpg, png, atau webp.")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, "TOO_LARGE", "Ukuran foto maksimal 5 MB.")
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", (file.filename or "foto").rsplit(".", 1)[0])[:40] or "foto"
    path = f"{dest_id}/{uuid.uuid4().hex[:8]}-{stem}.{ext}"
    storage = admin_db().storage.from_(BUCKET)
    storage.upload(path, data, {"content-type": file.content_type})
    url = storage.get_public_url(path)
    existing = [i["url"] for i in sorted(current.get("destination_images") or [], key=lambda i: i["position"])]
    guard(lambda: replace_images(dest_id, [*existing, url]))
    catalog.invalidate()
    return {"url": url, "images": [*existing, url]}

@router.post("/destinations/import")
def import_destinations(body: ImportIn):
    regencies = {r["id"]: r["name"] for r in fetch_all("regencies", "id, name")}
    existing = {r["id"] for r in fetch_all("destinations", "id")}
    results, ok = [], 0
    for n, row in enumerate(body.rows):
        line = n + 2
        try:
            data, tags, images, warnings = clean_import_row(row, regencies, existing)
            guard(lambda: save_destination(data, tags, images))
            existing.add(data["id"])
            ok += 1
            results.append({"line": line, "id": data["id"], "status": "ok", "warnings": warnings})
        except (ValueError, ApiError) as exc:
            results.append({"line": line, "id": None, "status": "error", "error": getattr(exc, "message", str(exc))})
        except Exception as exc:
            results.append({"line": line, "id": None, "status": "error", "error": str(exc)[:200]})
    catalog.invalidate()
    return {"total": len(body.rows), "ok": ok, "failed": len(body.rows) - ok, "results": results}

@router.get("/regencies")
def list_regencies():
    return {"data": admin_db().table("regencies").select("*").order("name").execute().data}

@router.post("/regencies", status_code=201)
def create_regency(body: RegencyIn):
    row = guard(lambda: admin_db().table("regencies").insert(body.model_dump()).execute().data)
    catalog.invalidate()
    return row[0]

@router.patch("/regencies/{rid}")
def patch_regency(rid: str, body: RegencyPatch):
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise ApiError(422, "VALIDATION", "Tidak ada perubahan.")
    rows = guard(lambda: admin_db().table("regencies").update(changes).eq("id", rid).execute().data)
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Kabupaten tidak ditemukan.")
    catalog.invalidate()
    return rows[0]

@router.delete("/regencies/{rid}", status_code=204)
def delete_regency(rid: str, force: bool = False):
    used = admin_db().table("destinations").select("id", count="exact").eq("regency_id", rid).limit(1).execute().count or 0
    if used and not force:
        raise ApiError(409, "IN_USE", f"Masih ada {used} destinasi di kabupaten ini. Pindahkan dulu, atau kirim force=true.")
    guard(lambda: admin_db().table("regencies").delete().eq("id", rid).execute())
    catalog.invalidate()
    return _no_content()

def _cat(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "labelEn": r["label_en"], "labelId": r["label_id"],
            "matchTerms": r["match_terms"], "sortOrder": r["sort_order"]}

@router.get("/categories")
def list_categories():
    rows = admin_db().table("preference_categories").select("*").order("sort_order").execute().data
    return {"data": [_cat(r) for r in rows]}

@router.post("/categories", status_code=201)
def create_category(body: CategoryIn):
    row = {"id": body.id, "label_en": body.labelEn, "label_id": body.labelId, "match_terms": [t.strip().lower() for t in body.matchTerms if t.strip()], "sort_order": body.sortOrder}
    res = guard(lambda: admin_db().table("preference_categories").insert(row).execute().data)
    catalog.invalidate()
    return _cat(res[0])

@router.patch("/categories/{cid}")
def patch_category(cid: str, body: CategoryPatch):
    sent = body.model_dump(exclude_unset=True)
    mapping = {"labelEn": "label_en", "labelId": "label_id", "matchTerms": "match_terms", "sortOrder": "sort_order"}
    changes = {mapping[k]: v for k, v in sent.items() if v is not None}
    if "match_terms" in changes:
        changes["match_terms"] = [t.strip().lower() for t in changes["match_terms"] if t.strip()]
    if not changes:
        raise ApiError(422, "VALIDATION", "Tidak ada perubahan.")
    rows = guard(lambda: admin_db().table("preference_categories").update(changes).eq("id", cid).execute().data)
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Kategori tidak ditemukan.")
    catalog.invalidate()
    return _cat(rows[0])

@router.delete("/categories/{cid}", status_code=204)
def delete_category(cid: str):
    """Preferensi pengguna yang memakai kategori ini ikut terhapus (cascade)."""
    guard(lambda: admin_db().table("preference_categories").delete().eq("id", cid).execute())
    catalog.invalidate()
    return _no_content()

def _admin_count() -> int:
    return admin_db().table("profiles").select("id", count="exact").eq("role", "admin").limit(1).execute().count or 0

@router.get("/users")
def list_users(q: str | None = Query(default=None, max_length=80)):
    emails = user_emails()
    profiles = fetch_all("profiles", "*", order="created_at", desc=True)
    wish = Counter(w["user_id"] for w in fetch_all("wishlist", "user_id"))
    prefs = Counter(p["user_id"] for p in fetch_all("user_preferences", "user_id"))
    out = [
        {"id": p["id"], "email": emails.get(p["id"], ""), "name": p["name"], "role": p["role"], "avatar": p["avatar"], "preferences": prefs.get(p["id"], 0), "wishlist": wish.get(p["id"], 0), "createdAt": p["created_at"]}
        for p in profiles
    ]
    if q:
        needle = q.lower()
        out = [u for u in out if needle in u["email"].lower() or needle in u["name"].lower()]
    return {"data": out, "total": len(out)}

@router.patch("/users/{user_id}")
def patch_user(user_id: str, body: UserPatch, me: CurrentUser = Depends(require_admin)):
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise ApiError(422, "VALIDATION", "Tidak ada perubahan.")
    target = admin_db().table("profiles").select("role").eq("id", user_id).limit(1).execute().data
    if not target:
        raise ApiError(404, "NOT_FOUND", "Pengguna tidak ditemukan.")
    if changes.get("role") == "user" and target[0]["role"] == "admin":
        if user_id == me.id:
            raise ApiError(409, "SELF_DEMOTE", "Anda tidak bisa menurunkan peran akun Anda sendiri.")
        if _admin_count() <= 1:
            raise ApiError(409, "LAST_ADMIN", "Minimal harus ada satu admin.")
    rows = guard(lambda: admin_db().table("profiles").update(changes).eq("id", user_id).execute().data)
    forget_admin(user_id)
    return {"id": user_id, "role": rows[0]["role"], "name": rows[0]["name"]}

@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: str, me: CurrentUser = Depends(require_admin)):
    if user_id == me.id:
        raise ApiError(409, "SELF_DELETE", "Anda tidak bisa menghapus akun Anda sendiri.")
    target = admin_db().table("profiles").select("role").eq("id", user_id).limit(1).execute().data
    if not target:
        raise ApiError(404, "NOT_FOUND", "Pengguna tidak ditemukan.")
    if target[0]["role"] == "admin" and _admin_count() <= 1:
        raise ApiError(409, "LAST_ADMIN", "Minimal harus ada satu admin.")
    try:
        admin_db().auth.admin.delete_user(user_id)
    except Exception as exc:
        raise ApiError(400, "DELETE_FAILED", "Gagal menghapus akun.") from exc
    forget_admin(user_id)
    return _no_content()

NEWS_COLUMNS = {
    "textEn": "text_en", "textId": "text_id", "imageUrl": "image_url", "gradientFrom": "gradient_from",
    "gradientTo": "gradient_to", "sortOrder": "sort_order", "isActive": "is_active",
}

def _news(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"], "textEn": r["text_en"], "textId": r["text_id"], "imageUrl": r.get("image_url"),
        "gradientFrom": r["gradient_from"], "gradientTo": r["gradient_to"], "sortOrder": r["sort_order"],
        "isActive": r["is_active"], "createdAt": r.get("created_at"), "updatedAt": r.get("updated_at"),
    }

def _storage_path(url: str | None) -> str | None:
    marker = f"/{BUCKET}/"
    if url and marker in url:
        return url.split(marker, 1)[1].split("?", 1)[0]
    return None

def _remove_image(url: str | None) -> None:
    path = _storage_path(url)
    if path:
        try:
            admin_db().storage.from_(BUCKET).remove([path])
        except Exception:
            pass

def _load_news(news_id: str) -> dict[str, Any]:
    try:
        rows = admin_db().table("news").select("*").eq("id", news_id).limit(1).execute().data
    except Exception as exc:
        raise ApiError(404, "NOT_FOUND", "Berita tidak ditemukan.") from exc
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Berita tidak ditemukan.")
    return rows[0]

@router.get("/news")
def list_news():
    rows = admin_db().table("news").select("*").order("sort_order").order("created_at", desc=True).execute().data
    return {"data": [_news(r) for r in rows], "total": len(rows)}

@router.get("/news/{news_id}")
def get_news(news_id: str):
    return _news(_load_news(news_id))

@router.post("/news", status_code=201)
def create_news(body: NewsIn):
    cols = {NEWS_COLUMNS[k]: v for k, v in body.model_dump().items()}
    row = guard(lambda: admin_db().table("news").insert(cols).execute().data)
    return _news(row[0])

@router.patch("/news/{news_id}")
def patch_news(news_id: str, body: NewsPatch):
    current = _load_news(news_id)
    sent = body.model_dump(exclude_unset=True)
    for key in ("textEn", "textId", "gradientFrom", "gradientTo", "sortOrder", "isActive"):
        if key in sent and sent[key] is None:
            raise ApiError(422, "VALIDATION", f"{key} tidak boleh null.")
    cols = {NEWS_COLUMNS[k]: v for k, v in sent.items()}
    if not cols:
        raise ApiError(422, "VALIDATION", "Tidak ada perubahan.")
    row = guard(lambda: admin_db().table("news").update(cols).eq("id", news_id).execute().data)
    if "image_url" in cols and cols["image_url"] != current.get("image_url"):
        _remove_image(current.get("image_url"))
    return _news(row[0])

@router.delete("/news/{news_id}", status_code=204)
def delete_news(news_id: str):
    current = _load_news(news_id)
    guard(lambda: admin_db().table("news").delete().eq("id", news_id).execute())
    _remove_image(current.get("image_url"))
    return _no_content()

@router.post("/news-image", status_code=201)
def upload_news_image(file: UploadFile = File(...)):
    ext = IMAGE_TYPES.get(file.content_type or "")
    if not ext:
        raise ApiError(422, "VALIDATION", "Hanya jpg, png, atau webp.")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise ApiError(413, "TOO_LARGE", "Ukuran gambar maksimal 5 MB.")
    path = f"news/{uuid.uuid4().hex}.{ext}"
    storage = admin_db().storage.from_(BUCKET)
    storage.upload(path, data, {"content-type": file.content_type})
    return {"url": storage.get_public_url(path)}