# AI Agent PEPITO

Kumpulan proyek AI agent internal PEPITO. Setiap proyek berada di foldernya sendiri dengan README, tes, dan
workflow CI masing-masing.

## Proyek

| Folder | Proyek | Status | Penanggung jawab |
|---|---|---|---|
| [hyper_personalization](hyper_personalization/README.md) | Mesin keputusan hyper-personalization: memilih tindakan per pelanggan, membuktikan dampaknya lewat eksperimen, dan menyerahkan paket tindakan ke tim | Shadow mode di data nyata · Tahap 2 | Tristan Ramdhani, Adi |

## Aturan bersama

- Satu proyek, satu folder di root. Kode, konfigurasi, dokumen, dan tes proyek tidak keluar dari foldernya.
- Workflow CI per proyek di `.github/workflows/<folder>.yml`, hanya berjalan bila folder proyek itu berubah.
- `main` hanya berubah melalui pull request yang sudah diperiksa dan lolos tes. Aktifkan hook sekali setelah clone:
  `git config core.hooksPath .githooks` (hook `pre-push` menolak push langsung ke `main`).
- Proyek Python memakai [uv](https://docs.astral.sh/uv/): `pyproject.toml`, `.python-version`, dan `uv.lock` ikut
  di-commit; perintah dijalankan dengan `uv run`, dependensi ditambah dengan `uv add`.
- Tidak ada komentar di skrip, tidak ada file kode di atas 500 baris, dan struktur mengikuti Clean Architecture + DDD.
- Kredensial hanya lewat environment variable atau vault. Data pelanggan, PII, dan file `*_RESTRICTED.csv` tidak
  pernah di-commit.

## Memulai

```
git clone https://github.com/SalesDevelopmentDepartment/AI-Agent.git
cd AI-Agent/<folder proyek>
```

Lanjutkan dengan README proyek yang bersangkutan.

## Menambah proyek baru

1. Buat folder baru di root dengan README yang menjelaskan tujuan, cara menjalankan, dan cara menguji.
2. Tambahkan workflow `.github/workflows/<folder>.yml` dengan `working-directory: <folder>` dan filter `paths`.
3. Tambahkan baris proyek di tabel di atas.
