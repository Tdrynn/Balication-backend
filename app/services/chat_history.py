"""Ubah baris chat_messages menjadi pesan yang dibaca aplikasi (src/lib/chat-api.ts)."""
from typing import Any

from app.services.retrieval import place_card

ROLE_TO_APP = {"user": "user", "assistant": "ai"}


def _cards(ids: list[str] | None, by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Kartu tempat; tempat yang sudah dinonaktifkan/dihapus dilewati."""
    return [place_card(by_id[i]) for i in (ids or []) if i in by_id]


def referenced_ids(rows: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    for r in rows:
        ids.extend(r.get("place_ids") or [])
        plan = r.get("plan")
        if isinstance(plan, dict):
            ids.extend(i for i in plan.get("placeIds", []) if isinstance(i, str))
    return list(dict.fromkeys(ids))


def to_messages(rows: list[dict[str, Any]], by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """rows harus sudah berurutan dari yang terlama."""
    out: list[dict[str, Any]] = []
    for r in rows:
        role = ROLE_TO_APP.get(r["role"])
        if role is None:
            continue
        item: dict[str, Any] = {
            "id": f"h{r['id']}",
            "role": role,
            "text": r["content"],
            "createdAt": r["created_at"],
        }
        places = _cards(r.get("place_ids"), by_id)
        if places:
            item["places"] = places
        plan = r.get("plan")
        if isinstance(plan, dict):
            cards = _cards(plan.get("placeIds"), by_id)
            if cards:
                item["plan"] = {
                    "days": plan.get("days", 1),
                    "travelers": plan.get("travelers"),
                    "placeIds": [c["id"] for c in cards],
                    "places": cards,
                }
        out.append(item)
    return out