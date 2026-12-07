from __future__ import annotations

import numpy as np
import pandas as pd

from hp.application.dataset_service import outcome_window
from hp.application.engine.context import EngineContext
from hp.domain.supplier import sku_promo


def _rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}"


def sales(ctx: EngineContext, lines: pd.DataFrame, df: pd.DataFrame, a: dict) -> dict | None:
    skus = set(map(str, a["cfg"]["offer"].get("skus") or []))
    if not skus or df.empty:
        return None
    _, mp = ctx.assignment()
    acc = mp.set_index("account_pid")["account_id"].astype(str)
    w = lines[lines["sku"].astype(str).isin(skus) & lines["account_id"].notna()]
    w = w.assign(account_id=w["account_id"].astype(str))
    vals = []
    for c, g in df.groupby("cohort"):
        t0 = a["t0_c1"] if int(c) == 1 else a["t0_c2"]
        _, start, end = outcome_window(a["cfg"], t0, a["post_days"])
        s = w[(w["ts"] >= start) & (w["ts"] < end)].groupby("account_id")["net_sales"].sum()
        vals.append(pd.DataFrame({"z": g["z_offer"].to_numpy(int),
                                  "v": g["account_pid"].map(acc).map(s).fillna(0.0).to_numpy(float)}))
    d = pd.concat(vals)
    t, k = d.loc[d["z"] == 1, "v"], d.loc[d["z"] == 0, "v"]
    if len(t) < 2 or len(k) < 2:
        return None
    est = float(t.mean() - k.mean())
    se = float(np.sqrt(t.var(ddof=1) / len(t) + k.var(ddof=1) / len(k)))
    return {"est": est, "ci": [est - 1.96 * se, est + 1.96 * se], "n_treated": int(len(t)), "n_control": int(len(k)),
            "total": est * len(t), "total_ci": [(est - 1.96 * se) * len(t), (est + 1.96 * se) * len(t)]}


def report(ctx: EngineContext, lines: pd.DataFrame, df: pd.DataFrame, a: dict) -> list[str]:
    if not sku_promo.is_supplier_sku(a.get("cfg") or {}):
        return []
    s = sales(ctx, lines, df, a)
    if s is None:
        return []
    a["supplier_sales"] = s
    return ["", "## Penjualan SKU supplier (untuk laporan supplier, agregat)", "",
            f"- Tambahan penjualan SKU promo per penerima voucher vs kontrol: {_rp(s['est'])} "
            f"(CI 95% {_rp(s['ci'][0])} s.d. {_rp(s['ci'][1])}).",
            f"- Total tambahan untuk {s['n_treated']:,} penerima: {_rp(s['total'])} "
            f"(CI {_rp(s['total_ci'][0])} s.d. {_rp(s['total_ci'][1])}).",
            "- Angka ini penjualan SKU supplier, bukan kontribusi PEPITO; kontribusi PEPITO tetap memakai seluruh "
            "keranjang sehingga kanibalisasi SKU lain ikut terhitung."]
