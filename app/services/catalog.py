"""Akses data katalog (destinasi, kabupaten, kategori) dengan cache singkat."""
import time
from typing import Any, Callable

from app.db import admin_db
from app.mapping import SELECT_DESTINATION, to_destination

_TTL_SECONDS = 60
_cache: dict[str, tuple[float, Any]] = {}


def _cached(key: str, loader: Callable[[], Any]) -> Any:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    value = loader()
    _cache[key] = (now + _TTL_SECONDS, value)
    return value


def invalidate() -> None:
    """Panggil setelah data katalog berubah (dashboard admin menunggu cache habis saja, 60 detik)."""
    _cache.clear()


def all_active(language: str = "en") -> list[dict[str, Any]]:
    """Seluruh destinasi aktif (maks. 1000 baris per query Supabase; naikkan dengan paginasi bila perlu)."""

    def load() -> list[dict[str, Any]]:
        rows = (
            admin_db()
            .table("destinations")
            .select(SELECT_DESTINATION)
            .eq("is_active", True)
            .order("rating", desc=True)
            .range(0, 999)
            .execute()
            .data
        )
        return [to_destination(r, language) for r in rows]

    return _cached(f"all:{language}", load)


def by_ids(ids: list[str], language: str = "en") -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    rows = (
        admin_db()
        .table("destinations")
        .select(SELECT_DESTINATION)
        .in_("id", list(set(ids)))
        .eq("is_active", True)
        .execute()
        .data
    )
    return {r["id"]: to_destination(r, language) for r in rows}


def category_terms() -> dict[str, list[str]]:
    """{'beach': ['beach'], 'temples': ['temple','culture'], ...}"""

    def load() -> dict[str, list[str]]:
        rows = admin_db().table("preference_categories").select("id, match_terms").execute().data
        return {r["id"]: [t.lower() for t in r["match_terms"]] for r in rows}

    return _cached("category_terms", load)
