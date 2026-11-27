# PEPITO Hyper-Personalization Engine

Mesin keputusan untuk personalisasi promosi retail. **Mesin memutuskan, tim mengeksekusi.**
Setiap hari mesin membaca data, memilih tindakan, mengevaluasi hasil, lalu menulis paket
tindakan untuk setiap tim. Manusia hanya menetapkan batas kebijakan sekali
(`config/governance.json`). Semua keputusan desain dan model ada di
[docs/00_decision_log.md](docs/00_decision_log.md).

Lingkungan Python dikelola dengan [uv](https://docs.astral.sh/uv/): Python 3.12 (`.python-version`) dan versi
dependensi yang terkunci di `uv.lock`. Persiapan sekali: `winget install astral-sh.uv`, lalu `uv sync` dari folder
proyek. Semua perintah dijalankan dengan `uv run`, sehingga lingkungan selalu sama dengan lock file.

## Siklus mesin

```
IDLE ──plan──> gate data? kategori layak? Ramadan?  ──NO_GO/POSTPONE──> cek ulang otomatis
  │                         │ GO
  │                         v
  │        LAUNCH cohort 1 (targeting dibekukan, assignment HMAC, paket per tim)
  │                         │ outcome window selesai
  │                         v
  │        EVALUATE interim ── konklusif ──┐
  │                         │ belum        │
  │                         v              │
  │        LAUNCH cohort 2 → EVALUATE final┤
  │                                        v
  └──────────── DECISION: SCALE_UP → produksi + holdout 10% (rollout tiap 14 hari)
                          REDESIGN / STOP / UNDERPOWERED → pilih eksperimen berikutnya
```

## Menjalankan

```
uv sync                          # sekali, dan setiap kali uv.lock berubah
uv run pytest -q                 # termasuk tes arsitektur
uv run hp demo                   # simulasi mesin 7 bulan pada data sintetis -> outputs/engine_demo/

# Produksi: jadwalkan harian
set HP_HMAC_SECRET=<secret dari vault internal>
uv run hp run --data D:/pepito_extract --as-of 2026-12-01 --state D:/pepito_engine
```

## Platform UI: Decision Intelligence

Satu alamat untuk semua mesin keputusan. Setiap mesin adalah plugin (`hp/interfaces/web/engines/`) dengan API
sendiri di `/api/engines/<id>/...` dan modul tampilan sendiri di `static/js/engines/<id>/`.

```
set HP_PG_HOST=192.168.86.51
set HP_PG_DB=PEPI_AI
set HP_PG_USER=sdd_pepito
set HP_PG_PASS=<password>
uv run hp ui --assume-app-consent
```

Buka `http://127.0.0.1:8765`. Platform memuat data dan menghitung rencana di latar belakang (±2–3 menit sekali saat
dinyalakan); setelah itu setiap halaman dan simulasi terbuka dalam hitungan detik.

| Bagian | Isi |
|---|---|
| Beranda platform | Portofolio semua mesin, status, rekomendasi terbaru, siklus keputusan bersama, roadmap |
| Mesin promosi · Ringkasan | Rekomendasi, KPI, diagram alur keputusan interaktif, sensitivitas keputusan, hal yang menunggu keputusan manajemen |
| Data & kualitas · Audiens | Alur data menuju mesin, gate kualitas, corong audiens, logika targeting |
| Evaluasi kategori | Efek realistis vs efek terdeteksi per departemen; rincian perhitungan langkah demi langkah di panel samping |
| Simulasi governance | Pratinjau instan dua parameter utama, perhitungan ulang penuh, perbandingan, simpan dengan alasan dan riwayat |
| Keputusan & eksekusi | Memo keputusan, parameter penilaian beserta asalnya, paket tindakan per tim, aturan keputusan |
| Pemantauan | Guardrail, funnel exposure, fairness dan coverage, registry dengan model card, holdout, dan drift dari state mesin; ringkasannya juga muncul di halaman modul GRD, EXL, FAI, MLO, HLD |
| Riwayat | Log keputusan dan isi setiap folder hasil (file berisi ID member tidak ditampilkan) |
| Mode presentasi | Slide layar penuh alur mesin dengan angka aktual (`#/engine/promotion/presentasi`, navigasi ← →, Esc) |
| Peta program | 41 modul dalam 6 lapisan (dokumen strategi + kesepakatan), status sesuai kondisi kode, roadmap Tahap 1–6 dengan kriteria selesai; tiap modul punya halaman: alur, data, keluaran, yang sudah dibangun, yang tersisa, pemicu, dependensi, dan dasar |
| Aktivitas tim | Modul yang sedang dikerjakan, penanggung jawab, kontributor, commit dan pull request per modul, dibaca langsung dari git |

UI hanya membaca database (cukup user read-only), hanya menampilkan agregat, dan secara default hanya dapat diakses
dari komputer yang menjalankannya.

Akses tim di jaringan kantor:

```
.\scripts\setup_ui_server.ps1         # sekali: salinan repo khusus server di ..\AI-Agent-UI
.\scripts\ui_lan.ps1 -SetupFirewall    # sekali, PowerShell sebagai Administrator
& "..\..\AI-Agent-UI\hyper_personalization\scripts\ui_lan.ps1"   # setiap kali menyalakan UI bersama
```

UI bersama selalu dijalankan dari salinan server, bukan dari salinan tempat bekerja, agar UI tetap mengikuti
`main` saat developer berpindah branch.

Skrip menarik `main` terbaru, meminta kredensial yang belum ada di environment, membuka UI di `0.0.0.0`, dan
menampilkan alamat yang dibagikan ke tim. Firewall hanya dibuka untuk subnet lokal (ubah dengan
`-RemoteAddress "192.168.85.0/24,192.168.86.0/24"`). Komputer lain mendapat mode hanya-lihat: semua halaman dan
simulasi dapat dibuka, tetapi perubahan governance hanya dapat disimpan dari komputer server atau IP yang
terdaftar sebagai anggota tim di `config/team.json` (lihat onboarding developer).
Mode tanpa database: `uv run hp ui --source synthetic`.
Alur kerja tim, branch per modul, dan cara UI ter-update: [docs/06_alur_kerja_tim.md](docs/06_alur_kerja_tim.md).
Ruang lingkup program, roadmap, dan pembagian kerja: [docs/program/README.md](docs/program/README.md).
Developer baru: [docs/07_onboarding_developer.md](docs/07_onboarding_developer.md). Aturan commit: [docs/08_aturan_commit.md](docs/08_aturan_commit.md).

## Yang ditulis mesin (per tanggal di folder state)

| File | Untuk | Isi |
|---|---|---|
| `management__summary.md` | Manajemen | Keputusan, alasan, tindakan per tim |
| `app_team__offer_payload_RESTRICTED.csv` | App team | Voucher per account: kategori, diskon, maks unit, masa berlaku |
| `app_team__buy_it_again_RESTRICTED.csv` | App team | Top-10 Buy It Again per account |
| `store_ops__stock_plan.csv` | Store Ops | Voucher per toko, kebutuhan stok tambahan maksimum |
| `finance__exposure.json` | Finance | Eksposur diskon maksimum, tanggal evaluasi |
| `data_science__category_candidates.csv` | Audit | Alasan memilih/menolak setiap kategori |
| `data_science__evaluation_report.md` | Audit | Estimand, CI, gatekeeping, sensitivity |
| `experiment_assignment.csv` | Audit | Assignment (pseudonym), probabilitas, versi policy |
| `engine_state.json` | Audit | Seluruh riwayat keputusan |

File `*_RESTRICTED` berisi account_id internal dan hanya untuk sistem eksekusi.

## Arsitektur kode (Clean Architecture + DDD)

```
hp/
├── domain/              aturan bisnis murni, tanpa IO
│   ├── customer/        features (RFM, interval, afinitas), segmentation
│   ├── experiment/      randomization, estimation, sequential, decision, power
│   ├── targeting/       policy (eligibility, skor, seleksi S)
│   ├── offer/           payloads (voucher, rencana stok)
│   ├── planning/        rules (ekonomi kategori, pemilihan desain)
│   ├── readiness/       gates (gate data go/no-go)
│   ├── recommendation/  buy_it_again
│   ├── guardrails/      rules
│   ├── sales/           transactions (skema kanonik, contribution)
│   ├── engine/          state
│   └── shared/          calendar (Ramadan / Idul Fitri)
├── application/         use case & port
│   ├── ports.py         EngineStorage, MemberSource, MemberSink
│   ├── decision_engine.py, planning_service.py, dataset_service.py
│   ├── action_pack_service.py, member_sync_service.py, readiness_service.py
│   └── reports/         evaluation, power, readiness
├── infrastructure/      adapter IO
│   ├── db/              connections (SQL Server, PostgreSQL), member_repository
│   ├── persistence/     csv_dataset, file_engine_storage
│   ├── config/  security/  synthetic/
└── interfaces/cli/      composition root & perintah CLI
```

Aturan dependensi dijaga otomatis oleh `tests/test_architecture.py`:

- `domain` tidak mengimpor layer lain.
- `application` hanya bergantung pada `domain` dan port.
- `infrastructure` mengimplementasikan port.
- Tidak ada file kode yang lebih dari 500 baris.

Perintah audit manual (`phase0`, `target`, `power`, `assign`, `outcomes`, `evaluate`, `bia`,
`demo-tools`) tetap tersedia untuk memeriksa langkah mesin.

## Belum ada (sengaja)

Uplift individual, bandit, optimasi MILP, deep learning, LLM. Ditambahkan hanya setelah
mesin membuktikan nilai dan baseline terkalahkan.
