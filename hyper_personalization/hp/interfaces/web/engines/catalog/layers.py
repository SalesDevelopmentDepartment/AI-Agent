from __future__ import annotations

LAYERS = [
    {"id": "data", "name": "Fondasi Data & Intelligence", "ref": "Dokumen §3–5",
     "desc": "Memahami pelanggan dan produk. Model di lapisan ini menghasilkan skor, bukan keputusan."},
    {"id": "action", "name": "Mesin Aksi", "ref": "Dokumen §2, §8.1",
     "desc": "Setiap mesin memutuskan satu jenis tindakan dan wajib membuktikan nilainya lewat eksperimen sebelum masuk produksi."},
    {"id": "orchestration", "name": "Orkestrasi Keputusan", "ref": "Dokumen §8",
     "desc": "Memilih satu tindakan terbaik per pelanggan dari semua mesin aksi, termasuk pilihan untuk tidak melakukan apa pun."},
    {"id": "experience", "name": "Pengalaman Pelanggan", "ref": "Dokumen §2.4, §2.8, §2.9, §6",
     "desc": "Titik sentuh tempat keputusan mesin sampai ke pelanggan dan exposure-nya tercatat."},
    {"id": "insight", "name": "Insight Fungsi Bisnis", "ref": "Dokumen §2.10–2.11",
     "desc": "Keluaran agregat untuk tim yang tidak berhadapan langsung dengan pelanggan."},
    {"id": "assurance", "name": "Pembelajaran & Assurance", "ref": "Dokumen §9–10",
     "desc": "Menjamin keputusan mesin benar, aman, adil, dan dapat diaudit."},
]

STATUSES = [
    {"id": "shadow", "label": "Aktif · shadow"},
    {"id": "built", "label": "Sudah dibangun"},
    {"id": "partial", "label": "Sebagian dibangun"},
    {"id": "planned", "label": "Direncanakan"},
    {"id": "deferred", "label": "Ditunda sampai ada pemicu"},
]

PHASES = [
    {"no": 1, "name": "Keandalan mesin", "state": "partial",
     "focus": "Exposure, guardrail, global holdout, fairness, keandalan operasi, registry policy.",
     "exit": "Skenario rusak di simulasi (stockout, delivery gagal, data terlambat, efek negatif) terdeteksi dan ditangani mesin, serta tercakup tes."},
    {"no": 2, "name": "Data nyata & shadow", "state": "now",
     "focus": "Ekstrak harian, gate data nyata, backtest baseline, shadow mode, integrasi App.",
     "exit": "Gate lolos, baseline mengalahkan pembandingnya, shadow berjalan beberapa minggu tanpa error atau pelanggaran governance, integrasi App teruji."},
    {"no": 3, "name": "Pilot live voucher", "state": "next",
     "focus": "Siklus plan, cohort 1, interim, cohort 2, keputusan. Buy It Again live di semua kelompok.",
     "exit": "Satu siklus selesai dengan keputusan yang valid secara statistik, apa pun hasilnya, dengan exposure tercatat dan tanpa kontaminasi."},
    {"no": 4, "name": "Multi-aksi", "state": "",
     "focus": "Action catalog, pengingat, win-back, pelengkap, discovery, poin loyalty, contact policy, eksperimen paralel.",
     "exit": "Setiap aksi baru punya minimal satu eksperimen selesai dengan keputusan valid, dan contact policy tidak menaikkan opt-out."},
    {"no": 5, "name": "Next Best Action", "state": "",
     "focus": "Tabel efek segmen × aksi, eksplorasi terkendali, off-policy evaluation, uplift bila mengalahkan tabel segmen.",
     "exit": "Dalam eksperimen, kebijakan NBA mengalahkan kebijakan satu-aksi terbaik dari Tahap 4."},
    {"no": 6, "name": "Perluasan", "state": "",
     "focus": "Bundle, waktu & kanal, promo supplier, journey, toko, model kompleks. LLM paling akhir.",
     "exit": "Setiap tambahan mengalahkan baseline yang lebih sederhana dan dapat dioperasikan tim internal."},
]
