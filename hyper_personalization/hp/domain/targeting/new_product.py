from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.complement.association import category_pairs
from hp.domain.planning.rules import margin_after_discount
from hp.domain.targeting import policy

PROGRAM = "complement"
CATEGORY = "produk_baru"
LABEL = "Produk baru"
UNIT = "sku"
COMPLEMENT = "complement"
DISCOVERY = "discovery"
SOURCES = {COMPLEMENT: "Pelengkap", DISCOVERY: "Penemuan"}
FIXED, VARIED = "tetap", "bervariasi"
BASKETS = {FIXED: "keranjang tetap", VARIED: "keranjang bervariasi"}
NO_CANDIDATE = "no_new_product_candidate"
NOT_DUE = "not_near_next_trip"
STORE_LACKS = "home_store_lacks_new_product"
MARGIN_FLOOR = "new_product_margin_floor"
REASONS = [NO_CANDIDATE, NOT_DUE, STORE_LACKS, MARGIN_FLOOR]
DEFAULTS = {"min_sku_days": 3, "min_support": 0.01, "min_lift": 1.2, "sku_options": 5, "min_due_ratio": 0.5,
            "max_due_ratio": 1.5, "fixed_basket_share": 0.7, "lookback_days": 365}
OPTION_COLUMNS = ["account_id", "source", "anchor_category", "sku_category", "rank", "sku", "affinity", "segment"]


def is_new_product(cfg: dict) -> bool:
    return cfg.get("program") == PROGRAM and (cfg.get("offer") or {}).get("unit") == UNIT


def is_pooled(category) -> bool:
    return category == CATEGORY


def rules(cfg: dict) -> dict:
    return {**DEFAULTS, **(cfg.get("new_product") or {})}


def segment(source: str, basket: str) -> str:
    return f"{source}|{basket}"


def label(seg: str) -> str:
    source, _, basket = str(seg).partition("|")
    return f"{SOURCES.get(source, source)} · {BASKETS.get(basket, basket)}"


def source_of(seg) -> str:
    return str(seg).partition("|")[0]


def _window(lines: pd.DataFrame, as_of, days: int) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    m = ((lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=days)) & (lines["qty"] > 0)
         & lines["account_id"].notna() & lines["sku"].notna() & lines["category"].notna())
    w = lines.loc[m, ["account_id", "sku", "category", "date", "net_sales"]]
    return w.assign(account_id=w["account_id"].astype(str), sku=w["sku"].astype(str))


def regular(w: pd.DataFrame, min_days: int) -> pd.DataFrame:
    n = w[["account_id", "sku", "category", "date"]].drop_duplicates().groupby(
        ["account_id", "sku", "category"]).size().rename("n_days").reset_index()
    return n[n["n_days"] >= int(min_days)]


def basket_kind(w: pd.DataFrame, reg: pd.DataFrame, share: float) -> pd.Series:
    total = w.groupby("account_id")["net_sales"].sum()
    mine = w.merge(reg[["account_id", "sku"]], on=["account_id", "sku"])
    part = mine.groupby("account_id")["net_sales"].sum().reindex(total.index, fill_value=0.0)
    s = part / total.where(total > 0)
    return pd.Series(np.where(s.fillna(0.0) >= float(share), FIXED, VARIED), index=total.index)


def complement_choice(reg: pd.DataFrame, bought: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    cols = ["account_id", "sku_category", "anchor_category", "strength"]
    anchors = reg[["account_id", "category"]].drop_duplicates()
    m = anchors.merge(pairs[["anchor", "complement", "confidence"]], left_on="category", right_on="anchor")
    if m.empty:
        return pd.DataFrame(columns=cols)
    have = bought.rename(columns={"category": "complement"}).assign(_have=True)
    m = m.merge(have, on=["account_id", "complement"], how="left")
    m = m[m["_have"].isna()].drop(columns="_have")
    if m.empty:
        return pd.DataFrame(columns=cols)
    m = m.assign(miss=np.log1p(-m["confidence"].clip(0.0, 0.999)))
    g = m.groupby(["account_id", "complement"])
    p = (1.0 - np.exp(g["miss"].sum())).rename("strength").reset_index()
    top = m.sort_values("confidence", ascending=False).drop_duplicates(["account_id", "complement"])
    p = p.merge(top[["account_id", "complement", "anchor"]], on=["account_id", "complement"])
    p = p.sort_values(["account_id", "strength", "complement"], ascending=[True, False, True])
    p = p.drop_duplicates("account_id").rename(columns={"complement": "sku_category", "anchor": "anchor_category"})
    return p[cols].reset_index(drop=True)


def discovery_choice(share: pd.DataFrame, sim: pd.DataFrame | None, ids, allowed: list[str] | None,
                     scores: pd.DataFrame | None = None) -> pd.DataFrame:
    cols = ["account_id", "sku_category", "anchor_category", "strength"]
    share = share.set_axis(share.index.astype(str), axis=0)
    keep = share.index.intersection(pd.Index(list(ids), dtype=str))
    if not len(keep) or share.shape[1] == 0:
        return pd.DataFrame(columns=cols)
    x = share.loc[keep]
    if scores is not None:
        raw = scores.reindex(index=x.index, columns=x.columns).fillna(0.0).to_numpy(np.float32).copy()
    else:
        raw = x.to_numpy(np.float32) @ sim.loc[x.columns, x.columns].to_numpy(np.float32)
    raw[x.to_numpy() > 0] = 0.0
    if allowed is not None:
        raw[:, ~x.columns.isin(allowed)] = 0.0
    best = raw.argmax(axis=1)
    val = raw[np.arange(len(x)), best]
    out = pd.DataFrame({"account_id": x.index, "sku_category": x.columns[best], "strength": val})
    out = out[out["strength"] > 0]
    top = float(out["strength"].quantile(0.95)) if len(out) else 0.0
    out["strength"] = (out["strength"] / top).clip(0.0, 1.0) if top > 0 else 0.0
    out["anchor_category"] = ""
    return out[cols].reset_index(drop=True)


def _ranked(rows: pd.DataFrame, key: list[str], n: int) -> pd.DataFrame:
    c = rows.groupby(key + ["sku"])["account_id"].nunique().rename("buyers").reset_index()
    c = c.sort_values(key + ["buyers", "sku"], ascending=[True] * len(key) + [False, True])
    c["rank"] = c.groupby(key).cumcount()
    return c[c["rank"] < n]


def sku_options(w: pd.DataFrame, choice: pd.DataFrame, n: int) -> pd.DataFrame:
    skus = w[["account_id", "sku", "category"]].drop_duplicates()
    parts = []
    cmp = choice[choice["source"] == COMPLEMENT]
    for anchor, need in cmp.groupby("anchor_category")["sku_category"]:
        buyers = set(w.loc[w["category"] == anchor, "account_id"])
        rows = skus[skus["category"].isin(set(need)) & skus["account_id"].isin(buyers)]
        if len(rows):
            r = _ranked(rows, ["category"], n).assign(anchor_category=anchor, source=COMPLEMENT)
            parts.append(r)
    dsc = choice[choice["source"] == DISCOVERY]
    if len(dsc):
        rows = skus[skus["category"].isin(set(dsc["sku_category"]))]
        if len(rows):
            parts.append(_ranked(rows, ["category"], n).assign(anchor_category="", source=DISCOVERY))
    if not parts:
        return pd.DataFrame(columns=["source", "anchor_category", "sku_category", "sku", "rank"])
    r = pd.concat(parts, ignore_index=True).rename(columns={"category": "sku_category"})
    return r[["source", "anchor_category", "sku_category", "sku", "rank"]]


def options(lines: pd.DataFrame, as_of, r: dict, categories: list[str] | None = None, share: pd.DataFrame | None = None,
            sim: pd.DataFrame | None = None, scores: pd.DataFrame | None = None) -> pd.DataFrame:
    w = _window(lines, as_of, int(r["lookback_days"]))
    if w.empty:
        return pd.DataFrame(columns=OPTION_COLUMNS)
    reg = regular(w, int(r["min_sku_days"]))
    bought = w[["account_id", "category"]].drop_duplicates()
    pairs = category_pairs(lines, as_of, categories, int(r["lookback_days"]), float(r["min_support"]),
                           float(r["min_lift"]))
    cmp = complement_choice(reg, bought, pairs).assign(source=COMPLEMENT)
    cmp["affinity"] = 0.5 + 0.5 * cmp["strength"].astype(float)
    parts = [cmp]
    if share is not None and (sim is not None or scores is not None):
        rest = set(reg["account_id"]) - set(cmp["account_id"])
        dsc = discovery_choice(share, sim, rest, categories, scores).assign(source=DISCOVERY)
        dsc["affinity"] = 0.5 * dsc["strength"].astype(float)
        parts.append(dsc)
    choice = pd.concat([p for p in parts if len(p)], ignore_index=True) if any(len(p) for p in parts) else cmp
    if choice.empty:
        return pd.DataFrame(columns=OPTION_COLUMNS)
    kind = basket_kind(w, reg, float(r["fixed_basket_share"]))
    choice["segment"] = [segment(s, kind.get(a, VARIED)) for s, a in zip(choice["source"], choice["account_id"])]
    opts = choice.merge(sku_options(w, choice, int(r["sku_options"])),
                        on=["source", "anchor_category", "sku_category"])
    return opts[OPTION_COLUMNS].sort_values(["account_id", "rank"]).reset_index(drop=True)


def pick(opts: pd.DataFrame, accounts: pd.DataFrame, store_sku: pd.DataFrame, margin: pd.Series,
         discount_pct: float, floor: float) -> tuple[pd.DataFrame, pd.Series]:
    home = accounts.set_index(accounts["account_id"].astype(str))["home_store_id"].astype(str)
    carried = pd.MultiIndex.from_arrays([store_sku["store_id"].astype(str), store_sku["sku"].astype(str)])
    o = opts.assign(home=opts["account_id"].map(home).astype(str))
    o["in_store"] = pd.MultiIndex.from_arrays([o["home"], o["sku"].astype(str)]).isin(carried)
    m = o["sku"].map(margin).astype(float)
    o["margin_ok"] = m.notna() & (margin_after_discount(m.fillna(0.0), float(discount_pct or 0.0)) >= float(floor))
    ok = o[o["in_store"] & o["margin_ok"]].drop_duplicates("account_id")
    reason = pd.Series(STORE_LACKS, index=pd.Index(o["account_id"].unique()))
    reason[o.loc[o["in_store"], "account_id"].unique()] = MARGIN_FLOOR
    reason = reason.drop(ok["account_id"].to_numpy(), errors="ignore")
    return ok.drop(columns=["home", "in_store", "margin_ok"]).reset_index(drop=True), reason


def eligibility(accounts: pd.DataFrame, acct_feats: pd.DataFrame, store_sku: pd.DataFrame, chosen: pd.DataFrame,
                failed: pd.Series, visit_ratio: pd.Series, cfg: dict, r: dict) -> pd.DataFrame:
    elig = policy.eligibility(accounts, acct_feats, store_sku, store_sku["sku"].astype(str).unique().tolist(), cfg)
    ids = elig["account_id"].astype(str)
    ratio = ids.map(visit_ratio.set_axis(visit_ratio.index.astype(str))).fillna(0.0).to_numpy(float)
    due = (ratio >= float(r["min_due_ratio"])) & (ratio <= float(r["max_due_ratio"]))
    has = ids.isin(set(chosen["account_id"].astype(str))).to_numpy()
    why = ids.map(failed.astype(object)).astype(object).fillna(NO_CANDIDATE).to_numpy(object)
    reason = elig["ineligible_reason"].to_numpy(object).copy()
    open_ = reason == ""
    reason[open_ & ~has] = why[open_ & ~has]
    reason[(reason == "") & ~due] = NOT_DUE
    elig["ineligible_reason"] = reason
    elig["eligible"] = elig["ineligible_reason"] == ""
    return elig


def score_frame(chosen: pd.DataFrame, intervals: pd.Series, full_gain_ratio: float) -> pd.DataFrame:
    keep = ["account_id", "sku", "sku_category", "source", "anchor_category", "segment", "affinity"]
    df = chosen[keep + [c for c in ("sku_choice", "category_choice") if c in chosen]].copy()
    df["interval_shrunk"] = df["account_id"].map(intervals.set_axis(intervals.index.astype(str))).to_numpy(float)
    df["overdue_ratio"] = float(full_gain_ratio)
    return df


def habit(lines: pd.DataFrame, pairs: pd.DataFrame, start, end) -> pd.Series:
    m = (lines["ts"] >= pd.Timestamp(start)) & (lines["ts"] < pd.Timestamp(end)) & lines["account_id"].notna()
    w = lines.loc[m & (lines["qty"] > 0), ["account_id", "category", "date"]]
    w = w.assign(account_id=w["account_id"].astype(str))
    p = pairs.assign(account_id=pairs["account_id"].astype(str))
    hit = w.merge(p[["account_id", "sku_category"]], left_on=["account_id", "category"],
                  right_on=["account_id", "sku_category"])
    days = hit.groupby("account_id")["date"].nunique()
    return p["account_id"].map(days).fillna(0).ge(2).set_axis(p.index)
