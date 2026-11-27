# Alur kerja tim

Repo ini satu-satunya sumber progres. Platform UI membaca status modul dari katalog di kode dan aktivitas dari
riwayat git, sehingga tidak ada laporan progres terpisah yang perlu diisi.

Proyek ini berada di folder `hyper_personalization/` dalam repo `AI-Agent`. Perintah dan path di dokumen ini
relatif terhadap folder tersebut.

## Branch per modul

Setiap modul memiliki branch sendiri dengan pola `modul/<kode>-<id>`, misalnya `modul/hld-holdout`.
Daftar lengkapnya terlihat di halaman setiap modul pada UI, atau dengan:

```
git fetch origin
git branch -r --list "origin/modul/*"
```

## Siklus kerja

1. Ambil versi terbaru dan pindah ke branch modul:
   ```
   git fetch origin
   git switch modul/hld-holdout
   git merge origin/main
   ```
2. Awali setiap pesan commit dengan kode modul dalam kurung siku. Aturan lengkapnya di
   [08_aturan_commit.md](08_aturan_commit.md).
   ```
   git commit -m "[HLD] Evaluasi berkala produksi vs holdout"
   ```
3. Push branch. UI langsung menandai modul tersebut **Dikerjakan** beserta jumlah commit dan kontributornya.
4. Buka pull request dari branch modul ke `main`. Rekan tim memeriksa, dan tes otomatis harus lolos.
5. Di pull request yang sama, perbarui entri modul di katalog (`hp/interfaces/web/engines/catalog/`):
   pindahkan butir yang selesai dari `pending` ke `built`, lalu sesuaikan `status`.
6. Setelah digabung, perubahan muncul di riwayat modul dan panel **Aktivitas tim** di beranda.

Pekerjaan yang menyentuh beberapa modul tetap dikerjakan di branch modul utamanya. Perubahan yang tidak terkait
modul mana pun (misalnya dokumentasi umum) memakai branch biasa dan tidak tampil di aktivitas modul.

## Penanggung jawab

Penanggung jawab modul ditetapkan di `config/team.json`:

```
{
  "members": [{"name": "Nama", "focus": "Tahap 2 · Data nyata"}],
  "assignments": {"c360": "Nama", "segmentation": "Nama"}
}
```

Kunci `assignments` adalah `id` modul. Kontributor yang melakukan commit di branch modul ikut tampil otomatis.

## Bagaimana UI ter-update

| Yang berubah | Kapan terlihat di UI |
|---|---|
| Commit di branch modul yang sudah di-push | Sekitar 2 menit (server mengambil dari remote secara berkala) |
| Pull request yang digabung ke `main` | Sekitar 2 menit (server memperbarui salinannya dari `main`) |
| Katalog modul (`catalog/*.py`) di komputer server | Refresh berikutnya, tanpa restart |
| `config/team.json` | Refresh berikutnya |
| Kode mesin atau server lainnya | Setelah server di-restart |
| Hasil mesin (audiens, rekomendasi) | Setelah job harian berjalan |

UI bersama berjalan dari salinan repo khusus server yang dibuat dengan `scripts/setup_ui_server.ps1` dan selalu
berada di `main`. Salinan itu memperbarui dirinya dari `main` setiap 2 menit, sehingga developer bebas bekerja di
branch mana pun di salinan masing-masing tanpa memengaruhi UI bersama.

## Aturan repo

- Tidak ada komentar di skrip dan tidak ada file di atas 500 baris.
- Clean Architecture + DDD: domain tidak bergantung pada application, infrastructure, atau interfaces.
- Kredensial hanya lewat environment variable. Data member dan file `*_RESTRICTED.csv` tidak pernah di-commit.
- `main` hanya berubah melalui pull request yang sudah diperiksa.
