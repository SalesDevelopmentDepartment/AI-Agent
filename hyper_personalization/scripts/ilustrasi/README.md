# Data ilustrasi Ringkasan simulasi

Data untuk memperagakan cara mesin bekerja dan dampaknya ke sales dan margin, selama run simulasi penuh belum berhasil.
Ini **bukan hasil run mesin**. Halaman menandainya dengan label "Ilustrasi", dan tab Akurasi disembunyikan.

| File | Isi |
|---|---|
| `baseline.json` | Data nyata: jumlah member, belanja, margin (PostgreSQL, 365 hari s.d. 8 Des 2026), serta gate dan konteks mesin dari run Dasar di server (populasi App, 9 Des 2026). Hanya agregat. |
| `asumsi.json` | Semua asumsi: respons member, siklus, porsi target, skenario. Ubah di sini. |
| `build.py` | Menyusun `outputs/sim_world_ilustrasi/<skenario>/`. Timeline dihitung dengan ledger simulasi proyek. |
| `jalankan_ui.ps1` | Membuka UI dengan data ini. |

## Cara pakai

```powershell
powershell -ExecutionPolicy Bypass -File scripts\ilustrasi\jalankan_ui.ps1           # buka UI
powershell -ExecutionPolicy Bypass -File scripts\ilustrasi\jalankan_ui.ps1 -Bangun   # setelah mengubah asumsi.json
```

Lalu buka `http://127.0.0.1:8765/#/ringkasan/skenario` dan pilih skenario di kanan atas.

## Cara angka dihitung

- **Mesin berjalan atau tidak.** Rasio efek/MDE tiap mesin diambil dari run nyata (populasi App). Rasio naik sebanding
  akar jumlah member yang layak, jadi rasio untuk populasi lain = rasio App × √(member layak / member layak App).
  Mesin berjalan bila rasio ≥ 1. Member baru diasumsikan berperilaku seperti member sekarang.
- **Skenario 2 dan 3** memakai jumlah member terkecil yang membuat WBK dan AVR lolos, dibulatkan ke 10 ribu.
- **Uang.** Per voucher: dikirim → dilihat (App 52%, voucher kasir 25%) → memang akan belanja (memakai voucher, biaya
  diskon tanpa tambahan sales) atau tambahan beli (tambahan sales). Margin bersih = tambahan sales × margin kotor nyata −
  biaya diskon. Rentang margin memakai respons ½× sampai 2×.
- **Promo massal** sebagai pembanding: diskon 10% ke semua member yang berbelanja, 12× setahun.
