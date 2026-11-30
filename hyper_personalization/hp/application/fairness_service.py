from __future__ import annotations

import pandas as pd

from hp.domain.fairness.benefit import flag_harm, group_effects, heterogeneity
from hp.domain.fairness.metrics import access_table, coverage_table, flag_disparities

DIMENSIONS = {"region": "Region", "store_type": "Format toko", "tenure_band": "Masa menjadi member",
              "spend_tier": "Kuartil belanja 12 bulan"}


def attributes(accounts: pd.DataFrame, stores: pd.DataFrame | None, profile: pd.DataFrame, as_of) -> pd.DataFrame:
    a = accounts[["account_id", "home_store_id", "join_date"]].copy()
    a["account_id"] = a["account_id"].astype(str)
    a["home_store_id"] = a["home_store_id"].astype(str)
    if stores is not None and len(stores):
        s = stores[["store_id", "region", "store_type"]].copy()
        s["store_id"] = s["store_id"].astype(str)
        a = a.merge(s, left_on="home_store_id", right_on="store_id", how="left").drop(columns=["store_id"])
    days = (pd.Timestamp(as_of) - pd.to_datetime(a["join_date"], errors="coerce")).dt.days
    a["tenure_band"] = pd.cut(days, [-1, 365, 3 * 365, 10 ** 6], labels=["< 1 tahun", "1-3 tahun", "> 3 tahun"]).astype(str)
    sales = profile.set_index(profile["account_id"].astype(str))["sales_365"]
    spend = a["account_id"].map(sales).fillna(0.0)
    a["spend_tier"] = pd.qcut(spend.rank(method="first"), 4, labels=["Q1 terendah", "Q2", "Q3", "Q4 tertinggi"]).astype(str)
    return a


def report(attrs: pd.DataFrame, eligible_ids, recipient_ids, discount_pct: float, face_value: float,
           thresholds: dict) -> dict:
    f = attrs.copy()
    f["eligible"] = f["account_id"].isin(set(map(str, eligible_ids)))
    f["recipient"] = f["account_id"].isin(set(map(str, recipient_ids))) & f["eligible"]
    f["discount_pct"] = float(discount_pct)
    f["face_value"] = float(face_value)
    n_el = int(f["eligible"].sum())
    overall = float(f.loc[f["eligible"], "recipient"].mean()) if n_el else 0.0
    min_ratio = float(thresholds.get("min_access_ratio", 0.8))
    min_size = int(thresholds.get("min_group_size", 100))
    rows, flags = [], []
    for col, label in DIMENSIONS.items():
        if col not in f.columns or f[col].isna().all():
            continue
        t = flag_disparities(access_table(f, col), overall, min_ratio, min_size)
        c = coverage_table(f, col)
        t = t.merge(c[["group", "n_members", "coverage_rate"]], on="group", how="left")
        t.insert(0, "dimension", label)
        rows.append(t)
        flags += [f"{label} '{r.group}': akses {r.access_rate:.1%} vs keseluruhan {overall:.1%} "
                  f"(rasio {r.access_ratio:.2f}, {int(r.n_eligible):,} member eligible)"
                  for r in t[t["flagged"]].itertuples()]
    table = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    depths = f.loc[f["recipient"], "discount_pct"].unique()
    return {"overall_access_rate": overall, "n_eligible": n_el, "n_recipient": int(f["recipient"].sum()),
            "min_access_ratio": min_ratio, "min_group_size": min_size, "flags": flags,
            "uniform_discount_depth": bool(len(depths) <= 1), "table": table}


def summary_lines(r: dict) -> list[str]:
    lines = [f"- Akses keseluruhan: {r['n_recipient']:,} penerima dari {r['n_eligible']:,} member eligible "
             f"({r['overall_access_rate']:.1%}).",
             f"- Kedalaman diskon {'sama untuk semua penerima' if r['uniform_discount_depth'] else 'BERBEDA antar penerima'}; "
             "harga dasar tidak dipersonalisasi.",
             f"- Batas: akses kelompok minimal {r['min_access_ratio']:.0%} dari keseluruhan, untuk kelompok "
             f"minimal {r['min_group_size']:,} member, dan selisihnya signifikan (CI 95%)."]
    if r["flags"]:
        lines.append("- **Peringatan ketimpangan** untuk ditinjau pemilik governance:")
        lines += [f"  - {x}" for x in r["flags"]]
    else:
        lines.append("- Tidak ada kelompok dengan ketimpangan akses yang melewati batas.")
    lines.append("- Coverage (siapa yang dapat dijangkau) dilaporkan terpisah di `data_science__fairness.csv` "
                 "dan bukan ukuran fairness.")
    return lines


def benefit_report(attrs: pd.DataFrame, outcomes: pd.DataFrame, thresholds: dict) -> dict:
    f = outcomes.merge(attrs, on="account_id", how="left")
    min_size = int(thresholds.get("min_group_size", 100))
    rows, flags, hetero = [], [], {}
    for col, label in DIMENSIONS.items():
        if col not in f.columns or f[col].isna().all():
            continue
        t = flag_harm(group_effects(f, col), min_size)
        if t.empty:
            continue
        h = heterogeneity(t)
        hetero[label] = h
        t.insert(0, "dimension", label)
        rows.append(t)
        flags += [f"{label} '{r.group}': dampak bersih Rp{r.effect_net:,.0f} per member "
                  f"(CI 95% Rp{r.ci_low:,.0f} s.d. Rp{r.ci_high:,.0f}, {int(r.n_accounts):,} member)"
                  for r in t[t["flagged"]].itertuples()]
    table = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return {"table": table, "flags": flags, "heterogeneity": hetero, "min_group_size": min_size,
            "n_targeted": int((f["s_flag"] == 1).sum())}


def benefit_lines(r: dict) -> list[str]:
    lines = [f"- Dampak bersih offer per kelompok dihitung pada {r['n_targeted']:,} member target "
             "(treatment vs kontrol di kelompok yang sama, CUPED, dikurangi biaya)."]
    for label, h in r["heterogeneity"].items():
        if h["df"]:
            verdict = "berbeda nyata" if h["p_value"] < 0.05 else "tidak berbeda nyata"
            lines.append(f"- {label}: dampak antarkelompok {verdict} (uji heterogenitas p = {h['p_value']:.3f}).")
    if r["flags"]:
        lines.append(f"- **Kelompok dirugikan** (dampak negatif signifikan, minimal {r['min_group_size']:,} member):")
        lines += [f"  - {x}" for x in r["flags"]]
    else:
        lines.append("- Tidak ada kelompok dengan dampak negatif yang signifikan.")
    lines.append("- Nilai diskon yang benar-benar ditukar per kelompok menyusul setelah data redeem POS tersedia.")
    return lines
