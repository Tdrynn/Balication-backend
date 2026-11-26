"""Data wisata untuk Home, Search, Detail, dan filter (publik, tanpa login)."""
from typing import Literal

from fastapi import APIRouter, Header, Query

from app.db import admin_db
from app.errors import ApiError
from app.mapping import SELECT_DESTINATION, parse_language, to_destination
from app.services import catalog

router = APIRouter(tags=["destinations"])


@router.get("/destinations")
def list_destinations(
    kind: Literal["Destination", "Activity", "Accommodation"] | None = None,
    regency: str | None = Query(default=None, description="id kabupaten, mis. 'badung'"),
    q: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    accept_language: str | None = Header(default=None),
):
    lang = parse_language(accept_language)

    # Tanpa filter: pakai cache (dipakai bersama chatbot dan perencana)
    if kind is None and regency is None and not q:
        data = catalog.all_active(lang)
        return {"data": data[offset : offset + limit], "total": len(data)}

    query = admin_db().table("destinations").select(SELECT_DESTINATION, count="exact").eq("is_active", True)
    if kind:
        query = query.eq("kind", kind)
    if regency:
        query = query.eq("regency_id", regency)
    if q:
        # buang karakter yang punya arti khusus pada filter PostgREST
        safe = "".join(c for c in q if c.isalnum() or c in " -")
        if safe.strip():
            query = query.or_(f"name.ilike.%{safe}%,area.ilike.%{safe}%,category.ilike.%{safe}%")
    res = query.order("rating", desc=True).range(offset, offset + limit - 1).execute()
    return {"data": [to_destination(r, lang) for r in res.data], "total": res.count}


@router.get("/destinations/popular")
def popular(limit: int = Query(default=10, ge=1, le=50), accept_language: str | None = Header(default=None)):
    lang = parse_language(accept_language)
    rows = (
        admin_db()
        .table("destinations")
        .select(SELECT_DESTINATION)
        .eq("is_active", True)
        .eq("is_popular", True)
        .order("rating", desc=True)
        .limit(limit)
        .execute()
        .data
    )
    return {"data": [to_destination(r, lang) for r in rows]}


@router.get("/destinations/{destination_id}")
def get_destination(destination_id: str, accept_language: str | None = Header(default=None)):
    rows = (
        admin_db()
        .table("destinations")
        .select(SELECT_DESTINATION)
        .eq("id", destination_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Destinasi tidak ditemukan.")
    return to_destination(rows[0], parse_language(accept_language))


@router.get("/meta/regencies")
def regencies():
    return {"data": admin_db().table("regencies").select("*").order("name").execute().data}


@router.get("/meta/preference-categories")
def preference_categories():
    rows = admin_db().table("preference_categories").select("*").order("sort_order").execute().data
    return {"data": rows}
