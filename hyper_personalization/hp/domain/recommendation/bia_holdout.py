from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.estimation import stratum_effect

Z95 = 1.96


def _hits(lines: pd.DataFrame, rec: pd.DataFrame, start, end) -> pd.Series:
    w = lines[(lines["ts"] >= start) & (lines["ts"] < end) & (lines["qty"] > 0)][["account_id", "sku"]]
    w = w.assign(account_id=w["account_id"].astype(str), sku=w["sku"].astype(str)).drop_duplicates()
    r = rec.assign(account_id=rec["account_id"].astype(str), sku=rec["sku"].astype(str))[["account_id", "sku"]]
    hit = r.merge(w, on=["account_id", "sku"]).groupby("account_id").size()
    return hit.reindex(r["account_id"].unique()).fillna(0.0)


def _spend(lines: pd.DataFrame, ids, start, end) -> pd.Series:
    w = lines[(lines["ts"] >= start) & (lines["ts"] < end) & lines["account_id"].notna()]
    return w.groupby(w["account_id"].astype(str))["contribution"].sum().reindex(ids).fillna(0.0)


def effect(lines: pd.DataFrame, assignment: pd.DataFrame, t0, end) -> dict:
    t0, end = pd.Timestamp(t0), pd.Timestamp(end)
    pre = t0 - (end - t0)
    a = assignment.assign(account_id=assignment["account_id"].astype(str))
    shown = a.groupby("account_id")["shown"].first()
    if shown.all() or (~shown).all():
        return {"available": False}
    ids = shown.index
    y_hit = _hits(lines, a, t0, end).reindex(ids).fillna(0.0)
    x_hit = _hits(lines, a, pre, t0).reindex(ids).fillna(0.0)
    y_c, x_c = _spend(lines, ids, t0, end), _spend(lines, ids, pre, t0)
    z = shown.astype(int).to_numpy()
    out = {"available": True, "shown": int(z.sum()), "holdout": int((1 - z).sum())}
    for name, y, x in (("recommended_items_bought", y_hit, x_hit), ("contribution", y_c, x_c)):
        r = stratum_effect(y.to_numpy(float), x.to_numpy(float), z)
        out[name] = {"est": r["est"], "ci": [r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]],
                     "shown_mean": float(np.mean(y.to_numpy()[z == 1])), "holdout_mean": float(np.mean(y.to_numpy()[z == 0]))}
    return out


def lines_md(r: dict) -> list[str]:
    if not r.get("available"):
        return ["- Holdout Buy It Again belum tersedia untuk eksperimen ini."]
    h, c = r["recommended_items_bought"], r["contribution"]
    return [f"- {r['shown']:,} member melihat Buy It Again, {r['holdout']:,} member holdout tidak.",
            f"- Item rekomendasi yang dibeli per member: {h['shown_mean']:.2f} vs {h['holdout_mean']:.2f}; selisih "
            f"setelah penyesuaian {h['est']:+.2f} (CI 95% {h['ci'][0]:+.2f} s.d. {h['ci'][1]:+.2f}).",
            f"- Kontribusi per member: selisih Rp{c['est']:,.0f} (CI 95% Rp{c['ci'][0]:,.0f} s.d. Rp{c['ci'][1]:,.0f})."]
