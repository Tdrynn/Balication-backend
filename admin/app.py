"""
Dashboard admin Balication (Streamlit).
"""
import re
import sys
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st

from app.config import get_settings
from app.db import admin_db, anon_client
from admin.csv_clean import (
    category_tags, clean_area, clean_category, to_bool, to_coords, to_int, to_kind, to_rating, to_regency, to_slug,
)

BUCKET = "destination-images"
KINDS = ["Destination", "Activity", "Accommodation"]
UNITS = ["person", "night"]
ROLES = ["user", "admin"]
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

st.set_page_config(page_title="Balication Admin", page_icon="🌴", layout="wide")


# ----------------------------------------------------------------------------
# Akses data
# ----------------------------------------------------------------------------
def fetch_all(table: str, columns: str = "*", order: str | None = None, desc: bool = False) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        q = admin_db().table(table).select(columns)
        if order:
            q = q.order(order, desc=desc)
        batch = q.range(start, start + 999).execute().data
        rows += batch
        if len(batch) < 1000:
            return rows
        start += 1000


def count_rows(table: str) -> int:
    return admin_db().table(table).select("*", count="exact").limit(1).execute().count or 0


def slugify(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


def user_emails() -> dict[str, str]:
    result: dict[str, str] = {}
    page = 1
    while True:
        users = admin_db().auth.admin.list_users(page=page, per_page=200)
        for u in users:
            result[str(u.id)] = u.email or ""
        if len(users) < 200:
            return result
        page += 1


def flash(message: str) -> None:
    st.session_state["flash"] = message
    st.rerun()


def show_flash() -> None:
    msg = st.session_state.pop("flash", None)
    if msg:
        st.success(msg)


MAPS_HOSTS = ("www.google.com", "google.com", "maps.google.com", "maps.app.goo.gl", "goo.gl")


def valid_maps_url(value: str) -> bool:
    value = (value or "").strip()
    if not value:
        return True
    from urllib.parse import urlparse

    p = urlparse(value)
    if p.scheme != "https" or p.hostname not in MAPS_HOSTS:
        return False
    if p.hostname in ("www.google.com", "google.com") and not p.path.startswith("/maps"):
        return False
    if p.hostname == "goo.gl" and not p.path.startswith("/maps"):
        return False
    return True


# ----------------------------------------------------------------------------
# Login
# ----------------------------------------------------------------------------
def login_view() -> None:
    st.title("Balication Admin Dashboard")
    with st.form("login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Masuk", type="primary")
    if not submitted:
        return
    try:
        res = anon_client().auth.sign_in_with_password({"email": email.strip(), "password": password})
        uid = str(res.user.id)
    except Exception:
        st.error("Email atau password salah.")
        return
    rows = admin_db().table("profiles").select("name, role").eq("id", uid).limit(1).execute().data
    if not rows or rows[0]["role"] != "admin":
        st.error("Akun ini bukan admin.")
        return
    st.session_state["admin"] = {"id": uid, "email": email.strip(), "name": rows[0]["name"]}
    st.rerun()


# ----------------------------------------------------------------------------
# Halaman: Ringkasan
# ----------------------------------------------------------------------------
def page_dashboard() -> None:
    st.header("Ringkasan")
    c = st.columns(5)
    c[0].metric("Pengguna", count_rows("profiles"))
    c[1].metric("Destinasi", count_rows("destinations"))
    c[2].metric("Item wishlist", count_rows("wishlist"))
    c[3].metric("Itinerary", count_rows("itineraries"))
    c[4].metric("Pesan chat", count_rows("chat_messages"))

    left, right = st.columns(2)

    dest = fetch_all("destinations", "kind, regency_id, is_active, is_popular")
    with left:
        st.subheader("Destinasi per jenis")
        st.bar_chart(pd.Series(Counter(d["kind"] for d in dest), name="jumlah"))
    with right:
        st.subheader("Destinasi per kabupaten")
        st.bar_chart(pd.Series(Counter(d["regency_id"] or "(kosong)" for d in dest), name="jumlah"))

    left, right = st.columns(2)
    with left:
        st.subheader("Pengguna baru (30 hari)")
        profiles = fetch_all("profiles", "created_at")
        if profiles:
            s = pd.to_datetime([p["created_at"] for p in profiles], utc=True)
            per_day = pd.Series(1, index=s.floor("D")).groupby(level=0).sum()
            st.bar_chart(per_day[per_day.index >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=30)])
        else:
            st.caption("Belum ada pengguna.")
    with right:
        st.subheader("Pesan chat per hari (30 hari)")
        chats = fetch_all("chat_messages", "created_at")
        if chats:
            s = pd.to_datetime([m["created_at"] for m in chats], utc=True)
            per_day = pd.Series(1, index=s.floor("D")).groupby(level=0).sum()
            st.bar_chart(per_day[per_day.index >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=30)])
        else:
            st.caption("Belum ada percakapan.")

    st.subheader("10 destinasi paling banyak disimpan")
    top = admin_db().table("v_wishlist_popularity").select("name, saves").order("saves", desc=True).limit(10).execute().data
    if top and any(t["saves"] for t in top):
        st.bar_chart(pd.DataFrame(top).set_index("name")["saves"])
    else:
        st.caption("Belum ada wishlist.")

    with st.expander("Pengaturan server"):
        s = get_settings()
        st.write({"supabase_url": s.supabase_url, "llm_provider": s.llm_provider, "llm_model": s.llm_model or "(bawaan)"})


# ----------------------------------------------------------------------------
# Halaman: Destinasi
# ----------------------------------------------------------------------------
def load_destinations() -> list[dict[str, Any]]:
    return fetch_all(
        "destinations",
        "*, regencies(name), destination_images(url, position), destination_tags(tag)",
        order="name",
    )


def upload_images(dest_id: str, files: list[Any]) -> list[str]:
    urls = []
    for f in files:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", f.name)
        path = f"{dest_id}/{uuid.uuid4().hex[:8]}-{safe}"
        admin_db().storage.from_(BUCKET).upload(path, f.getvalue(), {"content-type": f.type or "image/jpeg"})
        urls.append(admin_db().storage.from_(BUCKET).get_public_url(path))
    return urls


def save_destination(data: dict[str, Any], tags: list[str] | None, images: list[str] | None) -> None:
    db = admin_db()
    db.table("destinations").upsert(data).execute()
    if tags is not None:
        db.table("destination_tags").delete().eq("destination_id", data["id"]).execute()
        if tags:
            db.table("destination_tags").insert([{"destination_id": data["id"], "tag": t} for t in tags]).execute()
    if images is not None:
        db.table("destination_images").delete().eq("destination_id", data["id"]).execute()
        if images:
            db.table("destination_images").insert(
                [{"destination_id": data["id"], "url": u, "position": i} for i, u in enumerate(images)]
            ).execute()


def page_destinations() -> None:
    st.header("Destinasi")
    show_flash()

    rows = load_destinations()
    regencies = fetch_all("regencies", "id, name", order="name")
    regency_ids = [r["id"] for r in regencies]
    regency_name = {r["id"]: r["name"] for r in regencies}

    table = pd.DataFrame(
        [
            {
                "id": r["id"], "nama": r["name"], "jenis": r["kind"], "kategori": r["category"],
                "kabupaten": (r.get("regencies") or {}).get("name"), "harga": r["price"], "rating": r["rating"],
                "populer": r["is_popular"], "aktif": r["is_active"], "foto": len(r["destination_images"]),
            }
            for r in rows
        ]
    )
    search = st.text_input("Cari (nama / kategori / kabupaten)", "")
    if search and not table.empty:
        mask = table.apply(lambda col: col.astype(str).str.contains(search, case=False, na=False)).any(axis=1)
        table = table[mask]
    st.dataframe(table, hide_index=True)

    st.divider()
    by_id = {r["id"]: r for r in rows}
    NEW = "Tambah destinasi baru"
    choice = st.selectbox("Pilih destinasi untuk diedit", [NEW, *by_id.keys()], format_func=lambda i: i if i == NEW else f"{by_id[i]['name']}  ({i})")
    cur = by_id.get(choice)
    sk = choice

    with st.form(f"dest_form_{sk}"):
        a, b = st.columns(2)
        name = a.text_input("Nama*", cur["name"] if cur else "", key=f"name_{sk}")
        dest_id = b.text_input(
            "ID (slug, tidak bisa diubah setelah dibuat)", cur["id"] if cur else "", disabled=bool(cur), key=f"id_{sk}",
            help="Huruf kecil, angka, dan tanda hubung. Kosongkan untuk dibuat otomatis dari nama.",
        )
        a, b, c3 = st.columns(3)
        kind = a.selectbox("Jenis", KINDS, index=KINDS.index(cur["kind"]) if cur else 0, key=f"kind_{sk}")
        category = b.text_input("Kategori (mis. Beach, Water Park, Villa)", cur["category"] if cur else "", key=f"cat_{sk}")
        area = c3.text_input("Area (mis. Seminyak, Kuta)", cur["area"] if cur else "", key=f"area_{sk}")

        a, b, c3, d4 = st.columns(4)
        regency = a.selectbox(
            "Kabupaten", regency_ids, format_func=lambda i: regency_name[i],
            index=regency_ids.index(cur["regency_id"]) if cur and cur["regency_id"] in regency_ids else 0, key=f"reg_{sk}",
        )
        price = b.number_input("Harga (Rp, 0 = gratis)", min_value=0, step=5000, value=int(cur["price"]) if cur else 0, key=f"price_{sk}")
        unit = c3.selectbox("Satuan harga", UNITS, index=UNITS.index(cur["price_unit"]) if cur else 0, key=f"unit_{sk}")
        hours = d4.text_input("Jam buka", cur["hours"] if cur else "-", key=f"hours_{sk}")

        description = st.text_area("Deskripsi (Inggris)", cur["description"] if cur else "", key=f"desc_{sk}")
        description_id = st.text_area("Deskripsi (Indonesia, opsional)", (cur or {}).get("description_id") or "", key=f"descid_{sk}")

        a, b, c3, d4 = st.columns(4)
        rating = a.number_input("Rating (0-5)", 0.0, 5.0, float(cur["rating"]) if cur else 0.0, step=0.1, key=f"rating_{sk}")
        reviews = b.number_input("Jumlah ulasan", min_value=0, value=int(cur["reviews"]) if cur else 0, key=f"reviews_{sk}")
        lat = c3.number_input("Latitude", value=cur["latitude"] if cur else None, format="%.6f", key=f"lat_{sk}")
        lng = d4.number_input("Longitude", value=cur["longitude"] if cur else None, format="%.6f", key=f"lng_{sk}")

        maps_url = st.text_input(
            "Tautan Google Maps (opsional)", (cur or {}).get("maps_url") or "",
            placeholder="https://maps.app.goo.gl/... atau https://www.google.com/maps/place/...", key=f"maps_{sk}",
        )

        a, b = st.columns(2)
        popular = a.checkbox("Tampil di Popular Destination", cur["is_popular"] if cur else False, key=f"pop_{sk}")
        active = b.checkbox("Aktif (tampil di aplikasi)", cur["is_active"] if cur else True, key=f"act_{sk}")

        tags_text = st.text_input(
            "Tag (pisahkan dengan koma)", ", ".join(t["tag"] for t in sorted(cur["destination_tags"], key=lambda t: t["tag"])) if cur else "",
            key=f"tags_{sk}",
        )
        urls_text = st.text_area(
            "URL foto (satu per baris, foto pertama = sampul)",
            "\n".join(i["url"] for i in sorted(cur["destination_images"], key=lambda i: i["position"])) if cur else "",
            key=f"urls_{sk}",
        )
        files = st.file_uploader("Atau unggah foto (ditambahkan setelah URL di atas)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"files_{sk}")

        submitted = st.form_submit_button("Simpan", type="primary")

    if submitted:
        final_id = (cur["id"] if cur else (dest_id.strip() or slugify(name)))
        if not name.strip():
            st.error("Nama wajib diisi.")
        elif not SLUG.match(final_id):
            st.error("ID hanya boleh huruf kecil, angka, dan tanda hubung (contoh: seminyak-beach).")
        elif not cur and final_id in by_id:
            st.error(f"ID '{final_id}' sudah dipakai.")
        elif (lat is None) != (lng is None):
            st.error("Isi latitude dan longitude keduanya, atau kosongkan keduanya.")
        elif not valid_maps_url(maps_url):
            st.error("Tautan Maps harus diawali https:// dan berasal dari Google Maps (google.com/maps, maps.app.goo.gl, goo.gl/maps).")
        else:
            images = [u.strip() for u in urls_text.splitlines() if u.strip()]
            try:
                images += upload_images(final_id, files or [])
                save_destination(
                    {
                        "id": final_id, "kind": kind, "name": name.strip(), "category": category.strip() or "Destination",
                        "area": area.strip(), "regency_id": regency, "price": int(price), "price_unit": unit,
                        "hours": hours.strip() or "-", "description": description.strip(),
                        "description_id": description_id.strip() or None, "rating": round(float(rating), 1),
                        "reviews": int(reviews), "latitude": lat, "longitude": lng, "maps_url": maps_url.strip() or None, "is_popular": popular, "is_active": active,
                    },
                    [t.strip() for t in tags_text.split(",") if t.strip()],
                    images,
                )
            except Exception as exc:
                st.error(f"Gagal menyimpan: {exc}")
            else:
                flash(f"Tersimpan: {name.strip()} (perubahan tampil di aplikasi dalam ±60 detik).")

    if cur:
        with st.expander("Zona berbahaya"):
            confirm = st.checkbox(f"Saya yakin ingin menghapus '{cur['name']}' beserta foto, tag, dan wishlist terkait", key=f"del_{sk}")
            if st.button("Hapus destinasi", disabled=not confirm, type="secondary"):
                admin_db().table("destinations").delete().eq("id", cur["id"]).execute()
                flash(f"Dihapus: {cur['name']}")
            st.caption("Untuk menyembunyikan tanpa menghapus, hilangkan centang 'Aktif'.")


# ----------------------------------------------------------------------------
# Halaman: Impor CSV
# ----------------------------------------------------------------------------
CSV_COLUMNS = [
    "id", "name", "kind", "category", "area", "regency_id", "price", "price_unit", "hours", "description",
    "description_id", "rating", "reviews", "latitude", "longitude", "is_popular", "is_active", "maps_url", "tags", "images",
]


def page_import() -> None:
    st.header("Impor CSV")
    st.write(
        "Tambah atau perbarui banyak destinasi sekaligus. Penulisan dirapikan otomatis: huruf besar/kecil `kind`, "
        "nama kabupaten (mis. `Gianyar`), angka berformat `50,000`, rating `4,8`, `id` seperti `w_1` menjadi `w-1`, "
        "dan salah ketik kategori umum. Baris dengan `id` yang sudah ada akan **diperbarui**. "
        "Kolom `tags` dan `images` (dipisah `|`) bersifat opsional: jika kosong, foto yang sudah ada **tidak disentuh**, "
        "dan tag destinasi baru diambil dari kategori."
    )
    template = pd.DataFrame(
        [{
            "id": "contoh-pantai", "name": "Contoh Pantai", "kind": "Destination", "category": "Beach", "area": "Kuta, Badung",
            "regency_id": "badung", "price": 0, "price_unit": "person", "hours": "24 Hours", "description": "Deskripsi",
            "description_id": "", "rating": 4.5, "reviews": 100, "latitude": -8.7, "longitude": 115.17, "is_popular": False,
            "is_active": True, "maps_url": "https://maps.app.goo.gl/xxxx", "tags": "Beach|Sunset",
            "images": "https://contoh.com/1.jpg|https://contoh.com/2.jpg",
        }],
        columns=CSV_COLUMNS,
    )
    st.download_button("Unduh templat CSV", template.to_csv(index=False).encode("utf-8"), "destinasi-templat.csv", "text/csv")

    file = st.file_uploader("Pilih berkas CSV", type=["csv"])
    if not file:
        return
    df = pd.read_csv(file, dtype=str, encoding="utf-8-sig").fillna("")
    missing = [c for c in ("name", "kind", "regency_id") if c not in df.columns]
    if missing:
        st.error(f"Kolom wajib tidak ada: {', '.join(missing)}")
        return
    st.dataframe(df, hide_index=True)

    regencies = {r["id"]: r["name"] for r in fetch_all("regencies", "id, name")}
    existing = {r["id"] for r in fetch_all("destinations", "id")}
    if st.button(f"Impor {len(df)} baris", type="primary"):
        ok, errors, warnings = 0, [], []
        progress = st.progress(0.0)
        for n, row in df.iterrows():
            line = n + 2  # baris 1 = header
            try:
                name = row["name"].strip()
                if not name:
                    raise ValueError("name kosong")
                dest_id = to_slug(row.get("id", "")) or to_slug(name)
                if not SLUG.match(dest_id):
                    raise ValueError(f"id '{dest_id}' tidak valid")
                maps_url = (row.get("maps_url") or "").strip()
                if not valid_maps_url(maps_url):
                    raise ValueError("maps_url harus tautan https Google Maps")

                lat, lng, warn = to_coords(row.get("latitude", ""), row.get("longitude", ""))
                if warn:
                    warnings.append(f"Baris {line} ({name}): {warn}")

                category = clean_category(row.get("category", ""))
                unit = (row.get("price_unit") or "person").strip().lower()
                tags_raw = [t.strip() for t in row.get("tags", "").split("|") if t.strip()]
                images_raw = [u.strip() for u in row.get("images", "").split("|") if u.strip()]
                # tags: dari kolom bila ada; destinasi baru tanpa kolom -> dari kategori; selain itu jangan sentuh
                tags = tags_raw or (category_tags(category) if dest_id not in existing else None)

                save_destination(
                    {
                        "id": dest_id, "kind": to_kind(row["kind"]), "name": name, "category": category,
                        "area": clean_area(row.get("area", "")), "regency_id": to_regency(row["regency_id"], regencies),
                        "price": to_int(row.get("price")), "price_unit": "night" if unit == "night" else "person",
                        "hours": (row.get("hours") or "-").strip() or "-", "description": row.get("description", "").strip(),
                        "description_id": (row.get("description_id") or "").strip() or None,
                        "rating": to_rating(row.get("rating")), "reviews": to_int(row.get("reviews")),
                        "latitude": lat, "longitude": lng, "maps_url": maps_url or None,
                        "is_popular": to_bool(row.get("is_popular")), "is_active": to_bool(row.get("is_active"), default=True),
                    },
                    tags,
                    images_raw or None,  # None = biarkan foto yang sudah ada
                )
                ok += 1
            except Exception as exc:
                errors.append(f"Baris {line}: {exc}")
            progress.progress((n + 1) / len(df))
        st.success(f"Berhasil: {ok} dari {len(df)} baris.")
        for w in warnings:
            st.warning(w)
        for e in errors:
            st.error(e)


# ----------------------------------------------------------------------------
# Halaman: Pengguna
# ----------------------------------------------------------------------------
def page_users() -> None:
    st.header("Pengguna")
    show_flash()
    emails = user_emails()
    profiles = fetch_all("profiles", "*", order="created_at", desc=True)
    wish = Counter(w["user_id"] for w in fetch_all("wishlist", "user_id"))
    prefs = Counter(p["user_id"] for p in fetch_all("user_preferences", "user_id"))

    df = pd.DataFrame(
        [
            {
                "email": emails.get(p["id"], ""), "nama": p["name"], "peran": p["role"], "avatar": p["avatar"] or "",
                "preferensi": prefs.get(p["id"], 0), "wishlist": wish.get(p["id"], 0), "daftar": p["created_at"][:10], "id": p["id"],
            }
            for p in profiles
        ]
    )
    search = st.text_input("Cari email / nama", "")
    if search and not df.empty:
        df = df[df["email"].str.contains(search, case=False) | df["nama"].str.contains(search, case=False)]
    st.dataframe(df, hide_index=True)

    st.subheader("Ubah peran")
    by_email = {emails.get(p["id"], p["id"]): p for p in profiles}
    if not by_email:
        return
    email = st.selectbox("Pengguna", list(by_email))
    target = by_email[email]
    role = st.selectbox("Peran", ROLES, index=ROLES.index(target["role"]))
    if st.button("Simpan peran", type="primary"):
        if target["id"] == st.session_state["admin"]["id"] and role != "admin":
            st.error("Anda tidak bisa menurunkan peran akun Anda sendiri.")
        else:
            admin_db().table("profiles").update({"role": role}).eq("id", target["id"]).execute()
            flash(f"Peran {email} sekarang '{role}'.")
    st.caption("Menghapus akun pengguna dilakukan lewat Supabase Dashboard → Authentication, supaya tidak terhapus tak sengaja.")


# ----------------------------------------------------------------------------
# Halaman: Chat
# ----------------------------------------------------------------------------
def page_chat() -> None:
    st.header("Log chatbot")
    emails = user_emails()
    rows = (
        admin_db().table("chat_messages").select("*").order("created_at", desc=True).limit(500).execute().data
    )
    df = pd.DataFrame(
        [
            {
                "waktu": r["created_at"][:19].replace("T", " "), "email": emails.get(r["user_id"], ""), "peran": r["role"],
                "isi": r["content"], "tempat": ", ".join(r["place_ids"]), "penyedia": r["provider"] or "",
            }
            for r in rows
        ]
    )
    if df.empty:
        st.caption("Belum ada percakapan.")
        return
    a, b = st.columns(2)
    email = a.selectbox("Pengguna", ["(semua)", *sorted(set(df["email"]))])
    role = b.selectbox("Peran", ["(semua)", "user", "assistant"])
    if email != "(semua)":
        df = df[df["email"] == email]
    if role != "(semua)":
        df = df[df["peran"] == role]
    st.caption(f"Menampilkan {len(df)} dari 500 pesan terbaru.")
    st.dataframe(df, hide_index=True)

    st.subheader("Pertanyaan yang sering muncul")
    words = Counter(
        w for text in df[df["peran"] == "user"]["isi"] for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 3
    )
    if words:
        st.bar_chart(pd.Series(dict(words.most_common(15)), name="jumlah"))


# ----------------------------------------------------------------------------
# Rangka aplikasi
# ----------------------------------------------------------------------------
PAGES = {
    "Ringkasan": page_dashboard,
    "Destinasi": page_destinations,
    "Impor CSV": page_import,
    "Pengguna": page_users,
    "Log chatbot": page_chat,
}


def main() -> None:
    admin = st.session_state.get("admin")
    if not admin:
        login_view()
        return

    with st.sidebar:
        st.title("Balication Admin Dashboard")
        st.caption(f"{admin['name'] or admin['email']} · admin")
        page = st.radio("Menu", list(PAGES), label_visibility="collapsed")
        if st.button("Keluar"):
            st.session_state.pop("admin", None)
            st.rerun()
    PAGES[page]()


main()
