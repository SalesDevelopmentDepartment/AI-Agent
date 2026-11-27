# Onboarding developer

Langkah untuk anggota tim yang ikut mengembangkan platform. Setelah selesai, developer memiliki akses penuh:
repo, lingkungan development sendiri, dan hak menyimpan perubahan di UI bersama.

## 1. Akses yang perlu disiapkan

| Akses | Diberikan oleh | Cara |
|---|---|---|
| Repo `SalesDevelopmentDepartment/AI-Agent` | Admin organisasi GitHub | Settings → Collaborators and teams → role **Write** |
| PostgreSQL `PEPI_AI` (baca) | DBA (Adi) | User sendiri dengan hak SELECT seperti `sdd_pepito` |
| SQL Server `DBWH` (baca, bila mengerjakan ekstraksi) | DBA | User read-only sendiri |
| Hak simpan di UI bersama | Pemegang repo | Tambahkan nama dan IP di `config/team.json` lewat pull request |

Setiap developer memakai kredensial database sendiri agar akses dapat diaudit dan dicabut per orang.
Kredensial hanya disimpan di environment variable atau vault, tidak di repo, file, maupun chat.

## 2. Lingkungan development

Repo `AI-Agent` berisi beberapa proyek. Proyek ini ada di folder `hyper_personalization/`; semua perintah di bawah
dijalankan dari folder tersebut.

```
git clone https://github.com/SalesDevelopmentDepartment/AI-Agent.git
cd AI-Agent/hyper_personalization
git config core.hooksPath .githooks
uv sync
uv run pytest -q
```

Aturan pesan commit: [08_aturan_commit.md](08_aturan_commit.md).

Pasang uv sekali dengan `winget install astral-sh.uv`. uv menyiapkan Python 3.12 dan semua dependensi sesuai
`uv.lock` ke `.venv` di folder proyek. Untuk modul yang membaca SQL Server, pasang juga ODBC Driver for SQL Server.

Menambah atau memperbarui dependensi selalu lewat uv agar `uv.lock` ikut berubah dan ter-commit:

```
uv add nama-paket
uv add --dev nama-paket
uv lock --upgrade-package nama-paket
```

## 3. Menjalankan UI di laptop sendiri

```
set HP_PG_HOST=192.168.86.51
set HP_PG_DB=PEPI_AI
set HP_PG_USER=<user sendiri>
set HP_PG_PASS=<password sendiri>
uv run hp ui --assume-app-consent
```

Buka `http://127.0.0.1:8765`. Di laptop sendiri semua fitur terbuka, termasuk menyimpan governance. Perubahan
governance di laptop sendiri hanya berlaku di salinan lokal; perubahan yang perlu berlaku bersama dimasukkan
lewat pull request ke `config/governance.json`.

Tanpa akses database: `uv run hp ui --source synthetic`.

## 4. Hak simpan di UI bersama

UI bersama berjalan di komputer server dengan `scripts/ui_lan.ps1`. Komputer lain mendapat mode hanya-lihat,
kecuali IP-nya terdaftar sebagai anggota tim:

```
{
  "members": [
    {"name": "Nama Developer", "ip": "192.168.86.80", "focus": "Tahap 2 · Data nyata"}
  ]
}
```

Perubahan `config/team.json` berlaku tanpa restart setelah ditarik ke komputer server. Perubahan governance dari
UI bersama tercatat atas nama anggota tersebut di riwayat governance. Minta IT memberi IP tetap pada laptop
developer agar hak ini tidak berpindah ke perangkat lain.

## 5. Mulai bekerja

Ikuti [06_alur_kerja_tim.md](06_alur_kerja_tim.md): pilih modul, pindah ke branch `modul/<kode>-<id>`, awali
commit dengan kode modul, lalu buka pull request ke `main`.
