# Aktivasi run harian dalam mode simulasi

Untuk: DBA di server mesin. Semua perintah dijalankan di PowerShell sebagai Administrator, dari folder project
`hyper_personalization` di server mesin.

Prasyarat yang sudah selesai: environment variable sistem (`HP_PG_*` user `hp_engine`, `HP_MSSQL_*` user RO,
`HP_HMAC_SECRET`), policy RLS `rls_hp_engine` dari `sql/postgres/00_grants_for_dba.sql`, dan satu run manual yang
berhasil.

## 1. Ambil kode terbaru

```powershell
git pull
uv sync
```

Kode terbaru menghentikan run bila data sumber terbaca kosong, dan menyediakan mode simulasi.

Aplikasi membership belum dapat mengirim voucher personal, jadi run harian berjalan dalam **mode simulasi**:
- mesin mengambil keputusan setiap hari di data nyata;
- respons member terhadap voucher direkayasa oleh model simulasi;
- status disimpan di `outputs\simulation`, terpisah dari status eksperimen nyata;
- **paket tindakan tidak dikirim ke siapa pun.**

Penjelasan lengkapnya ada di `docs/10_simulasi_pembuktian.md`.

## 2. Buat tabel cadangan status mesin

Jalankan `sql/postgres/04_engine_state_backup.sql` sebagai superuser. Kolom hasil di akhir script harus berisi
`owner = hp_engine`, `rls_on = true`, `engine_write = true`, `ui_read = true`, `analyst_read = false`.

Mulai saat ini, setiap run harian menyalin status mesin ke tabel ini (langkah `backup_state`). Status mode
simulasi disimpan dengan nama cadangan `simulation`.

## 3. Hapus status mesin dari run sebelumnya

Run sebelumnya berjalan tanpa consent aplikasi, sehingga mesin mencatat NO_GO dan menunda pemeriksaan ulang 28 hari.
Status ini aman dihapus selama belum ada eksperimen yang berjalan.

```powershell
Remove-Item -Recurse -Force outputs\engine
```

## 4. Jalankan sekali secara manual dalam mode simulasi

```powershell
uv run hp daily --digest --assume-app-consent --simulate dasar
```

Run pertama juga menghitung kalibrasi respons dari promo historis (`outputs\simulation\simulation_calibration.json`).
Kalibrasi ini diperbarui otomatis setiap 28 hari.

Hasil yang diharapkan (sekitar 6 menit):

| Langkah | Status | Durasi |
|---|---|---|
| `sync_member` | `ok` | ±10 detik |
| `refresh_tables` | `ok` | ±2 menit |
| `engine` | `ok`, `"action": "LAUNCH"`, nama kategori, dan ringkasan `simulasi` | ±4 menit |
| `winback` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `complement` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `discovery` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `bundle` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `replenishment` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `loyalty` | `ok`, `"action": "LAUNCH"` atau `NO_GO` | ±1–2 menit |
| `supplier` | `ok`, `NO_GO` sampai ada data promo supplier | beberapa detik |
| `backup_state` | `ok`, jumlah file yang disalin | beberapa detik |

Baris terakhir: `Selesai: berhasil`. Bila `action` tetap `NO_GO`, alasannya ada di
`outputs\simulation\<tanggal>_plan\` untuk mesin promosi dan `outputs\simulation_winback\<tanggal>_plan\` untuk
mesin win-back.

Langkah `winback` menjalankan mesin win-back (WBK) memakai data yang sama. Kedua mesin saling membaca kunci kontak,
sehingga satu member hanya berada di satu eksperimen. Status WBK mode simulasi disimpan di
`outputs\simulation_winback` (cadangan `simulation_winback`). Untuk menjalankan tanpa WBK, tambahkan `--no-winback`.

Langkah `complement` menjalankan mesin pelengkap (CMP) dengan cara yang sama (status `outputs\simulation_complement`,
cadangan `simulation_complement`). Lewati dengan `--no-complement`. Lihat `docs/13_complement.md`. Langkah `discovery` (DSC) sama, lewati
dengan `--no-discovery`; lihat `docs/14_discovery.md`. Langkah `bundle` (BND) sama, lewati dengan
`--no-bundle`; lihat `docs/15_bundle.md`. Langkah `replenishment` (RPL) sama, lewati dengan
`--no-replenishment`; lihat `docs/19_replenishment.md`. Langkah `loyalty` dan `supplier` dijelaskan di
`docs/20_loyalty_supplier.md`.

## 5. Daftarkan jadwal harian

```powershell
powershell -ExecutionPolicy Bypass -File scripts\register_daily_task.ps1 -At 06:00 -AssumeAppConsent -Simulate dasar
```

- Jam dipasang setelah ETL malam DBWH selesai, supaya data transaksi kemarin sudah masuk.
- Perintah ini menimpa jadwal lama bila sudah terdaftar.

Lalu di **Task Scheduler**, cari tugas `PEPITO-HP-Daily`:

1. Klik kanan, pilih **Properties**, buka tab **General**.
2. Pilih **Run whether user is logged on or not**.
3. Klik OK dan masukkan password akun Windows.

Tanpa pengaturan ini, jadwal hanya jalan saat akun sedang login. Pengaturan ini perlu diulang setiap kali jadwal
didaftarkan ulang.

## 6. Uji jadwal

```powershell
Start-ScheduledTask -TaskName PEPITO-HP-Daily
Get-ScheduledTaskInfo -TaskName PEPITO-HP-Daily
```

- `LastTaskResult` harus `0`.
- Di `outputs\ops\daily_<tanggal>.log`, langkah `engine` harus `skipped` karena mesin sudah jalan di langkah 4.
  Ini tanda run aman diulang.

## 7. Laporan pembuktian untuk management

Laporan ini butuh waktu lama, perkiraan 30–60 menit, jadi jalankan di luar jam 06:00:

```powershell
uv run hp sim-proof --assume-app-consent
```

Kirim dua file berikut ke Tristan. Keduanya hanya berisi angka gabungan, tanpa data member:

- `outputs\proof\management__bukti_simulasi.md`
- `outputs\proof\proof_result.json`

Bila memori komputer tidak cukup atau proses terlalu lama, jalankan versi ringan:

```powershell
uv run hp sim-proof --assume-app-consent --starts 3 --seeds 100
```

Isi laporan dan cara kerjanya dijelaskan di `docs/10_simulasi_pembuktian.md`.

## 8. Alert ke tim (opsional)

Webhook chat:

```powershell
[Environment]::SetEnvironmentVariable("HP_ALERT_WEBHOOK", "<URL webhook Google Chat/Slack/Teams>", "Machine")
```

Atau email lewat SMTP internal: `HP_SMTP_HOST`, `HP_SMTP_PORT`, `HP_ALERT_EMAIL_TO`. Tambahkan `HP_SMTP_USER` dan
`HP_SMTP_PASS` bila SMTP butuh login. Buka PowerShell baru, lalu uji:

```powershell
uv run hp alert-test
```

Alert selalu juga ditulis ke `outputs\ops\alerts\`.

## 9. Aturan setelah LAUNCH

- **Paket tindakan di `outputs\simulation` tidak boleh dikirim ke member.** Folder ini ditandai `SIMULASI.md`, dan
  semua alert diberi awalan `[SIMULASI]`.
- Saat aplikasi siap untuk kampanye nyata, daftarkan ulang jadwal tanpa `-Simulate`. Mesin mulai dari status kosong
  di `outputs\engine`.

- **Jangan ganti `HP_HMAC_SECRET`.** Pembagian kelompok eksperimen bergantung pada secret ini.
- **Jangan hapus `outputs\engine`.** Folder ini menyimpan status eksperimen yang sedang berjalan. Bila folder
  hilang atau server diganti, kembalikan dari cadangan dengan `uv run hp state-restore` (mode simulasi:
  `uv run hp state-restore --state outputs\simulation --mirror simulation`), lalu lanjutkan run harian.
- **Jangan pindah folder.** Jadwal, status mesin, dan riwayat run terikat ke folder ini.
- Paket aksi ada di `outputs\engine\<tanggal>_...\`. Isinya daftar penerima voucher untuk dieksekusi tim aplikasi
  sesuai tanggalnya.
- Data opt-out dari aplikasi, bila tersedia, dipetakan ke `dim_member.marketing_consent = false`. Mesin langsung
  mengecualikan member tersebut.

## 10. Pemantauan harian

- Baca baris terakhir `outputs\ops\runs.jsonl`, atau ringkasan harian di kanal alert.
- **Run gagal:** mesin tidak mengambil keputusan hari itu. Penyebab yang paling mungkin:
  - koneksi atau password database;
  - policy RLS hilang (pesan error menyebut tabel yang terbaca 0 baris);
  - ETL DBWH belum selesai.

  Setelah diperbaiki, jalankan ulang `uv run hp daily --digest --assume-app-consent --simulate dasar`.
- Menghentikan sementara: `Disable-ScheduledTask -TaskName PEPITO-HP-Daily`
- Mengaktifkan lagi: `Enable-ScheduledTask -TaskName PEPITO-HP-Daily`
