import functools
import html
import itertools
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd
import streamlit as st
import base64

import socket
import httpx
import streamlit as st

with st.expander("Diagnostik koneksi (hapus setelah selesai)"):
    host = "balication.kiospanel.my.id"
    try:
        for fam, _, _, _, addr in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP):
            s = socket.socket(fam, socket.SOCK_STREAM)
            s.settimeout(5)
            try:
                s.connect(addr[:2])
                st.success(f"{fam.name} {addr[0]}: tersambung")
            except Exception as e:
                st.error(f"{fam.name} {addr[0]}: {e!r}")
            finally:
                s.close()
    except Exception as e:
        st.error(f"DNS gagal: {e!r}")

    for url in (f"https://{host}/docs", "https://example.com"):
        try:
            st.write(url, "→", httpx.get(url, timeout=10).status_code)
        except Exception as e:
            st.error(f"{url}: {e!r}")

ASSETS = Path(__file__).resolve().parent / "assets"

from admin.api_client import BASE_URL, Api, ApiFailure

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
    page_icon=str(_icon),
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
        "shadow": "0 1px 2px rgba(22, 58, 47, .04), 0 8px 24px rgba(22, 58, 47, .06)",
        "primary": "#16836D",
        "primary_hover": "#116B59",
        "primary_soft": "rgba(22, 131, 109, .10)",
        "primary_glow": "rgba(22, 131, 109, .26)",
        "on_primary": "#FFFFFF",
        "brand_gold": "#F0A93A",
        "accent_soft": "rgba(229, 163, 75, .12)",
        "sidebar": "#123D35",
        "sidebar_2": "#18584B",
        "sidebar_text": "#EAF6F0",
        "sidebar_line": "rgba(255, 255, 255, .12)",
        "sidebar_card": "rgba(255, 255, 255, .07)",
        "sidebar_hover": "rgba(255, 255, 255, .10)",
        "sidebar_active": "rgba(85, 198, 162, .20)",
        "sidebar_accent": "#55C6A2",
        "avatar_from": "#55C6A2",
        "avatar_to": "#2E9C7F",
        "avatar_text": "#08231C",
        "tone_green": "#25A887",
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
        "shadow": "0 1px 2px rgba(0, 0, 0, .25), 0 8px 26px rgba(0, 0, 0, .28)",
        "primary": "#42B99A",
        "primary_hover": "#62CCAE",
        "primary_soft": "rgba(66, 185, 154, .14)",
        "primary_glow": "rgba(66, 185, 154, .22)",
        "on_primary": "#FFFFFF",
        "brand_gold": "#F0A93A",
        "accent_soft": "rgba(229, 163, 75, .10)",
        "sidebar": "#0A1412",
        "sidebar_2": "#122019",
        "sidebar_text": "#EAF6F0",
        "sidebar_line": "rgba(255, 255, 255, .12)",
        "sidebar_card": "rgba(255, 255, 255, .07)",
        "sidebar_hover": "rgba(255, 255, 255, .10)",
        "sidebar_active": "rgba(85, 198, 162, .20)",
        "sidebar_accent": "#55C6A2",
        "avatar_from": "#55C6A2",
        "avatar_to": "#2E9C7F",
        "avatar_text": "#08231C",
        "tone_green": "#3CCB9F",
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
:root { --sp-1: .5rem; --sp-2: 1rem; --sp-3: 1.5rem; --sp-4: 2.25rem; }
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp, [data-testid="stAppViewContainer"] { background: var(--bal-bg) !important; color: var(--bal-text); }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding: var(--sp-4) 2.4rem 3.5rem; max-width: 1600px; }

[data-testid="stSidebar"] {
    background: linear-gradient(165deg, var(--bal-sidebar) 0%, var(--bal-sidebar-2) 100%) !important;
    border-right: 1px solid var(--bal-sidebar-line);
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span { color: var(--bal-sidebar-text) !important; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { opacity: .72; }
[data-testid="stSidebarCollapseButton"] *, [data-testid="stSidebarHeader"] * { color: var(--bal-sidebar-text) !important; }
[data-testid="stSidebar"] hr { border-color: var(--bal-sidebar-line); margin: 1rem 0; }
.bal-nav-label { font-size: 1rem; font-weight: 700; letter-spacing: .05em; opacity: .6; margin: .2rem .3rem; }

.st-key-sidebar_nav { gap: .5rem !important; }
.st-key-sidebar_nav [data-testid="stPageLink-NavLink"] {
    border-radius: 12px; padding: .40rem .5rem; gap: .7rem;
    background: transparent !important; transition: background .16s ease;
}
.st-key-sidebar_nav [data-testid="stPageLink-NavLink"] p { font-weight: 600; font-size: .95rem; }
.st-key-sidebar_nav [data-testid="stPageLink-NavLink"]:hover {
    background: var(--bal-sidebar-hover) !important;
}
[class*="st-key-navon_"] [data-testid="stPageLink-NavLink"],
[class*="st-key-navon_"] [data-testid="stPageLink-NavLink"]:hover {
    background: var(--bal-sidebar-active) !important;
}
[class*="st-key-navon_"] [data-testid="stPageLink-NavLink"] p { font-weight: 750; }
[class*="st-key-navon_"] [data-testid="stIconMaterial"] { color: var(--bal-sidebar-accent) !important; }

.bal-user {
    display: flex; align-items: center; gap: 11px; padding: 11px 12px; border-radius: 14px;
    background: var(--bal-sidebar-card); border: 1px solid var(--bal-sidebar-line);
}
.bal-avatar {
    width: 38px; height: 38px; border-radius: 12px; display: grid; place-items: center; flex: none;
    font-weight: 800; background: linear-gradient(135deg, var(--bal-avatar-from), var(--bal-avatar-to)); color: var(--bal-avatar-text);
}
.bal-user-name { color: var(--bal-sidebar-text); font-weight: 700; font-size: .93rem; line-height: 1.2; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bal-user-mail { color: var(--bal-sidebar-text); font-size: .76rem; opacity: .7; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.st-key-sidebar_account {
    margin-top: 1.1rem;
    padding: 8px !important;
    border: 2px solid var(--bal-border) !important;
    border-radius: 16px !important;
    background: var(--bal-bg) !important;
    gap: 15px !important;
}

.st-key-sidebar_account .bal-account-profile {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 1px 1px 5px;
}

.bal-account-avatar {
    width: 58px;
    height: 58px;
    flex-shrink: 0;
    display: grid;
    place-items: center;
    border-radius: 13px;
    background: #2F7774;
    color: white !important;
    font-size: 2rem;
    font-weight: 700;
}

.bal-account-name {
    color: var(--bal-text) !important;
    font-size: 1.12rem;
    font-weight: 750;
    margin-bottom: -8px;
}

.bal-account-email {
    color: var(--bal-muted) !important;
    font-size: .83rem;
}

[data-testid="stSidebar"] .st-key-sidebar_account .st-key-sidebar_logout button {
    width: 100%;
    min-height: 26px;
    border-radius: 10px;
    background: #A5233B !important;
    border: 1px solid #A5233B !important;
    box-shadow: none !important;
}
[data-testid="stSidebar"] .st-key-sidebar_account .st-key-sidebar_logout button p,
[data-testid="stSidebar"] .st-key-sidebar_account .st-key-sidebar_logout button span {
    color: #FFFFFF !important;
    font-weight: 700;
}
[data-testid="stSidebar"] .st-key-sidebar_account .st-key-sidebar_logout button:hover {
    background: #8F1D32 !important;
    border-color: #8F1D32 !important;
}

h1, h2, h3, h4, p, label, [data-testid="stMarkdownContainer"] { color: var(--bal-text); }
h2 { font-size: 1.3rem !important; font-weight: 750 !important; letter-spacing: -.025em; }
h3 { font-size: 1.05rem !important; font-weight: 700 !important; letter-spacing: -.02em; }
[data-testid="stCaptionContainer"], .small-muted { color: var(--bal-muted) !important; }

.bal-head { display: flex; align-items: center; gap: 16px; margin: 10px 0 var(--sp-3); }
.bal-title { font-size: clamp(1.65rem, 2.3vw, 2.15rem); font-weight: 800; letter-spacing: -.045em; line-height: 1.12; color: var(--bal-text); }
.bal-sub { color: var(--bal-muted); margin: .3rem 0 0; font-size: .96rem; }

.bal-section { margin: var(--sp-3) 0 var(--sp-1); }
.bal-section-title { font-size: 1.5rem; font-weight: 750; letter-spacing: -.025em; color: var(--bal-text); }
.bal-section-sub { color: var(--bal-muted); font-size: 1rem; margin-top: -.4rem; margin-bottom: -.5rem; }
.bal-card-title { font-size: 1rem; font-weight: 700; letter-spacing: -.015em; color: var(--bal-text); margin-bottom: .1rem; }

.bal-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: var(--sp-1); margin-top: -1.2rem;}
.bal-kpi {
    position: relative; overflow: hidden; display: flex; align-items: center; gap: 14px; padding: 17px 18px 17px 22px;
    background: var(--bal-surface); border: 1px solid var(--bal-border); border-radius: 18px;
    box-shadow: var(--bal-shadow); transition: border-color .18s ease;
}
.bal-kpi:hover { border-color: var(--tone, var(--bal-primary)); }
.t-green  { --tone: var(--bal-tone-green); }
.bal-kpi-body { min-width: 0; }
.bal-kpi-label { color: var(--bal-muted); font-size: .84rem; font-weight: 600; }
.bal-kpi-value { color: var(--bal-text); font-size: 1.75rem; font-weight: 800; letter-spacing: -.04em; line-height: 1.15; }
.bal-kpi-hint { color: var(--bal-muted); font-size: .76rem; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.bal-empty {
    text-align: center; padding: var(--sp-4) var(--sp-2); color: var(--bal-muted);
    border: 1px dashed var(--bal-border); border-radius: 14px; background: var(--bal-primary-soft);
}

.bal-brand { display: inline-flex; flex-direction: column; align-items: flex-start; overflow: visible; }
.bal-brand-bali {
    font-family: 'Idiqlat', serif; font-weight: 400; color: var(--bali-color, var(--bal-text));
    font-size: calc(28px * var(--s, 1)); line-height: calc(44px * var(--s, 1));
    padding: calc(6px * var(--s, 1)) calc(4px * var(--s, 1)) 0;
}
.bal-brand-cation {
    font-family: 'Hurricane', cursive; font-weight: 100; color: var(--bal-brand-gold);
    font-size: calc(52px * var(--s, 1)); line-height: calc(64px * var(--s, 1));
    padding: 0 calc(12px * var(--s, 1)); margin-left: calc(12px * var(--s, 1));
    margin-top: calc(-22px * var(--s, 1)); margin-bottom: calc(-10px * var(--s, 1));
}
.login-tagline { color: var(--bal-muted); margin: .2rem 0 1.4rem; }

[data-testid="stVerticalBlockBorderWrapper"], [class*="st-key-card_"] {
    background: var(--bal-surface) !important; border: 1px solid var(--bal-border) !important;
    border-radius: 18px; box-shadow: var(--bal-shadow);
}
[data-testid="stVerticalBlockBorderWrapper"] [class*="st-key-card_"] {
    background: transparent !important; border: 0 !important; box-shadow: none;
}
[data-testid="stForm"] {
    background: var(--bal-surface); border: 1px solid var(--bal-border); border-radius: 18px;
    padding: var(--sp-3); box-shadow: var(--bal-shadow);
}

[class*="st-key-card_"] [data-testid="stForm"] { background: transparent; border: 0; box-shadow: none; padding: 0; }
[data-testid="stExpander"] { border: 1px solid var(--bal-border) !important; border-radius: 14px; background: var(--bal-surface); }
[data-testid="stExpander"] summary { font-weight: 650; }
[data-testid="stVegaLiteChart"], [data-testid="stArrowVegaLiteChart"],
[data-testid="stDeckGlJsonChart"], [data-testid="stPlotlyChart"] { background: transparent !important; border-radius: 12px; }
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border: 1px solid var(--bal-border); border-radius: 14px; overflow: hidden; box-shadow: var(--bal-shadow);
}
hr { border-color: var(--bal-border) !important; }

[data-baseweb="tab-list"] { gap: 6px; }
[data-baseweb="tab"] { color: var(--bal-muted); font-weight: 650; }
[data-baseweb="tab"][aria-selected="true"] { color: var(--bal-primary); }
[data-baseweb="tab-highlight"] { background-color: var(--bal-primary) !important; }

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
    background: var(--bal-primary) !important; border-color: var(--bal-primary) !important; color: var(--bal-on-primary) !important;
    box-shadow: 0 6px 16px var(--bal-primary-glow);
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
    background: var(--bal-primary-hover) !important; border-color: var(--bal-primary-hover) !important;
}

[data-testid="stSidebar"] .stButton > button {
    background: var(--bal-sidebar-card) !important; color: var(--bal-sidebar-text) !important;
    border: 1px solid var(--bal-sidebar-line) !important; box-shadow: none;
}
[data-testid="stSidebar"] .stButton > button:hover { background: var(--bal-sidebar-hover) !important; border-color: var(--bal-sidebar-accent) !important; }
[data-testid="stAlert"] { border-radius: 13px; }

@media (max-width: 1050px) { .block-container { padding: 1.5rem 1.3rem 2.5rem; } }
@media (max-width: 700px) {
    .block-container { padding: 1.1rem .9rem 2rem; }
    .bal-kpi { padding: 13px 13px 13px 18px; }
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

def _ver() -> tuple[int, int]:
    try:
        major, minor = st.__version__.split(".")[:2]
        return int(major), int(minor)
    except Exception:
        return (0, 0)

STRETCH: dict[str, Any] = {"width": "stretch"} if _ver() >= (1, 50) else {"use_container_width": True}

def esc(value: Any) -> str:
    return html.escape(str(value))

def render(markup: str) -> None:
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

_card_ids = itertools.count()

def card():
    return st.container(border=True, key=f"card_{next(_card_ids)}")

def empty_state(message: str) -> None:
    render(f"<div class='bal-empty'>{esc(message)}</div>")

def kpi_row(items: list[tuple[str, int | str, str, str]]) -> None:
    cards = "".join(
        f"""<div class='bal-kpi t-{esc(tone)}'>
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

def api() -> Api:
    return Api(st.session_state.setdefault("tokens", {}))


def safe(fn):
    @functools.wraps(fn)
    def wrapper() -> None:
        try:
            fn()
        except ApiFailure as exc:
            if exc.status == 401:
                st.session_state.pop("admin", None)
                st.session_state.pop("tokens", None)
                st.rerun()
            st.error(f"{exc.message} ({exc.code})")

    return wrapper


def slugify(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", text.lower())).strip("-")


def flash(message: str) -> None:
    st.session_state["flash"] = message
    st.rerun()


def show_flash() -> None:
    msg = st.session_state.pop("flash", None)
    if msg:
        st.success(msg, icon=":material/check_circle:")


def is_light(hex_color: str) -> bool:
    n = int(hex_color.lstrip("#"), 16)
    def lin(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255) > 0.5


# Login
def login_view() -> None:
    st.markdown(
        "<style>[data-testid='stAppViewContainer']{background:"
        "radial-gradient(900px 480px at 15% -10%, var(--bal-primary-soft), transparent 60%),"
        "radial-gradient(800px 460px at 100% 110%, var(--bal-accent-soft), transparent 60%),"
        "var(--bal-bg) !important;}</style>",
        unsafe_allow_html=True,
    )
    st.markdown("<div style='height:6vh'></div>", unsafe_allow_html=True)
    _, center, _ = st.columns([1, 1.15, 1])
    with center:
        render(brand(1.35))
        render("<div class='login-tagline'>Kelola destinasi, berita beranda, dan pengguna Balication dalam satu tempat.</div>")
        with card():
            st.markdown("#### Selamat datang kembali")
            st.caption("Masuk menggunakan akun administrator.")
            with st.form("login", border=False):
                email = st.text_input("Email", placeholder="admin@balication.com")
                password = st.text_input("Password", type="password", placeholder="Masukkan password")
                submitted = st.form_submit_button("Masuk ke dashboard", type="primary", **STRETCH)
            if not submitted:
                st.caption("Balication · Admin workspace")
                return
            client = api()
            try:
                st.session_state["admin"] = client.login(email.strip(), password)
            except ApiFailure as exc:
                client.logout()
                st.error("Akun ini bukan admin." if exc.status == 403 else exc.message)
                return
            st.rerun()

@safe
def page_dashboard() -> None:
    page_header("Ringkasan Dashboard", "Pantau konten dan pengguna Balication dari satu halaman.")
    client = api()
    stats = client.get("/admin/stats")
    regency_names = {r["id"]: r["name"] for r in client.get("/admin/regencies")["data"]}
    c = stats["counts"]

    kpi_row(
        [
            ("Total pengguna", c["users"], "Akun terdaftar", "green"),
            ("Destinasi", c["destinations"], "Tempat & aktivitas wisata", "blue"),
            ("Wishlist", c["wishlist"], "Item tersimpan", "rose"),
            ("Itinerary", c["itineraries"], "Rencana perjalanan", "amber"),
            ("Berita", c["news"], "Slide di beranda", "violet"),
        ]
    )

    section("Sebaran destinasi", "Berdasarkan jenis dan wilayah.")
    left, right = st.columns(2)
    with left:
        with card():
            card_title("Destinasi berdasarkan jenis")
            if stats["destinationsByKind"]:
                st.bar_chart(pd.Series(stats["destinationsByKind"], name="Jumlah"), color=P["chart_1"], horizontal=True)
            else:
                empty_state("Belum ada data destinasi.")
    with right:
        with card():
            card_title("Destinasi berdasarkan kabupaten")
            by_regency = Counter()
            for rid, n in stats["destinationsByRegency"].items():
                by_regency[regency_names.get(rid, "Belum ditentukan")] += n
            if by_regency:
                st.bar_chart(pd.Series(by_regency, name="Jumlah"), color=P["chart_2"], horizontal=True)
            else:
                empty_state("Belum ada data destinasi.")

    section("Pengguna", "Pendaftaran 30 hari terakhir dan destinasi yang paling banyak disimpan.")
    left, right = st.columns(2)
    with left:
        with card():
            card_title("Pengguna baru")
            series = pd.Series({pd.Timestamp(r["date"]): r["count"] for r in stats["newUsersPerDay"]}, name="Pengguna")
            if series.sum() > 0:
                st.caption(f"{fmt_int(int(series.sum()))} pengguna baru")
                st.line_chart(series, color=P["chart_1"])
            else:
                empty_state("Belum ada pengguna baru dalam 30 hari terakhir.")
    with right:
        with card():
            card_title("Destinasi paling banyak disimpan")
            top = stats["topSaved"]
            if top:
                st.bar_chart(pd.DataFrame(top).set_index("name")["saves"], color=P["chart_1"], horizontal=True)
            else:
                empty_state("Belum ada data wishlist yang dapat ditampilkan.")

@safe
def page_destinations() -> None:
    page_header("Kelola Destinasi", "Tambah, cari, perbarui, dan atur visibilitas informasi wisata Balication.")
    show_flash()
    client = api()

    rows = client.all_pages("/admin/destinations")
    regencies = client.get("/admin/regencies")["data"]
    regency_ids = [r["id"] for r in regencies]
    regency_name = {r["id"]: r["name"] for r in regencies}

    kpi_row(
        [
            ("Total destinasi", len(rows), "Semua data", "blue"),
            ("Aktif", sum(1 for r in rows if r["isActive"]), "Tampil di aplikasi", "green"),
            ("Populer", sum(1 for r in rows if r["isPopular"]), "Di Popular Destination", "amber"),
            ("Tanpa foto", sum(1 for r in rows if not r["images"]), "Perlu dilengkapi", "rose"),
        ]
    )

    section("Daftar destinasi")
    table = pd.DataFrame(
        [
            {
                "id": r["id"], "nama": r["name"], "jenis": r["kind"], "kategori": r["category"], "kabupaten": r["regency"],
                "harga": r["price"], "rating": r["rating"], "populer": r["isPopular"], "aktif": r["isActive"],
                "foto": len(r["images"]),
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
    version = st.session_state.get("destinations_table_v", 0)
    edited = st.data_editor(
        table,
        hide_index=True,
        key=f"destinations_table_{version}",
        disabled=["id", "nama", "jenis", "kategori", "kabupaten", "harga", "rating", "foto"],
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
    changes: list[tuple[str, dict[str, Any]]] = []
    for before, after in zip(table.to_dict("records"), edited.to_dict("records")):
        patch: dict[str, Any] = {}
        if bool(after["populer"]) != before["populer"]:
            patch["isPopular"] = bool(after["populer"])
        if bool(after["aktif"]) != before["aktif"]:
            patch["isActive"] = bool(after["aktif"])
        if patch:
            changes.append((before["id"], patch))
    if changes:
        if st.button(f"Simpan {len(changes)} perubahan", type="primary", icon=":material/save:"):
            for destination_id, patch in changes:
                client.patch(f"/admin/destinations/{destination_id}", patch)
            st.session_state["destinations_table_v"] = version + 1
            flash("Perubahan destinasi tersimpan dan langsung tampil di aplikasi.")

    by_id = {r["id"]: r for r in rows}
    NEW = "Tambah destinasi baru"
    section("Tambah / edit destinasi")
    choice = st.selectbox(
        "Pilih destinasi yang ada untuk diedit, atau tambah yang baru", [NEW, *by_id.keys()],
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
            description_id = st.text_area("Deskripsi (Indonesia, opsional)", (cur or {}).get("descriptionId") or "", key=f"descid_{sk}")
            a, b = st.columns(2)
            popular = a.checkbox("Tampil di Popular Destination", cur["isPopular"] if cur else False, key=f"pop_{sk}")
            active = b.checkbox("Aktif (tampil di aplikasi)", cur["isActive"] if cur else True, key=f"act_{sk}")

        with t_price:
            a, b, c3 = st.columns(3)
            price = a.number_input("Harga (Rp, 0 = gratis)", min_value=0, step=5000, value=int(cur["price"]) if cur else 0, key=f"price_{sk}")
            unit = b.selectbox("Satuan harga", UNITS, index=UNITS.index(cur["priceUnit"]) if cur else 0, key=f"unit_{sk}")
            hours = c3.text_input("Jam buka", cur["hours"] if cur else "-", key=f"hours_{sk}")
            a, b = st.columns(2)
            rating = a.number_input("Rating (0-5)", 0.0, 5.0, float(cur["rating"]) if cur else 0.0, step=0.1, key=f"rating_{sk}")
            reviews = b.number_input("Jumlah ulasan", min_value=0, value=int(cur["reviews"]) if cur else 0, key=f"reviews_{sk}")

        with t_geo:
            a, b, c3 = st.columns(3)
            regency = a.selectbox(
                "Kabupaten", regency_ids, format_func=lambda i: regency_name[i],
                index=regency_ids.index(cur["regencyId"]) if cur and cur["regencyId"] in regency_ids else 0, key=f"reg_{sk}",
            )
            lat = b.number_input("Latitude", value=cur["latitude"] if cur else None, format="%.6f", key=f"lat_{sk}")
            lng = c3.number_input("Longitude", value=cur["longitude"] if cur else None, format="%.6f", key=f"lng_{sk}")
            maps_url = st.text_input(
                "Tautan Google Maps (opsional)", (cur or {}).get("mapsUrl") or "",
                placeholder="https://maps.app.goo.gl/... atau https://www.google.com/maps/place/...", key=f"maps_{sk}",
            )

        with t_media:
            tags_text = st.text_input("Tag (pisahkan dengan koma)", ", ".join(cur["tags"]) if cur else "", key=f"tags_{sk}")
            urls_text = st.text_area(
                "URL foto (satu per baris, foto pertama = sampul)", "\n".join(cur["images"]) if cur else "", key=f"urls_{sk}",
            )
            files = st.file_uploader(
                "Atau unggah foto (ditambahkan setelah URL di atas)", type=["jpg", "jpeg", "png", "webp"],
                accept_multiple_files=True, key=f"files_{sk}",
            )

        submitted = st.form_submit_button("Simpan destinasi", type="primary")

    if submitted:
        final_id = cur["id"] if cur else (dest_id.strip() or slugify(name))
        if not name.strip():
            st.error("Nama wajib diisi.")
        elif not SLUG.match(final_id):
            st.error("ID hanya boleh huruf kecil, angka, dan tanda hubung (contoh: seminyak-beach).")
        elif not cur and final_id in by_id:
            st.error(f"ID '{final_id}' sudah dipakai.")
        elif (lat is None) != (lng is None):
            st.error("Isi latitude dan longitude keduanya, atau kosongkan keduanya.")
        else:
            body = {
                "name": name.strip(), "kind": kind, "category": category.strip() or "Destination", "area": area.strip(),
                "regencyId": regency, "price": int(price), "priceUnit": unit, "hours": hours.strip() or "-",
                "description": description.strip(), "descriptionId": description_id.strip() or None,
                "rating": round(float(rating), 1), "reviews": int(reviews), "latitude": lat, "longitude": lng,
                "mapsUrl": maps_url.strip() or None, "isPopular": popular, "isActive": active,
                "tags": [t.strip() for t in tags_text.split(",") if t.strip()],
                "images": [u.strip() for u in urls_text.splitlines() if u.strip()],
            }
            try:
                if cur:
                    client.patch(f"/admin/destinations/{final_id}", body)
                else:
                    client.post("/admin/destinations", {**body, "id": final_id})
                for f in files or []:
                    client.upload(f"/admin/destinations/{final_id}/images/upload", f.name, f.getvalue(), f.type or "image/jpeg")
            except ApiFailure as exc:
                st.error(f"Gagal menyimpan: {exc.message}")
            else:
                flash(f"Tersimpan: {name.strip()}. Perubahan langsung tampil di aplikasi.")

    if cur:
        section("Zona berbahaya")
        with st.expander("Hapus destinasi"):
            confirm = st.checkbox(f"Saya yakin ingin menghapus '{cur['name']}' beserta foto, tag, dan wishlist terkait", key=f"del_{sk}")
            if st.button("Hapus destinasi", disabled=not confirm, key=f"delbtn_{sk}"):
                client.delete(f"/admin/destinations/{cur['id']}")
                flash(f"Dihapus: {cur['name']}")
            st.caption("Untuk menyembunyikan tanpa menghapus, hilangkan centang 'Aktif'.")

CSV_COLUMNS = [
    "id", "name", "kind", "category", "area", "regency_id", "price", "price_unit", "hours", "description",
    "description_id", "rating", "reviews", "latitude", "longitude", "is_popular", "is_active", "maps_url", "tags", "images",
]


@safe
def page_import() -> None:
    page_header("Impor Data Destinasi", "Masukkan banyak data destinasi sekaligus menggunakan berkas CSV.")

    with card():
        card_title("Cara kerja impor")
        st.markdown(
            "- Tambah atau perbarui banyak destinasi sekaligus. Baris dengan `id` yang sudah ada akan **diperbarui**.\n"
            "- Penulisan dirapikan otomatis oleh server: huruf besar/kecil `kind`, nama kabupaten (mis. `Gianyar`), angka "
            "berformat `50,000`, rating `4,8`, `id` seperti `w_1` menjadi `w-1`, dan salah ketik kategori umum.\n"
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
        st.download_button(
            "Unduh templat CSV", template.to_csv(index=False).encode("utf-8"), "destinasi-templat.csv", "text/csv",
            icon=":material/download:",
        )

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

    if st.button(f"Impor {len(df)} baris", type="primary"):
        rows = df.to_dict("records")
        ok, errors, warnings = 0, [], []
        progress = st.progress(0.0)
        for start in range(0, len(rows), 100):
            res = api().post("/admin/destinations/import", {"rows": rows[start : start + 100]})
            for r in res["results"]:
                line = r["line"] + start
                if r["status"] == "ok":
                    ok += 1
                    warnings += [f"Baris {line} ({r['id']}): {w}" for w in r["warnings"]]
                else:
                    errors.append(f"Baris {line}: {r['error']}")
            progress.progress(min(1.0, (start + 100) / len(rows)))
        st.success(f"Berhasil: {ok} dari {len(rows)} baris.", icon=":material/check_circle:")
        for w in warnings:
            st.warning(w)
        for e in errors:
            st.error(e)

def news_preview(text: str, image: str | None, c1: str, c2: str) -> str:
    if image:
        bg = f"linear-gradient(rgba(0,0,0,.32),rgba(0,0,0,.32)),url('{html.escape(image, quote=True)}') center/cover"
        color = "#FFFFFF"
    else:
        bg = f"linear-gradient(135deg,{c1},{c2})"
        color = "#0F2A28" if is_light(c1) and is_light(c2) else "#FFFFFF"
    return (
        f"<div style='background:{bg};color:{color};border-radius:24px;aspect-ratio:2/1;padding:18px;"
        f"font-weight:800;font-size:1.35rem;line-height:1.3;overflow:hidden'>{esc(text) or '&nbsp;'}</div>"
    )


@safe
def page_news() -> None:
    page_header("Berita Beranda", "Atur slide berita yang tampil di halaman beranda aplikasi.")
    show_flash()
    client = api()
    items = client.get("/admin/news")["data"]

    with_image = sum(1 for n in items if n["imageUrl"])
    kpi_row(
        [
            ("Total berita", len(items), "Semua slide", "blue"),
            ("Aktif", sum(1 for n in items if n["isActive"]), "Tampil di aplikasi", "green"),
            ("Memakai gambar", with_image, "Latar foto", "amber"),
            ("Memakai gradien", len(items) - with_image, "Latar warna", "violet"),
        ]
    )

    section("Daftar berita", "Slide tampil berurutan menurut angka urutan, yang kecil lebih dulu. Aktif dan Urutan bisa diubah langsung di tabel.")
    if items:
        version = st.session_state.get("news_table_v", 0)
        table = pd.DataFrame(
            [
                {"id": n["id"], "urutan": n["sortOrder"], "inggris": n["textEn"], "indonesia": n["textId"], "latar": "Gambar" if n["imageUrl"] else "Gradien", "aktif": n["isActive"]}
                for n in items
            ]
        )
        edited = st.data_editor(
            table,
            hide_index=True,
            key=f"news_table_{version}",
            disabled=["inggris", "indonesia", "latar"],
            column_config={
                "id": None,
                "urutan": st.column_config.NumberColumn("Urutan", min_value=0, max_value=9999, step=1, format="%d", width="small"),
                "inggris": st.column_config.TextColumn("Teks (Inggris)", width="large"),
                "indonesia": st.column_config.TextColumn("Teks (Indonesia)", width="large"),
                "latar": st.column_config.TextColumn("Latar", width="small"),
                "aktif": st.column_config.CheckboxColumn("Aktif", width="small"),
            },
            **STRETCH,
        )
        changes: list[tuple[str, dict[str, Any]]] = []
        for before, after in zip(table.to_dict("records"), edited.to_dict("records")):
            patch: dict[str, Any] = {}
            if bool(after["aktif"]) != before["aktif"]:
                patch["isActive"] = bool(after["aktif"])
            if pd.notna(after["urutan"]) and int(after["urutan"]) != before["urutan"]:
                patch["sortOrder"] = int(after["urutan"])
            if patch:
                changes.append((before["id"], patch))
        if changes:
            if st.button(f"Simpan {len(changes)} perubahan", type="primary", icon=":material/save:"):
                for news_id, patch in changes:
                    client.patch(f"/admin/news/{news_id}", patch)
                st.session_state["news_table_v"] = version + 1
                flash("Perubahan tersimpan dan langsung tampil di aplikasi.")
    else:
        empty_state("Belum ada berita. Tanpa berita, aplikasi menampilkan teks bawaan.")

    by_id = {n["id"]: n for n in items}
    NEW = "Tambah berita baru"
    section("Tambah / edit berita")
    choice = st.selectbox(
        "Pilih berita untuk diedit atau tambahkan berita baru", [NEW, *by_id],
        format_func=lambda i: i if i == NEW else f"{by_id[i]['sortOrder']}. {by_id[i]['textEn'][:60]}",
    )
    cur = by_id.get(choice)
    k = choice

    form, preview = st.columns([1.2, 1], gap="large")
    with form:
        text_en = st.text_area("Teks (Inggris)*", cur["textEn"] if cur else "", max_chars=160, height=96, key=f"en_{k}")
        text_id = st.text_area("Teks (Indonesia)*", cur["textId"] if cur else "", max_chars=160, height=96, key=f"id_{k}")
        existing = cur["imageUrl"] if cur else None
        remove = st.checkbox("Hapus gambar saat ini (latar jadi gradien)", key=f"rm_{k}") if existing else False
        upload = st.file_uploader(
            "Ganti gambar" if existing else "Gambar latar (opsional, jpg/png/webp, maks 5 MB)",
            type=["jpg", "jpeg", "png", "webp"], key=f"img_{k}",
        )
        a, b, c = st.columns(3)
        col_from = a.color_picker("Gradien awal", cur["gradientFrom"] if cur else "#2A7F78", key=f"c1_{k}")
        col_to = b.color_picker("Gradien akhir", cur["gradientTo"] if cur else "#12423F", key=f"c2_{k}")
        order = c.number_input("Urutan", min_value=0, max_value=9999, value=int(cur["sortOrder"]) if cur else len(items), key=f"ord_{k}")
        active = st.checkbox("Aktif (tampil di aplikasi)", cur["isActive"] if cur else True, key=f"act_{k}")

    shown = None
    if upload:
        shown = f"data:{upload.type or 'image/jpeg'};base64," + base64.b64encode(upload.getvalue()).decode()
    elif existing and not remove:
        shown = existing
    with preview:
        card_title("Pratinjau")
        st.markdown(news_preview(text_en, shown, col_from, col_to), unsafe_allow_html=True)
        st.caption("Gradien dipakai bila tidak ada gambar." if not shown else "Gambar diberi lapisan gelap tipis agar teks terbaca.")

    if st.button("Simpan berita", type="primary", key=f"save_{k}"):
        if not text_en.strip() or not text_id.strip():
            st.error("Teks Inggris dan Indonesia wajib diisi.")
        else:
            try:
                image_url = None if remove else existing
                if upload:
                    image_url = client.upload("/admin/news-image", upload.name, upload.getvalue(), upload.type or "image/jpeg")["url"]
                body = {
                    "textEn": text_en.strip(), "textId": text_id.strip(), "imageUrl": image_url,
                    "gradientFrom": col_from, "gradientTo": col_to, "sortOrder": int(order), "isActive": active,
                }
                if cur:
                    client.patch(f"/admin/news/{cur['id']}", body)
                else:
                    client.post("/admin/news", body)
            except ApiFailure as exc:
                st.error(f"Gagal menyimpan: {exc.message}")
            else:
                flash("Berita tersimpan dan langsung tampil di aplikasi.")

    if cur:
        section("Zona berbahaya")
        with st.expander("Hapus berita"):
            sure = st.checkbox("Saya yakin ingin menghapus berita ini", key=f"del_{k}")
            if st.button("Hapus berita", disabled=not sure, key=f"delbtn_{k}"):
                client.delete(f"/admin/news/{cur['id']}")
                flash("Berita dihapus.")
            st.caption("Untuk menyembunyikan tanpa menghapus, hilangkan centang 'Aktif'.")

@safe
def page_users() -> None:
    page_header("Kelola Pengguna", "Lihat akun terdaftar, aktivitas wishlist, preferensi, dan atur peran akses.")
    show_flash()
    client = api()
    users = client.get("/admin/users")["data"]

    df = pd.DataFrame(
        [
            {"email": u["email"], "nama": u["name"], "peran": u["role"], "avatar": u["avatar"] or "", "preferensi": u["preferences"], "wishlist": u["wishlist"], "daftar": u["createdAt"][:10], "id": u["id"]}
            for u in users
        ]
    )
    admins = sum(1 for u in users if u["role"] == "admin")
    kpi_row(
        [
            ("Total pengguna", len(users), "Akun terdaftar", "green"),
            ("Admin", admins, "Akses penuh", "violet"),
            ("Pengguna biasa", len(users) - admins, "Akses aplikasi", "blue"),
            ("Punya wishlist", sum(1 for u in users if u["wishlist"]), "Pengguna aktif menyimpan", "rose"),
        ]
    )

    section("Daftar pengguna")
    search = st.text_input("Cari email / nama", "", placeholder="Ketik untuk mencari…")
    if search and not df.empty:
        df = df[
            df["email"].str.contains(search, case=False, regex=False)
            | df["nama"].fillna("").str.contains(search, case=False, regex=False)
        ]
    st.caption(f"Menampilkan {fmt_int(len(df))} dari {fmt_int(len(users))} pengguna.")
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
    if not users:
        return

    section("Ubah peran", "Atur hak akses akun pengguna.")
    by_email = {u["email"] or u["id"]: u for u in users}
    with card():
        a, b = st.columns([2, 1])
        email = a.selectbox("Pengguna", list(by_email))
        target = by_email[email]
        role = b.selectbox("Peran", ROLES, index=ROLES.index(target["role"]))
        if st.button("Simpan peran", type="primary"):
            try:
                client.patch(f"/admin/users/{target['id']}", {"role": role})
            except ApiFailure as exc:
                st.error(exc.message)
            else:
                flash(f"Peran {email} sekarang '{role}'.")

    section("Zona berbahaya")
    with st.expander("Hapus akun pengguna"):
        st.caption(f"Akun yang dipilih di atas: {email}")
        sure = st.checkbox("Hapus akun ini beserta wishlist, preferensi, dan itinerary-nya (tidak bisa dibatalkan)", key="del_user")
        if st.button("Hapus akun", disabled=not sure, key="del_user_btn"):
            try:
                client.delete(f"/admin/users/{target['id']}")
            except ApiFailure as exc:
                st.error(exc.message)
            else:
                flash(f"Akun {email} dihapus.")

NAV = [
    ("ringkasan", "Ringkasan", ":material/dashboard:", page_dashboard),
    ("berita", "Berita", ":material/newspaper:", page_news),
    ("destinasi", "Destinasi", ":material/beach_access:", page_destinations),
    ("impor_csv", "Impor CSV", ":material/upload_file:", page_import),
    ("pengguna", "Pengguna", ":material/group:", page_users),
]


def main() -> None:
    admin = st.session_state.get("admin")
    if not admin:
        login_view()
        return

    pages = [
        st.Page(fn, title=title, url_path=slug, default=(i == 0))
        for i, (slug, title, _icon, fn) in enumerate(NAV)
    ]
    current = st.navigation(pages, position="hidden")

    display_name = admin["name"] or admin["email"]
    with st.sidebar:
        render(brand(1.0, "var(--bal-sidebar-text)"))
        st.caption("ADMIN CONSOLE")
        st.divider()
        render("<div class='bal-nav-label'>MENU</div>")
        with st.container(key="sidebar_nav"):
            for (slug, title, icon, _fn), page in zip(NAV, pages):
                state = "navon" if page.title == current.title else "navoff"
                with st.container(key=f"{state}_{slug}"):
                    st.page_link(page, label=title, icon=icon)
        st.divider()
        with st.container(key="sidebar_account"):
            render(
                f"""<div class='bal-account-profile'>
                    <div class='bal-avatar'>{esc((display_name or '?')[:1].upper())}</div>
                    <div style='min-width:0'>
                        <div class='bal-account-name'>{esc(display_name)}</div>
                        <div class='bal-account-email'>{esc(admin['email'])}</div>
                    </div>
                </div>"""
            )

            if st.button(
                "Logout / Keluar",
                icon=":material/logout:",
                key="sidebar_logout",
                **STRETCH,
            ):
                api().logout()
                st.session_state.pop("admin", None)
                st.rerun()

    current.run()

main()
