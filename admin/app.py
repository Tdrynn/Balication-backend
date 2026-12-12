"""
Dashboard admin Balication (Streamlit)
"""
import html
import re
import sys
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
import base64

ASSETS = Path(__file__).resolve().parent / "assets"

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

@st.cache_data
def logo_uri(name: str) -> str | None:
    path = ASSETS / name
    if not path.exists():
        return None
    mime = "image/svg+xml" if path.suffix == ".svg" else f"image/{path.suffix.lstrip('.')}"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()

_icon = ASSETS / "icon.png"
st.set_page_config(
    page_title="Balication Admin",
    page_icon=str(_icon) if _icon.exists() else "🌴",
    layout="wide",
    initial_sidebar_state="expanded",
)

PALETTES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F3F7F5",
        "surface": "#FFFFFF",
        "surface_2": "#EAF1ED",
        "text": "#183B32",
        "muted": "#5C7167",
        "border": "#DCE7E1",
        "primary": "#16836D",
        "primary_hover": "#116B59",
        "primary_soft": "rgba(22, 131, 109, .10)",
        "sidebar": "#123D35",
        "sidebar_2": "#18584B",
        "shadow": "0 1px 2px rgba(22, 58, 47, .04), 0 8px 24px rgba(22, 58, 47, .06)",
        "chart_1": "#16836D",
        "chart_2": "#D98A1F",
    },
    "dark": {
        "bg": "#0F1917",
        "surface": "#17241F",
        "surface_2": "#1F302A",
        "text": "#E6F1EB",
        "muted": "#9FB2A8",
        "border": "#2C4036",
        "primary": "#42B99A",
        "primary_hover": "#62CCAE",
        "primary_soft": "rgba(66, 185, 154, .14)",
        "sidebar": "#0A1412",
        "sidebar_2": "#122019",
        "shadow": "0 1px 2px rgba(0, 0, 0, .25), 0 8px 26px rgba(0, 0, 0, .28)",
        "chart_1": "#42B99A",
        "chart_2": "#F0B35C",
    },
}


def detect_theme() -> str | None:
    try:
        value = st.context.theme.type
    except Exception:
        return None
    return value if value in PALETTES else None


THEME = detect_theme()
P = PALETTES[THEME or "light"]

def _vars(palette: dict[str, str]) -> str:
    return "".join(f"--bal-{k.replace('_', '-')}:{v};" for k, v in palette.items())


if THEME:
    ROOT_CSS = f":root{{{_vars(PALETTES[THEME])}}}"
else:
    ROOT_CSS = (
        f":root{{{_vars(PALETTES['light'])}}}"
        f"@media (prefers-color-scheme: dark){{:root{{{_vars(PALETTES['dark'])}}}}}"
    )

BASE_CSS = """
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp, [data-testid="stAppViewContainer"] { background: var(--bal-bg) !important; color: var(--bal-text); }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding: 2.1rem 2.4rem 3.2rem; max-width: 1600px; }

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
    background: linear-gradient(165deg, var(--bal-sidebar) 0%, var(--bal-sidebar-2) 100%) !important;
    border-right: 1px solid rgba(255,255,255,.07);
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span { color: #EAF6F0 !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { opacity: .72; }
[data-testid="stSidebarCollapseButton"] *, [data-testid="stSidebarHeader"] * { color: #EAF6F0 !important; }
[data-testid="stSidebar"] hr { border-color: rgba(255,255,255,.14); margin: 1rem 0; }
.bal-nav-label { font-size: .72rem; font-weight: 700; letter-spacing: .14em; opacity: .6; margin: .2rem 0 .5rem .3rem; }

/* menu navigasi: radio disamarkan jadi item menu */
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] { gap: 2px; }
[data-testid="stSidebar"] [data-testid="stRadio"] label {
    border-radius: 12px; padding: 10px 12px; margin: 2px 0; width: 100%;
    transition: background .16s ease;
}
[data-testid="stSidebar"] [data-testid="stRadio"] label > div:first-child { display: none; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background: rgba(255,255,255,.09); }
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background: rgba(85, 198, 162, .20); box-shadow: inset 3px 0 #55C6A2; font-weight: 700;
}
.bal-user {
    display: flex; align-items: center; gap: 11px; padding: 11px 12px; border-radius: 14px;
    background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.10);
}
.bal-avatar {
    width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; flex: none;
    font-weight: 800; background: linear-gradient(135deg, #55C6A2, #2E9C7F); color: #08231C;
}
.bal-user-name { font-weight: 700; font-size: .93rem; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bal-user-mail { font-size: .76rem; opacity: .7; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* ---------- Tipografi ---------- */
h1, h2, h3, h4, p, label, [data-testid="stMarkdownContainer"] { color: var(--bal-text); }
h2 { font-size: 1.3rem !important; font-weight: 750 !important; letter-spacing: -.025em; }
h3 { font-size: 1.05rem !important; font-weight: 700 !important; letter-spacing: -.02em; }
[data-testid="stCaptionContainer"], .small-muted { color: var(--bal-muted) !important; }

/* ---------- Komponen kustom ---------- */
.bal-head { display: flex; align-items: center; gap: 16px; margin: 0 0 1.5rem; }
.bal-head-icon {
    width: 54px; height: 54px; border-radius: 17px; display: grid; place-items: center; flex: none; font-size: 1.55rem;
    background: linear-gradient(135deg, var(--bal-primary), var(--bal-primary-hover));
    box-shadow: 0 8px 20px rgba(22, 131, 109, .28);
}
.bal-title { font-size: clamp(1.65rem, 2.3vw, 2.15rem); font-weight: 800; letter-spacing: -.045em; line-height: 1.12; color: var(--bal-text); }
.bal-sub { color: var(--bal-muted); margin: .3rem 0 0; font-size: .96rem; }

.bal-section { margin: 2rem 0 .85rem; }
.bal-section-title { font-size: 1.15rem; font-weight: 750; letter-spacing: -.025em; color: var(--bal-text); }
.bal-section-sub { color: var(--bal-muted); font-size: .88rem; margin-top: .1rem; }
.bal-card-title { font-size: 1rem; font-weight: 700; letter-spacing: -.015em; color: var(--bal-text); margin-bottom: .1rem; }

.bal-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-bottom: .4rem; }
.bal-kpi {
    display: flex; align-items: center; gap: 14px; padding: 17px 18px;
    background: var(--bal-surface); border: 1px solid var(--bal-border); border-radius: 18px;
    box-shadow: var(--bal-shadow); transition: transform .18s ease, border-color .18s ease;
}
.bal-kpi:hover { transform: translateY(-2px); border-color: var(--bal-primary); }
.bal-kpi-icon { width: 46px; height: 46px; border-radius: 14px; display: grid; place-items: center; flex: none; font-size: 1.3rem; }
.t-green  { background: rgba(37, 168, 135, .16); }
.t-amber  { background: rgba(229, 163, 75, .20); }
.t-blue   { background: rgba(66, 133, 244, .16); }
.t-rose   { background: rgba(236, 92, 122, .16); }
.t-violet { background: rgba(139, 108, 224, .17); }
.bal-kpi-body { min-width: 0; }
.bal-kpi-label { color: var(--bal-muted); font-size: .84rem; font-weight: 600; }
.bal-kpi-value { color: var(--bal-text); font-size: 1.75rem; font-weight: 800; letter-spacing: -.04em; line-height: 1.15; }
.bal-kpi-hint { color: var(--bal-muted); font-size: .76rem; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.bal-empty {
    text-align: center; padding: 2.2rem 1rem; color: var(--bal-muted);
    border: 1px dashed var(--bal-border); border-radius: 14px; background: var(--bal-primary-soft);
}
.bal-empty-icon { font-size: 1.6rem; margin-bottom: .3rem; }

(Hurricane, emas). Ukuran = nilai px x --s */
.bal-brand { display: inline-flex; flex-direction: column; align-items: flex-start; overflow: visible; }
.bal-brand-bali {
    font-family: 'Idiqlat', serif; font-weight: 400; color: var(--bali-color, var(--bal-text));
    font-size: calc(28px * var(--s, 1)); line-height: calc(44px * var(--s, 1));
    padding: calc(6px * var(--s, 1)) calc(4px * var(--s, 1)) 0;
}
.bal-brand-cation {
    font-family: 'Hurricane', cursive; font-weight: 100; color: #F0A93A;
    font-size: calc(52px * var(--s, 1)); line-height: calc(64px * var(--s, 1));
    padding: 0 calc(12px * var(--s, 1)); margin-left: calc(12px * var(--s, 1));
    margin-top: calc(-22px * var(--s, 1)); margin-bottom: calc(-10px * var(--s, 1));
}15rem; font-weight: 800; letter-spacing: -.06em; }
.login-tagline { color: var(--bal-muted); margin: .2rem 0 1.4rem; }

/* ---------- Kartu, form, tabel ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--bal-surface) !important; border: 1px solid var(--bal-border) !important;
    border-radius: 18px; box-shadow: var(--bal-shadow);
}
[data-testid="stForm"] {
    background: var(--bal-surface); border: 1px solid var(--bal-border); border-radius: 18px;
    padding: 1.2rem 1.3rem; box-shadow: var(--bal-shadow);
}
[data-testid="stExpander"] { border: 1px solid var(--bal-border) !important; border-radius: 14px; background: var(--bal-surface); }
[data-testid="stExpander"] summary { font-weight: 650; }
[data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"],
[data-testid="stDeckGlJsonChart"], [data-testid="stPlotlyChart"] { background: transparent !important; border-radius: 12px; }
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border: 1px solid var(--bal-border); border-radius: 14px; overflow: hidden; box-shadow: var(--bal-shadow);
}
hr { border-color: var(--bal-border) !important; }

/* tab */
[data-baseweb="tab-list"] { gap: 6px; }
[data-baseweb="tab"] { color: var(--bal-muted); font-weight: 650; }
[data-baseweb="tab"][aria-selected="true"] { color: var(--bal-primary); }
[data-baseweb="tab-highlight"] { background-color: var(--bal-primary) !important; }

/* ---------- Input & tombol ---------- */
[data-baseweb="select"] > div, [data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
[data-testid="stNumberInput"] input, [data-testid="stDateInput"] input {
    border-radius: 11px !important; background: var(--bal-surface) !important;
    color: var(--bal-text) !important; border-color: var(--bal-border) !important;
}
[data-baseweb="select"] > div:focus-within, [data-testid="stTextInput"] input:focus,
[data-testid="stTextArea"] textarea:focus, [data-testid="stNumberInput"] input:focus {
    border-color: var(--bal-primary) !important; box-shadow: 0 0 0 3px var(--bal-primary-soft) !important;
}
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color: var(--bal-muted) !important; opacity: .8; }
[data-testid="stFileUploaderDropzone"] { border-radius: 14px; border: 1.5px dashed var(--bal-border); background: var(--bal-primary-soft); }

.stButton > button, .stFormSubmitButton > button, [data-testid="stDownloadButton"] button {
    border-radius: 11px; font-weight: 700; min-height: 42px; transition: all .16s ease;
}
.stButton > button[kind="secondary"], [data-testid="stDownloadButton"] button {
    background: var(--bal-surface) !important; color: var(--bal-text) !important; border: 1px solid var(--bal-border) !important;
}
.stButton > button[kind="secondary"]:hover, [data-testid="stDownloadButton"] button:hover {
    border-color: var(--bal-primary) !important; color: var(--bal-primary) !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
    background: var(--bal-primary) !important; border-color: var(--bal-primary) !important; color: #FFFFFF !important;
    box-shadow: 0 6px 16px rgba(22, 131, 109, .22);
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
    background: var(--bal-primary-hover) !important; border-color: var(--bal-primary-hover) !important;
}
/* tombol di sidebar (harus setelah aturan umum di atas) */
[data-testid="stSidebar"] .stButton > button {
    background: rgba(255,255,255,.09) !important; color: #F4FFF9 !important; border: 1px solid rgba(255,255,255,.16) !important;
    box-shadow: none;
}
[data-testid="stSidebar"] .stButton > button:hover { background: rgba(255,255,255,.17) !important; border-color: rgba(255,255,255,.32) !important; color: #FFFFFF !important; }
[data-testid="stAlert"] { border-radius: 13px; }

@media (max-width: 1050px) { .block-container { padding: 1.5rem 1.3rem 2.5rem; } }
@media (max-width: 700px) {
    .block-container { padding: 1.1rem .9rem 2rem; }
    .bal-kpi { padding: 13px; }
    .bal-kpi-value { font-size: 1.4rem; }
}
"""

st.markdown(
    "<style>@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Hurricane&family=Idiqlat&display=swap');"
    + ROOT_CSS
    + BASE_CSS
    + "</style>",
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Komponen tampilan
# ----------------------------------------------------------------------------
def _ver() -> tuple[int, int]:
    try:
        major, minor = st.__version__.split(".")[:2]
        return int(major), int(minor)
    except Exception:
        return (0, 0)


# Streamlit baru memakai width="stretch"; versi lama memakai use_container_width.
STRETCH: dict[str, Any] = {"width": "stretch"} if _ver() >= (1, 50) else {"use_container_width": True}


def esc(value: Any) -> str:
    return html.escape(str(value))


def render(markup: str) -> None:
    """HTML satu baris: baris berawalan spasi akan dibaca Markdown sebagai blok kode."""
    st.markdown("".join(line.strip() for line in markup.splitlines()), unsafe_allow_html=True)


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def page_header(title: str, subtitle: str) -> None:
    render(
        f"""<div class='bal-head'>
        <div><div class='bal-title'>{esc(title)}</div><p class='bal-sub'>{esc(subtitle)}</p></div>
        </div>"""
    )


def section(title: str, subtitle: str = "") -> None:
    sub = f"<div class='bal-section-sub'>{esc(subtitle)}</div>" if subtitle else ""
    render(f"<div class='bal-section'><div class='bal-section-title'>{esc(title)}</div>{sub}</div>")


def card_title(title: str) -> None:
    render(f"<div class='bal-card-title'>{esc(title)}</div>")


def empty_state(message: str, icon: str = "📭") -> None:
    render(f"<div class='bal-empty'><div class='bal-empty-icon'>{icon}</div>{esc(message)}</div>")


def kpi_row(items: list[tuple[str, str, int | str, str, str]]) -> None:
    """items: (ikon, label, nilai, keterangan, warna: green|amber|blue|rose|violet)"""
    cards = "".join(
        f"""<div class='bal-kpi'>
        <div class='bal-kpi-body'>
            <div class='bal-kpi-label'>{esc(label)}</div>
            <div class='bal-kpi-value'>{esc(fmt_int(value) if isinstance(value, int) else value)}</div>
            <div class='bal-kpi-hint'>{esc(hint)}</div>
        </div></div>"""
        for label, value, hint, tone in items
    )
    render(f"<div class='bal-kpis'>{cards}</div>")


def brand(scale: float = 1.0, bali_color: str = "var(--bal-text)") -> str:
    return (
        f"<div class='bal-brand' role='img' aria-label='Balication' style='--s:{scale};--bali-color:{bali_color}'>"
        "<div class='bal-brand-bali'>Bali</div>"
        "<div class='bal-brand-cation'>Cation</div></div>"
    )


def daily_counts(timestamps: list[str], days: int = 30) -> pd.Series:
    """Jumlah per hari untuk `days` hari terakhir; hari tanpa data bernilai 0."""
    stamps = pd.to_datetime(timestamps, utc=True, errors="coerce").dropna()
    index = pd.date_range(end=pd.Timestamp.now(tz="UTC").floor("D"), periods=days, freq="D")
    per_day = pd.Series(1, index=stamps.floor("D")).groupby(level=0).sum()
    result = per_day.reindex(index, fill_value=0)
    result.index = index.tz_localize(None)
    return result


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
        st.success(msg, icon="✅")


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
    st.markdown(
        "<style>[data-testid='stAppViewContainer']{background:"
        "radial-gradient(900px 480px at 15% -10%, var(--bal-primary-soft), transparent 60%),"
        "radial-gradient(800px 460px at 100% 110%, rgba(229,163,75,.12), transparent 60%),"
        "var(--bal-bg) !important;}</style>",
        unsafe_allow_html=True,
    )
    st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([1, 1.15, 1])
    with center:
        render(brand(1.35))
        render(
            "<div style='margin-bottom:10px' class='login-tagline'>Kelola informasi wisata, pengguna, dan percakapan chatbot "
            "Balication dalam satu tempat.</div>"
        )
        with st.container(border=True):
            st.markdown("#### Selamat datang kembali")
            st.caption("Masuk menggunakan akun administrator.")
            with st.form("login", border=False):
                email = st.text_input("Email", placeholder="admin@balication.com")
                password = st.text_input("Password", type="password", placeholder="Masukkan password")
                submitted = st.form_submit_button("Masuk ke dashboard", type="primary", **STRETCH)
            if not submitted:
                st.caption("Balication · Admin workspace")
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
    page_header("Ringkasan Dashboard", "Pantau aktivitas dan kelola ekosistem Balication dari satu halaman.")

    kpi_row(
        [
            ("Total pengguna", count_rows("profiles"), "Akun terdaftar", "green"),
            ("Destinasi", count_rows("destinations"), "Tempat & aktivitas wisata", "blue"),
            ("Wishlist", count_rows("wishlist"), "Item tersimpan", "rose"),
            ("Itinerary", count_rows("itineraries"), "Rencana perjalanan", "amber"),
            ("Pesan chatbot", count_rows("chat_messages"), "Riwayat percakapan", "violet"),
        ]
    )

    section("Aktivitas & konten", "Sebaran destinasi berdasarkan jenis dan wilayah.")
    dest = fetch_all("destinations", "kind, regency_id, is_active, is_popular")
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            card_title("Destinasi berdasarkan jenis")
            kinds = Counter(d.get("kind") or "Tidak diketahui" for d in dest)
            if kinds:
                st.bar_chart(pd.Series(kinds, name="Jumlah"), color=P["chart_1"], horizontal=True)
            else:
                empty_state("Belum ada data destinasi.", "🏝️")
    with right:
        with st.container(border=True):
            card_title("Destinasi berdasarkan kabupaten")
            regencies = fetch_all("regencies", "id, name")
            regency_names = {r["id"]: r["name"] for r in regencies}
            counts = Counter(regency_names.get(d.get("regency_id"), "Belum ditentukan") for d in dest)
            if counts:
                st.bar_chart(pd.Series(counts, name="Jumlah"), color=P["chart_2"], horizontal=True)
            else:
                empty_state("Belum ada data destinasi.", "🏝️")

    section("Aktivitas 30 hari terakhir", "Tren pendaftaran pengguna dan penggunaan chatbot.")
    left, right = st.columns(2)
    with left:
        with st.container(border=True):
            card_title("Pengguna baru")
            profiles = fetch_all("profiles", "created_at")
            recent = daily_counts([p["created_at"] for p in profiles]) if profiles else None
            if recent is not None and recent.sum() > 0:
                st.caption(f"{fmt_int(int(recent.sum()))} pengguna baru")
                st.line_chart(recent, color=P["chart_1"])
            else:
                empty_state("Belum ada pengguna baru dalam 30 hari terakhir.", "👥")
    with right:
        with st.container(border=True):
            card_title("Pesan chatbot")
            chats = fetch_all("chat_messages", "created_at")
            recent = daily_counts([m["created_at"] for m in chats]) if chats else None
            if recent is not None and recent.sum() > 0:
                st.caption(f"{fmt_int(int(recent.sum()))} pesan")
                st.area_chart(recent, color=P["chart_2"])
            else:
                empty_state("Belum ada pesan dalam 30 hari terakhir.", "💬")

    section("Paling diminati")
    with st.container(border=True):
        card_title("Destinasi paling banyak disimpan")
        top = admin_db().table("v_wishlist_popularity").select("name, saves").order("saves", desc=True).limit(10).execute().data
        if top and any(t["saves"] for t in top):
            st.bar_chart(pd.DataFrame(top).set_index("name")["saves"], color=P["chart_1"], horizontal=True)
        else:
            empty_state("Belum ada data wishlist yang dapat ditampilkan.", "❤️")

    st.write("")
    with st.expander("Konfigurasi layanan", expanded=False):
        settings = get_settings()
        a, b, c = st.columns(3)
        a.text_input("Supabase URL", settings.supabase_url, disabled=True)
        b.text_input("LLM Provider", settings.llm_provider, disabled=True)
        c.text_input("LLM Model", settings.llm_model or "(bawaan)", disabled=True)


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
    page_header("Kelola Destinasi", "Tambah, cari, perbarui, dan atur visibilitas informasi wisata Balication.")
    show_flash()

    rows = load_destinations()
    regencies = fetch_all("regencies", "id, name", order="name")
    regency_ids = [r["id"] for r in regencies]
    regency_name = {r["id"]: r["name"] for r in regencies}

    kpi_row(
        [
            ("Total destinasi", len(rows), "Semua data", "blue"),
            ("Aktif", sum(1 for r in rows if r["is_active"]), "Tampil di aplikasi", "green"),
            ("Populer", sum(1 for r in rows if r["is_popular"]), "Di Popular Destination", "amber"),
            ("Tanpa foto", sum(1 for r in rows if not r["destination_images"]), "Perlu dilengkapi", "rose"),
        ]
    )

    section("Daftar destinasi")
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
    total = len(table)
    f1, f2, f3 = st.columns([2.4, 1, 1])
    search = f1.text_input("Cari (nama / kategori / kabupaten)", "", placeholder="Ketik untuk mencari…")
    kind_filter = f2.selectbox("Jenis", ["Semua", *KINDS])
    status_filter = f3.selectbox("Status", ["Semua", "Aktif", "Nonaktif"])

    if not table.empty:
        if search:
            mask = table.apply(lambda col: col.astype(str).str.contains(search, case=False, na=False, regex=False)).any(axis=1)
            table = table[mask]
        if kind_filter != "Semua":
            table = table[table["jenis"] == kind_filter]
        if status_filter != "Semua":
            table = table[table["aktif"] == (status_filter == "Aktif")]

    st.caption(f"Menampilkan {fmt_int(len(table))} dari {fmt_int(total)} destinasi.")
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "id": st.column_config.TextColumn("ID", width="small"),
            "nama": st.column_config.TextColumn("Nama", width="medium"),
            "jenis": st.column_config.TextColumn("Jenis", width="small"),
            "kategori": st.column_config.TextColumn("Kategori", width="small"),
            "kabupaten": st.column_config.TextColumn("Kabupaten", width="small"),
            "harga": st.column_config.NumberColumn("Harga", format="Rp %d"),
            "rating": st.column_config.ProgressColumn("Rating", min_value=0, max_value=5, format="%.1f"),
            "populer": st.column_config.CheckboxColumn("Populer", width="small"),
            "aktif": st.column_config.CheckboxColumn("Aktif", width="small"),
            "foto": st.column_config.NumberColumn("Foto", format="%d", width="small"),
        },
        **STRETCH,
    )

    by_id = {r["id"]: r for r in rows}
    NEW = "Tambah destinasi baru"
    section("Tambah / edit destinasi", "Pilih destinasi yang ada untuk diedit, atau tambah yang baru.")
    choice = st.selectbox(
        "Pilih destinasi untuk diedit", [NEW, *by_id.keys()],
        format_func=lambda i: i if i == NEW else f"{by_id[i]['name']}  ({i})",
    )
    cur = by_id.get(choice)
    sk = choice

    with st.form(f"dest_form_{sk}"):
        t_info, t_price, t_geo, t_media = st.tabs(["Informasi", "Harga & rating", "Lokasi", "Foto & tag"])

        with t_info:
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
            description = st.text_area("Deskripsi (Inggris)", cur["description"] if cur else "", key=f"desc_{sk}")
            description_id = st.text_area("Deskripsi (Indonesia, opsional)", (cur or {}).get("description_id") or "", key=f"descid_{sk}")
            a, b = st.columns(2)
            popular = a.checkbox("Tampil di Popular Destination", cur["is_popular"] if cur else False, key=f"pop_{sk}")
            active = b.checkbox("Aktif (tampil di aplikasi)", cur["is_active"] if cur else True, key=f"act_{sk}")

        with t_price:
            a, b, c3 = st.columns(3)
            price = a.number_input("Harga (Rp, 0 = gratis)", min_value=0, step=5000, value=int(cur["price"]) if cur else 0, key=f"price_{sk}")
            unit = b.selectbox("Satuan harga", UNITS, index=UNITS.index(cur["price_unit"]) if cur else 0, key=f"unit_{sk}")
            hours = c3.text_input("Jam buka", cur["hours"] if cur else "-", key=f"hours_{sk}")
            a, b = st.columns(2)
            rating = a.number_input("Rating (0-5)", 0.0, 5.0, float(cur["rating"]) if cur else 0.0, step=0.1, key=f"rating_{sk}")
            reviews = b.number_input("Jumlah ulasan", min_value=0, value=int(cur["reviews"]) if cur else 0, key=f"reviews_{sk}")

        with t_geo:
            a, b, c3 = st.columns(3)
            regency = a.selectbox(
                "Kabupaten", regency_ids, format_func=lambda i: regency_name[i],
                index=regency_ids.index(cur["regency_id"]) if cur and cur["regency_id"] in regency_ids else 0, key=f"reg_{sk}",
            )
            lat = b.number_input("Latitude", value=cur["latitude"] if cur else None, format="%.6f", key=f"lat_{sk}")
            lng = c3.number_input("Longitude", value=cur["longitude"] if cur else None, format="%.6f", key=f"lng_{sk}")
            maps_url = st.text_input(
                "Tautan Google Maps (opsional)", (cur or {}).get("maps_url") or "",
                placeholder="https://maps.app.goo.gl/... atau https://www.google.com/maps/place/...", key=f"maps_{sk}",
            )

        with t_media:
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

        submitted = st.form_submit_button("Simpan destinasi", type="primary")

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
        st.write("")
        with st.expander("⚠️ Zona berbahaya"):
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
    page_header("Impor Data Destinasi", "Masukkan banyak data destinasi sekaligus menggunakan berkas CSV.")

    with st.container(border=True):
        card_title("Cara kerja impor")
        st.markdown(
            "- Tambah atau perbarui banyak destinasi sekaligus. Baris dengan `id` yang sudah ada akan **diperbarui**.\n"
            "- Penulisan dirapikan otomatis: huruf besar/kecil `kind`, nama kabupaten (mis. `Gianyar`), angka berformat "
            "`50,000`, rating `4,8`, `id` seperti `w_1` menjadi `w-1`, dan salah ketik kategori umum.\n"
            "- Kolom `tags` dan `images` (dipisah `|`) bersifat opsional: jika kosong, foto yang sudah ada **tidak "
            "disentuh**, dan tag destinasi baru diambil dari kategori."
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
        st.download_button("⬇️ Unduh templat CSV", template.to_csv(index=False).encode("utf-8"), "destinasi-templat.csv", "text/csv")

    section("Unggah berkas")
    file = st.file_uploader("Pilih berkas CSV", type=["csv"])
    if not file:
        return
    df = pd.read_csv(file, dtype=str, encoding="utf-8-sig").fillna("")
    missing = [c for c in ("name", "kind", "regency_id") if c not in df.columns]
    if missing:
        st.error(f"Kolom wajib tidak ada: {', '.join(missing)}")
        return
    section("Pratinjau", f"{fmt_int(len(df))} baris siap diimpor.")
    st.dataframe(df, hide_index=True, **STRETCH)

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
        st.success(f"Berhasil: {ok} dari {len(df)} baris.", icon="✅")
        for w in warnings:
            st.warning(w)
        for e in errors:
            st.error(e)


# ----------------------------------------------------------------------------
# Halaman: Pengguna
# ----------------------------------------------------------------------------
def page_users() -> None:
    page_header("Kelola Pengguna", "Lihat akun terdaftar, aktivitas wishlist, preferensi, dan atur peran akses.")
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
    admins = sum(1 for p in profiles if p["role"] == "admin")
    kpi_row(
        [
            ("Total pengguna", len(profiles), "Akun terdaftar", "green"),
            ("Admin", admins, "Akses penuh", "violet"),
            ("Pengguna biasa", len(profiles) - admins, "Akses aplikasi", "blue"),
            ("Punya wishlist", len(wish), "Pengguna aktif menyimpan", "rose"),
        ]
    )

    section("Daftar pengguna")
    search = st.text_input("Cari email / nama", "", placeholder="Ketik untuk mencari…")
    if search and not df.empty:
        df = df[
            df["email"].str.contains(search, case=False, regex=False)
            | df["nama"].fillna("").str.contains(search, case=False, regex=False)
        ]
    st.caption(f"Menampilkan {fmt_int(len(df))} dari {fmt_int(len(profiles))} pengguna.")
    st.dataframe(
        df,
        hide_index=True,
        column_config={
            "email": st.column_config.TextColumn("Email", width="large"),
            "nama": st.column_config.TextColumn("Nama", width="medium"),
            "peran": st.column_config.TextColumn("Peran", width="small"),
            "avatar": st.column_config.TextColumn("Avatar", width="small"),
            "preferensi": st.column_config.NumberColumn("Preferensi", format="%d", width="small"),
            "wishlist": st.column_config.NumberColumn("Wishlist", format="%d", width="small"),
            "daftar": st.column_config.TextColumn("Terdaftar", width="small"),
            "id": st.column_config.TextColumn("ID", width="small"),
        },
        **STRETCH,
    )

    section("Ubah peran", "Atur hak akses akun pengguna.")
    by_email = {emails.get(p["id"], p["id"]): p for p in profiles}
    if not by_email:
        return
    with st.container(border=True):
        a, b = st.columns([2, 1])
        email = a.selectbox("Pengguna", list(by_email))
        target = by_email[email]
        role = b.selectbox("Peran", ROLES, index=ROLES.index(target["role"]))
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
    page_header("Ubah Atau Tambah Berita", "Tambah atau edit berita yang tampil di carousel halaman home.")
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
        empty_state("Belum ada percakapan.", "💬")
        return

    kpi_row(
        [
            ("Pesan dimuat", len(df), "Maksimal 500 terbaru", "violet"),
            ("Dari pengguna", int((df["peran"] == "user").sum()), "Pertanyaan masuk", "blue"),
            ("Jawaban AI", int((df["peran"] == "assistant").sum()), "Balasan chatbot", "green"),
            ("Pengguna unik", int(df["email"].nunique()), "Yang pernah chat", "amber"),
        ]
    )

    section("Riwayat pesan")
    a, b = st.columns(2)
    email = a.selectbox("Pengguna", ["(semua)", *sorted(set(df["email"]))])
    role = b.selectbox("Peran", ["(semua)", "user", "assistant"])
    if email != "(semua)":
        df = df[df["email"] == email]
    if role != "(semua)":
        df = df[df["peran"] == role]
    st.caption(f"Menampilkan {fmt_int(len(df))} dari {fmt_int(len(rows))} pesan terbaru.")
    st.dataframe(
        df,
        hide_index=True,
        column_config={
            "waktu": st.column_config.TextColumn("Waktu", width="small"),
            "email": st.column_config.TextColumn("Email", width="medium"),
            "peran": st.column_config.TextColumn("Peran", width="small"),
            "isi": st.column_config.TextColumn("Isi pesan", width="large"),
            "tempat": st.column_config.TextColumn("Tempat", width="medium"),
            "penyedia": st.column_config.TextColumn("Penyedia", width="small"),
        },
        **STRETCH,
    )

    section("Pertanyaan yang sering muncul", "Kata yang paling sering muncul di pesan pengguna.")
    words = Counter(
        w for text in df[df["peran"] == "user"]["isi"] for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 3
    )
    with st.container(border=True):
        if words:
            st.bar_chart(pd.Series(dict(words.most_common(15)), name="jumlah"), color=P["chart_1"])
        else:
            empty_state("Belum ada pesan pengguna pada filter ini.", "🔎")


# ----------------------------------------------------------------------------
# Rangka aplikasi
# ----------------------------------------------------------------------------
PAGES = {
    "Ringkasan": page_dashboard,
    "Berita": page_chat,
    "Destinasi": page_destinations,
    "Impor CSV": page_import,
    "Pengguna": page_users,
}

NAV_LABELS = {
    "Ringkasan": "Ringkasan",
    "Berita": "Berita",
    "Destinasi": "Destinasi",
    "Impor CSV": "Impor CSV",
    "Pengguna": "Pengguna",
}


def main() -> None:
    admin = st.session_state.get("admin")
    if not admin:
        login_view()
        return

    display_name = admin["name"] or admin["email"]
    with st.sidebar:
        render(brand(1.0, "#F4FFF9"))
        st.caption("ADMIN CONSOLE")
        st.write("")
        render(
            f"""<div class='bal-user'>
            <div class='bal-avatar'>{esc((display_name or '?')[:1].upper())}</div>
            <div style='min-width:0'>
                <div class='bal-user-name'>{esc(display_name)}</div>
                <div class='bal-user-mail'>{esc(admin['email'])}</div>
            </div></div>"""
        )
        st.divider()
        render("<div class='bal-nav-label'>MENU </div>")
        page = st.radio("Menu", list(PAGES), label_visibility="collapsed", format_func=lambda x: NAV_LABELS.get(x, x))
        st.divider()
        if st.button("Keluar", **STRETCH):
            st.session_state.pop("admin", None)
            st.rerun()

    PAGES[page]()


main()