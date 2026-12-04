"""Mengubah baris database menjadi JSON yang dibaca aplikasi (lihat BACKEND_GUIDE.md bagian 4.2)."""
from typing import Any

# Satu query mengambil destinasi lengkap dengan kabupaten, foto, dan tag
SELECT_DESTINATION = "*, regencies(name), destination_images(url, position), destination_tags(tag)"


# Terjemahan Indonesia untuk kategori dan tag (kunci = huruf kecil). Yang tidak ada di sini tampil apa adanya.
ID_LABELS = {
    "nature": "Alam", "museum & art": "Museum & Seni", "beach": "Pantai", "amusement parks": "Taman Hiburan",
    "theme parks": "Taman Hiburan", "shopping": "Belanja", "temples & culture": "Pura & Budaya",
    "culinary": "Kuliner", "water sport": "Olahraga Air", "waterfall": "Air Terjun",
    "zoo & wildlife": "Kebun Binatang & Satwa", "hotel & resort": "Hotel & Resor",
    "hiking & trekking": "Hiking & Trekking", "water park": "Taman Air", "spa & wellness": "Spa & Kebugaran",
    "villa": "Vila", "guest house": "Penginapan", "guesthouse": "Penginapan", "cultural experience": "Pengalaman Budaya",
    "adventure": "Petualangan", "destination": "Destinasi", "activity": "Aktivitas", "accommodation": "Akomodasi",
    "family": "Keluarga", "sunset": "Matahari Terbenam", "sunrise": "Matahari Terbit", "photography": "Fotografi",
    "pool": "Kolam Renang",
}


def label_id(text: str) -> str:
    text = text.strip()
    return ID_LABELS.get(text.lower(), text)


def label_id_list(text: str) -> str:
    """'Nature, Beach' -> 'Alam, Pantai' (jumlah dan urutan bagian tetap sama)."""
    return ", ".join(label_id(p) for p in text.split(","))


def to_destination(row: dict[str, Any], language: str = "en") -> dict[str, Any]:
    """`language` tidak lagi mengubah teks: Inggris selalu di field utama, Indonesia di `translations.id`.
    Dengan begitu aplikasi bisa berganti bahasa seketika tanpa memuat ulang data."""
    images = sorted(row.get("destination_images") or [], key=lambda i: i.get("position", 0))
    regency = row.get("regencies") or {}
    category = row.get("category") or ""
    tags = [t["tag"] for t in (row.get("destination_tags") or [])]
    description_id = row.get("description_id")

    return {
        "id": row["id"],
        "kind": row["kind"],
        "name": row["name"],
        "category": category,
        "area": row.get("area") or "",
        "regency": regency.get("name"),
        "regencyId": row.get("regency_id"),
        "rating": float(row.get("rating") or 0),
        "reviews": int(row.get("reviews") or 0),
        "price": int(row.get("price") or 0),
        "priceUnit": row.get("price_unit") or "person",
        "hours": row.get("hours") or "-",
        "description": row.get("description") or "",
        "tags": tags,
        "images": [i["url"] for i in images],
        "latitude": row.get("latitude"),
        "longitude": row.get("longitude"),
        "mapsUrl": row.get("maps_url"),
        "translations": {
            "id": {
                "description": description_id or row.get("description") or "",
                "category": label_id_list(category),
                "tags": [label_id(t) for t in tags],
            }
        },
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
