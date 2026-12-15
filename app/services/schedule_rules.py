"""Aturan jadwal harian (MURNI, tanpa database): batas lama di satu tempat dan jendela berangkat-kembali.

Angka-angkanya HARUS sama dengan src/lib/trip-planner.ts di aplikasi.
"""
import re
from typing import Any

STEP = 15
MIN_STAY = 30
MAX_STAY = {"dining": 90, "Destination": 240, "Activity": 360}

DAY_EARLIEST = 5 * 60    # 05.00
DAY_LATEST = 23 * 60     # 23.00
MIN_WINDOW = 4 * 60      # jendela minimal 4 jam

MAX_ITINERARIES = 30     # itinerary tersimpan per pengguna
MAX_DAYS_TOTAL = 21

DINING_RE = re.compile(r"culinary|restaurant|cafe|café|dining|warung|eatery|kuliner", re.I)


def stay_kind(dest: dict[str, Any]) -> str:
    if dest.get("kind") != "Accommodation" and DINING_RE.search(dest.get("category") or ""):
        return "dining"
    return dest.get("kind") or "Destination"


def max_stay(dest: dict[str, Any]) -> int:
    return MAX_STAY.get(stay_kind(dest), MAX_STAY["Destination"])


class RuleError(ValueError):
    pass


def check_day(day: dict[str, Any], dest_by_id: dict[str, dict[str, Any]], label: str) -> None:
    """day: {departMinutes?, returnMinutes?, returnTravelMinutes?, stops:[{destinationId,startMinutes,durationMinutes}]}"""
    stops = day["stops"]
    for s in stops:
        dest = dest_by_id.get(s["destinationId"])
        if dest is None:
            continue
        cap = max_stay(dest)
        if s["durationMinutes"] > cap:
            raise RuleError(f"{label}: lama di \"{dest.get('name', s['destinationId'])}\" maksimal {cap} menit.")
        if s["durationMinutes"] < MIN_STAY:
            raise RuleError(f"{label}: lama di satu tempat minimal {MIN_STAY} menit.")

    for a, b in zip(stops, stops[1:]):
        if a["startMinutes"] + a["durationMinutes"] > b["startMinutes"]:
            raise RuleError(f"{label}: jadwal tumpang tindih atau tidak berurutan.")

    depart, back = day.get("departMinutes"), day.get("returnMinutes")
    if depart is None and back is None:
        return
    if depart is None or back is None:
        raise RuleError(f"{label}: jam berangkat dan jam kembali harus diisi bersamaan.")
    if depart < DAY_EARLIEST or back > DAY_LATEST:
        raise RuleError(f"{label}: jam harus antara 05.00 dan 23.00.")
    if back - depart < MIN_WINDOW:
        raise RuleError(f"{label}: rentang berangkat sampai kembali minimal 4 jam.")
    if stops:
        if stops[0]["startMinutes"] < depart:
            raise RuleError(f"{label}: tempat pertama lebih awal dari jam berangkat.")
        end = stops[-1]["startMinutes"] + stops[-1]["durationMinutes"] + (day.get("returnTravelMinutes") or 0)
        if end > back:
            raise RuleError(f"{label}: jadwal (termasuk perjalanan pulang) melewati jam kembali.")


def check_itinerary(days: list[dict[str, Any]], dest_by_id: dict[str, dict[str, Any]], offset: int = 0) -> None:
    for i, d in enumerate(days):
        check_day(d, dest_by_id, f"Hari {offset + i + 1}")


def day_total_minutes(day: dict[str, Any]) -> int:
    """Total dari berangkat sampai tiba kembali di akomodasi."""
    stops = day["stops"]
    if not stops:
        return 0
    start = day.get("departMinutes")
    if start is None:
        start = stops[0]["startMinutes"] - (stops[0].get("travelMinutes") or 0)
    end = stops[-1]["startMinutes"] + stops[-1]["durationMinutes"] + (day.get("returnTravelMinutes") or 0)
    return max(0, end - start)
