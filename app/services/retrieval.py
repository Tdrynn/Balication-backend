"""Memilih destinasi yang relevan untuk konteks chatbot (RAG sederhana, tanpa embedding)."""
import re
from typing import Any

STOP_WORDS = {
    "di", "yang", "dan", "ke", "dari", "untuk", "dengan", "ada", "apa", "mau", "ingin", "saya", "aku",
    "the", "and", "for", "with", "what", "where", "best", "some", "any", "can", "you", "are",
}


def tokenize(message: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", message.lower()) if len(w) > 2 and w not in STOP_WORDS]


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
        hay = " ".join([d["name"], d["area"], d.get("regency") or "", d["category"], *d["tags"]]).lower()
        score = 3 * sum(1 for w in words if w in hay)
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
