from __future__ import annotations

from hp.domain.simulation.response import odds_lift

STRATEGY_LABELS = {
    "tanpa_promo": "Tanpa promo",
    "massal": "Promo massal ke semua member eligible",
    "acak": "Promo ke member acak (jumlah sama dengan target mesin)",
    "target_tanpa_uji": "Promo bertarget langsung tanpa uji",
    "mesin": "Mesin: uji dulu, scale bila terbukti, stop bila tidak",
}
DECISION_LABELS = {
    "SCALE_UP_CONTROLLED": "scale-up", "STOP_NEGATIVE": "stop (rugi)", "STOP_NEGLIGIBLE": "stop (efek kecil)",
    "UNDERPOWERED": "belum cukup bukti", "REDESIGN_BELOW_HURDLE": "redesign",
}
PARAM_LABELS = {
    "slope_multiplier": "Pengali respons hasil kalibrasi", "view_rate": "Member yang melihat voucher", "pos_view_rate": "Member tanpa app yang melihat voucher kasir",
    "delivery_failure_rate": "Voucher gagal terkirim", "redeem_if_buying": "Pembeli rutin yang memakai voucher",
    "new_trip_share": "Pembelian tambahan yang berupa kunjungan baru", "pull_forward_share": "Pembelian yang hanya dimajukan",
}


def rp(v: float) -> str:
    sign = "-" if v < 0 else ""
    v = abs(v)
    if v >= 1e9:
        return f"{sign}Rp{v / 1e9:,.2f} M"
    if v >= 1e6:
        return f"{sign}Rp{v / 1e6:,.1f} jt"
    return f"{sign}Rp{v:,.0f}"


def _pct(v) -> str:
    return "-" if v is None else f"{v:.0%}"


def mde_mean(result: dict) -> float | None:
    v = [r["effect_rp"] for d in result.get("detection", []) for r in d["rows"] if r["multiple"] == 1.0]
    return sum(v) / len(v) if v else None


def upper_bound(result: dict) -> list[str]:
    sc = next((s for s in result["scenarios"].values() if s["params"].get("max_conversion")), None)
    mde = mde_mean(result)
    if sc is None or not sc["aggregate"].get("n") or not mde:
        return []
    top = sc["aggregate"]["true_theta_mean"]
    out = [f"**Batas atas efek voucher.** Bila setiap member yang melihat voucher dan tadinya tidak akan membeli "
           f"ternyata membeli, efek per member target hanya {rp(top)}. Efek terkecil yang dapat dibuktikan eksperimen "
           f"(MDE) rata-rata {rp(mde)}, jadi batas atas ini {top / mde:.0%} dari MDE."]
    if top < mde:
        out.append("Voucher dengan nilai seperti ini tidak dapat terbukti menguntungkan lewat eksperimen, berapa pun "
                   "respons member, sehingga mesin selalu berhenti. Bila efek sebenarnya mendekati skenario dasar, "
                   "berhenti mencegah kerugian. Bila efek sebenarnya mendekati batas atas, berhenti melewatkan "
                   "keuntungan kecil yang tidak dapat dibuktikan. Untuk membedakan keduanya dengan bukti, penawarannya "
                   "yang perlu diperkuat (nilai voucher, cakupan kategori, atau jumlah penerima), bukan aturan "
                   "keputusan mesin.")
    return out


def gate_summary(result: dict) -> list[str]:
    gates = [s["gate"] for s in result["starts"] if s.get("status") == "GO" and s.get("gate")]
    if not gates:
        return []
    blocked = [g for g in gates if not g["pass"]]
    alt = sorted({g["alternative"] for g in blocked if g.get("alternative")})
    out = [f"**Gate batas atas di perencana.** Pada {len(blocked)} dari {len(gates)} titik mulai, batas atas voucher "
           f"yang dipilih berada di bawah MDE, sehingga mesin dengan gate ini tidak meluncurkannya sama sekali dan biaya "
           f"uji menjadi nol."]
    if alt:
        out.append(f"Pada sebagian titik itu mesin akan beralih ke kandidat lain yang masih mungkin terbukti: {', '.join(alt)}.")
    out.append("Hasil strategi di bawah tetap menguji voucher tersebut, untuk menunjukkan bahwa aturan keputusan "
               "sekuensial juga menghentikannya bila tetap diluncurkan.")
    return out


def _gate_cell(s: dict) -> str:
    g = s.get("gate")
    if not g:
        return "-"
    ratio = f"{g['upper_bound_ratio']:.2f}x MDE"
    return f"lolos ({ratio})" if g["pass"] else f"ditolak ({ratio})"


def _headline(name: str, label: str, a: dict, stress: bool = False) -> str:
    s = a["strategies"]
    m, mass, tgt = s["mesin"], s["massal"], s["target_tanpa_uji"]
    scale = a["decisions"].get("SCALE_UP_CONTROLLED", 0.0)
    verdict = "menguntungkan" if a["true_theta_mean"] > 0 else "merugikan"
    tag = " (uji batas, bukan perkiraan)" if stress else ""
    return (f"- **{label}**{tag}: promosi yang dipilih sebenarnya {verdict} ({rp(a['true_theta_mean'])} per member target). "
            f"Mesin memutuskan scale-up pada {scale:.0%} simulasi. Hasil sepanjang horizon: mesin {rp(m['mean'])}, "
            f"promo massal {rp(mass['mean'])}, promo bertarget tanpa uji {rp(tgt['mean'])}.")


def _detection(rows: list[dict], h: str = "##") -> list[str]:
    if not rows:
        return []
    out = [f"{h} Uji deteksi pada data nyata", "",
           "Kelompok penerima diacak ulang pada transaksi nyata, lalu efek yang besarnya diketahui ditambahkan ke "
           "member target penerima. Efek nol mengukur alarm palsu; efek sebesar MDE mengukur daya deteksi.", "",
           "| Mulai | Kategori | Efek ditambahkan per member | Mesin scale | Mesin stop |", "|---|---|---|---|---|"]
    for d in rows:
        for r in d["rows"]:
            label = "nol" if r["multiple"] == 0 else f"{r['multiple']:g}x MDE ({rp(r['effect_rp'])})"
            out.append(f"| {d['t0']} | {d['category']} | {label} | {r['scale']:.0%} | {r['stop']:.0%} |")
    return out


def _program(result: dict, h: str) -> list[str]:
    sub = h + "#"
    out = [f"{h} Ringkasan", ""]
    for name, sc in result["scenarios"].items():
        if sc["aggregate"].get("n"):
            out.append(_headline(name, sc["label"], sc["aggregate"], bool(sc["params"].get("stress"))))
    ub = upper_bound(result)
    if ub:
        out += [""] + ub
    gs = gate_summary(result)
    if gs:
        out += [""] + gs
    if not any(sc["aggregate"].get("n") for sc in result["scenarios"].values()):
        out.append("- Tidak ada titik mulai yang lolos rencana mesin, sehingga mesin tidak meluncurkan eksperimen. "
                   "Alasannya ada di tabel titik mulai.")
    out += ["", f"{h} Hasil per strategi (kontribusi bersih tambahan, horizon penuh)", ""]
    for name, sc in result["scenarios"].items():
        a = sc["aggregate"]
        if not a.get("n"):
            continue
        out += [f"{sub} {sc['label']}", "", "| Strategi | Rata-rata | Rentang 90% | Peluang rugi | Diskon keluar |",
                "|---|---|---|---|---|"]
        for s, label in STRATEGY_LABELS.items():
            v = a["strategies"][s]
            out.append(f"| {label} | {rp(v['mean'])} | {rp(v['p05'])} s.d. {rp(v['p95'])} | {v['prob_loss']:.0%} | "
                       f"{rp(v['discount'])} |")
        out.append("")
    out += [f"{h} Ketepatan keputusan mesin", "",
            "| Skenario | Efek sebenarnya per member target | Layak scale | Scale saat layak | Merugikan | "
            "Scale saat merugikan | Keputusan |", "|---|---|---|---|---|---|---|"]
    for name, sc in result["scenarios"].items():
        a = sc["aggregate"]
        if not a.get("n"):
            continue
        dec = ", ".join(f"{DECISION_LABELS.get(k, k)} {v:.0%}" for k, v in sorted(a["decisions"].items(), key=lambda x: -x[1]))
        out.append(f"| {sc['label']} | {rp(a['true_theta_mean'])} | {a['share_worth_scaling']:.0%} | "
                   f"{_pct(a['scale_when_worth'])} | {a['share_harmful']:.0%} | {_pct(a['scale_when_harmful'])} | {dec} |")
    out += ["", "Layak scale: efek sebenarnya minimal sebesar efek terkecil yang direncanakan dapat dideteksi (MDE). "
            "Scale saat merugikan adalah kesalahan yang membakar anggaran; angka ini harus mendekati nol. Efek di antara "
            "nol dan MDE terlalu kecil untuk dibuktikan, sehingga mesin wajar berhenti.", ""]
    out += _detection(result.get("detection", []), h)
    out += ["",
            f"{h} Titik mulai yang diuji", "",
            "| Mulai | Kategori | Diskon | Desain | Member eligible | Target | Gate batas atas | Keterangan |",
            "|---|---|---|---|---|---|---|---|"]
    for s in result["starts"]:
        if s["status"] == "GO":
            note = "dua tahap" if s["covers_stage2"] else "tahap 1 saja (data belum cukup)"
            out.append(f"| {s['t0']} | {s['category']} | {s['discount_pct']}% | {s['design']} | {s['n_eligible']:,} | "
                       f"{s['n_target']:,} | {_gate_cell(s)} | {note} |")
        else:
            out.append(f"| {s['t0']} | - | - | - | - | - | - | {s['status']}: {'; '.join(s.get('reasons', []))} |")
    return out


EXTRA_TITLES = {
    "complement": ("Mesin pelengkap (CMP)", "Voucher kategori pelengkap untuk member yang rutin membeli kategori jangkar "
                   "tetapi jarang membeli pelengkapnya. Aturan keputusan dan strategi pembanding sama dengan PRM."),
    "discovery": ("Mesin discovery (DSC)", "Voucher kategori baru yang mirip dengan kebiasaan belanja member, untuk "
                  "member yang belum pernah membeli kategori itu. Aturan keputusan dan strategi pembanding sama dengan "
                  "PRM."),
    "bundle": ("Mesin bundle (BND)", "Diskon kategori pelengkap yang hanya berlaku bila dibeli bersama kategori jangkar."),
    "replenishment": ("Mesin pengingat beli ulang (RPL)", "Pengingat tanpa diskon saat member mendekati jadwal beli."),
    "loyalty": ("Mesin poin loyalty (LOY)", "Poin, bukan diskon, untuk kategori yang rutin dibeli."),
}


def render(result: dict) -> str:
    wb = result.get("winback")
    out = ["# Pembuktian mesin hyper-personalization melalui simulasi", "",
           "> **SIMULASI.** Angka di laporan ini bukan hasil kampanye nyata. Transaksi member diambil dari data nyata; "
           "respons member terhadap voucher direkayasa oleh model simulasi yang dikalibrasi dari promo historis.", "",
           f"Data sampai {result['data_through']}. {result['seeds']} pengulangan per titik mulai per skenario, "
           f"horizon {result['horizon_days']} hari.", "",
           "Yang dibuktikan: dengan asumsi perilaku member yang sama, keputusan mesin dibandingkan dengan cara promosi "
           "lain. Yang tidak dibuktikan: besar efek promosi yang sebenarnya, karena itu hanya bisa diukur lewat kampanye "
           "nyata.", ""]
    if wb:
        out += ["Laporan ini mencakup dua mesin aksi: promosi kategori personal (PRM) dan win-back untuk member yang "
                "mulai menjauh (WBK). Keduanya memakai aturan keputusan yang sama.", "",
                "## Mesin promosi kategori (PRM)", ""] + _program(result, "###")
        out += ["", "## Mesin win-back (WBK)", "",
                "Voucher belanja semua kategori untuk member yang sudah melewati jarak kunjungan khasnya. Strategi "
                "pembanding memakai populasi yang sama: promo massal ke semua member yang mulai menjauh, promo acak, "
                "dan target mesin tanpa uji.", ""] + _program(wb, "###")
    else:
        out += _program(result, "##")
    for name, res in (result.get("programs") or {}).items():
        title, desc = EXTRA_TITLES.get(name, (name, ""))
        out += ["", f"## {title}", "", desc, ""] + _program(res, "###")
    cal = result["calibration"]
    out += ["", "## Kalibrasi respons dari promo historis", "", f"Metode: {cal['method']}. "
            f"Kemiringan gabungan {cal['pooled_slope']:.2f} dari {cal['pooled_cells']:,} sel toko-minggu-kategori"
            + (" (data kurang, memakai nilai bawaan)." if cal.get("pooled_from_default") else "."), "",
            "| Kategori | Sel | Kemiringan | Lift peluang beli pada diskon 5% / 10% / 15% |", "|---|---|---|---|"]
    used = {s["category"] for s in result["starts"] if s["status"] == "GO"}
    for c, v in sorted(cal["categories"].items()):
        if c in used:
            lifts = " / ".join(f"{odds_lift(v['slope'], d, 1.0):.2f}x" for d in (5, 10, 15))
            out.append(f"| {c} | {v['cells']:,} | {v['slope']:.2f} | {lifts} |")
    if wb:
        out += ["", f"Win-back memakai kemiringan gabungan ({cal['pooled_slope']:.2f}) karena vouchernya tidak terikat "
                "kategori. Kalibrasi ini diukur dari promo kategori, sehingga respons member yang mulai menjauh terhadap "
                "voucher belanja adalah asumsi terbesar di bagian WBK."]
    out += ["", "## Asumsi per skenario", "", "| Asumsi | " + " | ".join(sc["label"] for sc in result["scenarios"].values())
            + " |", "|---|" + "---|" * len(result["scenarios"])]
    for k, label in PARAM_LABELS.items():
        if any(k not in sc["params"] for sc in result["scenarios"].values()):
            continue
        cells = []
        for sc in result["scenarios"].values():
            x = sc["params"][k]
            if k == "slope_multiplier":
                cells.append("semua terdorong" if sc["params"].get("max_conversion") else f"{x:.1f}x")
            else:
                cells.append(f"{x:.0%}")
        out.append(f"| {label} | " + " | ".join(cells) + " |")
    out += ["", "## Cara membaca dan batasan", "",
            "- Member yang tetap akan membeli tanpa voucher ditentukan dari transaksi nyata mereka. Voucher untuk member "
            "ini adalah subsidi: biaya tanpa tambahan penjualan.",
            "- Pembelian tambahan hanya terjadi pada member yang tidak membeli di data nyata, dengan peluang dari "
            "kalibrasi promo historis dan frekuensi belanja member itu sendiri.",
            "- Nilai produksi diasumsikan sama tiap siklus selama horizon; mesin yang berhenti dianggap tidak "
            "menghasilkan apa-apa sesudahnya (konservatif, karena mesin sebenarnya mencoba kategori lain).",
            "- Keputusan mesin memakai aturan statistik yang sama dengan produksi: dua tahap O'Brien-Fleming, CUPED, "
            "dan hurdle dari governance.", "- Hasil nyata bisa berbeda. Simulasi menunjukkan bahwa mesin melindungi "
            "anggaran saat promosi tidak efektif dan menangkap nilai saat promosi efektif."]
    return "\n".join(out) + "\n"
