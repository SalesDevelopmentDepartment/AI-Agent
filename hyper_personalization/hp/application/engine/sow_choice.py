from __future__ import annotations

import pandas as pd

from hp.application import ppi_service, sow_service
from hp.application.dataset_service import new_product_options
from hp.application.engine.context import EngineContext
from hp.application.engine.ppi_choice import ADOPTED, CHALLENGER, LABEL, SLEEP
from hp.domain.offer import arms
from hp.domain.targeting import new_product
from hp.domain.wallet import sow


def rules(gov: dict) -> dict:
    return ppi_service.rules(gov)["sow"]


def applies(ctx: EngineContext) -> bool:
    s = rules(ctx.gov)
    return new_product.is_new_product(ctx.base_cfg) and bool(s["enabled"]) and bool(s["category_choice"]["enabled"])


def state(ctx: EngineContext) -> dict:
    return ctx.state.setdefault("sow", {}).setdefault("category_choice", {"stage": SLEEP})


def backtest(lines: pd.DataFrame, as_of, r_np: dict, s: dict) -> dict:
    as_of = pd.Timestamp(as_of)
    o = as_of - pd.Timedelta(days=int(s["category_choice"]["horizon_days"]))
    rule = new_product_options(lines, o, r_np)
    mine = sow_service.options(lines, o, r_np, s)
    if mine.empty:
        return {"available": False, "reason": "celah belanja belum bisa dihitung"}
    fut = lines[(lines["ts"] >= o) & (lines["ts"] < as_of) & (lines["qty"] > 0) & lines["account_id"].notna()]
    return {**sow.backtest(rule, mine, fut[["account_id", "category"]]), "as_of": str(o.date())}


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment") -> dict:
    if not applies(ctx):
        return ds
    s = rules(ctx.gov)
    st = state(ctx)
    day = str(pd.Timestamp(as_of).date())
    if st["stage"] == SLEEP and role == "experiment" and st.get("checked") != day:
        bt = backtest(lines, as_of, new_product.rules(ctx.base_cfg), s)
        st.update(backtest=bt, checked=day)
        if bt.get("passes"):
            st.update(stage=CHALLENGER, since=day)
            ctx.log(as_of, "SOW_CATEGORY_CHOICE_CHALLENGER", hit_sow=bt["hit_sow"], hit_rule=bt["hit_rule"])
    if st["stage"] == SLEEP or (role != "experiment" and st["stage"] != ADOPTED):
        return ds
    return {**ds, "sow_choice": {"stage": st["stage"], "share": float(s["category_choice"]["challenger_share"]), "sow": s}}


def _decide(ctx: EngineContext, res: dict, a: dict) -> None:
    st = state(ctx)
    got = res.get("arms") or {}
    if st["stage"] != CHALLENGER or sow.SOW_ARM not in got or sow.RULE_ARM not in got:
        return
    mine, rule = got[sow.SOW_ARM], got[sow.RULE_ARM]
    st["result"] = {"experiment_id": a["experiment_id"], "sow": mine, "rule": rule}
    if mine["ci"][0] > rule["est"]:
        st.update(stage=ADOPTED, adopted=str(a.get("c2_end") or a.get("c1_end")))


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, stage: int) -> list[str]:
    if not applies(ctx):
        return []
    st = state(ctx)
    out = ["", "## Pemilihan kategori berbasis celah belanja (SOW)", "", f"- Status: {LABEL[st['stage']]}."]
    bt = st.get("backtest") or {}
    if bt.get("available"):
        out.append(f"- Uji balik {bt['as_of']} ({bt['n']:,} member penemuan): kategori pilihan SOW dibeli "
                   f"{bt['hit_sow']:.1%}, pilihan aturan {bt['hit_rule']:.1%}; beda {bt['diff']:+.1%} "
                   f"(CI {bt['ci'][0]:+.1%} s.d. {bt['ci'][1]:+.1%}); kategori sama {bt['same']:.0%}.")
    elif st["stage"] == SLEEP:
        out.append("- Uji balik belum cukup data.")
    _, mp = ctx.assignment()
    if "category_choice" in mp:
        res = arms.compare(df, mp.set_index("account_pid")["category_choice"])
        if res.get("available"):
            out += [f"- Lengan {k}: {v['n']:,} penerima, margin bersih vs kontrol Rp{v['est']:,.0f} per member "
                    f"(CI Rp{v['ci'][0]:,.0f} s.d. Rp{v['ci'][1]:,.0f})." for k, v in res["arms"].items()]
            if stage == int(a["cfg"]["analysis"]["n_stages"]):
                _decide(ctx, res, a)
                if st["stage"] == ADOPTED:
                    out.append("- Pilihan kategori SOW lebih baik dari aturan; dipakai untuk semua member mulai "
                               "siklus berikutnya.")
    return out
