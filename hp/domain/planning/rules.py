from __future__ import annotations

import copy

import pandas as pd

from hp.domain.shared.calendar import ramadan_periods


def category_economics(lines: pd.DataFrame, as_of, category: str) -> dict:
    as_of = pd.Timestamp(as_of)
    m = (lines["category"] == category) & (lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=365)) \
        & (lines["qty"] > 0)
    sub = lines.loc[m]
    sales = sub["net_sales"].sum()
    return {"margin": float(sub["contribution"].sum() / sales) if sales > 0 else 0.0,
            "avg_unit_price": float(sales / sub["qty"].sum()) if len(sub) else 0.0}


def margin_after_discount(margin: float, d_pct: float) -> float:
    d = d_pct / 100
    return (margin - d) / (1 - d)


def data_gates(prep_info: dict, identity_share_sales: float, gov: dict) -> list[str]:
    fails = []
    if identity_share_sales < gov["min_identity_coverage_sales"]:
        fails.append(f"Coverage identitas {identity_share_sales:.1%} < {gov['min_identity_coverage_sales']:.0%}")
    if prep_info["share_sales_cogs_imputed"] > gov["max_cogs_imputed_share"]:
        fails.append(f"COGS diimputasi {prep_info['share_sales_cogs_imputed']:.1%} > {gov['max_cogs_imputed_share']:.0%}")
    return fails


def next_non_ramadan_start(start, length_days: int) -> pd.Timestamp:
    t = pd.Timestamp(start)
    for _ in range(10):
        end = t + pd.Timedelta(days=length_days)
        hit = [(s, e) for s, e, _ in ramadan_periods() if s <= end and e >= t]
        if not hit:
            return t
        t = max(e for _, e in hit) + pd.Timedelta(days=8)
    return t


def choose_design(tb: pd.DataFrame) -> pd.Series:
    best = tb["MDE_theta_H"].min()
    near = tb[tb["MDE_theta_H"] <= best * 1.05]
    return near.sort_values(["MDE_delta_HL", "vouchers"]).iloc[0]


def design_dict(row: pd.Series, candidates: dict) -> dict:
    if row["design"] in candidates:
        return copy.deepcopy(candidates[row["design"]])
    return {"type": "custom_probs", "p_treat_s1": float(row["P(Z=1|S=1)"]), "p_treat_s0": float(row["P(Z=1|S=0)"])}


def top_categories(lines: pd.DataFrame, as_of, limit: int | None, lookback_days: int = 365) -> list[str]:
    as_of = pd.Timestamp(as_of)
    m = (lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days)) & lines["category"].notna()
    ranked = lines.loc[m].groupby("category")["contribution"].sum().sort_values(ascending=False)
    names = [str(c) for c in ranked.index]
    return names[:limit] if limit else sorted(names)
