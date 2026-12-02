# Simulasi untuk pembuktian mesin

Aplikasi membership dikelola pihak ketiga dan belum dapat mengirim voucher personal, sehingga kampanye nyata belum
bisa dijalankan. Manajemen membutuhkan bukti sebelum menyetujui mesin. Bukti itu dibuat lewat simulasi: mesin
mengambil keputusan di data nyata, dan respons member terhadap voucher direkayasa.

## Yang dibuktikan dan yang tidak

- **Dibuktikan:** dengan asumsi perilaku member yang sama, keputusan mesin dibandingkan dengan cara promosi lain
  (massal, acak, bertarget tanpa uji). Diukur juga ketepatan keputusan mesin: seberapa sering mesin menangkap promosi
  yang menguntungkan dan seberapa jarang mesin meneruskan promosi yang merugikan.
- **Tidak dibuktikan:** besar efek promosi yang sebenarnya. Angka itu hanya bisa diukur lewat kampanye nyata.

## Cara respons member direkayasa

Untuk setiap voucher yang diterbitkan mesin:

1. **Terkirim dan dilihat.** Sebagian voucher gagal terkirim, dan hanya sebagian member yang melihatnya.
2. **Member yang tetap akan membeli.** Bila member membeli kategori itu di transaksi nyata selama masa berlaku
   voucher, ia dianggap tetap membeli tanpa voucher. Bila ia memakai voucher, diskonnya adalah **subsidi**: biaya tanpa
   tambahan penjualan.
3. **Member yang terdorong membeli.** Member yang tidak membeli di data nyata dapat terdorong membeli. Peluangnya
   dihitung dari dua hal:
   - **frekuensi belanja kategori member itu sendiri;**
   - **kalibrasi promo historis:** seberapa besar promo massal menaikkan peluang beli, per kategori dan kedalaman
     diskon. Ini diukur sebagai log-odds pembelian per toko-minggu, dikoreksi efek toko-kategori dan minggu-kategori.
4. **Nilai pembelian tambahan.** Nilainya adalah belanja kategori khas member, dikurangi diskon. Sebagian pembelian
   tambahan berupa kunjungan baru yang membawa belanja lain. Sebagian lagi hanya pembelian yang dimajukan, sehingga
   mengurangi belanja sesudahnya.

Hasilnya ditambahkan sebagai transaksi rekaan di atas transaksi nyata (ID transaksi berawalan `SIM|`). Evaluasi
eksperimen, global holdout, ekonomi pelanggan, dan funnel exposure berjalan tanpa diubah di atas transaksi itu.

## Skenario

Asumsi tiap skenario ada di `config/simulation.json`:

| Asumsi | Efek nol | Pesimis | Dasar | Optimis |
|---|---|---|---|---|
| Pengali respons hasil kalibrasi | 0 | 0,5 | 1 | 1,5 |
| Member yang melihat voucher | 50% | 30% | 50% | 70% |
| Pembeli rutin yang memakai voucher | 60% | 70% | 60% | 50% |
| Pembelian tambahan berupa kunjungan baru | 0% | 10% | 25% | 40% |
| Pembelian yang hanya dimajukan | 0% | 30% | 15% | 5% |

Skenario kelima, **batas atas**, adalah uji batas dan bukan perkiraan: setiap member yang melihat voucher dan
tadinya tidak akan membeli dianggap membeli. Laporan membandingkan efek maksimum ini dengan efek terkecil yang dapat
dibuktikan eksperimen (MDE). Bila batas atas di bawah MDE, voucher dengan nilai itu tidak mungkin terbukti
menguntungkan, sehingga yang perlu diperkuat adalah penawarannya.

Skenario efek nol penting. Promosi yang tidak mengubah perilaku tetap mengeluarkan diskon untuk pembeli rutin, jadi
mesin harus menghentikannya.

## Perintah

| Perintah | Kegunaan |
|---|---|
| `uv run hp daily --assume-app-consent --simulate dasar` | Run harian dalam mode simulasi; status di `outputs/simulation`, alert berlabel `[SIMULASI]` |
| `uv run hp sim-proof --assume-app-consent` | Laporan pembuktian untuk manajemen di `outputs/proof/management__bukti_simulasi.md` |
| `uv run hp sim-replay --assume-app-consent --scenario dasar --start 2025-12-01 --end 2026-11-30 --every-days 7` | Mesin dijalankan hari demi hari di data historis dengan respons rekaan |
| `uv run hp sim-calibrate` | Hanya menghitung kalibrasi respons dari promo historis |

## Isi laporan pembuktian

`sim-proof` memilih beberapa titik mulai di data historis, masing-masing berjarak 28 hari. Di setiap titik mulai,
mesin merencanakan siklus seperti di produksi: kategori, diskon, desain, dan target. Lalu:

1. **Uji deteksi pada data nyata.**
   - Kelompok penerima diacak ulang ratusan kali.
   - Efek yang besarnya diketahui ditambahkan: nol, setengah MDE, satu MDE, dan dua kali MDE.
   - Hasilnya menunjukkan tingkat alarm palsu dan daya deteksi aturan keputusan mesin.
2. **Perbandingan strategi.** Lima strategi dibandingkan di dunia simulasi yang sama, dengan ratusan pengulangan per
   skenario. Ukurannya kontribusi bersih tambahan dan diskon yang dikeluarkan sepanjang horizon.

   | Strategi | Cara kerja |
   |---|---|
   | Tanpa promo | Tidak ada voucher |
   | Promo massal | Semua member eligible mendapat voucher setiap siklus |
   | Promo acak | Jumlah penerima sama dengan target mesin, dipilih acak |
   | Promo bertarget tanpa uji | Target mesin langsung, tanpa eksperimen |
   | Mesin | Uji dulu, scale bila terbukti, stop bila tidak |

3. **Mesin win-back (WBK).** Langkah 1 dan 2 diulang untuk WBK di titik mulai yang sama, dengan populasi member
   yang mulai menjauh. Hasilnya dilaporkan di bagian tersendiri dan di tombol pilihan mesin pada tab Bukti
   simulasi. Lewati dengan `--no-winback`.
4. **Ketepatan keputusan.**
   - **Scale saat layak:** porsi simulasi berefek minimal MDE yang diputuskan scale.
   - **Scale saat merugikan:** porsi simulasi berefek nol atau negatif yang diputuskan scale. Angka ini harus
     mendekati nol.

## Tampilan di UI

Tab **Bukti simulasi** pada mesin promosi menampilkan dua bagian:

1. **Laporan pembuktian.** Isinya perbandingan strategi per skenario, ketepatan keputusan, uji deteksi, titik mulai,
   dan asumsi. Laporan markdown lengkap dapat dibuka dari tombol *Laporan lengkap*.
2. **Run harian mode simulasi.** Isinya voucher yang diterbitkan, pembelian tambahan, subsidi, kontribusi bersih
   kumulatif, rincian per eksperimen, dan keputusan mesin dari hari ke hari.

Sumber datanya:

| Data | Ditulis oleh | Dicadangkan ke PostgreSQL |
|---|---|---|
| `outputs/proof/proof_result.json` dan laporan markdown | `hp sim-proof` | cadangan `proof`, otomatis setelah laporan selesai (matikan dengan `--no-backup`) |
| `outputs/simulation/simulation_daily.jsonl` | `hp daily --simulate` setiap hari | cadangan `simulation`, langkah `backup_state` |

UI di komputer lain menarik kedua cadangan itu dengan `--state-from-pg`:

```powershell
uv run hp ui --source pg --assume-app-consent --state-from-pg --host 0.0.0.0
```

Folder tujuan dapat diubah dengan `--sim-state` dan `--proof`. Catatan harian dan laporan hanya berisi angka
gabungan. File berlabel RESTRICTED tidak terbaca oleh pengguna UI.

## Batasan

- Model respons adalah asumsi. Kalibrasi dari promo massal di toko belum tentu sama dengan voucher personal di
  aplikasi. Karena itu hasil dilaporkan untuk empat skenario.
- Nilai produksi diasumsikan sama di setiap siklus selama horizon.
- Mesin yang berhenti dianggap tidak menghasilkan apa-apa sesudahnya. Asumsi ini konservatif, karena mesin
  sebenarnya mencoba kategori lain.
- Paket tindakan di `outputs/simulation` tidak boleh dikirim ke member.
- Begitu aplikasi siap, run harian dijalankan tanpa `--simulate` dengan status baru di `outputs/engine`.
