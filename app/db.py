"""Klien Supabase.

PENTING: `admin_db()` memakai service_role key dan TIDAK PERNAH dipakai untuk login pengguna.
Di supabase-py, memanggil sign_in pada sebuah klien mengganti header Authorization klien itu
dengan token pengguna, sehingga akses database berikutnya tunduk pada RLS. Karena itu setiap
proses login/daftar memakai klien anon baru lewat `anon_client()`.
"""
from functools import lru_cache

from supabase import Client, create_client

from app.config import get_settings


@lru_cache
def admin_db() -> Client:
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_service_role_key)


def anon_client() -> Client:
    s = get_settings()
    return create_client(s.supabase_url, s.supabase_anon_key)
