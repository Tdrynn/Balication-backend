"""Itinerary: simpan/ambil yang terakhir, dan buat jadwal di server."""
from typing import Any

from fastapi import APIRouter, Depends, Header

from app.db import admin_db
from app.errors import ApiError
from app.mapping import parse_language
from app.schemas import GenerateIn, ItineraryIn
from app.security import CurrentUser, current_user
from app.services import catalog, planner

router = APIRouter(tags=["itineraries"])

KEEP_LAST = 5  # riwayat itinerary per pengguna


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


@router.put("/me/itineraries/latest", status_code=200)
def save_latest(body: ItineraryIn, accept_language: str | None = Header(default=None), user: CurrentUser = Depends(current_user)):
    db = admin_db()

    ids = {s.destinationId for day in body.days for s in day.stops}
    if body.stayDestinationId:
        ids.add(body.stayDestinationId)
    found = {r["id"] for r in db.table("destinations").select("id").in_("id", list(ids)).execute().data} if ids else set()
    missing = sorted(ids - found)
    if missing:
        raise ApiError(422, "VALIDATION", f"Destinasi tidak dikenal: {', '.join(missing)}")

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
    itinerary_id = created["id"]

    day_rows = (
        db.table("itinerary_days")
        .insert([{"itinerary_id": itinerary_id, "day_index": i, "title": d.title} for i, d in enumerate(body.days)])
        .execute()
        .data
    )
    day_id_by_index = {r["day_index"]: r["id"] for r in day_rows}
    stop_rows = [
        {
            "day_id": day_id_by_index[i],
            "position": pos,
            "destination_id": s.destinationId,
            "start_minutes": s.startMinutes,
            "duration_minutes": s.durationMinutes,
        }
        for i, d in enumerate(body.days)
        for pos, s in enumerate(d.stops)
    ]
    if stop_rows:
        db.table("itinerary_stops").insert(stop_rows).execute()

    # Simpan hanya KEEP_LAST terakhir
    old = (
        db.table("itineraries")
        .select("id")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .range(KEEP_LAST, KEEP_LAST + 100)
        .execute()
        .data
    )
    if old:
        db.table("itineraries").delete().in_("id", [r["id"] for r in old]).execute()

    return _load_latest(user.id, parse_language(accept_language)) or {}


def _load_latest(user_id: str, lang: str) -> dict[str, Any] | None:
    rows = (
        admin_db()
        .table("itineraries")
        .select("*, itinerary_days(id, day_index, title, itinerary_stops(position, destination_id, start_minutes, duration_minutes))")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    if not rows:
        return None
    it = rows[0]
    days = sorted(it["itinerary_days"], key=lambda d: d["day_index"])
    ids = [s["destination_id"] for d in days for s in d["itinerary_stops"]]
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
                "stops": [
                    {
                        "destinationId": s["destination_id"],
                        "startMinutes": s["start_minutes"],
                        "durationMinutes": s["duration_minutes"],
                        "destination": dest.get(s["destination_id"]),
                    }
                    for s in sorted(d["itinerary_stops"], key=lambda s: s["position"])
                ],
            }
            for d in days
        ],
    }


@router.get("/me/itineraries/latest")
def get_latest(accept_language: str | None = Header(default=None), user: CurrentUser = Depends(current_user)):
    result = _load_latest(user.id, parse_language(accept_language))
    if result is None:
        raise ApiError(404, "NOT_FOUND", "Belum ada itinerary tersimpan.")
    return result