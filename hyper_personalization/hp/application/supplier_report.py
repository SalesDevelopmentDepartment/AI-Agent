from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.application.engine.context import OUTCOME_FILE

REPORT_FILE = "management__supplier_report.md"
TABLE_FILE = "supplier__performance.csv"
DECISION_LABEL = {"SCALE_UP_CONTROLLED": "lanjut ke produksi", "STOP_NEGATIVE": "dihentikan (rugi)",
                  "STOP_FUTILITY": "dihentikan (tidak cukup efek)", "SUSPEND_GUARDRAIL": "dihentikan (guardrail)"}


def _arm_counts(run: str | None) -> tuple[int, int]:
    p = Path(run) / OUTCOME_FILE if run else None
    if p is None or not p.is_file():
        return 0, 0
    o = pd.read_csv(p, usecols=["z_offer"])
    return int((o["z_offer"] == 1).sum()), int((o["z_offer"] == 0).sum())


def performance(state: dict, promos: list[dict]) -> pd.DataFrame:
    rows = []
    for e in state.get("registry", []):
        lr = e.get("learning") or {}
        res = e.get("result") or {}
        if not lr.get("supplier"):
            continue
        n_t, n_c = _arm_counts(lr.get("outcomes_run"))
        face = float(lr.get("face_value_max") or 0.0)
        share = float(lr.get("funded_share") or 0.0)
        est = res.get("est")
        ss = (e.get("evaluation") or {}).get("supplier_sales") or {}
        rows.append({"supplier": lr["supplier"], "promo_id": lr.get("promo_id"), "experiment_id": e["experiment_id"],
                     "category": e.get("category"), "status": e.get("status"),
                     "decision": DECISION_LABEL.get(res.get("decision"), res.get("decision") or "berjalan"),
                     "treated": n_t, "control": n_c, "net_per_member": est,
                     "ci_low": (res.get("ci") or [None, None])[0], "ci_high": (res.get("ci") or [None, None])[1],
                     "funded_share": share, "max_supplier_funding": n_t * face * share,
                     "max_retailer_discount": n_t * face * (1 - share), "sku_sales_per_member": ss.get("est"),
                     "sku_sales_total": ss.get("total"), "sku_sales_total_low": (ss.get("total_ci") or [None])[0],
                     "sku_sales_total_high": (ss.get("total_ci") or [None, None])[1]})
    tested = {r["promo_id"] for r in rows}
    for p in promos:
        if p.get("promo_id") not in tested:
            rows.append({"supplier": p["supplier"], "promo_id": p["promo_id"], "experiment_id": None,
                         "category": p.get("category"), "status": "belum diuji", "decision": "belum diuji",
                         "treated": 0, "control": 0, "net_per_member": None, "ci_low": None, "ci_high": None,
                         "funded_share": float(p.get("funded_share") or 0.0), "max_supplier_funding": 0.0,
                         "max_retailer_discount": 0.0, "sku_sales_per_member": None, "sku_sales_total": None,
                         "sku_sales_total_low": None, "sku_sales_total_high": None})
    return pd.DataFrame(rows)


def _rp(v) -> str:
    return "-" if v is None or v != v else f"Rp{float(v):,.0f}".replace(",", ".")


def report(df: pd.DataFrame) -> str:
    md = ["# Laporan kinerja per supplier (SUP)", ""]
    if df.empty:
        return "\n".join(md + ["Belum ada promo supplier yang terdaftar atau diuji."]) + "\n"
    agg = df.groupby("supplier").agg(promos=("promo_id", "nunique"), tested=("experiment_id", "count"),
                                     treated=("treated", "sum"), funding=("max_supplier_funding", "sum")).reset_index()
    md += ["| Supplier | Promo | Diuji | Penerima voucher | Dana supplier maksimum |", "|---|---|---|---|---|"]
    md += [f"| {r.supplier} | {r.promos} | {r.tested} | {r.treated:,} | {_rp(r.funding)} |" for r in agg.itertuples()]
    md += ["", "## Per promo", "", "| Supplier | Promo | Keputusan | Kontribusi bersih PEPITO per member | CI 95% | "
           "Tambahan penjualan SKU supplier | CI 95% |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r.supplier} | {r.promo_id} | {r.decision} | {_rp(r.net_per_member)} | "
           f"{_rp(r.ci_low)} s.d. {_rp(r.ci_high)} | {_rp(r.sku_sales_total)} | "
           f"{_rp(r.sku_sales_total_low)} s.d. {_rp(r.sku_sales_total_high)} |" for r in df.itertuples()]
    md += ["", "Kontribusi bersih dihitung untuk retailer dari seluruh keranjang setelah dana supplier, sehingga "
           "kanibalisasi SKU lain ikut terhitung. Tambahan penjualan SKU supplier adalah angka agregat untuk supplier, "
           "tanpa data member. Member yang akan tetap membeli tanpa diskon tidak ditawari, sehingga dana supplier tidak "
           "terbuang."]
    return "\n".join(md) + "\n"
