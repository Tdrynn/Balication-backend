"""Itinerary: simpan, edit, tambah hari, ambil yang terakhir, dan buat jadwal di server."""
from typing import Any

from fastapi import APIRouter, Depends, Header

from app.db import admin_db
from app.errors import ApiError
from app.mapping import parse_language
from app.schemas import AddDaysIn, DayIn, GenerateIn, ItineraryIn
from app.security import CurrentUser, current_user
from app.services import catalog, planner
from app.services.schedule_rules import MAX_DAYS_TOTAL, MAX_ITINERARIES, RuleError, check_itinerary

router = APIRouter(tags=["itineraries"])


@router.post("/itineraries/generate")
def generate(body: GenerateIn, accept_language: str | None = Header(default=None), _: CurrentUser = Depends(current_user)):
    """Menyusun jadwal TANPA menyimpannya. Simpan hasilnya dengan PUT /me/itineraries/latest."""
    lang = parse_language(accept_language)
    all_dest = catalog.all_active(lang)
    by_id = {d["id"]: d for d in all_dest}

    if body.selectedIds:
        unknown = [i for i in body.selectedIds if i not in by_id]
        if unknown:
            raise ApiError(422, "VALIDATION", f"Destinasi tidak dikenal: {', '.join(unknown)}")
        selected_ids = list(dict.fromkeys(body.selectedIds))
    else:
        pool = planner.candidates(all_dest, body.categories, body.regencyIds, catalog.category_terms())
        selected_ids = planner.preselect(pool, body.budgetMaxPerPerson, body.days, body.travelers)

    selected = [by_id[i] for i in selected_ids]
    if not any(d["kind"] != "Accommodation" for d in selected):
        raise ApiError(422, "VALIDATION", "Tidak ada destinasi yang cocok untuk dijadwalkan.")
    return planner.build(selected, body.days, body.travelers)


# ---------------------------------------------------------------------------
# Penulisan
# ---------------------------------------------------------------------------
def _dest_rows(db, days: list[DayIn], extra: list[str | None] = ()) -> dict[str, dict[str, Any]]:
    ids = {s.destinationId for d in days for s in d.stops}
    ids |= {d.stayDestinationId for d in days if d.stayDestinationId}
    ids |= {i for i in extra if i}
    if not ids:
        return {}
    rows = db.table("destinations").select("id, name, kind, category").in_("id", list(ids)).execute().data
    found = {r["id"]: r for r in rows}
    missing = sorted(ids - set(found))
    if missing:
        raise ApiError(422, "VALIDATION", f"Destinasi tidak dikenal: {', '.join(missing)}")
    return found


def _validate(days: list[DayIn], dest: dict[str, dict[str, Any]], offset: int = 0) -> None:
    try:
        check_itinerary([d.model_dump() for d in days], dest, offset)
    except RuleError as e:
        raise ApiError(422, "VALIDATION", str(e)) from e


def _write_days(db, itinerary_id: str, days: list[DayIn], start_index: int) -> None:
    day_rows = (
        db.table("itinerary_days")
        .insert(
            [
                {
                    "itinerary_id": itinerary_id,
                    "day_index": start_index + i,
                    "title": d.title,
                    "stay_destination_id": d.stayDestinationId,
                    "depart_minutes": d.departMinutes,
                    "return_minutes": d.returnMinutes,
                    "return_travel_minutes": d.returnTravelMinutes,
                }
                for i, d in enumerate(days)
            ]
        )
        .execute()
        .data
    )
    day_id = {r["day_index"]: r["id"] for r in day_rows}
    stops = [
        {
            "day_id": day_id[start_index + i],
            "position": pos,
            "destination_id": s.destinationId,
            "start_minutes": s.startMinutes,
            "duration_minutes": s.durationMinutes,
            "travel_minutes": s.travelMinutes,
            "travel_km": s.travelKm,
        }
        for i, d in enumerate(days)
        for pos, s in enumerate(d.stops)
    ]
    if stops:
        db.table("itinerary_stops").insert(stops).execute()


def _prune(db, user_id: str) -> None:
    """Itinerary lama TIDAK dihapus kecuali jumlahnya melewati MAX_ITINERARIES (yang paling lama dulu)."""
    old = (
        db.table("itineraries")
        .select("id")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .range(MAX_ITINERARIES, MAX_ITINERARIES + 200)
        .execute()
        .data
    )
    if old:
        db.table("itineraries").delete().in_("id", [r["id"] for r in old]).execute()


def _owned(db, user_id: str, itinerary_id: str) -> dict[str, Any]:
    rows = db.table("itineraries").select("*").eq("id", itinerary_id).eq("user_id", user_id).limit(1).execute().data
    if not rows:
        raise ApiError(404, "NOT_FOUND", "Itinerary tidak ditemukan.")
    return rows[0]


def _clear_days(db, itinerary_id: str) -> None:
    ids = [r["id"] for r in db.table("itinerary_days").select("id").eq("itinerary_id", itinerary_id).execute().data]
    if ids:
        db.table("itinerary_stops").delete().in_("day_id", ids).execute()
        db.table("itinerary_days").delete().in_("id", ids).execute()


@router.put("/me/itineraries/latest", status_code=200)
def save_latest(body: ItineraryIn, accept_language: str | None = Header(default=None), user: CurrentUser = Depends(current_user)):
    """Membuat itinerary BARU. Yang lama tetap tersimpan."""
    db = admin_db()
    dest = _dest_rows(db, body.days, [body.stayDestinationId])
    _validate(body.days, dest)

    created = (
        db.table("itineraries")
        .insert(
            {
                "user_id": user.id,
                "travelers": body.travelers,
                "total_cost": body.totalCost,
                "total_hours": body.totalHours,
                "stay_destination_id": body.stayDestinationId,
                "vehicle": body.vehicleId,
            }
        )
        .execute()
        .data[0]
    )
    _write_days(db, created["id"], body.days, 0)
    _prune(db, user.id)
    return _load(user.id, parse_language(accept_language), created["id"]) or {}


@router.put("/me/itineraries/{itinerary_id}", status_code=200)
def replace_itinerary(
    itinerary_id: str,
    body: ItineraryIn,
    accept_language: str | None = Header(default=None),
    user: CurrentUser = Depends(current_user),
):
    """Menyimpan perubahan (durasi, jam, dll.) pada itinerary yang sudah ada, tanpa membuat salinan."""
    db = admin_db()
    _owned(db, user.id, itinerary_id)
    dest = _dest_rows(db, body.days, [body.stayDestinationId])
    _validate(body.days, dest)
    db.table("itineraries").update(
        {
            "travelers": body.travelers,
            "total_cost": body.totalCost,
            "total_hours": body.totalHours,
            "stay_destination_id": body.stayDestinationId,
            "vehicle": body.vehicleId,
        }
    ).eq("id", itinerary_id).execute()
    _clear_days(db, itinerary_id)
    _write_days(db, itinerary_id, body.days, 0)
    return _load(user.id, parse_language(accept_language), itinerary_id) or {}


@router.post("/me/itineraries/{itinerary_id}/days", status_code=200)
def add_days(
    itinerary_id: str,
    body: AddDaysIn,
    accept_language: str | None = Header(default=None),
    user: CurrentUser = Depends(current_user),
):
    """Menambah hari di bawah hari yang ada. Hari lama tidak diubah."""
    db = admin_db()
    _owned(db, user.id, itinerary_id)
    existing = db.table("itinerary_days").select("day_index").eq("itinerary_id", itinerary_id).execute().data
    start = max((r["day_index"] for r in existing), default=-1) + 1
    if start + len(body.days) > MAX_DAYS_TOTAL:
        raise ApiError(422, "VALIDATION", f"Total hari maksimal {MAX_DAYS_TOTAL}.")
    dest = _dest_rows(db, body.days)
    _validate(body.days, dest, offset=start)
    _write_days(db, itinerary_id, body.days, start)
    db.table("itineraries").update({"total_cost": body.totalCost, "total_hours": body.totalHours}).eq("id", itinerary_id).execute()
    return _load(user.id, parse_language(accept_language), itinerary_id) or {}


# ---------------------------------------------------------------------------
# Pembacaan
# ---------------------------------------------------------------------------
_SELECT = (
    "*, itinerary_days(id, day_index, title, stay_destination_id, depart_minutes, return_minutes, return_travel_minutes, "
    "itinerary_stops(position, destination_id, start_minutes, duration_minutes, travel_minutes, travel_km))"
)


def _load(user_id: str, lang: str, itinerary_id: str | None = None) -> dict[str, Any] | None:
    q = admin_db().table("itineraries").select(_SELECT).eq("user_id", user_id)
    if itinerary_id:
        q = q.eq("id", itinerary_id)
    rows = q.order("created_at", desc=True).limit(1).execute().data
    if not rows:
        return None
    it = rows[0]
    days = sorted(it["itinerary_days"], key=lambda d: d["day_index"])
    ids = [s["destination_id"] for d in days for s in d["itinerary_stops"]]
    ids += [d["stay_destination_id"] for d in days if d.get("stay_destination_id")]
    if it.get("stay_destination_id"):
        ids.append(it["stay_destination_id"])
    dest = catalog.by_ids(ids, lang)

    return {
        "id": it["id"],
        "createdAt": it["created_at"],
        "travelers": it["travelers"],
        "totalCost": it["total_cost"],
        "totalHours": it["total_hours"],
        "stayDestinationId": it.get("stay_destination_id"),
        "vehicleId": it.get("vehicle") or "car",
        "stay": dest.get(it.get("stay_destination_id") or ""),
        "days": [
            {
                "title": d["title"],
                "stayDestinationId": d.get("stay_destination_id"),
                "stay": dest.get(d.get("stay_destination_id") or ""),
                "departMinutes": d.get("depart_minutes"),
                "returnMinutes": d.get("return_minutes"),
                "returnTravelMinutes": d.get("return_travel_minutes"),
                "stops": [
                    {
                        "destinationId": s["destination_id"],
                        "startMinutes": s["start_minutes"],
                        "durationMinutes": s["duration_minutes"],
                        "travelMinutes": s.get("travel_minutes"),
                        "travelKm": s.get("travel_km"),
                        "destination": dest.get(s["destination_id"]),
                    }
                    for s in sorted(d["itinerary_stops"], key=lambda s: s["position"])
                ],
            }
            for d in days
        ],
    }


def _load_latest(user_id: str, lang: str) -> dict[str, Any] | None:
    """Dipakai juga oleh chat.py."""
    return _load(user_id, lang)


@router.get("/me/itineraries/latest")
def get_latest(accept_language: str | None = Header(default=None), user: CurrentUser = Depends(current_user)):
    result = _load(user.id, parse_language(accept_language))
    if result is None:
        raise ApiError(404, "NOT_FOUND", "Belum ada itinerary tersimpan.")
    return result
