# Spesifikasi integrasi aplikasi membership

Untuk: tim pengembang aplikasi membership (pihak ketiga) dan tim POS/IT PEPITO.

PEPITO menjalankan mesin yang setiap hari memilih member penerima voucher personal sebagai eksperimen terkontrol.
Dokumen ini menjelaskan apa yang dibutuhkan dari aplikasi dan POS agar voucher itu sampai ke member dan hasilnya
dapat diukur. Mesin hanya mengirim daftar voucher; aplikasi tidak perlu membuat keputusan apa pun.

## Ringkasan

Integrasi dibagi tiga tingkat. **Tingkat 1 sudah cukup untuk memulai kampanye nyata.**

| Tingkat | Isi | Status |
|---|---|---|
| 1 | Menerima daftar voucher, menampilkannya hanya ke member penerima, dan memastikan voucher dapat ditukar di POS | **Wajib** |
| 2 | Mengirim balik kapan voucher dilihat member, serta opt-out dan komplain | Disarankan |
| 3 | Notifikasi push saat voucher terbit, dan rekomendasi "Beli lagi" | Opsional |

## Alur harian

1. Sekitar pukul 06.00, mesin menulis daftar voucher baru (bila ada).
2. Daftar itu dikirim ke aplikasi dan sistem voucher loyalty.
3. Aplikasi menampilkan voucher kepada member penerima mulai `valid_from` sampai akhir `valid_to`.
4. Member menukar voucher di kasir. POS mencatat transaksi dengan `promo_id` khusus eksperimen.
5. Mesin membaca penukaran dari data penjualan, dan (Tingkat 2) event dari aplikasi, lalu mengevaluasi sendiri.

## Tingkat 1: wajib

### 1.1 Daftar voucher dari mesin

Setiap peluncuran menghasilkan satu file CSV (UTF-8, pemisah koma, baris pertama nama kolom). Satu baris = satu
voucher untuk satu member.

| Kolom | Tipe | Contoh | Arti |
|---|---|---|---|
| `account_id` | teks | `100234567` | ID member di sistem membership PEPITO |
| `voucher_id` | teks, 14 karakter | `V-3FA81C0D92BE` | Kode voucher unik; dipakai sebagai kode voucher di loyalty dan POS |
| `experiment_id` | teks | `PEPITO-PROMO-01-C03-COFFEE` | Eksperimen asal voucher |
| `cohort` | teks | `1`, `2`, atau `prod` | Gelombang pengiriman |
| `category` | teks | `coffee` atau `semua_kategori` | Kategori produk yang didiskon; `semua_kategori` berarti berlaku untuk seluruh belanja |
| `discount_pct` | angka | `10` | Persen diskon |
| `max_units` | angka | `2` | Maksimum unit yang didiskon dengan voucher ini (voucher kategori) |
| `max_discount_rp` | angka, boleh kosong | `25000` | Maksimum potongan rupiah (voucher semua kategori) |
| `single_use` | boolean | `True` | Voucher hanya dapat dipakai sekali |
| `channel` | teks | `in_app_offer` | Kanal tampil |
| `valid_from` | tanggal `YYYY-MM-DD` | `2026-12-15` | Hari pertama berlaku |
| `valid_to` | tanggal `YYYY-MM-DD` | `2026-12-28` | Hari terakhir berlaku (inklusif) |

Kolom tambahan yang muncul pada mesin tertentu (boleh diabaikan bila tidak dipakai):

| Kolom | Mesin | Arti |
|---|---|---|
| `arm` | WBK, LOY | Lengan perlakuan. `message_only`: kirim notifikasi tanpa voucher (`discount_pct` 0, jangan buat voucher di POS). `voucher`: pada LOY berarti diskon biasa, bukan poin |
| `send_date`, `send_hour`, `timing_arm`, `push_capped` | semua | Jadwal kirim dari TCH; `push_capped` berarti member sudah mencapai batas push sehingga dikirim in-app |
| `sku_hint` | CMP | SKU pelengkap yang disarankan untuk ditampilkan bersama voucher |
| `routine_sku`, `routine_sku_in_stock` | RPL, LOY | SKU yang biasa dibeli member dan ketersediaannya di toko utama |
| `brand_hint` | DSC | Merek yang disarankan di kategori baru |
| `bundle_skus`, `bundle_price`, `bundle_regular_price` | BND | Pasangan SKU paket dan harga paket vs harga normal |

Cara pengiriman disepakati bersama, dengan urutan pilihan berikut:

1. **Jalur sinkron voucher loyalty yang sudah ada.** `voucher_id` dipakai sebagai `VOUCHER_CODE`. Hasil sinkron
   sudah tercatat di `RXL_LOYALTY_SYNC_VOUCHER_LOG`, sehingga mesin dapat mengetahui voucher yang gagal terkirim.
2. **File di folder bersama atau SFTP internal.** Satu file per peluncuran, nama file tidak diubah.

Ketentuan:

- `voucher_id` unik dan stabil. File yang sama dapat dikirim ulang; aplikasi harus mengabaikan voucher yang sudah
  ada (idempoten), bukan membuat voucher ganda.
- File berisi data member (`account_id`). Simpan hanya selama voucher berlaku ditambah 30 hari, dan jangan dibagikan
  ke pihak lain.

### 1.2 Tampilan di aplikasi

- Voucher **hanya** tampil untuk `account_id` yang ada di file. Member lain tidak boleh melihat atau menukarnya.
  Mesin sengaja menahan voucher dari sebagian member sebagai kelompok pembanding; bila kelompok ini ikut menerima
  voucher, hasil eksperimen tidak dapat dipakai.
- Tampilkan: besar diskon, kategori atau "semua kategori", batas unit atau batas potongan, dan masa berlaku.
- Voucher hilang dari tampilan setelah `valid_to` atau setelah ditukar.
- Jangan menambahkan, menggabungkan, atau mengubah nilai voucher, dan jangan mengirim promo serupa lewat kanal lain
  kepada member yang sama selama masa berlaku.

### 1.3 Penukaran di POS

- Voucher terikat ke member: hanya dapat ditukar oleh member pemilik `account_id`, sekali pakai, dalam masa berlaku.
- Diskon dibatasi `max_units` (voucher kategori) atau `max_discount_rp` (voucher semua kategori).
- Setiap eksperimen memakai **`promo_id` POS tersendiri**. Tim POS/IT mencatat `promo_id` ini ke PEPITO agar mesin
  dapat membaca penukaran dari data penjualan.
- Transaksi penukaran harus membawa nomor kartu atau nomor HP member, seperti transaksi member biasa.

### 1.4 Penanganan khusus

| File dari mesin | Kapan muncul | Tindakan |
|---|---|---|
| `app_team__delivery_failures_RESTRICTED.csv` | Banyak voucher gagal tersinkron | Sinkronkan ulang voucher dalam file ini |
| `app_team__blocked_stores.csv` | Stok di toko tertentu terganggu | Jangan menerbitkan voucher baru untuk member dengan toko utama di daftar ini |

## Tingkat 2: disarankan

Tanpa data ini mesin tetap mengukur hasil, tetapi tidak dapat membedakan "voucher tidak dilihat" dari "voucher
dilihat tetapi tidak menarik", dan guardrail opt-out belum terpantau.

### 2.1 Event voucher

File CSV harian (atau API, bila lebih mudah), satu baris per event:

| Kolom | Tipe | Contoh | Arti |
|---|---|---|---|
| `voucher_id` | teks | `V-3FA81C0D92BE` | Dari file voucher |
| `event_type` | teks | `delivered`, `viewed` | `delivered`: voucher masuk ke akun member di aplikasi. `viewed`: member membuka detail voucher atau voucher tampil di layar |
| `event_ts` | waktu ISO 8601 dengan zona waktu | `2026-12-15T09:12:44+07:00` | Waktu kejadian |
| `channel` | teks | `in_app_offer`, `push` | Kanal |
| `event_key` | teks unik | `V-3FA81C0D92BE|viewed|1` | Kunci unik agar pengiriman ulang tidak tercatat ganda |

Cukup kirim event `viewed` pertama per voucher. Event `redeemed` tidak perlu dikirim karena dibaca dari POS.

File diimpor oleh mesin dengan `hp import-app-events --input <file.csv>`. Baris dengan voucher, event, kanal, atau
waktu (tanpa zona waktu) yang tidak valid ditolak dan ditulis ke file penolakan; `event_key` yang sudah pernah
diimpor diabaikan.

### 2.2 Opt-out dan komplain

| Data | Isi minimal | Dipakai untuk |
|---|---|---|
| Opt-out | `account_id`, waktu, kanal | Member langsung dikecualikan dari voucher berikutnya; dibandingkan antara penerima dan pembanding |
| Komplain terkait promo | `account_id`, waktu, kategori komplain | Guardrail: eksperimen dihentikan bila penerima komplain jauh lebih banyak |

Opt-out cukup diperbarui di data master member (persetujuan pemasaran = tidak) bila itu lebih mudah.

## Tingkat 3: opsional

- **Notifikasi push** saat voucher terbit. Teks dan waktu kirimnya sama untuk semua penerima dalam satu eksperimen.
- **Rekomendasi "Beli lagi".** Mesin dapat mengirim file `app_team__buy_it_again_RESTRICTED.csv` (`account_id`,
  `sku`, `score`, `rank`), berisi 10 produk teratas per member untuk ditampilkan di aplikasi.

## Uji penerimaan

Sebelum kampanye nyata, lakukan uji bersama dengan file uji berisi member internal PEPITO:

- [ ] File voucher diterima dan voucher tampil hanya di akun member yang ada di file.
- [ ] Member yang tidak ada di file tidak melihat voucher dan tidak dapat menukarnya di POS.
- [ ] Penukaran di POS memotong sesuai `discount_pct` dan batasnya, sekali pakai, hanya dalam masa berlaku.
- [ ] Transaksi penukaran tercatat dengan `promo_id` eksperimen dan identitas member.
- [ ] Mengirim ulang file yang sama tidak membuat voucher ganda.
- [ ] Voucher yang gagal tersinkron tercatat di log sinkron dan dapat dikirim ulang.
- [ ] (Tingkat 2) Event `viewed` diterima PEPITO dengan `voucher_id` dan waktu yang benar.

## Pertanyaan untuk tim aplikasi

1. Apakah aplikasi sudah dapat menampilkan voucher yang terikat ke satu member dari sistem loyalty? Bila ya, apakah
   jalur sinkron `RXL_LOYALTY_SYNC_VOUCHER_LOG` yang sekarang bisa dipakai?
2. Jalur pengiriman file mana yang paling mudah: sinkron loyalty, folder bersama, atau SFTP?
3. Apakah POS dapat membuat promo dengan batas potongan rupiah (untuk voucher semua kategori), selain batas unit?
4. Apakah aplikasi mencatat kapan voucher dibuka? Bila ya, dalam bentuk apa dan seberapa sering dapat dikirim?
5. Berapa lama waktu yang dibutuhkan untuk Tingkat 1, dan apa yang dibutuhkan dari PEPITO untuk memulai?
