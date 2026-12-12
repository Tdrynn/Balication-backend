"""Memilih destinasi yang relevan untuk konteks chatbot (RAG sederhana, tanpa embedding)."""
import re
from typing import Any

STOP_WORDS = {
    "di", "yang", "dan", "ke", "dari", "untuk", "dengan", "ada", "apa", "mau", "ingin", "saya", "aku",
    "the", "and", "for", "with", "what", "where", "best", "some", "any", "can", "you", "are",
    # kata umum yang tidak membedakan tempat (rating hanya dipakai sebagai pengurut)
    "bali", "rating", "tertinggi", "terbaik", "berdasarkan", "beberapa", "pilihan", "berikan", "kasih",
    "rekomendasi", "rekomendasikan", "tempat", "wisata", "top", "highest", "give", "recommend", "list",
    "itinerary", "itinerari", "rencana", "jadwal", "susun", "buat", "buatkan", "hari", "days", "day", "trip", "plan",
    "perjalanan", "liburan", "tolong", "bisa", "bisakah", "saya", "anda", "kamu", "create", "make", "build",
}

PLAN_RE = re.compile(r"itinerar|rencana|jadwal|susun|\btrip\b|\bplan\b|\d+\s*(hari|day)|perjalanan|liburan", re.I)


def wants_plan(message: str, history_text: str = "") -> bool:
    """Perkiraan kasar: apakah pengguna sedang membahas itinerary? (memperbesar daftar kandidat)."""
    return bool(PLAN_RE.search(message) or PLAN_RE.search(history_text[-400:]))

# Kata Indonesia -> kata yang muncul di data (kategori/tag/nama berbahasa Inggris)
SYNONYMS = {
    "pantai": ["beach"], "pura": ["temple"], "candi": ["temple"], "budaya": ["culture", "cultural"],
    "air": ["waterfall"], "terjun": ["waterfall"], "gunung": ["mountain", "volcano", "hiking"],
    "sawah": ["rice", "terrace"], "alam": ["nature"], "belanja": ["shopping"], "kuliner": ["culinary", "restaurant", "food"],
    "makan": ["restaurant", "culinary", "food"], "restoran": ["restaurant"], "kafe": ["cafe"],
    "selam": ["diving", "scuba"], "snorkeling": ["snorkel"], "selancar": ["surf"], "hotel": ["hotel", "stay"],
    "penginapan": ["hotel", "villa", "stay"], "vila": ["villa"], "murah": ["free"], "gratis": ["free"],
    "keluarga": ["family"], "anak": ["family", "kids"], "taman": ["park", "garden"], "pasar": ["market"],
    "senja": ["sunset"], "matahari": ["sunrise", "sunset"], "pijat": ["spa", "massage"], "spa": ["spa"],
}


def tokenize(message: str) -> list[list[str]]:
    """Satu kelompok per kata pesan: [kata, *padanan Inggris]. Kelompok dihitung sekali saat mencocokkan."""
    return [
        [w, *SYNONYMS.get(w, [])]
        for w in re.split(r"[^a-z0-9]+", message.lower())
        if len(w) > 2 and w not in STOP_WORDS
    ]


def _haystack(d: dict[str, Any]) -> str:
    id_tr = (d.get("translations") or {}).get("id") or {}
    return " ".join(
        [d["name"], d["area"], d.get("regency") or "", d["category"], *d["tags"],
         id_tr.get("category") or "", *(id_tr.get("tags") or [])]
    ).lower()


def retrieve(
    all_dest: list[dict[str, Any]],
    message: str,
    preference_terms: list[str],
    limit: int = 12,
) -> list[dict[str, Any]]:
    """Skor = 3 x jumlah kata pesan yang cocok + 1 bila cocok minat pengguna + rating/5 (pemecah seri)."""
    words = tokenize(message)
    scored = []
    for d in all_dest:
        hay = _haystack(d)
        score = 3 * sum(1 for group in words if any(w in hay for w in group))
        if any(t in hay for t in preference_terms):
            score += 1
        score += d["rating"] / 5
        scored.append((score, d))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [d for _, d in scored[:limit]]


def describe(d: dict[str, Any]) -> str:
    price = "gratis" if d["price"] == 0 else f"Rp{d['price']}/{'malam' if d['priceUnit'] == 'night' else 'orang'}"
    return f"- id={d['id']} | {d['name']} | {d['kind']} | {d['category']} | {d['area']} | {price} | jam {d['hours']} | rating {d['rating']}"


def place_card(d: dict[str, Any]) -> dict[str, Any]:
    """Bentuk 'Place' yang dibaca src/lib/chat-api.ts."""
    price = "Free" if d["price"] == 0 else f"Est. IDR {round(d['price'] / 1000)}K"
    return {
        "id": d["id"],
        "name": d["name"],
        "area": d["area"],
        "rating": d["rating"],
        "hours": d["hours"],
        "price": price,
        "imageUrl": d["images"][0] if d["images"] else None,
    }


def pick_candidates(
    all_dest: list[dict[str, Any]],
    message: str,
    preference_terms: list[str],
    planning: bool,
    must_include: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Kandidat untuk model. Mode itinerary: lebih banyak tempat, minimal 2 penginapan, plus wishlist/itinerary pengguna."""
    if not planning:
        return retrieve(all_dest, message, preference_terms, limit=12)
    ranked = retrieve(all_dest, message, preference_terms, limit=len(all_dest))
    picked = ranked[:30]
    have = {d["id"] for d in picked}
    stays = [d for d in ranked if d["kind"] == "Accommodation"]
    for d in stays[:2]:
        if d["id"] not in have:
            picked.append(d)
            have.add(d["id"])
    by_id = {d["id"]: d for d in all_dest}
    for i in must_include or []:
        if i in by_id and i not in have:
            picked.append(by_id[i])
            have.add(i)
    return picked


def describe_itinerary(it: dict[str, Any] | None) -> list[str]:
    """Itinerary tersimpan -> baris teks untuk prompt (hanya nama, wilayah, jam)."""
    if not it:
        return ["(belum ada)"]
    lines = [f"Jumlah wisatawan: {it['travelers']}, perkiraan total biaya: Rp{it['totalCost']}"]
    if it.get("stay"):
        lines.append(f"Penginapan: {it['stay']['name']} ({it['stay']['area']}) [id={it['stay']['id']}]")
    for n, day in enumerate(it["days"], start=1):
        parts = []
        for s in day["stops"]:
            d = s.get("destination")
            if not d:
                continue
            h, m = divmod(int(s["startMinutes"]) % 1440, 60)
            parts.append(f"{h:02d}.{m:02d} {d['name']} ({d['area']}, {s['durationMinutes']} mnt) [id={d['id']}]")
        lines.append(f"Hari {n} - {day['title']}: " + "; ".join(parts))
    return lines


def itinerary_ids(it: dict[str, Any] | None) -> list[str]:
    if not it:
        return []
    ids = [s["destinationId"] for day in it["days"] for s in day["stops"]]
    if it.get("stayDestinationId"):
        ids.append(it["stayDestinationId"])
    return ids


MAX_DAYS = 7
MAX_PER_DAY = 4
MAX_MEALS_PER_DAY = 2
DINING_RE = re.compile(r"culinary|restaurant|cafe|café|dining|warung|eatery|kuliner", re.I)  # sama dengan isDining di aplikasi


def is_dining(d: dict[str, Any]) -> bool:
    return d["kind"] != "Accommodation" and bool(DINING_RE.search(d.get("category") or ""))


def validate_plan(plan: dict[str, Any] | None, allowed: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Rapikan 'plan' dari model: id harus ada di kandidat, 1-7 hari, <=4 tempat/hari, <=1 penginapan."""
    if not isinstance(plan, dict):
        return None
    try:
        days = int(plan.get("days"))
    except (TypeError, ValueError):
        return None
    days = max(1, min(MAX_DAYS, days))
    raw_ids = plan.get("placeIds")
    if not isinstance(raw_ids, list):
        return None
    visits: list[str] = []
    meals: list[str] = []
    stay: str | None = None
    for i in dict.fromkeys(x for x in raw_ids if isinstance(x, str)):
        d = allowed.get(i)
        if d is None:
            continue
        if d["kind"] == "Accommodation":
            stay = stay or i
        elif is_dining(d):
            meals.append(i)
        else:
            visits.append(i)
    visits = visits[: days * MAX_PER_DAY]
    meals = meals[: days * MAX_MEALS_PER_DAY]
    if not visits and not meals:
        return None
    try:
        travelers = int(plan["travelers"]) if plan.get("travelers") is not None else None
    except (TypeError, ValueError):
        travelers = None
    if travelers is not None:
        travelers = max(1, min(20, travelers))
    ids = [*visits, *meals, *([stay] if stay else [])]
    return {"days": days, "travelers": travelers, "placeIds": ids}