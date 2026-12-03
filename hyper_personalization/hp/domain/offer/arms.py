from __future__ import annotations

import pandas as pd

from hp.domain.experiment.estimation import stratum_effect
from hp.domain.experiment.randomization import hmac_uniform

BASE = "utama"
MESSAGE_ONLY = "message_only"
VOUCHER = "voucher"
LABELS = {BASE: "lengan utama", MESSAGE_ONLY: "pesan tanpa voucher", VOUCHER: "voucher diskon"}
Z95 = 1.96


def split(pay: pd.DataFrame, arms: dict | None, secret: bytes, exp_id: str) -> pd.DataFrame:
    out = pay.copy()
    out["arm"] = BASE
    if out.empty or not arms:
        return out
    u = hmac_uniform(out["account_id"].astype(str).to_numpy(), secret, f"{exp_id}|arm")
    edge = 0.0
    for name, share in sorted(arms.items()):
        m = (u >= edge) & (u < edge + float(share))
        out.loc[m, "arm"] = name
        edge += float(share)
    msg = out["arm"] == MESSAGE_ONLY
    if msg.any():
        out.loc[msg, "discount_pct"] = 0
        out.loc[msg, "max_units"] = 0
    vch = out["arm"] == VOUCHER
    if vch.any() and "benefit" in out:
        out.loc[vch, "benefit"] = "discount"
    return out


def compare(df: pd.DataFrame, arm_of: pd.Series) -> dict:
    d = df.assign(arm=df["account_pid"].map(arm_of))
    treated = d[d["z_offer"] == 1].dropna(subset=["arm"])
    control = d[d["z_offer"] == 0]
    names = sorted(treated["arm"].unique())
    if len(names) < 2 or control.empty:
        return {"available": False}
    rows = {}
    for n in names:
        g = pd.concat([treated[treated["arm"] == n], control])
        r = stratum_effect(g["y"] - g["k"], g["x"], g["z_offer"])
        rows[n] = {"n": int((treated["arm"] == n).sum()), "est": r["est"],
                   "ci": [r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]]}
    a, b = names[0], names[1]
    pair = treated[treated["arm"].isin([a, b])]
    r = stratum_effect(pair["y"] - pair["k"], pair["x"], (pair["arm"] == a).astype(int))
    return {"available": True, "arms": rows, "diff": {"a": a, "b": b, "est": r["est"],
                                                      "ci": [r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]]}}


def lines_md(r: dict) -> list[str]:
    if not r.get("available"):
        return []
    out = ["| Lengan | Penerima | Nilai bersih vs kontrol per member | CI 95% |", "|---|---|---|---|"]
    out += [f"| {LABELS.get(k, k)} | {v['n']:,} | Rp{v['est']:,.0f} | Rp{v['ci'][0]:,.0f} s.d. Rp{v['ci'][1]:,.0f} |"
            for k, v in r["arms"].items()]
    d = r["diff"]
    verdict = ("berbeda nyata" if d["ci"][0] > 0 or d["ci"][1] < 0 else "belum berbeda nyata")
    out += ["", f"Selisih {LABELS.get(d['a'], d['a'])} dikurangi {LABELS.get(d['b'], d['b'])}: Rp{d['est']:,.0f} "
            f"(CI 95% Rp{d['ci'][0]:,.0f} s.d. Rp{d['ci'][1]:,.0f}), {verdict}."]
    return out
