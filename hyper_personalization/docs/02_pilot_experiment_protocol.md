# Pilot Experiment Protocol — Personalized Promotion Intelligence

Versi: 0.2. Protokol ini dijalankan oleh **decision engine** (`hp/application/decision_engine.py`). Parameter
bertanda **[M]** diturunkan mesin dari data pada saat perencanaan siklus, lalu dikunci di
`engine_state.json` sebelum assignment. Setelah dikunci, tidak ada yang berubah berdasarkan
outcome. Batas kebijakan ada di `config/governance.json`.

## 1. Pertanyaan

1. **Primary (komersial):** apakah penawaran kepada pelanggan pilihan Targeting Policy v1
   menghasilkan incremental net contribution positif setelah biaya?
2. **Key secondary (ilmiah):** apakah policy memilih pelanggan yang lebih responsif
   daripada pemilihan acak?

## 2. Populasi & eligibility

Account/household yang (dievaluasi pada t0, sebelum randomisasi):
consent marketing, app aktif, ≥ 4 trip dalam 365 hari, transaksi terakhir ≤ 60 hari,
toko utama menjual SKU offer. Ramadan tidak boleh beririsan dengan observation window.

## 3. Targeting Policy v1 (dibekukan)

```
affinity      = porsi spend kategori dalam 365 hari
interval      = (m·median_individu + 3·prior_kategori) / (m + 3)
overdue_ratio = hari sejak beli kategori terakhir / interval
gain          = 0 jika r < 0,8; naik linear 0,8→2,0; 1 untuk 2,0–4,0; exp(−(r−4)/4) setelahnya
score         = affinity × gain   (affinity < 0,02 → 0)
S = 1         untuk 20% eligible teratas (tie-break HMAC)
```

`policy_version` = nama + hash konfigurasi, tercatat di setiap baris assignment.
Ini **hipotesis targeting**, bukan estimasi uplift.

## 4. Desain **[M]**

Semua kandidat memakai P(Z=1 | S) yang sama untuk setiap unit dalam strata yang sama,
sehingga estimator per strata (pooled lintas arm) valid untuk semuanya.

| Desain | P(Z=1\|S=1) | P(Z=1\|S=0) | Kegunaan |
|---|---|---|---|
| three_arm (A/B/C, q=0,2) | 0,40 | 0,067 | Hemat voucher; arm C = kondisi produksi |
| stratified 50/20 | 0,50 | 0,20 | Presisi delta_HL terbaik; voucher ~2× |
| hybrid (C 15% + stratified) | 0,575 | 0,17 | Uji operasional + presisi |
| optimal @ budget | hasil optimasi | hasil optimasi | Var(delta_HL) minimum untuk budget tetap |

Unit randomisasi: `household_id` **[governance]**. Assignment via HMAC-SHA256
(`experiment_id|arm`, `experiment_id|offer`), secret internal di `HP_HMAC_SECRET`.

## 5. Penawaran

SKU/kategori, diskon, kanal, waktu, masa berlaku identik untuk semua penerima **[M]**.
Voucher terikat account, sekali pakai, maksimal 2 unit. Sumber pendanaan dicatat.

## 6. Waktu

| Jendela | Durasi |
|---|---|
| Pre-period (kovariat CUPED) | 56 hari sebelum t0 |
| Treatment | 14 hari |
| Post-treatment | P75 interval kategori, dibulatkan ke minggu, 14–56 hari **[M]** |
| Primary outcome | Treatment + post |
| Interim (tahap 1) | 50% informasi **[M]** |

## 7. Outcome & estimand

- Y_i = Σ (net_sales − COGS + supplier funding terealisasi) **semua** transaksi account dalam
  outcome window. Account tanpa transaksi = 0. Diskon sudah di net_sales (tidak dihitung dua kali).
- K_i = biaya variabel per voucher di luar diskon **[M]**. Biaya pengembangan dan tim di business case, bukan di K.

```
tau_H        = E[Y | Z=1, S=1] − E[Y | Z=0, S=1]
tau_L        = E[Y | Z=1, S=0] − E[Y | Z=0, S=0]
PRIMARY      theta_H_net = tau_H − E[K | Z=1, S=1]
KEY SECOND.  delta_HL    = tau_H − tau_L
Turunan      Delta_targeting = (1 − p)·delta_HL,  Delta_eligible = q(1 − p)·delta_HL
```

## 8. Analisis

1. ITT berdasarkan assignment awal. Tidak ada filter berdasarkan exposure, klik, atau redemption.
2. Per strata: CUPED dengan θ_s = Cov(Y, X)/Var(X) di strata itu; selisih rata-rata Y_adj; SE Neyman.
3. Batas z O'Brien-Fleming: interim 2,797; final 1,977 (alpha 0,05 dua sisi).
4. Gatekeeping: delta_HL diuji confirmatory hanya jika batas bawah CI theta_H_net > 0.
5. Sensitivity (tidak menggantikan primary): tanpa CUPED, winsorized pada cap pre-registered **[M]**, bootstrap.
6. Deskriptif (tanpa klaim): efek per desil skor; Buy It Again × promo; hasil treatment vs post terpisah;
   ITT arm C vs B jika ada.
7. Balance check pre-period: |SMD| > 0,1 dilaporkan (CUPED menyesuaikan, tidak membatalkan randomisasi).

## 9. Keputusan (otomatis)

| Kondisi (CI 95% theta_H_net) | Keputusan | Tindakan mesin |
|---|---|---|
| Guardrail dilanggar | SUSPEND_GUARDRAIL | Hentikan, keluarkan kategori |
| Interim (cohort 1): batas bawah > 0 / batas atas < 0 / lainnya | Stop efikasi / stop harm / luncurkan cohort 2 | Otomatis |
| Batas bawah > 0, estimasi ≥ hurdle | SCALE_UP_CONTROLLED | Produksi + global holdout |
| Batas bawah > 0, estimasi < hurdle | REDESIGN_BELOW_HURDLE | Coba diskon/kategori lain |
| Batas atas < 0 | STOP_NEGATIVE | Keluarkan kategori |
| Mencakup 0, batas atas < hurdle + MEI [M] | STOP_NEGLIGIBLE | Keluarkan kategori |
| Mencakup 0, batas atas ≥ hurdle + MEI | UNDERPOWERED | Eksperimen baru terpisah (maks 1x) |

MEI (efek minimum yang berarti) = MDE theta_H rencana. Klaim keunggulan model hanya jika
gatekeeping mengizinkan dan batas bawah CI delta_HL > 0. Signifikan dengan CI lebih lebar dari
target memicu peringatan winner's curse di laporan.

## 10. Guardrail **[governance]**

| Guardrail | Ukuran | Aksi |
|---|---|---|
| Stockout SKU uji | Kenaikan porsi hari stockout store-SKU yang dijual, dibanding baseline 28 hari toko itu | Hentikan offer baru di toko tsb |
| Opt-out / complaint | Selisih Z=1 vs Z=0 melewati batas dan signifikan (batas bawah satu sisi 95% > 0) | Suspend |
| Margin floor | Margin offer < floor | Tidak diaktifkan |
| Frekuensi kontak | Pesan per account per minggu | Tahan pengiriman |

Pelanggaran tidak mengeluarkan account dari analisis ITT.

## 11. Logging (lihat `sql/postgres/02_engine_tables.sql`)

`experiment_assignment` (arm, S, skor, Z, probabilitas, policy_version) dan
`offer_exposure` (assigned → delivered → viewed → redeemed, terpisah). Transaksi POS adalah
sumber outcome dan tidak diduplikasi.

## 12. Persetujuan

Persetujuan manusia diberikan **sekali** pada `config/governance.json` (batas diskon, margin
floor, plafon liability, holdout, guardrail) dan pada dasar pemrosesan data (UU PDP). Setiap
siklus setelahnya diputuskan mesin dan tercatat; tim dapat mengaudit lewat `engine_state.json`
dan laporan per tanggal.
