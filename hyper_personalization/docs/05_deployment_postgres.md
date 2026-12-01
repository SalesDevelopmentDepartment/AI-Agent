# Deployment PostgreSQL (PEPI_AI) — Runbook untuk DBA

## Arsitektur data

```
DBWH_8555 (SQL Server)                     PEPI_AI (PostgreSQL)
  RXL_LOYALID_CUSTOMER_MST ── hp sync-member ──> ml_stg.hp_stg_member_src
                                                   └─ CALL public.sp_refresh_dim_member() ─> public.dim_member
                                         (sudah ada, direplikasi tim) core.fact_sales / dim_item / dim_store / fact_inventory_daily
                                                   ├─ ml_stg.sp_hp_refresh_identity_map()   ─> ml_stg.hp_identity_map
                                                   ├─ ml_stg.sp_hp_refresh_member_profile()  ─> ml_stg.hp_member_profile
                                                   └─ ml_stg.sp_hp_refresh_member_division_quarter() ─> ml_stg.hp_member_division_quarter
                                          decision engine ─> ml_stg.hp_experiment_* , hp_offer_exposure, hp_engine_run
```

Hanya master member yang ditarik dari SQL Server. Transaksi, produk, toko, dan stok dibaca dari
`core.*` yang sudah ada di PEPI_AI, sehingga DBWH tidak di-scan setiap hari.

## Langkah untuk Adi (pertama kali)

**A. Siapkan komputer/server** yang bisa mengakses 192.168.85.55 (SQL Server) dan 192.168.86.51 (PostgreSQL):

1. Salin folder project ini (atau clone repo-nya).
2. Pasang **uv** (`winget install astral-sh.uv`) dan **ODBC Driver 18 for SQL Server**. uv menyediakan Python 3.12
   sendiri bila belum ada.
3. Dari folder project: `uv sync`

**B. Jalankan script SQL** (tabel di bawah, urutan 1 → 3). Di script #1 ganti `<<PASS>>` dengan
password `hp_engine` yang baru, lalu simpan password itu di vault (jangan di-commit).

**C. Isi dim_member:**

```powershell
cd <folder project>
powershell -ExecutionPolicy Bypass -File scripts\sync_member.ps1
```

Script akan meminta password RO (SQL Server) dan hp_engine (PostgreSQL), menjalankan dry-run,
meminta konfirmasi, lalu sinkronisasi. Output yang diharapkan pada run pertama:

```
NOTICE:  dim_member: source=258900, inserted=258900, updated=0, deactivated=0
```

**D. Verifikasi** (bisa dengan user apa saja yang punya SELECT):

```sql
SELECT count(*) AS total, count(*) FILTER (WHERE mobile_app_activated) AS app_aktif,
       count(*) FILTER (WHERE mobile_no_norm IS NULL) AS tanpa_hp, max(updated_at) AS terakhir
FROM public.dim_member;
-- referensi uji 26 Nov 2026: total 258.900 | app_aktif 25.931 | tanpa_hp 899
```

**E. Jadwalkan harian** (Task Scheduler), setelah env var `HP_*` di-set sebagai variabel sistem di server:
`powershell -ExecutionPolicy Bypass -File <folder project>\scripts\sync_member.ps1 -Yes`

## Urutan pemasangan (sekali)

| # | Script | Dijalankan sebagai | Isi |
|---|---|---|---|
| 1 | `sql/postgres/00_grants_for_dba.sql` | superuser | Role `hp_engine` + hak minimum, termasuk policy RLS `rls_hp_engine` di tabel `core` yang memakai RLS (tanpa policy, `hp_engine` membaca 0 baris tanpa error). Ganti `<<DITETAPKAN_DBA>>` |
| 2 | `sql/postgres/01_dim_member.sql` | `dwh_owner` / superuser | Desain ulang `dim_member` (tabel lama kosong, tanpa dependent), staging, `fn_norm_phone`, `sp_refresh_dim_member` |
| 3 | `sql/postgres/02_engine_tables.sql` | superuser atau `hp_engine` | Tabel & procedure mesin di `ml_stg` (prefix `hp_`); owner otomatis diset ke `hp_engine` |
| 4 | (sudah termasuk di script #1 dan #3) | — | Hak baca hasil mesin untuk `sdd_pepito`, `analis_ro` |
| 5 | `sql/postgres/03_fix_engine_ownership.sql` | superuser | **Hanya untuk instalasi 26 Nov 2026**: script #3 versi awal dijalankan sebagai `postgres`, sehingga `hp_engine` tidak bisa menulis ke tabel mesin. Script ini memindahkan owner ke `hp_engine` dan memberi hak baca |
| 6 | `sql/postgres/04_engine_state_backup.sql` | superuser | Tabel `ml_stg.hp_engine_file` untuk cadangan status mesin. Owner `hp_engine`; `sdd_pepito` hanya membaca file tanpa `RESTRICTED` (RLS); `analis_ro` tidak punya akses |

## Jadwal harian (server mesin)

Environment variable: `HP_MSSQL_HOST/DB/USER/PASS`, `HP_PG_HOST/DB/USER/PASS` (user `hp_engine`).

| Urutan | Perintah | Estimasi |
|---|---|---|
| 1 | `uv run hp sync-member` | ±1 menit (258,9 ribu member) |
| 2 | `CALL ml_stg.sp_hp_refresh_identity_map(<kemarin-7 hari>, <kemarin>)` | detik (window 7 hari) |
| 3 | `CALL ml_stg.sp_hp_refresh_member_profile(<hari ini>)` | ±2 menit |
| 4 | `CALL ml_stg.sp_hp_refresh_member_division_quarter(<kuartal berjalan>)` | ±30 detik |
| 5 | `uv run hp run --as-of <hari ini>` (decision engine) | — |

Backfill awal identity map: `CALL ml_stg.sp_hp_refresh_identity_map(20250101, <kemarin>)`.

Urutan 1-5 dijalankan sekaligus oleh `uv run hp daily`:

- Kunci `outputs/ops/daily.lock` mencegah dua run berjalan bersamaan.
- Langkah mesin dilewati bila tanggal yang sama sudah dijalankan (`--force` untuk mengulang).
- Sebelum refresh, run memastikan `core.fact_sales`, `core.fact_inventory_daily`, `core.dim_store`, dan `public.dim_member` terbaca oleh `hp_engine`; bila salah satu terbaca 0 baris, refresh dibatalkan agar tabel mesin tidak dikosongkan.
- Langkah mesin gagal (bukan menahan diam-diam) bila member atau transaksi yang dimuat kosong.
- Bila sinkron atau refresh gagal, langkah berikutnya tidak dijalankan (tanpa aksi) dan alert dikirim.
- Riwayat run di `outputs/ops/runs.jsonl`, tampil di halaman modul OPS.
- Setelah langkah mesin, status mesin (`outputs/engine`) dan riwayat run disalin ke `ml_stg.hp_engine_file`; hanya file yang berubah yang diunggah. Bila folder hilang: `uv run hp state-restore` (menolak menimpa status lokal yang lebih baru kecuali `--force`).
- UI menampilkan pilot produksi dengan `uv run hp ui --state outputs/engine --state-from-pg`: status ditarik dari cadangan setiap `--sync-every` detik, tanpa file `RESTRICTED`.

Pendaftaran jadwal (sekali, oleh DBA di server mesin, setelah env var di bawah di-set sebagai variabel sistem):
`powershell -ExecutionPolicy Bypass -File scripts
egister_daily_task.ps1 -At 06:00`

| Env var | Wajib | Isi |
|---|---|---|
| `HP_PG_HOST/DB/USER/PASS` | ya | user `hp_engine` |
| `HP_HMAC_SECRET` | ya | secret pseudonimisasi produksi |
| `HP_MSSQL_HOST/DB/USER/PASS` | untuk sinkron member | user RO |
| `HP_ALERT_WEBHOOK` | opsional | URL incoming webhook chat tim (Google Chat, Slack, Teams) |
| `HP_SMTP_HOST`, `HP_SMTP_PORT`, `HP_ALERT_EMAIL_TO` | opsional | server SMTP internal dan penerima alert |
| `HP_SMTP_USER/PASS`, `HP_SMTP_FROM`, `HP_SMTP_STARTTLS` | opsional | bila SMTP butuh login |

Uji kanal alert: `uv run hp alert-test`. Alert selalu juga ditulis ke `outputs/ops/alerts/`.

## Hasil uji end-to-end (26 Nov 2026, schema `pg_temp`, data nyata, PII dikosongkan)

| Uji | Hasil |
|---|---|
| DDL & procedure | ✅ Terpasang di PostgreSQL 18.3 |
| Sync member #1 | ✅ 258.900 inserted (25.931 app aktif) |
| Sync member #2 (idempotensi) | ✅ 0 inserted, 0 updated |
| `fn_norm_phone` | ✅ `0812-…`, `+62 812 …`, `812…` → `62812…`; teks → NULL |
| Identity map 12 bulan (28 detik) | card 162.506 · **phone 110.789** · unresolved 3.070 |
| Sales member terpetakan | Feb 2026: 32,6% dari 32,9% sales berkartu (99%); Nov 2026: 34,7% dari 34,7% |
| Profil member (114 detik) | 192.862 member aktif 12 bulan; 72.380 ≥ 4 trip & aktif 60 hari; **16.823 di antaranya app aktif** |
| Agregat divisi × kuartal 2026Q3 (29 detik) | 6 divisi; FOOD Rp111,6 M, FRESH Rp71,0 M, NON FOOD Rp14,8 M |

Konsistensi: 16.823 member app yang terjangkau di PostgreSQL vs 16.808 di audit SQL Server.
Selisih 0,1% karena perbedaan batas hari.

## Catatan

- **40% kode kartu di transaksi adalah nomor HP**, bukan hanya di Februari 2026. Tanpa identity map,
  ±110 ribu identitas transaksi tidak terhubung ke member.
- 256.331 nomor HP unik dari 258.900 member: ±2.500 nomor dipakai lebih dari satu kartu (indikasi
  household). Pencocokan HP memilih kartu aktif dengan update terbaru, dan kasus ini dipantau.
- Procedure tidak memakai temp table (local buffer sesi default 8 MB tidak cukup).
- `first_txn_date` dihitung dari data PEPI_AI (sejak 2025-01); histori lebih lama ada di DBWH.
