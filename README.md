# Balication Backend

Backend **FastAPI** + database **Supabase** + dashboard admin **Streamlit** untuk aplikasi Balication (Expo / React Native).

```
Aplikasi Expo ──HTTP──► FastAPI (app/) ──► Supabase (Auth + Postgres + Storage)
                                ▲
Admin (browser) ─► Streamlit (admin/) ──┘
```

> Status: kode ditulis dan lolos pemeriksaan sintaks + tes logika murni (`python -m unittest`), tetapi **belum dijalankan terhadap Supabase sungguhan**. Uji bertahap di langkah 6.

## Isi folder

| Path | Fungsi |
|---|---|
| `supabase/schema.sql` | Tabel, enum, indeks, trigger, RLS, bucket gambar |
| `supabase/seed.sql` | Kabupaten, kategori minat, **18 destinasi CONTOH** (data fiktif/perkiraan, ganti lewat dashboard) |
| `app/` | API FastAPI (auth, destinasi, profil, wishlist, preferensi, itinerary, chatbot) |
| `admin/app.py` | Dashboard admin Streamlit |
| `app-client/` | File yang disalin ke proyek aplikasi (lihat langkah 8) |
| `tests/` | Tes logika murni (tanpa jaringan) |

## 1. Buat proyek Supabase
1. Daftar di supabase.com → **New project** (catat password database).
2. **SQL Editor** → jalankan isi `supabase/schema.sql`, lalu `supabase/seed.sql`.
3. **Authentication → Providers → Email**: matikan **Confirm email** selama pengembangan (jika aktif, pendaftaran dari aplikasi membalas `EMAIL_CONFIRMATION_REQUIRED`).
4. **Project Settings → API**: salin `Project URL`, `anon` key, dan `service_role` key.

## 2. Isi `.env`
```
copy .env.example .env      # Windows   (macOS/Linux: cp)
```
Isi `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`. Kunci `service_role` melewati semua aturan keamanan: **hanya** di server, jangan di aplikasi dan jangan di-commit.

## 3. Pasang dan jalankan API
```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 3000 --reload
```
Buka http://localhost:3000/docs (dokumentasi interaktif) dan http://localhost:3000/health.
Jalankan dari **folder root proyek ini** (bukan dari dalam `app/`).

## 4. Jadikan akun Anda admin
Daftar dulu lewat aplikasi atau `/docs` (`POST /auth/register`), lalu di SQL Editor:
```sql
update public.profiles set role = 'admin'
where id = (select id from auth.users where email = 'email-anda@contoh.com');
```

## 5. Jalankan dashboard admin
```
streamlit run admin/app.py
```
Login dengan akun admin tadi. Halaman: Ringkasan, Destinasi (tambah/ubah/hapus, tag, gambar + unggah ke Storage), Impor CSV, Pengguna (ubah peran), Log chatbot.
Dashboard memakai kunci `service_role`: **jangan dipublikasikan ke internet** tanpa lapisan login/jaringan tambahan.

## 6. Uji cepat
```
curl http://localhost:3000/destinations/popular
curl -X POST http://localhost:3000/auth/register -H "Content-Type: application/json" ^
  -d "{\"name\":\"Uji\",\"email\":\"uji@contoh.com\",\"password\":\"rahasia123\"}"
```
(macOS/Linux: ganti `^` dengan `\` dan sesuaikan tanda kutip.) Salin `accessToken` lalu di `/docs` klik **Authorize** untuk mencoba `/me`, `/me/wishlist`, `/chat`.

## 7. Chatbot AI
Atur di `.env`:
- `LLM_PROVIDER=mock` — tanpa AI, hasil pencarian saja (bawaan, untuk uji alur).
- `claude` + `ANTHROPIC_API_KEY`, atau `gemini` + `GEMINI_API_KEY`, atau `ollama` + `OLLAMA_URL` + `LLM_MODEL`.

Server memilih destinasi relevan dari database, menyertakannya di prompt, dan hanya meloloskan `placeIds` yang ada di daftar itu (AI tidak bisa mengarang tempat). Kunci AI tidak pernah masuk ke aplikasi. Batas laju `CHAT_RATE_PER_MINUTE` per pengguna.

## 8. Hubungkan aplikasi
Salin dari `app-client/` ke proyek aplikasi:

| File | Tujuan di aplikasi |
|---|---|
| `http.ts` | `src/lib/http.ts` (baru) |
| `user-data.ts` | `src/lib/user-data.ts` (baru) |
| `wishlist-store.ts` | `src/lib/wishlist-store.ts` (ganti) |
| `itinerary.ts` | `src/lib/itinerary.ts` (ganti) |
| `destinations.ts` | `src/lib/destinations.ts` (ganti) |
| `chat-api.ts` | `src/lib/chat-api.ts` (ganti) |
| `api.ts` | `src/lib/api.ts` (ganti) |
| `auth.tsx` | `src/context/auth.tsx` (ganti) |
| `preferences.tsx` | `src/context/preferences.tsx` (ganti) |
| `chatbot.tsx` | `src/app/tabs/chatbot.tsx` atau lokasi chatbot Anda (ganti) |
| `translations-api.txt` | tempel ke objek `en` dan `id` di `src/lib/translations.ts` |

Lalu:
```
npx expo install expo-secure-store
```
`.env` aplikasi (`EXPO_PUBLIC_API_URL`, tanpa garis miring akhir):

| Perangkat | Nilai |
|---|---|
| Emulator Android | `http://10.0.2.2:3000` |
| HP asli (Expo Go) | `http://IP-LAPTOP:3000` (satu Wi-Fi; cek dengan `ipconfig`) |
| Emulator iOS | `http://localhost:3000` |

Mulai ulang dengan `npx expo start --clear`. Di Windows, izinkan port 3000 di firewall bila HP tidak bisa terhubung. Jika pendaftaran lama (versi lokal) masih tersimpan di HP, hapus data aplikasi sekali.

Perubahan perilaku: sesi kini **tersimpan** (pengguna tetap masuk sampai Sign Out); `KEEP_SIGNED_IN` tidak dipakai lagi. Wishlist, preferensi, dan itinerary tersinkron per akun.

## Format error
`{"error": {"code": "...", "message": "..."}}` — kode: `UNAUTHORIZED`, `EMAIL_TAKEN`, `INVALID_CREDENTIALS`, `EMAIL_CONFIRMATION_REQUIRED`, `RATE_LIMITED`, `VALIDATION`, `NOT_FOUND`, `AI_UNAVAILABLE`.

## Masalah umum
| Gejala | Penyebab / solusi |
|---|---|
| `ModuleNotFoundError: app` | Jalankan `uvicorn`/`streamlit` dari folder root proyek |
| Aplikasi: "Tidak bisa terhubung ke server" | Alamat salah untuk jenis perangkat, API mati, atau firewall; tes `http://ALAMAT:3000/health` dari browser HP |
| Daftar membalas 403 `EMAIL_CONFIRMATION_REQUIRED` | Matikan "Confirm email" (langkah 1) |
| 401 terus-menerus setelah lama | Refresh token habis: login ulang (normal) |
| Dashboard: "bukan admin" | Jalankan SQL langkah 4 dengan email yang benar |
| Gambar tidak terunggah | Jalankan bagian bucket di `schema.sql`; cek bucket `destination-images` ada |
| Perubahan `.env` tidak terbaca | Restart uvicorn/streamlit |

## Batasan yang perlu diketahui
- Daftar destinasi dibatasi 1000 baris per permintaan.
- Batas laju chatbot disimpan di memori proses (hilang saat restart, tidak dibagi antar proses). Untuk produksi multi-proses, pakai Redis.
- Penggantian preferensi (hapus lalu isi) tidak transaksional.
- Server memakai `service_role` dan membatasi data per pengguna di kode; RLS di database adalah lapisan tambahan.
- Produksi: pakai HTTPS, batasi `CORS_ORIGINS`, simpan rahasia di pengelola rahasia platform, dan sembunyikan dashboard di balik VPN/login tambahan.
