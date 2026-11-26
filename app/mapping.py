"""Mengubah baris database menjadi JSON yang dibaca aplikasi (lihat BACKEND_GUIDE.md bagian 4.2)."""
from typing import Any

# Satu query mengambil destinasi lengkap dengan kabupaten, foto, dan tag
SELECT_DESTINATION = "*, regencies(name), destination_images(url, position), destination_tags(tag)"


def to_destination(row: dict[str, Any], language: str = "en") -> dict[str, Any]:
    images = sorted(row.get("destination_images") or [], key=lambda i: i.get("position", 0))
    regency = row.get("regencies") or {}
    description = row.get("description") or ""
    if language == "id" and row.get("description_id"):
        description = row["description_id"]

    return {
        "id": row["id"],
        "kind": row["kind"],
        "name": row["name"],
        "category": row["category"],
        "area": row.get("area") or "",
        "regency": regency.get("name"),
        "regencyId": row.get("regency_id"),
        "rating": float(row.get("rating") or 0),
        "reviews": int(row.get("reviews") or 0),
        "price": int(row.get("price") or 0),
        "priceUnit": row.get("price_unit") or "person",
        "hours": row.get("hours") or "-",
        "description": description,
        "tags": [t["tag"] for t in (row.get("destination_tags") or [])],
        "images": [i["url"] for i in images],
        "latitude": row.get("latitude"),
        "longitude": row.get("longitude"),
    }


def haystack(destination: dict[str, Any]) -> str:
    """Teks yang dicocokkan dengan kata kunci kategori preferensi (huruf kecil)."""
    return " ".join([destination.get("category", ""), *destination.get("tags", [])]).lower()


def matches_categories(destination: dict[str, Any], category_ids: list[str], terms: dict[str, list[str]]) -> bool:
    text = haystack(destination)
    return any(any(term in text for term in terms.get(cid, [])) for cid in category_ids)


def parse_language(header: str | None) -> str:
    """'id-ID,id;q=0.9,en;q=0.8' -> 'id'. Hanya 'id' dan 'en' yang dipakai."""
    if not header:
        return "en"
    first = header.split(",")[0].strip().lower()[:2]
    return "id" if first == "id" else "en"
