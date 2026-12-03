# Waktu dan kanal (TCH)

TCH menentukan kapan dan lewat kanal apa voucher dari setiap mesin aksi dikirim. TCH bukan mesin aksi tersendiri:
TCH bekerja di atas payload voucher yang sudah diputuskan PRM, WBK, CMP, DSC, atau BND.

## Jadwal

| Kelompok penerima | Tanggal kirim | Jam kirim |
|---|---|---|
| Jadwal personal (separuh penerima) | Sehari sebelum perkiraan kunjungan berikutnya (kunjungan terakhir + jarak kunjungan khas), dibatasi masa berlaku voucher | Jam belanja paling sering member dalam 180 hari |
| Jadwal tetap (separuh penerima) | Hari pertama masa berlaku | 09.00 |

Pembagian personal dan tetap memakai HMAC per eksperimen. Kedua kelompok sama-sama menerima voucher, jadi estimand
utama eksperimen (penerima vs pembanding) tidak berubah.

## Kanal

Push bila member mengaktifkan push dan token perangkatnya valid; selain itu in-app.

## Evaluasi

Setiap hari mesin membandingkan tingkat penukaran jadwal personal dan tetap (beserta interval kepercayaan 95%) dari
data penukaran POS. Hasilnya tersimpan di status eksperimen (`timing_channel`). Respons per jam dan per kanal baru
bisa diukur setelah App mengirim event `delivered` dan `viewed`.

## Payload dan konfigurasi

Payload voucher mendapat kolom `timing_arm`, `send_date`, `send_hour`, dan `channel`, dan paket tindakan meminta App
team mengirim sesuai kolom tersebut.

```json
"timing_channel": {"enabled": true, "personal_share": 0.5, "fixed_hour": 9, "lead_days": 1, "lookback_days": 180}
```
