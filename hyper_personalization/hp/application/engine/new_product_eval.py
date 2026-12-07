from __future__ import annotations

import pandas as pd

from hp.application.engine.context import EngineContext
from hp.application.engine.winback_eval import by_segment
from hp.domain.targeting import new_product


def _rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}"


def habit(lines: pd.DataFrame, d: pd.DataFrame, a: dict) -> dict:
    days = int(a["cfg"]["windows"]["treatment_days"]) + int(a["post_days"])
    parts = []
    for c, start in ((1, a["t0_c1"]), (2, a.get("t0_c2"))):
        g = d[d["cohort"] == c]
        if g.empty or not start:
            continue
        end = pd.Timestamp(start) + pd.Timedelta(days=days)
        parts.append(g.assign(again=new_product.habit(lines, g[["account_id", "sku_category"]], start, end)))
    if not parts:
        return {}
    x = pd.concat(parts)
    treat, ctrl = x[x["z_offer"] == 1], x[x["z_offer"] == 0]
    if treat.empty or ctrl.empty:
        return {}
    return {"treated": float(treat["again"].mean()), "control": float(ctrl["again"].mean()),
            "n_treated": int(len(treat)), "n_control": int(len(ctrl)), "horizon_days": days}


def _table(title: str, res: dict, name) -> list[str]:
    out = ["", f"## {title}", "", "| Kelompok | Voucher | Kontrol | Margin bersih / member | Total | Status |",
           "|---|---|---|---|---|---|"]
    for k, r in sorted(res.items(), key=lambda kv: -kv[1]["total"]):
        role = "untung" if r["total"] > 0 else ("dikeluarkan" if r["harmful"] else "belum untung")
        out.append(f"| {name(k)} | {r['n_treated']:,} | {r['n_control']:,} | {_rp(r['est'])} "
                   f"({_rp(r['ci'][0])} s.d. {_rp(r['ci'][1])}) | {_rp(r['total'])} | {role} |")
    return out


def report(ctx: EngineContext, lines: pd.DataFrame, df: pd.DataFrame, a: dict) -> list[str]:
    if not new_product.is_new_product(a["cfg"]):
        return []
    _, mp = ctx.assignment()
    keep = [c for c in ("account_pid", "account_id", "sku_category", "segment") if c in mp]
    d = df.merge(mp[keep], on="account_pid", how="left")
    if "segment" not in d:
        d["segment"] = new_product.segment(new_product.COMPLEMENT, new_product.VARIED)
    d["source"] = d["segment"].map(new_product.source_of)
    h = habit(lines, d, a) if "sku_category" in d and "account_id" in d else {}
    segs = by_segment(d)
    srcs = by_segment(d.assign(segment=d["source"]))
    a["habit"], a["segment_results"], a["source_results"] = h, segs, srcs
    out = ["", "## Kebiasaan baru", ""]
    if h:
        out.append(f"- Membeli kategori produk baru di 2 hari berbeda atau lebih dalam {h['horizon_days']} hari "
                   f"(minimal sekali tanpa voucher): voucher {h['treated']:.1%} vs kontrol {h['control']:.1%} "
                   f"(selisih {h['treated'] - h['control']:+.1%}).")
    out += _table("Hasil per sumber", srcs, lambda k: new_product.SOURCES.get(k, k))
    out += _table("Hasil per kelompok", segs, new_product.label)
    if segs:
        out.append(f"\nTotal portofolio: {_rp(sum(r['total'] for r in segs.values()))}.")
    return out
