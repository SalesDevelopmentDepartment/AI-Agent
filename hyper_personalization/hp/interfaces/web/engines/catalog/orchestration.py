from __future__ import annotations

from hp.interfaces.web.engines.catalog.builder import module

MODULES = [
    module(
        "contact", "CPL", "Contact Policy & Slot Eksperimen", "orchestration", 4, "partial",
        question="Berapa banyak pesan yang boleh diterima pelanggan, dan bagaimana beberapa eksperimen berjalan tanpa saling mencemari?",
        summary="Satu aksi utama per pelanggan per periode, frequency cap, dan slot eksperimen yang saling eksklusif.",
        metric="Opt-out & kontaminasi antareksperimen", channel="Semua kanal",
        inputs=["Kandidat aksi dari semua mesin", "Riwayat kontak", "Consent"],
        outputs=["Alokasi slot eksperimen", "Daftar kontak yang diizinkan"],
        flow=[("Slot", "Pelanggan dibagi ke slot eksklusif."), ("Cap", "Batas frekuensi per periode."), ("Prioritas", "Arbitrase sederhana.")],
        source=["Dokumen §8.3 frequency cap", "Kesepakatan: contact policy dan eksperimen paralel, Tahap 4"],
        built=["Ledger kontak dari setiap payload offer eksperimen dan produksi",
               "Satu aksi utama: anggota eksperimen aktif (kedua kelompok) tidak disentuh rollout produksi; penerima "
               "offer yang masih berlaku dan penerima rollout terakhir kebijakan produksi tidak masuk eksperimen baru",
               "Frequency cap per member per periode (governance contact_policy), diterapkan sebelum randomisasi "
               "sehingga eksperimen tetap tidak bias",
               "Slot eksperimen eksklusif berbasis HMAC, dialokasikan per eksperimen",
               "Pemantauan kontak per siklus di tab Pemantauan dan halaman modul",
               "Buku kontak dan kunci eksperimen lintas mesin: PRM dan WBK saling membaca sebelum memilih member",
               "Arbitrase PRM vs WBK sebelum randomisasi: member di irisan (kunjungan terakhir 30-60 hari) yang sudah "
               "melewati jarak kunjungan khasnya minimal 1,5x ke WBK, sisanya ke PRM (governance arbitration)",
               "Arbitrase lintas mesin berbasis nilai per segmen dari tabel efek (bobot alokasi per segmen)",
               "Analisis opt-out menurut frekuensi kontak lintas mesin (hp executive)"],
        pending=[],
        blocked=[
                 "Event opt-out dari App"],
        deps=["c360"],
    ),
    module(
        "nba", "NBA", "Next Best Action", "orchestration", 5, "partial",
        question="Dari semua aksi yang tersedia, tindakan mana yang terbaik untuk setiap member hari ini?",
        summary="Orkestrator yang memilih satu aksi utama per member berdasarkan bukti dari mesin-mesin lain, termasuk pilihan tanpa aksi.",
        metric="Nilai kebijakan vs aksi tunggal terbaik", channel="Semua kanal",
        inputs=["Efek per segmen dari setiap mesin", "Contact policy & frequency cap"],
        outputs=["Satu aksi utama per member", "Eksplorasi terkendali untuk pembelajaran"],
        flow=[("Kandidat aksi", "Aksi dari semua mesin, termasuk tanpa aksi."), ("Arbitrase", "Satu aksi per member per periode."),
              ("Eksplorasi", "Sebagian keputusan diacak dengan probabilitas tercatat."), ("Evaluasi", "Off-policy & holdout.")],
        source=["Dokumen §8.1–8.4", "Kesepakatan: Tahap 5, tabel efek segmen × aksi dari eksperimen"],
        built=["Alokasi satu mesin aksi per member aktif per periode (91 hari) secara acak berbobot (governance nba), "
               "berbasis HMAC sehingga stabil dan dapat diaudit",
               "Propensitas alokasi dicatat per eksperimen (nba_allocation.json) untuk evaluasi off-policy",
               "Member yang mulai menjauh tetap diatur arbitrase WBK; semua mesin aksi berjalan paralel tanpa slot",
               "Pemilihan berbasis nilai per segmen dari tabel efek (governance nba.mode = value), tetap dengan eksplorasi dan propensitas tercatat per member",
               "Evaluasi off-policy (IPS) kebijakan berbasis nilai vs kebijakan saat ini dari propensitas tercatat",
               "Antrean sesuai daya uji (governance nba.mode = queue, default): mesin mengambil member secukupnya agar "
               "ujinya dapat dibuktikan dengan margin, sisanya untuk mesin berikutnya sesuai urutan nba.queue",
               "NBO v2: tiap siklus mesin menyusun kebijakan per segmen (RFM atau tahap pelanggan) dari tabel efek "
               "eksperimen selesai semua mesin; aksi dengan nilai bersih tertinggi, atau tanpa aksi bila semua <= 0",
               "NBO tidur sampai >= nbo.min_programs mesin punya bukti per segmen dan batas bawah selisih nilai per "
               "member vs alokasi sekarang > 0; saat aktif menggantikan antrean, nbo.explore_share tetap diacak"],
        pending=[],
        blocked=[
                 "Hasil eksperimen nyata setelah pilot live"],
        deps=["contact", "promotion", "replenishment", "winback", "complement", "discovery", "loyalty"],
    ),
    module(
        "bandit", "BDT", "Eksplorasi Adaptif (Contextual Bandit)", "orchestration", 6, "deferred",
        question="Bisakah mesin menggeser porsi aksi ke yang lebih baik sambil tetap belajar?",
        summary="Thompson Sampling atau LinUCB untuk menyeimbangkan eksplorasi dan eksploitasi setelah NBA terbukti.",
        metric="Regret vs kebijakan tetap", channel="Semua kanal",
        inputs=["Log keputusan dengan probabilitas", "Feedback outcome yang andal"],
        outputs=["Kebijakan alokasi adaptif"],
        flow=[("Prior", "Dari hasil eksperimen."), ("Alokasi", "Porsi aksi diperbarui berkala."), ("Pengaman", "Guardrail dan batas eksplorasi.")],
        source=["Dokumen §5.3, §11.3", "Kesepakatan: bandit ditunda sampai baseline eksperimen dan guardrail matang"],
        trigger="NBA mengalahkan aksi tunggal, variasi aksi layak, feedback andal, dan guardrail berjalan.",
        built=[
               "Thompson sampling untuk bobot alokasi NBA dengan porsi minimum dan langkah perubahan dibatasi (governance nba.mode = adaptive)"],
        pending=[],
        blocked=[
                 "Hasil eksperimen nyata setelah pilot live"],
        deps=["nba", "guardrail"],
    ),
    module(
        "offer_opt", "OPT", "Optimasi Offer (MILP)", "orchestration", 6, "deferred",
        question="Kombinasi pelanggan, SKU, diskon, dan budget mana yang memaksimalkan nilai dalam semua batas?",
        summary="Optimasi berkendala untuk alokasi offer di bawah batas margin, stok, budget, dan frequency cap.",
        metric="Nilai teralokasi vs heuristik", channel="Semua kanal",
        inputs=["Estimasi efek per aksi", "Batas governance", "Stok & budget"],
        outputs=["Alokasi offer optimal per siklus"],
        flow=[("Objective", "Nilai bersih yang diharapkan."), ("Batas", "Margin, stok, budget, cap."), ("Solusi", "MILP dibanding heuristik.")],
        source=["Dokumen §5.3 offer optimization", "Kesepakatan: MILP ditunda"],
        trigger="Estimasi efek per aksi cukup andal dan heuristik terbukti meninggalkan nilai.",
        built=[
               "Optimasi diskon per segmen dalam plafon anggaran (knapsack pilihan ganda, dibanding heuristik)"],
        pending=[],
        blocked=[
                 "Hasil eksperimen nyata setelah pilot live"],
        deps=["nba", "uplift"],
    ),
]
