from __future__ import annotations

import pandas as pd

from hp.application.engine.context import EngineContext
from hp.domain.experiment.estimation import stratum_effect
from hp.domain.winback import segments

Z95 = 1.96
MIN_GROUP = 10


def _rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}"


def reactivation(lines: pd.DataFrame, d: pd.DataFrame, a: dict, horizon: int) -> dict:
    t0 = {1: a["t0_c1"], 2: a.get("t0_c2")}
    parts = []
    for c, start in t0.items():
        g = d[d["cohort"] == c]
        if g.empty or not start:
            continue
        n = segments.visits(lines, g["account_id"], start, pd.Timestamp(start) + pd.Timedelta(days=horizon))
        parts.append(g.assign(back=n >= 2))
    if not parts:
        return {}
    x = pd.concat(parts)
    treat, ctrl = x[x["z_offer"] == 1], x[x["z_offer"] == 0]
    if treat.empty or ctrl.empty:
        return {}
    return {"treated": float(treat["back"].mean()), "control": float(ctrl["back"].mean()),
            "n_treated": int(len(treat)), "n_control": int(len(ctrl)), "horizon_days": horizon}


def by_segment(d: pd.DataFrame) -> dict:
    out = {}
    for seg, g in d.groupby("segment"):
        z = g["z_offer"].to_numpy()
        if (z == 1).sum() < MIN_GROUP or (z == 0).sum() < MIN_GROUP:
            continue
        r = stratum_effect(g["y"] - g["k"], g["x"], g["z_offer"])
        lo, hi = r["est"] - Z95 * r["se"], r["est"] + Z95 * r["se"]
        out[str(seg)] = {"n_treated": int((z == 1).sum()), "n_control": int((z == 0).sum()), "est": float(r["est"]),
                         "ci": [float(lo), float(hi)], "total": float(r["est"]) * int((z == 1).sum()),
                         "harmful": bool(hi < 0)}
    return out


def report(ctx: EngineContext, lines: pd.DataFrame, df: pd.DataFrame, a: dict) -> list[str]:
    if not a.get("ladder"):
        return []
    _, mp = ctx.assignment()
    keep = [c for c in ("account_pid", "account_id", "segment") if c in mp]
    d = df.merge(mp[keep], on="account_pid", how="left")
    if "segment" not in d:
        d["segment"] = "semua"
    react = reactivation(lines, d, a, int(segments.rules(ctx.gov)["reactivation_days"]))
    segs = by_segment(d)
    a["reactivation"], a["segment_results"] = react, segs
    out = ["", "## Kembali berbelanja", ""]
    if react:
        out.append(f"- Kunjungan kedua dalam {react['horizon_days']} hari: voucher {react['treated']:.1%} "
                   f"vs kontrol {react['control']:.1%} (selisih {react['treated'] - react['control']:+.1%}).")
    sent = [s for s in a["ladder"] if s.get("sent")]
    if sent:
        out.append(f"- Kembali setelah pesan saja: {sum(s['returned'] for s in sent):,} member; voucher dikirim ke "
                   f"{sum(s['vouchers'] for s in sent):,} member yang belum kembali.")
    out += ["", "## Subsidi silang per kelompok", "",
            "| Kelompok | Voucher | Kontrol | Margin bersih / member | Total | Peran |", "|---|---|---|---|---|---|"]
    for seg, r in sorted(segs.items(), key=lambda kv: -kv[1]["total"]):
        role = "menyubsidi" if r["total"] > 0 else ("dikeluarkan" if r["harmful"] else "disubsidi")
        out.append(f"| {segments.label(seg)} | {r['n_treated']:,} | {r['n_control']:,} | {_rp(r['est'])} "
                   f"({_rp(r['ci'][0])} s.d. {_rp(r['ci'][1])}) | {_rp(r['total'])} | {role} |")
    if segs:
        out.append(f"\nTotal portofolio: {_rp(sum(r['total'] for r in segs.values()))}.")
    return out
