from __future__ import annotations

import pandas as pd

from hp.application import ppi_service
from hp.application.dataset_service import new_product_options
from hp.application.engine.context import EngineContext
from hp.domain.offer import arms
from hp.domain.preference import sku_choice
from hp.domain.targeting import new_product

SLEEP, CHALLENGER, ADOPTED = "sleep", "challenger", "adopted"
LABEL = {SLEEP: "tidur", CHALLENGER: "penantang", ADOPTED: "aktif penuh"}


def rules(gov: dict) -> dict:
    return ppi_service.rules(gov)


def applies(ctx: EngineContext) -> bool:
    p = rules(ctx.gov)
    return new_product.is_new_product(ctx.base_cfg) and bool(p["enabled"]) and bool(p["sku_choice"]["enabled"])


def state(ctx: EngineContext) -> dict:
    return ctx.state.setdefault("ppi", {}).setdefault("sku_choice", {"stage": SLEEP})


def backtest(lines: pd.DataFrame, products: pd.DataFrame, as_of, r_np: dict, p: dict) -> dict:
    as_of = pd.Timestamp(as_of)
    o = as_of - pd.Timedelta(days=int(p["sku_choice"]["horizon_days"]))
    pp = ppi_service.frame(lines, products, o, p)
    if pp is None:
        return {"available": False, "reason": "fitur preferensi belum tersedia"}
    opts = new_product_options(lines, o, r_np)
    fut = lines[(lines["ts"] >= o) & (lines["ts"] < as_of) & (lines["qty"] > 0) & lines["account_id"].notna()]
    res = sku_choice.backtest_options(opts, sku_choice.Profile(lines, products, o, pp), fut[["account_id", "sku", "category"]])
    return {**res, "as_of": str(o.date())}


def attach(ctx: EngineContext, ds: dict, lines: pd.DataFrame, as_of, role: str = "experiment") -> dict:
    if not applies(ctx) or ds.get("products") is None:
        return ds
    p = rules(ctx.gov)
    st = state(ctx)
    day = str(pd.Timestamp(as_of).date())
    if st["stage"] == SLEEP and role == "experiment" and st.get("checked") != day:
        bt = backtest(lines, ds["products"], as_of, new_product.rules(ctx.base_cfg), p)
        st.update(backtest=bt, checked=day)
        if bt.get("passes"):
            st.update(stage=CHALLENGER, since=day)
            ctx.log(as_of, "PPI_SKU_CHOICE_CHALLENGER", hit_ppi=bt["hit_ppi"], hit_rule=bt["hit_rule"])
    if st["stage"] == SLEEP or (role != "experiment" and st["stage"] != ADOPTED):
        return ds
    return {**ds, "ppi_choice": {"stage": st["stage"], "share": float(p["sku_choice"]["challenger_share"]), "ppi": p}}


def _decide(ctx: EngineContext, res: dict, a: dict) -> None:
    st = state(ctx)
    got = res.get("arms") or {}
    if st["stage"] != CHALLENGER or sku_choice.PPI_ARM not in got or sku_choice.RULE_ARM not in got:
        return
    ppi_, rule = got[sku_choice.PPI_ARM], got[sku_choice.RULE_ARM]
    st["result"] = {"experiment_id": a["experiment_id"], "ppi": ppi_, "rule": rule}
    if ppi_["ci"][0] > rule["est"]:
        st.update(stage=ADOPTED, adopted=str(a.get("c2_end") or a.get("c1_end")))


def report(ctx: EngineContext, df: pd.DataFrame, a: dict, stage: int) -> list[str]:
    if not applies(ctx):
        return []
    st = state(ctx)
    out = ["", "## Pemilihan SKU berbasis preferensi (PPI)", "", f"- Status: {LABEL[st['stage']]}."]
    bt = st.get("backtest") or {}
    if bt.get("available"):
        out.append(f"- Uji balik {bt['as_of']} ({bt['n']:,} member): SKU pilihan PPI dibeli {bt['hit_ppi']:.1%}, pilihan "
                   f"aturan {bt['hit_rule']:.1%}; beda {bt['diff']:+.1%} (CI {bt['ci'][0]:+.1%} s.d. {bt['ci'][1]:+.1%}).")
    elif st["stage"] == SLEEP:
        out.append("- Uji balik belum cukup data.")
    _, mp = ctx.assignment()
    if "sku_choice" in mp:
        res = arms.compare(df, mp.set_index("account_pid")["sku_choice"])
        if res.get("available"):
            out += [f"- Lengan {k}: {v['n']:,} penerima, margin bersih vs kontrol Rp{v['est']:,.0f} per member "
                    f"(CI Rp{v['ci'][0]:,.0f} s.d. Rp{v['ci'][1]:,.0f})." for k, v in res["arms"].items()]
            if stage == int(a["cfg"]["analysis"]["n_stages"]):
                _decide(ctx, res, a)
                if st["stage"] == ADOPTED:
                    out.append("- Pilihan SKU PPI lebih baik dari aturan; dipakai untuk semua member mulai siklus berikutnya.")
    return out
