# Aturan commit

Aturan ini membuat setiap commit langsung terbaca oleh platform UI: modul yang sedang dikerjakan, siapa yang
mengerjakan, riwayat perubahan, dan status modul. Tidak ada laporan progres yang perlu diisi manual.

## 1. Persiapan sekali saja

Setelah clone, aktifkan hook commit dari root repo `AI-Agent`:

```
git config core.hooksPath .githooks
```

Ada dua hook:

- `commit-msg` menolak commit di branch modul yang pesannya tidak diawali kode modul.
- `pre-push` menolak push langsung ke `main`. Semua perubahan masuk ke `main` melalui pull request.

Repo ini berada di organisasi GitHub paket gratis, sehingga penguncian `main` di sisi GitHub (branch protection)
tidak tersedia untuk repo privat. Penguncian dilakukan oleh hook ini dan oleh disiplin review.

## 2. Format pesan commit

```
[KODE] Uraian singkat perubahan
```

- `KODE` adalah kode tiga karakter modul, sama dengan bagian awal nama branch: branch `modul/c36-c360` memakai
  `[C36]`, branch `modul/hld-holdout` memakai `[HLD]`. Daftar kode ada di peta program UI dan di
  [program/README.md](program/README.md).
- Uraian dalam bahasa Indonesia, kalimat perintah, maksimal sekitar 72 karakter. Jelaskan apa yang berubah,
  bukan prosesnya.
- Satu commit, satu perubahan yang utuh. Tes harus tetap lolos di setiap commit.

| Contoh | Keterangan |
|---|---|
| `[C36] Tambah pemetaan consent per tujuan` | Benar |
| `[SEG] Bandingkan K-Means dengan RFM pada data nyata` | Benar |
| `[OPS] Jadwalkan run harian pukul 05.00` | Benar |
| `update` | Ditolak: tanpa kode dan tidak jelas |
| `[HLD] ...` di branch `modul/c36-c360` | Ditolak: kode tidak sesuai branch |
| `C36 tambah consent` | Ditolak: kode harus dalam kurung siku |

Pekerjaan yang menyentuh beberapa modul memakai kode modul utamanya. Pekerjaan yang tidak terkait modul mana
pun (dokumentasi umum, perbaikan CI) memakai branch lain seperti `docs/...` atau `fix/...` dan tidak wajib
berkode.

## 3. Siklus harian

```
git fetch origin
git switch modul/c36-c360
git merge origin/main
python -m pytest -q
git commit -m "[C36] Tambah pemetaan consent per tujuan"
git push
```

Commit merge dari `origin/main` dibuat otomatis oleh git dan tidak perlu diberi kode.

## 4. Menandai progres modul

Status di UI dan di dokumen program berasal dari katalog modul, bukan dari pesan commit. Pada commit yang
menyelesaikan sebuah pekerjaan:

1. Buka file lapisan modul di `hp/interfaces/web/engines/catalog/` (misalnya `intelligence.py` untuk C36).
2. Pindahkan butir yang selesai dari `pending` ke `built`.
3. Ubah `status` bila perlu: `planned` menjadi `partial` saat bagian pertama selesai, `partial` menjadi `built`
   saat `pending` kosong.
4. Jalankan `python -m hp docs`, lalu `python -m pytest -q`. Tes gagal bila dokumen program tidak diperbarui.
5. Commit perubahan katalog dan dokumen bersama kode yang menyelesaikannya.

Contoh untuk C36 setelah pemetaan consent selesai. Sebelum:

```
built=["dim_member dan sinkronisasi harian dari DBWH", "Identity map kartu ke HP ternormalisasi (62…)", "Pseudonimisasi HMAC untuk semua keluaran"],
pending=["Pemetaan consent dan preferensi resmi", "Penanganan kartu yang dipakai satu rumah tangga", "Rekonsiliasi dengan laporan penjualan resmi"],
```

Sesudah:

```
built=["dim_member dan sinkronisasi harian dari DBWH", "Identity map kartu ke HP ternormalisasi (62…)", "Pseudonimisasi HMAC untuk semua keluaran", "Pemetaan consent dan preferensi resmi"],
pending=["Penanganan kartu yang dipakai satu rumah tangga", "Rekonsiliasi dengan laporan penjualan resmi"],
```

## 5. Pull request

- Judul pull request memakai format yang sama: `[C36] Pemetaan consent dan preferensi`.
- Buka dari branch modul ke `main`, lalu minta rekan tim memeriksa.
- CI menjalankan tes dan memeriksa bahwa setiap commit di branch modul diawali kode yang benar.
- Gabungkan dengan **Create a merge commit** atau **Squash and merge**. Keduanya dikenali UI selama judul
  pull request diawali kode modul.

## 6. Kapan UI berubah

| Tindakan | Yang terlihat di UI | Waktu |
|---|---|---|
| `git push` ke branch modul | Kotak modul bertanda **Dikerjakan**, jumlah commit, inisial kontributor, commit di panel Aktivitas tim | Sekitar 2 menit |
| Pull request digabung ke `main` | Riwayat modul bertambah, status modul, checklist, dan isi modal Penjelasan ikut berubah | Sekitar 2 menit |
| Perubahan `config/team.json` digabung ke `main` | Penanggung jawab dan warna di sidebar | Sekitar 2 menit |
| Perubahan kode mesin atau server Python | Perilaku mesin | Setelah server UI dinyalakan ulang |

UI bersama berjalan dari salinan repo khusus server yang selalu berada di `main`. Salinan itu mengambil
perubahan dari GitHub setiap 2 menit dan memperbarui dirinya secara fast-forward. Perubahan lokal di server,
seperti governance yang disimpan dari UI, tetap aman; bila bentrok dengan isi `main`, pembaruan ditunda sampai
perubahan itu dimasukkan lewat pull request.
Waktu sinkronisasi terakhir dan statusnya terlihat di judul panel **Aktivitas tim** di beranda.

## 7. Yang tidak boleh masuk commit

- Kredensial, password, token, atau connection string. Kredensial hanya lewat environment variable.
- Data member, PII, hasil ekstrak, folder `data/` dan `outputs/`, serta file `*_RESTRICTED.csv`.
- Komentar di skrip, file kode di atas 500 baris, dan pelanggaran aturan lapisan Clean Architecture.
- Atribusi alat bantu otomatis di pesan commit atau isi repo.
- Push langsung atau force push ke `main`. Pengecualian darurat (`HP_ALLOW_MAIN_PUSH=1`) hanya dengan
  persetujuan kedua anggota tim.
