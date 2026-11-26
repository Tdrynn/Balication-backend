"""Penyusun itinerary (cerminan logika di src/lib/itinerary.ts pada aplikasi).

Fungsi-fungsi di sini MURNI (tanpa akses database) supaya mudah diuji.
"""
from typing import Any

from app.mapping import matches_categories

DAY_START = 9 * 60          # 09.00
TRAVEL_GAP = 45             # menit antar tempat
STOP_MINUTES = {"Destination": 120, "Activity": 180, "Accommodation": 0}


def stop_cost(d: dict[str, Any], travelers: int, nights: int) -> int:
    if d["priceUnit"] == "night":
        return d["price"] * max(1, nights)
    return d["price"] * travelers


def candidates(
    all_dest: list[dict[str, Any]],
    category_ids: list[str],
    regency_ids: list[str],
    terms: dict[str, list[str]],
) -> list[dict[str, Any]]:
    """Destinasi yang cocok kategori dan wilayah; jika tidak ada yang cocok, longgarkan."""
    by_region = [d for d in all_dest if not regency_ids or d.get("regencyId") in regency_ids]
    by_category = (
        [d for d in by_region if matches_categories(d, category_ids, terms)] if category_ids else by_region
    )
    pool = by_category or by_region or all_dest
    return sorted(pool, key=lambda d: d["rating"], reverse=True)


def preselect(
    pool: list[dict[str, Any]],
    budget_per_person: int | None,
    days: int,
    travelers: int,
) -> list[str]:
    """Tempat berating tertinggi sampai anggaran habis, ditambah satu penginapan yang muat."""
    budget = float("inf") if budget_per_person is None else budget_per_person
    nights = max(1, days - 1)
    max_stops = max(2, days * 3)
    chosen: list[str] = []
    spent = 0.0
    stops = 0
    has_stay = False

    for d in pool:
        per_person = stop_cost(d, travelers, nights) / travelers
        if spent + per_person > budget:
            continue
        if d["kind"] == "Accommodation":
            if has_stay:
                continue
            has_stay = True
        else:
            if stops >= max_stops:
                continue
            stops += 1
        spent += per_person
        chosen.append(d["id"])
    return chosen


def _place_name(area: str) -> str:
    return (area.split(",")[0].strip() if area else "") or area


def build(selected: list[dict[str, Any]], days: int, travelers: int) -> dict[str, Any]:
    days = max(1, days)
    travelers = max(1, travelers)
    stay = next((d for d in selected if d["kind"] == "Accommodation"), None)
    visits = [d for d in selected if d["kind"] != "Accommodation"]

    # Kelompokkan yang berdekatan: urut kabupaten, lalu lintang (utara ke selatan)
    ordered = sorted(visits, key=lambda d: (d.get("regencyId") or "", -(d.get("latitude") or 0.0)))

    # Bagi rata: 7 tempat / 3 hari -> 3, 2, 2
    per_day = [len(ordered) // days + (1 if i < len(ordered) % days else 0) for i in range(days)]

    result_days: list[dict[str, Any]] = []
    cursor = 0
    for count in per_day:
        chunk = ordered[cursor : cursor + count]
        cursor += count
        if not chunk:
            continue
        time_cursor = DAY_START
        stops = []
        for d in chunk:
            duration = STOP_MINUTES[d["kind"]]
            stops.append(
                {
                    "destinationId": d["id"],
                    "startMinutes": time_cursor,
                    "durationMinutes": duration,
                    "destination": d,
                }
            )
            time_cursor += duration + TRAVEL_GAP
        places = list(dict.fromkeys(_place_name(d["area"]) for d in chunk))[:2]
        result_days.append({"title": " & ".join(places), "stops": stops})

    nights = max(1, days - 1)
    total_cost = sum(stop_cost(d, travelers, nights) for d in selected)
    total_hours = round(sum(s["durationMinutes"] for day in result_days for s in day["stops"]) / 60)

    return {
        "travelers": travelers,
        "totalCost": total_cost,
        "totalHours": total_hours,
        "stayDestinationId": stay["id"] if stay else None,
        "stay": stay,
        "days": result_days,
    }
