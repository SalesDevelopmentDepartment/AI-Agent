from __future__ import annotations

CATALOG = [
    {"key": "assumed_max_category_lift", "group": "Gate detektabilitas", "label": "Asumsi kenaikan realistis kontribusi kategori",
     "type": "percent", "min": 0.05, "max": 2.0, "step": 0.05,
     "help": "Seberapa besar promo diasumsikan paling banyak menaikkan kontribusi kategori. Efek realistis = kontribusi kategori per member terpilih x angka ini. 100% berarti promo dianggap mampu menggandakan kontribusi kategori."},
    {"key": "min_plausible_effect_to_mde", "group": "Gate detektabilitas", "label": "Rasio minimum efek realistis / MDE",
     "type": "number", "min": 0.5, "max": 3.0, "step": 0.1,
     "help": "Kategori hanya diuji jika efek realistis setidaknya sebesar kelipatan ini dari efek terkecil yang bisa dideteksi eksperimen (MDE). 1,0 berarti efek realistis minimal sama dengan MDE."},
    {"key": "upper_bound_gate", "group": "Gate detektabilitas", "label": "Batasi efek realistis dengan batas atas voucher",
     "type": "boolean",
     "help": "Batas atas = efek per member target bila setiap member yang tadinya tidak akan membeli ternyata membeli satu kali dengan voucher ini, dihitung dari data. Bila aktif, efek realistis tidak boleh melebihi batas atas, sehingga voucher yang mustahil terbukti tidak diluncurkan."},
    {"key": "max_candidate_categories", "group": "Gate detektabilitas", "label": "Jumlah departemen kandidat",
     "type": "integer", "min": 3, "max": 99, "step": 1,
     "help": "Mesin hanya mengevaluasi N departemen dengan kontribusi member terbesar 12 bulan terakhir."},
    {"key": "allowed_discount_pct", "group": "Batas penawaran", "label": "Level diskon yang diizinkan (%)",
     "type": "list", "help": "Mesin memilih level terkecil yang tetap menjaga margin minimum."},
    {"key": "min_margin_after_discount", "group": "Batas penawaran", "label": "Margin minimum setelah diskon",
     "type": "percent", "min": 0.0, "max": 0.5, "step": 0.01,
     "help": "Margin setelah diskon = (margin - diskon) / (1 - diskon). Level diskon yang membuat margin di bawah angka ini tidak dipakai."},
    {"key": "max_units_per_voucher", "group": "Batas penawaran", "label": "Maksimum unit per voucher",
     "type": "integer", "min": 1, "max": 10, "step": 1, "help": "Membatasi pengurasan stok oleh satu pelanggan."},
    {"key": "max_discount_liability_per_cycle_rp", "group": "Batas penawaran", "label": "Plafon eksposur diskon per siklus (Rp)",
     "type": "nullable_number", "min": 0, "step": 1000000,
     "help": "Kosong = tanpa plafon. Eksposur = jumlah voucher x diskon x harga rata-rata x maksimum unit."},
    {"key": "required_net_return_per_account_rp", "group": "Ekonomi", "label": "Hurdle kontribusi bersih per member (Rp)",
     "type": "number", "min": 0, "step": 500,
     "help": "Scale-up hanya jika estimasi kontribusi bersih per member terpilih minimal sebesar ini. 0 = break-even."},
    {"key": "variable_cost_per_assigned_account_rp", "group": "Ekonomi", "label": "Biaya variabel per voucher (Rp)",
     "type": "number", "min": 0, "step": 100, "help": "Biaya di luar diskon untuk setiap penerima voucher."},
    {"key": "precision_tolerance", "group": "Ekonomi", "label": "Toleransi presisi",
     "type": "number", "min": 1.0, "max": 2.0, "step": 0.05,
     "help": "Target lebar CI = SE rencana x z x angka ini. Hasil signifikan dengan CI lebih lebar diberi peringatan winner's curse."},
    {"key": "min_identity_coverage_sales", "group": "Gate data", "label": "Coverage identitas minimum",
     "type": "percent", "min": 0.0, "max": 1.0, "step": 0.01, "help": "Porsi sales yang terhubung ke member."},
    {"key": "max_cogs_imputed_share", "group": "Gate data", "label": "Porsi COGS diimputasi maksimum",
     "type": "percent", "min": 0.0, "max": 0.5, "step": 0.01, "help": "Di atas angka ini mesin menolak berjalan karena kontribusi tidak andal."},
    {"key": "global_holdout_share", "group": "Produksi", "label": "Porsi global holdout",
     "type": "percent", "min": 0.0, "max": 0.3, "step": 0.01, "help": "Member terpilih yang sengaja tidak diberi offer saat produksi untuk mengukur efek jangka panjang."},
    {"key": "max_underpowered_retries", "group": "Produksi", "label": "Batas ulang eksperimen underpowered",
     "type": "integer", "min": 0, "max": 5, "step": 1, "help": "Setelah batas ini kategori dikeluarkan."},
    {"key": "exclude_ramadan_windows", "group": "Produksi", "label": "Hindari jendela Ramadan", "type": "boolean",
     "help": "Eksperimen tidak dijalankan jika outcome window beririsan dengan Ramadan."},
]


def coerce(key: str, value):
    spec = next((c for c in CATALOG if c["key"] == key), None)
    if spec is None:
        raise KeyError(f"Parameter tidak dikenal: {key}")
    t = spec["type"]
    if t == "boolean":
        return bool(value)
    if t == "list":
        items = value if isinstance(value, list) else str(value).replace(";", ",").split(",")
        return sorted({int(float(v)) for v in items if str(v).strip()})
    if t == "nullable_number" and value in (None, ""):
        return None
    v = int(float(value)) if t == "integer" else float(value)
    if "min" in spec and v < spec["min"]:
        raise ValueError(f"{spec['label']} minimal {spec['min']}")
    if "max" in spec and v > spec["max"]:
        raise ValueError(f"{spec['label']} maksimal {spec['max']}")
    return v


def apply_overrides(gov: dict, overrides: dict) -> dict:
    merged = dict(gov)
    for k, v in overrides.items():
        merged[k] = coerce(k, v)
    return merged
