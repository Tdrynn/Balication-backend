"""Data milik pengguna yang sedang masuk: profil, preferensi, wishlist."""
from fastapi import APIRouter, Depends, Response

from app.db import admin_db
from app.errors import ApiError
from app.schemas import PreferencesIn, ProfilePatch
from app.security import CurrentUser, current_user

router = APIRouter(prefix="/me", tags=["me"])


def _user_out(user: CurrentUser) -> dict:
    rows = admin_db().table("profiles").select("name, avatar").eq("id", user.id).limit(1).execute().data
    profile = rows[0] if rows else {"name": "", "avatar": None}
    return {"id": user.id, "name": profile["name"], "email": user.email, "avatar": profile["avatar"]}


# ---------------------------------------------------------------- profil
@router.get("")
def get_me(user: CurrentUser = Depends(current_user)):
    return _user_out(user)


@router.patch("")
def patch_me(body: ProfilePatch, user: CurrentUser = Depends(current_user)):
    changes: dict = {}
    if body.name is not None:
        changes["name"] = body.name
    if body.avatar is not None:
        changes["avatar"] = body.avatar or None  # '' = kembali ke huruf pertama nama
    if changes:
        admin_db().table("profiles").update(changes).eq("id", user.id).execute()
    return _user_out(user)


# ------------------------------------------------------------ preferensi
@router.get("/preferences")
def get_preferences(user: CurrentUser = Depends(current_user)):
    rows = admin_db().table("user_preferences").select("category_id").eq("user_id", user.id).execute().data
    return {"categories": [r["category_id"] for r in rows]}


@router.put("/preferences")
def put_preferences(body: PreferencesIn, user: CurrentUser = Depends(current_user)):
    ids = list(dict.fromkeys(body.categories))  # buang duplikat, urutan tetap
    known = {r["id"] for r in admin_db().table("preference_categories").select("id").execute().data}
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise ApiError(422, "VALIDATION", f"Kategori tidak dikenal: {', '.join(unknown)}")
    if len(ids) < 3:
        raise ApiError(422, "VALIDATION", "Pilih minimal 3 kategori.")

    db = admin_db()
    # Ganti seluruhnya. (Dua langkah, bukan satu transaksi; cukup aman untuk data sekecil ini.)
    db.table("user_preferences").delete().eq("user_id", user.id).execute()
    db.table("user_preferences").insert([{"user_id": user.id, "category_id": i} for i in ids]).execute()
    return {"categories": ids}


# --------------------------------------------------------------- wishlist
@router.get("/wishlist")
def get_wishlist(user: CurrentUser = Depends(current_user)):
    rows = (
        admin_db()
        .table("wishlist")
        .select("destination_id")
        .eq("user_id", user.id)
        .order("created_at")  # lama ke baru
        .execute()
        .data
    )
    return {"ids": [r["destination_id"] for r in rows]}


@router.put("/wishlist/{destination_id}", status_code=204)
def add_wishlist(destination_id: str, user: CurrentUser = Depends(current_user)):
    db = admin_db()
    exists = db.table("destinations").select("id").eq("id", destination_id).eq("is_active", True).limit(1).execute().data
    if not exists:
        raise ApiError(404, "NOT_FOUND", "Destinasi tidak ditemukan.")
    db.table("wishlist").upsert(
        {"user_id": user.id, "destination_id": destination_id},
        on_conflict="user_id,destination_id",
        ignore_duplicates=True,
    ).execute()
    return Response(status_code=204)


@router.delete("/wishlist/{destination_id}", status_code=204)
def remove_wishlist(destination_id: str, user: CurrentUser = Depends(current_user)):
    admin_db().table("wishlist").delete().eq("user_id", user.id).eq("destination_id", destination_id).execute()
    return Response(status_code=204)
