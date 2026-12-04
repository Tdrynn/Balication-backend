"""POST /chat: chatbot yang dibekali konteks aplikasi (katalog, preferensi, wishlist)."""
import logging
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends

from app.config import get_settings
from app.db import admin_db
from app.errors import ApiError
from app.schemas import ChatIn
from app.security import CurrentUser, current_user
from app.services import catalog, llm
from app.routers.itineraries import _load_latest
from app.services.retrieval import (
    describe,
    describe_itinerary,
    itinerary_ids,
    pick_candidates,
    place_card,
    validate_plan,
    wants_plan,
)

router = APIRouter(tags=["chat"])
log = logging.getLogger("balication.chat")

_hits: dict[str, deque[float]] = defaultdict(deque)


def _check_rate(user_id: str) -> None:
    """Batas per pengguna (di memori; untuk beberapa proses/server pakai Redis)."""
    limit = get_settings().chat_rate_per_minute
    now = time.monotonic()
    window = _hits[user_id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit:
        raise ApiError(429, "RATE_LIMITED", "Terlalu banyak pesan. Coba lagi sebentar lagi.")
    window.append(now)


@router.post("/chat")
def chat(body: ChatIn, user: CurrentUser = Depends(current_user)):
    _check_rate(user.id)
    db = admin_db()

    # 1. Konteks pengguna
    pref_ids = [r["category_id"] for r in db.table("user_preferences").select("category_id").eq("user_id", user.id).execute().data]
    wish_ids = [r["destination_id"] for r in db.table("wishlist").select("destination_id").eq("user_id", user.id).execute().data]
    terms = catalog.category_terms()
    pref_terms = [t for pid in pref_ids for t in terms.get(pid, [])]

    # 2. Itinerary tersimpan (dibaca dari database; aplikasi menyinkronkannya setiap kali disimpan)
    try:
        saved = _load_latest(user.id, body.language)
    except Exception:
        log.warning("Gagal membaca itinerary pengguna", exc_info=True)
        saved = None

    # 3. Konteks katalog: destinasi paling relevan dengan pertanyaan
    all_dest = catalog.all_active(body.language)
    by_id = {d["id"]: d for d in all_dest}
    history_text = " ".join(h.text for h in body.history[-4:])
    planning = wants_plan(body.message, history_text)
    candidates = pick_candidates(
        all_dest, body.message, pref_terms, planning, must_include=[*itinerary_ids(saved), *wish_ids]
    )
    wishlist_names = [by_id[i]["name"] for i in wish_ids if i in by_id][:8]

    # 4. Panggil model (riwayat dibatasi 10 pesan terakhir)
    history = [{"role": h.role, "content": h.text} for h in body.history[-10:]]
    system = llm.system_prompt(
        body.language, pref_ids, wishlist_names, [describe(d) for d in candidates], describe_itinerary(saved)
    )
    raw, provider = llm.complete(
        system, [*history, {"role": "user", "content": body.message}], body.language, candidates, planning
    )

    # 5. Validasi: hanya id yang ada di daftar kandidat yang boleh menjadi kartu / bagian plan
    out = llm.parse_output(raw)
    reply, place_ids = out["reply"], out["placeIds"]
    allowed = {d["id"]: d for d in candidates}
    places = [place_card(allowed[i]) for i in dict.fromkeys(place_ids) if i in allowed][:4]
    plan = validate_plan(out["plan"], allowed)
    if plan:
        plan["places"] = [place_card(allowed[i]) for i in plan["placeIds"]]
    if not reply:
        reply = "Maaf, coba tanyakan dengan cara lain." if body.language == "id" else "Sorry, please try rephrasing."

    # 6. Catat percakapan (untuk dashboard admin); gagal mencatat tidak boleh menggagalkan jawaban
    try:
        db.table("chat_messages").insert(
            [
                # place_ids wajib diisi eksplisit: insert massal mengirim null untuk kolom yang tidak ada di salah satu baris
                {"user_id": user.id, "role": "user", "content": body.message, "place_ids": [], "provider": provider},
                {
                    "user_id": user.id,
                    "role": "assistant",
                    "content": reply,
                    "place_ids": [p["id"] for p in places],
                    "provider": provider,
                },
            ]
        ).execute()
    except Exception as exc:
        # Lihat pesan ini di terminal uvicorn bila log chatbot di panel admin kosong.
        log.error("GAGAL MENCATAT CHAT ke tabel chat_messages: %s", exc, exc_info=True)

    return {"reply": reply, "places": places, "plan": plan}