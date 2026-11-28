# Koperasi Susu Nusantara — Backend API

Backend Flask untuk sistem informasi Koperasi Susu Nusantara. Project ini menangani autentikasi Supabase, manajemen user, profil anggota/pengurus, transaksi pembelian susu, grade susu, laporan, export Excel, scheduler laporan bulanan, email notifikasi, dan upload laporan ke Google Drive.

## Tech Stack

- Python 3.11
- Flask
- Supabase Auth dan Supabase Database
- Flask-CORS
- Flask-Limiter (rate limiting)
- Flask-APScheduler / APScheduler
- Pydantic (input validation)
- Pandas, OpenPyXL, XlsxWriter untuk export Excel
- Google Drive API

## Fitur Utama

- Login, refresh token, logout, register anggota mandiri dengan verifikasi email OTP.
- Forgot password dengan OTP email.
- Email dikirim via Resend API (HTTPS), bukan SMTP.
- Auth berbasis cookie HttpOnly atau header `Authorization: Bearer <token>`.
- Role access: `admin`, `pengurus`, `anggota`.
- CRUD user oleh admin.
- Profil user berdasarkan role.
- CRUD pembelian susu dan potongan.
- Upload foto bukti pembelian ke Google Drive.
- CRUD grade susu.
- Dashboard ringkasan liter, transaksi, dan estimasi pendapatan.
- Pembuatan laporan berdasarkan periode.
- Export laporan ke Excel.
- Scheduler laporan bulanan otomatis.
- Email notifikasi laporan ke pengurus.
- Upload file laporan ke Google Drive.

## Struktur Project

```text
.
|-- app.py                    # Flask app, CORS, CSRF, security headers, blueprint, scheduler
|-- auth/                     # Route autentikasi (rate limited)
|-- config/                   # Settings, Supabase client, scheduler config, rate limiter
|   |-- limiter.py            # Flask-Limiter instance
|   |-- settings.py           # Pydantic settings (validated on startup)
|   |-- supabase_client.py    # Supabase client factory
|   `-- time.py               # Scheduler config
|-- jobs/                     # Export Excel, scheduler, Google Drive service
|-- middleware/               # Decorator auth, role, dan CSRF
|-- route/                    # HTTP route / blueprint
|-- schema/                   # Pydantic validation schema
|-- service/                  # Business logic dan akses Supabase
|-- utils/                    # Helper auth profile, logger, dan audit
|   |-- audit.py              # Audit logging dengan data masking
|   |-- auth_profile.py       # Token verification helper
|   `-- logger.py             # Rotating file logger + dedicated audit log
|-- exports/                  # Output file export (dibuat saat runtime)
|-- logs/                     # app.log & audit.log (dibuat otomatis)
`-- requirements.txt
```

## Setup Lokal

Clone repo lalu masuk ke folder project.

Buat virtual environment:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Di WSL/Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependency:

```powershell
pip install -r requirements.txt
```

**Catatan platform:** `app.py` memakai `fcntl` untuk lock scheduler, yang hanya tersedia di Linux/macOS. Di Windows, jalankan lewat WSL — jika dijalankan langsung dari PowerShell, `python app.py` akan berhenti dengan `ModuleNotFoundError: No module named 'fcntl'`. Deployment (`render.yaml`) memakai Linux sehingga tidak terpengaruh.

Buat file `.env` di root project. **`SECRET_KEY` dan `CORS_ORIGINS` wajib diisi.** Jika `SECRET_KEY` kosong, aplikasi akan generate random key dan mencetak warning.

Contoh:

```env
HOST=0.0.0.0
PORT=6009
DEBUG=False
SECRET_KEY=ganti-dengan-string-acak-yang-panjang-dan-unik
CORS_ORIGINS=http://localhost:5173
COOKIE_SECURE=True
COOKIE_SAMESITE=Lax

SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-role-key
SUPABASE_ANON_KEY=your-anon-key

SCHEDULER_TIMEZONE=Asia/Jakarta
SCHEDULER_LAPORAN_DAY=1
SCHEDULER_LAPORAN_HOUR=5

EXPORT_DIR=exports
DEFAULT_PENGURUS_ID=

OTP_EXPIRY_MINUTES=15
OTP_REQUEST_COOLDOWN_MINUTES=2
OTP_DAILY_REQUEST_LIMIT=5
OTP_MAX_FAILED_ATTEMPTS=5

MAX_CONTENT_LENGTH=2097152
ALLOWED_PHOTO_MIME_TYPES=image/jpeg,image/png,image/webp
DEFAULT_PHOTO_EXTENSION=jpg
PEMBELIAN_PHOTO_FILENAME_PREFIX=pembelian

SCOPE_UPLOAD=https://www.googleapis.com/auth/drive.file
SERVICE_ACCOUNT_FILE=credential/client_secret.json
GDRIVE_TOKEN_FILE=credential/token.json
GDRIVE_ALLOW_LOCAL_OAUTH_FLOW=False
GDRIVE_FOLDER_ID=
GDRIVE_FOTO_FOLDER_ID=
GDRIVE_UPLOAD_MAX_RETRIES=5

# Deprecated — hanya untuk backward compatibility, tidak dipakai lagi
# selama RESEND_API_KEY terisi.
EMAIL_HOST=
EMAIL_PORT=587
EMAIL_SENDER=
EMAIL_PASSWORD=

RESEND_API_KEY=re_xxxxxxxxxxxx
RESEND_FROM_EMAIL=Koperasi Susu Nusantara <noreply@yourdomain.com>

SENTRY_DSN=
```

Jalankan server:

```bash
python app.py
```

Default server berjalan di:

```text
http://localhost:6009
```

Cek health endpoint:

```text
GET /ping
```

## Auth dan Cookie

Login akan mengirim `access_token` dan `refresh_token` sebagai cookie HttpOnly. Untuk frontend beda origin seperti Vite `http://localhost:5173` ke backend `http://localhost:6009`, request harus mengirim credentials.

Axios:

```js
axios.defaults.withCredentials = true;
```

Fetch:

```js
fetch("http://localhost:6009/dashboard/", {
  credentials: "include",
});
```

Backend menerima access token lewat cookie atau header `Authorization: Bearer <token>`. **Refresh token hanya diterima dari cookie** untuk memperkecil attack surface.

Cookie auth memakai konfigurasi:

- `COOKIE_SECURE`: default `True`. Gunakan `False` hanya di development HTTP lokal.
- `COOKIE_SAMESITE`: default `Lax`; sesuaikan jika frontend/backend beda domain.
- `CORS_ORIGINS`: daftar origin frontend dipisahkan koma, misalnya `https://app.example.com,https://admin.example.com`.

## Role Access

| Role | Keterangan |
| --- | --- |
| `admin` | Kelola user dan grade, dapat mengakses endpoint pengurus tertentu |
| `pengurus` | Kelola pembelian, laporan, export, data master |
| `anggota` | Melihat dashboard dan riwayat pembelian sendiri |

## Endpoint Utama

### Auth

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `POST` | `/auth/login` | Public | Login dan set cookie token |
| `POST` | `/auth/refresh` | Public | Refresh access token |
| `POST` | `/auth/register` | Public | Step 1: Kirim OTP verifikasi email (email + nama) |
| `POST` | `/auth/register/verify-otp` | Public | Step 2: Verifikasi OTP, return session token |
| `POST` | `/auth/register/complete` | Public | Step 3: Lengkapi data dan buat akun anggota |
| `POST` | `/auth/logout` | Login | Logout dan hapus cookie |
| `POST` | `/auth/forgot-password` | Public | Kirim OTP reset password |
| `POST` | `/auth/verify-otp` | Public | Verifikasi OTP |
| `POST` | `/auth/reset-password` | Public | Reset password |

### Profile

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/profile/` | Login | Ambil profil user aktif |
| `PATCH` | `/profile/` | Login | Update profil user aktif |
| `POST` | `/profile/request-email-change` | Login | Kirim OTP ke email baru (3/menit) |
| `POST` | `/profile/verify-email-change` | Login | Verifikasi OTP + password, ubah email (5/menit) |

### Dashboard

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/dashboard/` | `pengurus`, `anggota` | Ringkasan pembelian dan data terbaru |

### Admin User

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `POST` | `/admin/register` | `admin` | Buat user anggota/pengurus (migrasi non-reg jika `id_anggota_non_reg` dikirim) |
| `GET` | `/admin/` | `admin` | List user anggota/pengurus |
| `GET` | `/admin/anggota-non-registrasi` | `admin` | List anggota non-registrasi |
| `GET` | `/admin/users/<user_id>` | `admin` | Detail user |
| `PATCH` | `/admin/users/<user_id>` | `admin` | Update user |
| `DELETE` | `/admin/users/<user_id>` | `admin` | Hapus user |

### Grade

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/grade/` | Login | List grade susu |
| `POST` | `/grade/` | `admin` | Buat grade |
| `GET` | `/grade/chart/` | `admin` | Chart pembelian per grade bulan ini |
| `GET` | `/grade/<id_grade>` | Login | Detail grade |
| `PUT` | `/grade/<id_grade>` | `admin` | Update grade |
| `DELETE` | `/grade/<id_grade>` | `admin` | Hapus grade |

### Pembelian

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/pembelian/` | `pengurus` | List pembelian, optional `start_date`, `end_date`, `page`, `per_page` (max 100) |
| `GET` | `/pembelian/history` | `anggota` | Riwayat pembelian anggota aktif, optional `page`, `per_page` (max 100) |
| `POST` | `/pembelian/create` | `pengurus` | Buat pembelian, mendukung upload foto opsional |
| `GET` | `/pembelian/<id_pembelian>` | `anggota`, `pengurus` | Detail pembelian |
| `PATCH` | `/pembelian/<id_pembelian>` | `pengurus` | Update pembelian, mendukung ganti foto opsional |
| `DELETE` | `/pembelian/<id_pembelian>` | `pengurus` | Hapus pembelian |

### Laporan

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/laporan/` | `pengurus` | List laporan, optional `start_date` dan `end_date` |
| `GET` | `/laporan/<id_laporan>` | `pengurus` | Detail laporan |
| `POST` | `/laporan/create` | `pengurus` | Buat laporan |
| `PUT` | `/laporan/update/<id_laporan>` | `pengurus` | Update laporan |
| `DELETE` | `/laporan/delete/<id_laporan>` | `pengurus` | Hapus laporan |

### Export

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `POST` | `/export/direct` | `pengurus` | Export Excel langsung dari periode |
| `GET` | `/export/laporan/<id_laporan>` | `pengurus` | Export Excel dari laporan yang sudah ada |

### Data Master

| Method | Endpoint | Akses | Deskripsi |
| --- | --- | --- | --- |
| `GET` | `/data/` | `pengurus` | Data awal pembelian: anggota, anggota non-registrasi, dan grade |

## Contoh Request

Login:

```http
POST /auth/login
Content-Type: application/json

{
  "email": "user@example.com",
  "password": "password123"
}
```

Buat grade:

```http
POST /grade/
Content-Type: application/json

{
  "nama_grade": "A",
  "harga_per_liter": 5000,
  "deskripsi": "Grade kualitas A"
}
```

Buat pembelian:

```http
POST /pembelian/create
Content-Type: multipart/form-data

data={
  "id_anggota": "uuid-anggota",
  "id_grade": 1,
  "jumlah_susu": 10.5,
  "simpan_pinjam": 1000,
  "kredit_sapi": 500,
  "waserda": 500,
  "transportasi": 500
}
foto=@bukti-pembelian.jpg
```

Field `foto` opsional. Tipe yang didukung mengikuti `ALLOWED_PHOTO_MIME_TYPES`, ukuran maksimal mengikuti `MAX_CONTENT_LENGTH`, dan prefix nama file mengikuti `PEMBELIAN_PHOTO_FILENAME_PREFIX`.

Export langsung:

```http
POST /export/direct
Content-Type: application/json

{
  "start": "2026-05-01",
  "end": "2026-05-31",
  "id_anggota": null,
  "judul_laporan": "Rekapan Pembayaran Susu Mei 2026"
}
```

## Scheduler Laporan Bulanan

Scheduler diinisialisasi dari `app.py` memakai `ConfigTime`. Job utama:

```py
Scheduler.create_laporan_bulanan()
```

Job ini membuat laporan bulan sebelumnya, mengirim email notifikasi ke pengurus, export Excel, dan mencoba upload ke Google Drive jika `GDRIVE_FOLDER_ID` tersedia.

### Retry dan Alert Upload GDrive

Jika upload ke Google Drive gagal, scheduler akan otomatis mencoba ulang hingga `GDRIVE_UPLOAD_MAX_RETRIES` kali (default 5) dengan exponential backoff:

| Attempt | Jeda sebelum retry |
| --- | --- |
| 1 → 2 | 2 detik |
| 2 → 3 | 4 detik |
| 3 → 4 | 8 detik |
| 4 → 5 | 16 detik |
| 5 (terakhir) | — |

Jika semua percobaan gagal, sistem mengirim email alert ke seluruh pengurus dengan subjek `[ALERT] GDrive Upload Gagal - <bulan>`. Email berisi nama laporan, path file, pesan error terakhir, dan timestamp. File Excel tetap tersimpan di folder `exports/` sehingga upload manual masih bisa dilakukan.

Jumlah maksimal retry bisa dikonfigurasi lewat `.env`:

```env
GDRIVE_UPLOAD_MAX_RETRIES=5
```

Scheduler berjalan otomatis saat aplikasi start, mengikuti jadwal di `config/time.py`. Repo ini tidak menyertakan script trigger manual. Untuk menguji tanpa menunggu jadwal, set sementara `SCHEDULER_LAPORAN_DAY`/`SCHEDULER_LAPORAN_HOUR` di `.env`, atau panggil job-nya lewat shell:

```bash
flask --app app shell
```

```py
from jobs.scheduler import Scheduler
Scheduler.create_laporan_bulanan()
```

Perintah ini menjalankan proses nyata: membuat laporan, mengirim email ke pengurus, dan upload ke Google Drive.

## Google Drive

Google Drive service memakai OAuth client. Pastikan:

- `SERVICE_ACCOUNT_FILE` mengarah ke file credential OAuth client. File ini sensitif dan tidak boleh dicommit.
- `SCOPE_UPLOAD` terisi scope Drive.
- Folder `credential/` tersedia.
- `GDRIVE_TOKEN_FILE` mengarah ke lokasi token OAuth lokal. File token ini sensitif dan tidak boleh dicommit.
- `GDRIVE_ALLOW_LOCAL_OAUTH_FLOW=True` hanya untuk membuat token saat setup lokal. Untuk production gunakan `False`.
- `GDRIVE_FOTO_FOLDER_ID` terisi jika ingin menyimpan foto pembelian ke folder Drive khusus.
- Token default akan disimpan sebagai `credential/token.json`.

Saat `token.json` sudah berisi `refresh_token`, aplikasi akan mencoba refresh otomatis setiap kali `GDriveService` dipakai dan token sudah expired. Token hasil refresh disimpan kembali ke `GDRIVE_TOKEN_FILE`, jadi pastikan path token bisa ditulis oleh proses aplikasi. Jika refresh gagal di production, aplikasi akan mengembalikan error eksplisit agar token bisa dibuat ulang, bukan membuka OAuth browser flow.

## Email (Resend API)

Email OTP dikirim via Resend API (HTTPS port 443) karena banyak cloud provider memblokir outbound SMTP port 587/465. Konfigurasi:

- `RESEND_API_KEY`: API key dari https://resend.com.
- `RESEND_FROM_EMAIL`: alamat pengirim, format `Nama <email@domain>`. Domain harus diverifikasi di Resend dashboard.

Email dikirim di background thread agar tidak memblokir response HTTP.

Variabel `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_SENDER`, `EMAIL_PASSWORD` masih ada di settings untuk backward compatibility tetapi tidak digunakan saat `RESEND_API_KEY` terisi.

## OTP Reset Password

OTP reset password disimpan sebagai hash, bukan plaintext. Tabel `Reset_password` perlu memiliki kolom berikut:

```sql
alter table "Reset_password"
add column if not exists otp_hash text,
add column if not exists failed_attempts integer not null default 0;
```

Jika kolom lama `otp_code` masih ada, jadikan nullable atau hapus setelah semua flow lama tidak dipakai lagi. Backend baru tidak menyimpan OTP plaintext.

Limit OTP dikontrol dari `.env`:

- `OTP_EXPIRY_MINUTES`: masa berlaku OTP dan reset token session.
- `OTP_REQUEST_COOLDOWN_MINUTES`: jeda minimal meminta OTP baru.
- `OTP_DAILY_REQUEST_LIMIT`: batas request OTP per email per 24 jam.
- `OTP_MAX_FAILED_ATTEMPTS`: batas percobaan OTP salah sebelum kode harus dibuat ulang.

Reset token session (`session_token`) yang dihasilkan setelah verifikasi OTP juga dicek masa berlakunya berdasarkan `expired_at`. Token yang sudah kadaluarsa tidak bisa digunakan untuk reset password.

Endpoint `POST /auth/forgot-password` selalu mengembalikan response sukses yang sama, baik email terdaftar maupun tidak, untuk mencegah enumerasi email.

## OTP Registrasi (Verifikasi Email)

Registrasi mandiri anggota mewajibkan verifikasi email via OTP sebelum akun dibuat. Data registrasi disimpan sementara di tabel `Pending_registration` sampai OTP diverifikasi.

```sql
CREATE TABLE IF NOT EXISTS "Pending_registration" (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    nama_lengkap TEXT NOT NULL,
    nomor_kartu TEXT DEFAULT '',
    desa_anggota TEXT DEFAULT '',
    kelompok_pos TEXT DEFAULT '',
    tanggal_bergabung TEXT,
    otp_hash TEXT NOT NULL,
    failed_attempts INT DEFAULT 0,
    expired_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    is_verified BOOLEAN DEFAULT FALSE
);

CREATE INDEX idx_pending_reg_email ON "Pending_registration" (email);
```

Flow 3 langkah:

1. `POST /auth/register` — validasi email + nama, simpan di `Pending_registration`, kirim OTP ke email.
2. `POST /auth/register/verify-otp` — verifikasi OTP, tandai `is_verified=True`, return `session_token`.
3. `POST /auth/register/complete` — validasi `session_token`, terima password dan data profil, buat akun di Supabase Auth dan tabel Users/Anggota, hapus data sementara.

Registrasi via admin (`POST /admin/register`) tetap tanpa verifikasi email — admin bisa mendaftarkan anggota walaupun email belum diverifikasi.

## Ganti Email Profil (OTP + Password)

Perubahan email memerlukan verifikasi ganda: OTP yang dikirim ke email baru dan password akun saat ini.

Tabel `Pending_email_change`:

```sql
CREATE TABLE IF NOT EXISTS "Pending_email_change" (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    users_id UUID NOT NULL,
    current_email TEXT NOT NULL,
    new_email TEXT NOT NULL,
    otp_hash TEXT NOT NULL,
    failed_attempts INT DEFAULT 0,
    expired_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

Flow:

1. `POST /profile/request-email-change` — validasi email baru, cek duplikat, kirim OTP ke email baru.
2. `POST /profile/verify-email-change` — verifikasi OTP + password, update email di Auth, tabel Users, dan tabel role (Anggota/Pengurus).

Limit mengikuti konfigurasi OTP yang sama (`OTP_EXPIRY_MINUTES`, `OTP_REQUEST_COOLDOWN_MINUTES`, `OTP_MAX_FAILED_ATTEMPTS`).

## Pembelian Anggota Non-Registrasi

Pengurus bisa menambahkan pembelian untuk anggota yang belum terdaftar di aplikasi. Data anggota disimpan di tabel terpisah `Anggota_non_registrasi` agar mudah dibedakan dari anggota terdaftar.

```sql
CREATE TABLE IF NOT EXISTS "Anggota_non_registrasi" (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    nama TEXT NOT NULL,
    no_kartu TEXT DEFAULT '',
    desa_anggota TEXT DEFAULT '',
    kelompok_pos TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE "Pembelian"
ALTER COLUMN "id_anggota_L" DROP NOT NULL;

ALTER TABLE "Pembelian"
ADD COLUMN IF NOT EXISTS id_anggota_manual UUID REFERENCES "Anggota_non_registrasi"(id);
```

Saat membuat pembelian, kirim salah satu:
- `id_anggota` — untuk anggota terdaftar (existing flow)
- `id_anggota_manual_existing` — untuk reuse anggota non-registrasi yang sudah ada (menghindari duplikat)
- `nama_manual` + opsional `no_kartu_manual`, `desa_manual`, `kelompok_pos_manual` — untuk anggota baru non-registrasi

Validasi: `nama_manual` dan `desa_manual` tidak boleh mengandung angka.

### Migrasi ke Anggota Terdaftar

Ada 2 jalur migrasi otomatis dari `Anggota_non_registrasi` ke anggota terdaftar:

**1. Via Admin Register (`POST /admin/register`)**

Saat admin mendaftarkan user baru dengan field `id_anggota_non_reg`, sistem akan:
1. Membuat akun user seperti biasa (Auth + Users + Anggota)
2. Update semua Pembelian yang mereferensi `id_anggota_manual` ke `id_anggota_L` baru
3. Hapus record dari `Anggota_non_registrasi`

**2. Via Registrasi Mandiri (`POST /auth/register/complete`)**

Saat anggota mendaftar sendiri lewat form registrasi 3 langkah, setelah akun berhasil dibuat, sistem otomatis mencari record di `Anggota_non_registrasi` yang cocok berdasarkan `nama` (case-insensitive) dan `no_kartu`. Jika ditemukan:
1. Update semua Pembelian yang mereferensi `id_anggota_manual` ke `id_anggota_L` baru
2. Hapus record dari `Anggota_non_registrasi`

Jika auto-match gagal (misalnya nama tidak persis sama), registrasi tetap berhasil — migrasi bisa dilakukan manual oleh admin nanti.

## Konfigurasi dan Rahasia

Konfigurasi aplikasi dipusatkan di `config/settings.py` dan bisa dioverride dari `.env`. Nilai seperti `CORS_ORIGINS`, `COOKIE_SECURE`, limit OTP, `MAX_CONTENT_LENGTH`, `ALLOWED_PHOTO_MIME_TYPES`, `DEFAULT_PHOTO_EXTENSION`, dan `PEMBELIAN_PHOTO_FILENAME_PREFIX` bukan rahasia, tetapi tetap praktis ditaruh di `.env` jika sering berubah antar environment.

Nilai rahasia wajib disimpan di `.env` atau secret manager deployment, bukan hardcode di source code: `SECRET_KEY`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`, `SERVICE_ACCOUNT_FILE` beserta file credential-nya, `GDRIVE_TOKEN_FILE` beserta file token-nya, dan `EMAIL_PASSWORD`.

**Penting:**

- `SECRET_KEY` tidak lagi memiliki default value. Jika kosong, aplikasi akan auto-generate random key dan mencetak warning. Key ini tidak persisten antar restart, jadi OTP hash yang sudah dibuat akan invalid.
- `DEBUG` default-nya `False`. Hanya set `True` di development lokal.
- `COOKIE_SECURE` default-nya `True`. Set `False` hanya jika development tanpa HTTPS.

## Security

### Rate Limiting

Endpoint auth dilindungi rate limiter (Flask-Limiter) untuk mencegah brute-force:

| Endpoint | Limit |
| --- | --- |
| `POST /auth/login` | 5 per menit |
| `POST /auth/register` | 3 per menit |
| `POST /auth/register/verify-otp` | 5 per menit |
| `POST /auth/register/complete` | 5 per menit |
| `POST /auth/forgot-password` | 3 per menit |
| `POST /auth/verify-otp` | 5 per menit |
| `POST /auth/reset-password` | 3 per menit |
| `POST /auth/refresh` | 10 per menit |
| Endpoint lainnya | 200 per menit (default) |

Jika limit terlampaui, API mengembalikan `429 Too Many Requests`.

### CSRF Protection

Semua request `POST`, `PATCH`, `PUT`, dan `DELETE` wajib menyertakan header:

```text
X-Requested-With: XMLHttpRequest
```

Jika header tidak ada, API mengembalikan `403 CSRF validation failed`. Frontend Axios sudah otomatis mengirim header ini. Endpoint `GET /ping` dikecualikan dari pengecekan CSRF.

### Security Headers

Setiap response otomatis menyertakan header keamanan:

- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `X-XSS-Protection: 1; mode=block`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`
- `Strict-Transport-Security: max-age=31536000; includeSubDomains` (jika `COOKIE_SECURE=True`)

### Input Validation

Request body divalidasi dengan Pydantic schema sebelum diproses:

- `LoginSchema` dan `RegisterSchema` untuk endpoint auth.
- `CreatePembelianSchema` dan `UpdatePembelianSchema` untuk endpoint pembelian.
- Data `multipart/form-data` yang dikirim via field `data` (JSON string) divalidasi dengan `json.loads` + schema.

#### Validasi Nama dan Desa

Nama (nama lengkap, nama anggota, nama pengurus) dan nama desa divalidasi agar tidak mengandung angka (`/\d/`). Validasi ini diterapkan di semua entry point:

| Layer | File | Field |
| --- | --- | --- |
| Pydantic schema | `schema/auth_schema.py` | `nama_lengkap`, `desa_anggota` |
| Registrasi admin | `service/admin_register_service.py` | `nama`, `desa_anggota` |
| Update profil | `service/profile_service.py` | `nama`, `desa_anggota` |
| Update user admin | `service/admin_user_service.py` | `nama`, `desa_anggota` |

#### Pydantic Error Message

Pydantic v2 `field_validator` yang menggunakan `raise ValueError(...)` secara otomatis menambahkan prefix `"Value error, "` pada pesan error. Prefix ini di-strip sebelum dikembalikan ke client agar pesan error bersih. Contoh di `registration_verification_service.py`:

```python
except ValidationError as e:
    msg = e.errors()[0]['msg']
    if msg.startswith('Value error, '):
        msg = msg[len('Value error, '):]
    raise ServiceError(msg)
```

Pattern yang sama diterapkan di `pembelian_route.py` untuk validasi schema pembelian.

### File Upload Security

Upload foto pembelian melalui 3 layer validasi:

1. **MIME type check**: hanya tipe yang ada di `ALLOWED_PHOTO_MIME_TYPES` yang diterima.
2. **Magic bytes verification**: konten file dicek terhadap file signature (JPEG: `FF D8 FF`, PNG: `89 50 4E 47`, WebP: `RIFF`) untuk mencegah MIME type spoofing.
3. **File size check**: ukuran file dibatasi oleh `MAX_CONTENT_LENGTH`.

### Error Handling

- Error `500` mengembalikan pesan generik ke client, detail error hanya di-log di server.
- Error dari token verification mengembalikan `"Token tidak valid atau kadaluarsa"`, bukan pesan exception mentah.
- Global exception handler menangani `404`, `405`, `413`, `429`, `HTTPException`, dan unhandled `Exception`.

### Audit Logging

Event keamanan dicatat ke log dengan prefix `AUDIT`:

- Login gagal, akses ditolak, OTP gagal/berhasil
- CRUD pada data penting (pembelian, laporan, user, grade)
- Profil diupdate

Data sensitif di-mask dalam audit log:
- Email: `j***n@gmail.com`
- IP address: `192.168.***.***.***`
- User agent: dipotong 80 karakter
- Field sensitif (`password`, `token`, `secret`, `otp`): `***REDACTED***`

Audit log disimpan terpisah di `logs/audit.log` selain di `logs/app.log`, dengan rotation 10 MB x 20 backups.

### Dependency Audit

Jalankan secara berkala:

```bash
pip audit
```

Install `pip-audit` jika belum ada:

```bash
pip install pip-audit
```

## Catatan Development

- Gunakan import auth profile dan grade route yang sudah dirapikan:

```py
from utils.auth_profile import auth_users
from route.grade_route import grade_bp
```

- Jangan commit file `.env`, token Google, atau credential rahasia. `.gitignore` sudah mengecualikan `.env`, `credential/`, `token.json`, `client_secret*.json`, dan `service-account*.json`.
- Output export berada di folder `exports/`.
- Verifikasi perubahan dilakukan manual (belum ada automated test): jalankan server, cek `GET /ping`, lalu uji endpoint yang berubah.

### Optimasi Query Supabase

Semua query Supabase sudah dioptimasi untuk meminimalkan latensi, terutama karena server Render (US) berkomunikasi dengan Supabase (Singapore):

- **Batch query**: `admin_user_service.get_all_users()` menggunakan batch `.in_()` untuk mengambil profil Anggota dan Pengurus, menghindari N+1 query (loop per user).
- **Select spesifik**: semua query menggunakan kolom spesifik (`select('col1, col2')`) alih-alih `select('*')` untuk mengurangi ukuran payload response.
- **Gabung query duplikat**: `password_reset_service.forgot_password()` menggabungkan pengecekan cooldown dan daily limit dalam satu query.

Jika menambahkan query baru, ikuti pola ini: selalu select kolom yang dibutuhkan saja, dan gunakan batch `.in_()` untuk menghindari loop query.
