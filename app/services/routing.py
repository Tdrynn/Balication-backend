"""Jarak dan waktu mengemudi antar titik lewat OSRM (OpenStreetMap, mobil).

Satu panggilan /route untuk satu hari: OSRM mengembalikan satu 'leg' untuk setiap pasangan titik berurutan.
Server publik https://router.project-osrm.org hanya untuk pemakaian ringan (maks. ~1 permintaan/detik, tanpa jaminan);
untuk produksi jalankan OSRM sendiri atau pakai layanan berbayar, lalu isi OSRM_URL di .env.

OSRM menghitung waktu tanpa kemacetan; faktor kemacetan dan waktu parkir ditambahkan di aplikasi (trip-planner.ts).
"""
import logging
import time
from typing import Any, Callable

import httpx

from app.config import get_settings

log = logging.getLogger("balication.routing")

TIMEOUT = httpx.Timeout(8.0, connect=4.0)
CACHE_TTL = 24 * 3600
CACHE_MAX = 1000
MAX_POINTS = 15

Point = tuple[float, float]  # (lat, lng)
_cache: dict[str, tuple[float, list[dict[str, float]]]] = {}


def cache_key(points: list[Point]) -> str:
    """Koordinat dibulatkan ke 5 desimal (~1 m) supaya titik yang sama memakai hasil yang sama."""
    return ";".join(f"{lng:.5f},{lat:.5f}" for lat, lng in points)


def parse_osrm(data: dict[str, Any], expected_legs: int) -> list[dict[str, float]] | None:
    """Ambil [{km, driveMinutes}] dari respons OSRM; None bila tidak lengkap."""
    if data.get("code") != "Ok":
        return None
    routes = data.get("routes") or []
    legs = routes[0].get("legs") if routes else None
    if not isinstance(legs, list) or len(legs) != expected_legs:
        return None
    out = []
    for leg in legs:
        try:
            out.append({"km": round(float(leg["distance"]) / 1000, 1), "driveMinutes": round(float(leg["duration"]) / 60, 1)})
        except (KeyError, TypeError, ValueError):
            return None
    return out


def _fetch(points: list[Point]) -> dict[str, Any]:
    base = get_settings().osrm_url.rstrip("/")
    coords = ";".join(f"{lng:.5f},{lat:.5f}" for lat, lng in points)  # OSRM memakai urutan lng,lat
    res = httpx.get(
        f"{base}/route/v1/driving/{coords}",
        params={"overview": "false", "steps": "false", "alternatives": "false"},
        headers={"User-Agent": "balication-backend/1.0"},
        timeout=TIMEOUT,
    )
    res.raise_for_status()
    return res.json()


def road_legs(points: list[Point], fetch: Callable[[list[Point]], dict[str, Any]] = _fetch) -> list[dict[str, float]] | None:
    """Leg ke-i = titik i -> titik i+1. None bila OSRM gagal (pemanggil memakai perkiraan sendiri)."""
    if len(points) < 2 or len(points) > MAX_POINTS:
        return None
    key = cache_key(points)
    now = time.monotonic()
    hit = _cache.get(key)
    if hit and hit[0] > now:
        return hit[1]
    try:
        legs = parse_osrm(fetch(points), len(points) - 1)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("OSRM gagal: %s", exc)
        return None
    if legs is None:
        log.warning("Respons OSRM tidak lengkap untuk %d titik", len(points))
        return None
    if len(_cache) >= CACHE_MAX:
        _cache.clear()
    _cache[key] = (now + CACHE_TTL, legs)
    return legs