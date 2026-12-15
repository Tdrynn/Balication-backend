"""Berita beranda (publik, tanpa login). Dikelola admin lewat /admin/news."""
from fastapi import APIRouter

from app.db import admin_db

router = APIRouter(tags=["news"])


@router.get("/news")
def list_news():
    """Berita aktif berurutan sesuai sortOrder. Kedua bahasa dikirim; aplikasi memilih sesuai bahasa pengguna."""
    rows = (
        admin_db().table("news").select("*").eq("is_active", True)
        .order("sort_order").order("created_at", desc=True).execute().data
    )
    return {
        "data": [
            {"id": r["id"], "textEn": r["text_en"], "textId": r["text_id"], "imageUrl": r.get("image_url"),
             "gradientFrom": r["gradient_from"], "gradientTo": r["gradient_to"]}
            for r in rows
        ]
    }
