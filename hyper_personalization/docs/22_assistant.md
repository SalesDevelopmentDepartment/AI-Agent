# Asisten belanja (AST)

AST menjawab permintaan pelanggan dalam bahasa sehari-hari. LLM hanya dipakai untuk memahami permintaan dan merangkai
kalimat; produk, harga, dan penawaran selalu berasal dari data internal.

## Alur

1. **Pahami.** LLM menafsirkan pertanyaan menjadi niat (`cari_produk`, `beli_lagi`, `penawaran`, `lainnya`) dan kata
   kunci. Bila jawaban LLM tidak valid atau server tidak terjangkau, dipakai aturan kata kunci.
2. **Hitung.**
   - `cari_produk`: pencarian semantik dengan embedding bge-m3 di antara produk yang terjual 12 bulan terakhir, sedikit
     diprioritaskan ke kategori favorit member. Tanpa LLM, dipakai pencocokan kata.
   - `beli_lagi`: Buy It Again member.
   - `penawaran`: voucher aktif member dari semua mesin (sama dengan `hp pos-offers`).
   - Harga yang disebut adalah harga rata-rata 90 hari dari transaksi.
3. **Rangkai.** LLM menulis jawaban singkat hanya dari fakta di atas. Daftar produk yang ditampilkan ke pelanggan tetap
   diambil dari fakta, bukan dari teks LLM. Tanpa LLM, dipakai jawaban templat.

## Model dan server

LLM berjalan di server internal (Ollama), tanpa layanan berbayar. Pengaturan di `config/llm.json`:

```json
{"url": "http://192.168.86.51:11434", "chat_model": "qwen3:14b", "embed_model": "bge-m3",
 "timeout_seconds": 60, "product_name_column": null}
```

- `HP_OLLAMA_URL` dapat menggantikan `url`.
- `product_name_column`: nama kolom nama produk di `core.dim_item`. Selama kosong, teks produk dibuat dari merek,
  kategori, dan divisi, sehingga pencarian kurang tepat. Mohon isi setelah nama kolomnya dipastikan.
- Indeks embedding disimpan di `outputs/assistant` dan dihitung ulang hanya bila katalog produk aktif berubah.

## Privasi

ID member, nama, nomor HP, dan data pribadi lain tidak dikirim ke LLM. LLM hanya menerima pertanyaan, nama produk,
kategori, harga rata-rata, dan teks penawaran.

## Perintah

```powershell
uv run hp ask --account <id> --question "saya butuh kopi untuk pagi hari" --as-of 2026-12-03 --assume-app-consent
```

Tambahkan `--no-llm` untuk mode tanpa LLM dan `--simulate` untuk membaca voucher aktif dari folder simulasi.
