from __future__ import annotations

import json
import math

import pandas as pd

from hp.application import availability_service, lco_service, ppi_service, sow_service
from hp.domain.availability import recovery
from hp.domain.bundle import policy as bundle
from hp.domain.complement import policy as complement
from hp.domain.contact import arbitration, nba
from hp.domain.customer import features
from hp.domain.discovery import policy as discovery
from hp.domain.discovery import similarity
from hp.domain.replenishment import policy as replenishment
from hp.domain.experiment.holdout import global_holdout_mask
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.ml import (bundle_targeting, loyalty_targeting, sku_propensity, supplier_targeting, uplift_model,
                          winback_targeting)
from hp.domain.preference import ppi, sku_choice
from hp.domain.wallet import sow
from hp.domain.supplier import sku_promo
from hp.domain.experiment.randomization import pseudonymize
from hp.domain.sales.transactions import account_window_sum
from hp.domain.shared.calendar import overlaps_ramadan
from hp.domain.customer import propensity
from hp.domain.customer.segmentation import rfm_segments
from hp.domain.planning.rules import top_categories
from hp.domain.targeting import loyalty_sku, new_product, policy, sku_personal
from hp.domain.winback import policy as winback
from hp.domain.winback import segments as wb_segments


def offer_skus(ds: dict, cfg: dict) -> list[str]:
    o = cfg["offer"]
    if o.get("skus"):
        return list(o["skus"])
    if winback.is_all(o["category"]):
        return []
    return ds["products"].loc[ds["products"]["category"] == o["category"], "sku"].tolist()


def derive_post_days(cat_feats: pd.DataFrame, eligible_ids, w: dict) -> int:
    if w.get("post_days"):
        return int(w["post_days"])
    iv = cat_feats.loc[cat_feats["account_id"].isin(set(eligible_ids)), "interval_shrunk"].dropna()
    d = float(iv.quantile(w.get("post_quantile", 0.75))) if len(iv) else 28.0
    d = min(max(d, w.get("post_min_days", 14)), w.get("post_max_days", 56))
    return int(math.ceil(d / 7) * 7)


_ACCT_CACHE: dict = {}


def _account_features_cached(lines: pd.DataFrame, as_of) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of)))
    if key not in _ACCT_CACHE:
        if len(_ACCT_CACHE) > 16:
            _ACCT_CACHE.clear()
        _ACCT_CACHE[key] = features.account_features(lines, as_of)
    return _ACCT_CACHE[key]


def account_profile(lines: pd.DataFrame, as_of) -> pd.DataFrame:
    return _account_features_cached(lines, as_of)


_VISIT_CACHE: dict = {}


def visit_features(lines: pd.DataFrame, as_of, shrink_k: float = 3.0, lookback_days: int = 365) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of)), shrink_k, lookback_days)
    if key not in _VISIT_CACHE:
        if len(_VISIT_CACHE) > 16:
            _VISIT_CACHE.clear()
        _VISIT_CACHE[key] = features.category_features(lines, as_of, None, shrink_k, lookback_days)
    return _VISIT_CACHE[key]


_SIM_CACHE: dict = {}
_FAV_CACHE: dict = {}


def favorite_skus(lines: pd.DataFrame, as_of, lookback_days: int = 365, shrink_k: float = 3.0) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of)), lookback_days, shrink_k)
    if key not in _FAV_CACHE:
        if len(_FAV_CACHE) > 8:
            _FAV_CACHE.clear()
        _FAV_CACHE[key] = sku_personal.favorite(lines, as_of, lookback_days, shrink_k)
    return _FAV_CACHE[key]


def discovery_model(lines: pd.DataFrame, as_of, lookback_days: int = 365) -> tuple[pd.DataFrame, pd.DataFrame]:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of)), lookback_days)
    if key not in _SIM_CACHE:
        if len(_SIM_CACHE) > 8:
            _SIM_CACHE.clear()
        m = similarity.share_matrix(lines, as_of, lookback_days)
        _SIM_CACHE[key] = (m, similarity.category_similarity(m))
    return _SIM_CACHE[key]


_NEW_CACHE: dict = {}
_PROP_CACHE: dict = {}
PROPENSITY_HIGH = "will_buy_without_offer"
PROPENSITY_LOW = "unlikely_to_buy_sku"
UPLIFT_NONE = "no_predicted_uplift"
CHALLENGER_SLICE = "reserved_challenger_test"
CHAMPION_SLICE = "served_by_champion_policy"


def prm_propensity(lines: pd.DataFrame, as_of, r: dict, extra: pd.DataFrame | None = None, products=None):
    key = (id(lines), len(lines), id(extra), 0 if extra is None else len(extra), str(pd.Timestamp(as_of)),
           r["horizon_days"], r["train_origins"],
           r["origin_step_days"], r["min_sku_days"], r["shrink_k"], r["max_train_rows"], r["min_auc"], id(products),
           json.dumps(r.get("ppi"), sort_keys=True))
    if key not in _PROP_CACHE:
        if len(_PROP_CACHE) > 4:
            _PROP_CACHE.clear()
        args = (as_of, r["horizon_days"], r["train_origins"], r["origin_step_days"], r["min_sku_days"], r["shrink_k"],
                r["max_train_rows"], r["lookback_days"])
        df = ppi_service.enrich(sku_propensity.training(lines, *args), lines, products, as_of, r)
        n_app = len(df)
        if extra is not None and len(extra):
            df = pd.concat([df, ppi_service.enrich(sku_propensity.training(extra, *args), extra, products, as_of, r)])
            if len(df) > int(r["max_train_rows"]):
                df = df.sample(int(r["max_train_rows"]), random_state=sku_propensity.SEED)
        model, val = ppi_service.fit_best(df, sku_propensity.FEATURES, sku_propensity.fit, sku_propensity.validate, r)
        val.update({"rows_app": int(n_app), "rows_non_app": int(len(df) - min(n_app, len(df)))})
        _PROP_CACHE[key] = (model, val)
    return _PROP_CACHE[key]


def _prm_ml(lines, as_of, fav, catf, ml: dict, secret: bytes, full_gain: float, extra=None, products=None):
    r = ml["rules"]
    model, _ = prm_propensity(lines, as_of, r, extra, products)
    if model is None or not ml.get("phase"):
        return None, catf
    cand = fav[fav["n_sku_days"] >= int(r["min_sku_days"])]
    reason = pd.Series("", index=fav["account_id"].astype(str).to_numpy(), dtype=object)
    if cand.empty:
        return reason, catf
    x = sku_propensity.features(lines, cand, as_of, r["lookback_days"])
    x = ppi.join(x, ppi_service.for_models([model, ml.get("uplift")], lines, products, as_of, r.get("ppi")))
    p = pd.Series(sku_propensity.predict(model, x), index=x.index)
    reason[p[p > float(r["p_max"])].index] = PROPENSITY_HIGH
    reason[p[p < float(r["p_min"])].index] = PROPENSITY_LOW
    ids = catf["account_id"].astype(str)
    score = ids.map(1.0 - p).fillna(0.0) * catf["affinity"].to_numpy()
    if ml.get("uplift") is not None:
        u = pd.Series(uplift_model.predict(ml["uplift"], x), index=x.index)
        explore = hmac_uniform(u.index.to_numpy(), secret, "uplift|explore") < float(r["uplift_explore_share"])
        none = u[(u.to_numpy() <= 0) & ~explore].index
        reason[none[reason.reindex(none).to_numpy() == ""]] = UPLIFT_NONE
        score = ids.map(u.rank(pct=True)).fillna(0.0)
        catf = catf.assign(uplift=ids.map(u).to_numpy())
    return reason, catf.assign(p_buy=ids.map(p).to_numpy(), affinity=score.to_numpy(), overdue_ratio=full_gain)




def new_product_options(lines: pd.DataFrame, as_of, r: dict) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of)), json.dumps(r, sort_keys=True))
    if key not in _NEW_CACHE:
        if len(_NEW_CACHE) > 8:
            _NEW_CACHE.clear()
        look = int(r["lookback_days"])
        cats = top_categories(lines, as_of, r.get("max_categories"), look)
        share, sim = discovery_model(lines, as_of, look)
        _NEW_CACHE[key] = new_product.options(lines, as_of, r, cats, share, sim)
    return _NEW_CACHE[key]


_CHOICE_CACHE: dict = {}


def _ppi_choice(opts: pd.DataFrame, lines: pd.DataFrame, ds: dict, as_of, secret: bytes) -> pd.DataFrame:
    pc = ds.get("ppi_choice")
    if not pc or opts.empty:
        return opts
    pp = ppi_service.frame(lines, ds.get("products"), as_of, pc["ppi"])
    if pp is None:
        return opts
    key = (id(lines), len(lines), id(ds["products"]), str(pd.Timestamp(as_of).date()))
    if key not in _CHOICE_CACHE:
        _CHOICE_CACHE.clear()
        _CHOICE_CACHE[key] = sku_choice.Profile(lines, ds["products"], as_of, pp)
    ids = pd.Index(opts["account_id"].astype(str).unique())
    mine = ids if pc["stage"] == "adopted" else ids[hmac_uniform(ids.to_numpy(), secret, "ppi|choice") < float(pc["share"])]
    out = sku_choice.rerank(opts, _CHOICE_CACHE[key], mine)
    arm = out["account_id"].astype(str).isin(set(mine))
    return out.assign(sku_choice=arm.map({True: sku_choice.PPI_ARM, False: sku_choice.RULE_ARM}).to_numpy())


def _sow_choice(opts: pd.DataFrame, lines: pd.DataFrame, ds: dict, as_of, r: dict, secret: bytes) -> pd.DataFrame:
    sc = ds.get("sow_choice")
    if not sc or opts.empty:
        return opts
    ids = pd.Index(opts["account_id"].astype(str).unique())
    mine = ids if sc["stage"] == "adopted" else ids[hmac_uniform(ids.to_numpy(), secret, "sow|choice") < float(sc["share"])]
    return sow.mix(opts, sow_service.options(lines, as_of, r, sc["sow"]), mine)


def _arbitrate(elig: pd.DataFrame, ds: dict, lines: pd.DataFrame, acct: pd.DataFrame, as_of, wb: bool) -> pd.DataFrame:
    r = ds.get("arbitration")
    if not r or not r.get("enabled", True):
        return elig
    visits, _ = visit_features(lines, as_of)
    ids = elig["account_id"]
    rec = ids.map(acct.set_index("account_id")["recency_days"]).fillna(10 ** 6)
    ratio = ids.map(visits.set_index("account_id")["overdue_ratio"])
    return arbitration.apply(elig, rec, ratio, wb, r)


def build_targeting(ds: dict, lines: pd.DataFrame, cfg: dict, as_of, secret: bytes) -> tuple[pd.DataFrame, dict]:
    acct = _account_features_cached(lines, as_of)
    t = cfg["targeting"]
    avr = None
    if winback.is_winback(cfg):
        visits, prior = visit_features(lines, as_of, t["interval_shrinkage_k"], t["affinity_lookback_days"])
        catf = winback.lapse_frame(visits, acct)
        elig = winback.eligibility(ds["accounts"], acct, ds["store_sku"], cfg["eligibility"])
        ratio = cfg["eligibility"].get("min_lapse_ratio")
        if ratio is not None:
            catf = wb_segments.frame(catf, acct, float(cfg["offer"].get("voucher_share") or 0.0),
                                     cfg["offer"].get("max_discount_rp"), float(ratio))
            elig = wb_segments.lapse_filter(elig, catf, float(ratio))
            if ds.get("wbk_ml"):
                ml = ds["wbk_ml"]
                pp = ppi_service.for_models([ml.get("propensity_model"), ml.get("uplift")], lines, ds.get("products"),
                                            as_of, ml["rules"].get("ppi"))
                elig, catf = winback_targeting.apply(lines, as_of, elig, catf, ml, secret, t["overdue_gain"]["full_from"],
                                                     pp)
    elif new_product.is_new_product(cfg):
        r = new_product.rules(cfg)
        visits, prior = visit_features(lines, as_of, t["interval_shrinkage_k"], t["affinity_lookback_days"])
        v = visits.set_index(visits["account_id"].astype(str))
        opts = _ppi_choice(_sow_choice(new_product_options(lines, as_of, r), lines, ds, as_of, r, secret), lines, ds,
                           as_of, secret)
        econ = sku_personal.economics(lines, as_of, opts["sku"].unique(), t["affinity_lookback_days"])
        chosen, failed = new_product.pick(opts, ds["accounts"], ds["store_sku"],
                                          econ["margin"], cfg["offer"]["discount_pct"],
                                          cfg["eligibility"].get("min_margin_after_discount", 0.0))
        elig = new_product.eligibility(ds["accounts"], acct, ds["store_sku"], chosen, failed, v["overdue_ratio"],
                                       cfg["eligibility"], r)
        catf = new_product.score_frame(chosen, v["interval_shrunk"], t["overdue_gain"]["full_from"])
        catf = catf.assign(account_id=catf["account_id"].astype(elig["account_id"].dtype))
    elif recovery.is_avr(cfg):
        visits, prior = visit_features(lines, as_of, t["interval_shrinkage_k"], t["affinity_lookback_days"])
        elig, catf, avr = availability_service.target(ds, lines, cfg, as_of, acct, visits, t["overdue_gain"]["full_from"])
    elif complement.is_complement(cfg):
        comp, prior = features.category_features(lines, as_of, cfg["offer"]["category"], t["interval_shrinkage_k"],
                                                 t["affinity_lookback_days"])
        anchor, _ = features.category_features(lines, as_of, complement.anchor_of(cfg), t["interval_shrinkage_k"],
                                               t["affinity_lookback_days"])
        rules = {**cfg["eligibility"], "full_gain_ratio": t["overdue_gain"]["full_from"]}
        catf = complement.score_frame(anchor, comp, rules)
        elig = complement.eligibility(ds["accounts"], acct, ds["store_sku"], offer_skus(ds, cfg), rules, anchor, comp)
    elif bundle.is_bundle(cfg):
        comp, prior = features.category_features(lines, as_of, cfg["offer"]["category"], t["interval_shrinkage_k"],
                                                 t["affinity_lookback_days"])
        anchor, _ = features.category_features(lines, as_of, bundle.anchor_of(cfg), t["interval_shrinkage_k"],
                                               t["affinity_lookback_days"])
        rate = bundle.together_rate(lines, as_of, bundle.anchor_of(cfg), cfg["offer"]["category"],
                                    t["affinity_lookback_days"])
        rules = {**cfg["eligibility"], "full_gain_ratio": t["overdue_gain"]["full_from"]}
        catf = bundle.score_frame(anchor, comp, rate, rules)
        elig = bundle.eligibility(ds["accounts"], acct, ds["store_sku"], offer_skus(ds, cfg), rules, anchor, comp, rate)
        ml = ds.get("bnd_ml")
        pm = ((ml or {}).get("pairs") or {}).get(bundle_targeting.pair_key(bundle.anchor_of(cfg), cfg["offer"]["category"]))
        if ml and ml.get("phase") and pm and pm.get("model") is not None:
            pp = ppi_service.for_models([pm["model"], ml.get("uplift")], lines, ds.get("products"), as_of,
                                        ml["rules"].get("ppi"))
            elig, catf = bundle_targeting.apply(lines, as_of, bundle.anchor_of(cfg), cfg["offer"]["category"], elig,
                                                catf, ml, pm["model"], secret, t["overdue_gain"]["full_from"], pp)
    elif discovery.is_discovery(cfg):
        target, prior = features.category_features(lines, as_of, cfg["offer"]["category"], t["interval_shrinkage_k"],
                                                   t["affinity_lookback_days"])
        m, sim = discovery_model(lines, as_of, t["affinity_lookback_days"])
        catf = discovery.score_frame(target, similarity.scores(m, sim, cfg["offer"]["category"]),
                                     t["overdue_gain"]["full_from"])
        elig = discovery.eligibility(ds["accounts"], acct, ds["store_sku"], offer_skus(ds, cfg), cfg["eligibility"],
                                     target)
    elif loyalty_sku.is_loyalty_sku(cfg):
        fav = favorite_skus(lines, as_of, t["affinity_lookback_days"], t["interval_shrinkage_k"])
        econ = sku_personal.economics(lines, as_of, fav["sku"].unique(), t["affinity_lookback_days"])
        catf, prior = sku_personal.score_frame(fav), float(fav["interval_shrunk"].median()) if len(fav) else 14.0
        ml = ds.get("loy_ml")
        if ml and ml.get("phase"):
            pp = ppi_service.for_models([ml.get("buy_model"), ml.get("risk_model"), ml.get("uplift")], lines,
                                        ds.get("products"), as_of, ml["rules"].get("ppi"))
            override, catf = loyalty_targeting.apply(lines, as_of, fav, catf, ml, secret, t["overdue_gain"]["full_from"],
                                                     pp)
        else:
            override = loyalty_sku.rule_override(fav)
        rules = loyalty_sku.margin_rules(cfg, float(cfg["offer"].get("redemption_share") or 1.0))
        elig = sku_personal.eligibility(ds["accounts"], acct, ds["store_sku"], fav, econ, rules, override)
        catf = catf.assign(account_id=catf["account_id"].astype(elig["account_id"].dtype))
    elif sku_promo.is_supplier_sku(cfg):
        promo = cfg["supplier"]["promo"]
        tm = sku_promo.terms(lines, as_of, promo, ds["products"],
                             float(cfg["eligibility"].get("min_margin_after_discount", 0.0)), t["affinity_lookback_days"])
        fav = sku_promo.assign(lines, as_of, tm, t["affinity_lookback_days"], t["interval_shrinkage_k"])
        catf = sku_personal.score_frame(fav).assign(affinity=lambda x: x["affinity"].fillna(0.0))
        prior = float(fav["interval_shrunk"].median()) if len(fav) else 14.0
        override = sku_promo.override(fav)
        ml = ds.get("sup_ml")
        pm = ((ml or {}).get("promos") or {}).get(str(promo["promo_id"]))
        if ml and ml.get("phase") and pm and pm.get("model") is not None:
            pp = ppi_service.for_models([pm["model"], ml.get("uplift")], lines, ds.get("products"), as_of,
                                        ml["rules"].get("ppi"))
            override, catf = supplier_targeting.apply(lines, as_of, fav, tm, catf, override, ml, pm["model"], secret,
                                                      t["overdue_gain"]["full_from"], pp)
        rules = {**cfg["eligibility"], "discount_pct": 0.0, "min_sku_days": 0}
        elig = sku_personal.eligibility(ds["accounts"], acct, ds["store_sku"], fav, sku_promo.margin_table(tm), rules,
                                        override)
        catf = catf.assign(account_id=catf["account_id"].astype(elig["account_id"].dtype))
    elif sku_personal.is_sku(cfg):
        fav = favorite_skus(lines, as_of, t["affinity_lookback_days"], t["interval_shrinkage_k"])
        econ = sku_personal.economics(lines, as_of, fav["sku"].unique(), t["affinity_lookback_days"])
        catf, prior = sku_personal.score_frame(fav), float(fav["interval_shrunk"].median()) if len(fav) else 14.0
        rules = {**cfg["eligibility"], "discount_pct": cfg["offer"]["discount_pct"]}
        override = None
        if ds.get("prm_ml"):
            override, catf = _prm_ml(lines, as_of, fav, catf, ds["prm_ml"], secret, t["overdue_gain"]["full_from"],
                                     ds.get("train_lines"), ds.get("products"))
        elig = sku_personal.eligibility(ds["accounts"], acct, ds["store_sku"], fav, econ, rules, override)
        catf = catf.assign(account_id=catf["account_id"].astype(elig["account_id"].dtype))
    else:
        catf, prior = features.category_features(lines, as_of, cfg["offer"]["category"], t["interval_shrinkage_k"],
                                                 t["affinity_lookback_days"])
        elig = policy.eligibility(ds["accounts"], acct, ds["store_sku"], offer_skus(ds, cfg), cfg["eligibility"])
        if replenishment.needs_regular_buyers(cfg):
            elig = replenishment.regular_buyers(elig, catf, cfg["eligibility"])
    elig = _arbitrate(elig, ds, lines, acct, as_of, winback.is_winback(cfg))
    if ds.get("nba") and not winback.is_winback(cfg):
        segs = None
        if ds["nba"].get("segment_weights"):
            seg = rfm_segments(acct)
            seg = (lco_service.stages(lines, as_of, ds["nba"].get("lco") or lco_service.rules({}))
                   if ds["nba"].get("segmentation") == "lifecycle"
                   else seg.set_index(seg["account_id"].astype(str))["segment"].astype(str))
            segs = elig["account_id"].astype(str).map(seg).fillna("unknown")
        elig = nba.apply(elig, cfg.get("program") or "promotion", secret, as_of, ds["nba"], ds["nba"]["programs"],
                         segs)
    _contact_exclusions(elig, ds.get("contact_policy"), as_of)
    _propensity_exclusions(elig, ds.get("propensity_exclusion"), lines, as_of, cfg)
    sl, salt = ((ds.get("prm_slice"), "prm|challenger") if sku_personal.is_sku(cfg) else
                (ds.get("loy_slice"), "loy|challenger") if loyalty_sku.is_loyalty_sku(cfg) else
                (ds.get("wbk_slice"), "wbk|challenger") if winback.is_winback(cfg) else
                (ds.get("bnd_slice"), "bnd|challenger") if bundle.is_bundle(cfg) and cfg["offer"]["category"] in
                (ds.get("bnd_slice") or {}).get("cats", []) else
                (ds.get("sup_slice"), "sup|challenger") if sku_promo.is_supplier_sku(cfg) and cfg["offer"]["category"] in
                (ds.get("sup_slice") or {}).get("cats", []) else (None, ""))
    if sl:
        inside = hmac_uniform(elig["account_id"].astype(str).to_numpy(), secret, salt) < float(sl["share"])
        out = (~inside if sl["keep"] == "challenger" else inside) & elig["eligible"].to_numpy(bool)
        elig.loc[out, ["eligible", "ineligible_reason"]] = [False, CHALLENGER_SLICE if sl["keep"] == "champion"
                                                           else CHAMPION_SLICE]
    held = global_holdout_mask(elig["account_id"], secret, cfg["eligibility"].get("global_holdout_share")) & elig["eligible"]
    elig.loc[held, ["eligible", "ineligible_reason"]] = [False, "global_holdout"]
    frac = cfg["eligibility"].get("queue_fraction")
    if frac is not None and float(frac) < 1.0:
        key = f"{cfg.get('program') or 'promotion'}|{cfg['offer'].get('category')}"
        rest = nba.spare(elig["account_id"], secret, key, float(frac)) & elig["eligible"].to_numpy(bool)
        elig.loc[rest, ["eligible", "ineligible_reason"]] = [False, nba.QUEUE_SPARE]
    scored = policy.score_and_select(elig, catf, t, secret, cfg["experiment_id"])
    post = derive_post_days(catf, scored.loc[scored["eligible"], "account_id"], cfg["windows"])
    meta = {"as_of": str(pd.Timestamp(as_of).date()), "policy_version": policy.policy_version(t),
            "category_prior_interval_days": prior, "n_eligible": int(scored["eligible"].sum()),
            "n_selected_s1": scored.attrs["n_selected"], "n_target_s1": scored.attrs["n_target"],
            "derived_post_days": post}
    if avr:
        meta["availability"] = avr
    return scored, meta


_NEAR_CERTAIN: dict = {}


def _propensity_exclusions(elig: pd.DataFrame, pe: dict | None, lines: pd.DataFrame, as_of, cfg: dict) -> None:
    if not pe or cfg["offer"].get("unit") == sku_personal.UNIT or (cfg.get("program") or "promotion") not in pe.get("programs", ["promotion"]):
        return
    c, thr = cfg["offer"]["category"], float(pe.get("threshold", 0.9))
    key = (str(pd.Timestamp(as_of).date()), c, thr, len(lines))
    if key not in _NEAR_CERTAIN:
        _NEAR_CERTAIN.clear()
        _NEAR_CERTAIN[key] = propensity.near_certain(lines, as_of, c, thr)
    hit = elig["account_id"].astype(str).isin(_NEAR_CERTAIN[key]) & elig["eligible"]
    elig.loc[hit, ["eligible", "ineligible_reason"]] = [False, "near_certain_buyer"]


def _contact_exclusions(elig: pd.DataFrame, cp: dict | None, as_of) -> None:
    if not cp or pd.Timestamp(cp["as_of"]) != pd.Timestamp(as_of).normalize() or cp["blocked"].empty:
        return
    reason = elig["account_id"].astype(str).map(cp["blocked"])
    hit = reason.notna() & elig["eligible"]
    elig.loc[hit, "eligible"] = False
    elig.loc[hit, "ineligible_reason"] = reason[hit]


def outcome_window(cfg: dict, t0, post_days: int) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    t0 = pd.Timestamp(t0)
    w = cfg["windows"]
    return t0 - pd.Timedelta(days=w["pre_days"]), t0, t0 + pd.Timedelta(days=w["treatment_days"] + post_days)


_HIST_CACHE: dict = {}
HIST_CACHE_MAX = 24


def historical_frame_full(ds: dict, lines: pd.DataFrame, cfg: dict, t0, secret: bytes):
    key = (id(lines), len(lines), str(pd.Timestamp(t0)), cfg["offer"]["category"], (ds.get("contact_policy") or {}).get("key"),
           json.dumps(ds.get("arbitration"), sort_keys=True), json.dumps(ds.get("nba"), sort_keys=True),
           json.dumps(ds.get("prm_slice"), sort_keys=True), json.dumps(ds.get("wbk_slice"), sort_keys=True),
           (ds.get("wbk_ml") or {}).get("key"), (ds.get("loy_ml") or {}).get("key"),
           json.dumps(ds.get("loy_slice"), sort_keys=True), (ds.get("bnd_ml") or {}).get("key"),
           json.dumps(ds.get("bnd_slice"), sort_keys=True), (ds.get("sup_ml") or {}).get("key"),
           json.dumps(ds.get("sup_slice"), sort_keys=True),
           json.dumps([cfg["targeting"], cfg["windows"], cfg["eligibility"], cfg["offer"].get("skus"), cfg.get("program"),
                       cfg["offer"].get("discount_pct") if cfg["offer"].get("unit") == sku_personal.UNIT else None,
                       cfg["offer"].get("redemption_share"),
                       cfg.get("new_product"), (ds.get("prm_ml") or {}).get("key"),
                       cfg.get("complement"), cfg.get("bundle"), (cfg.get("supplier") or {}).get("promo"),
                       cfg.get("availability"), str(ds.get("stock_date")), id(ds.get("stockout"))],
                      sort_keys=True))
    if key in _HIST_CACHE:
        _HIST_CACHE[key] = _HIST_CACHE.pop(key)
        return _HIST_CACHE[key]
    while len(_HIST_CACHE) >= HIST_CACHE_MAX:
        _HIST_CACHE.pop(next(iter(_HIST_CACHE)))
    _HIST_CACHE[key] = _historical_frame_full(ds, lines, cfg, t0, secret)
    return _HIST_CACHE[key]


def _historical_frame_full(ds: dict, lines: pd.DataFrame, cfg: dict, t0, secret: bytes):
    t0 = pd.Timestamp(t0)
    scored0, meta0 = build_targeting(ds, lines, cfg, t0, secret)
    out_days = cfg["windows"]["treatment_days"] + meta0["derived_post_days"]
    th = t0 - pd.Timedelta(days=out_days)
    scored, meta = build_targeting(ds, lines, cfg, th, secret)
    e = scored[scored["eligible"]]
    pre_start, start, end = outcome_window(cfg, th, meta0["derived_post_days"])
    if cfg["offer"].get("unit") == sku_personal.UNIT and "sku" in e:
        cat_lines = sku_personal.pair_lines(lines, e[["account_id", "sku"]], start, end)
    else:
        cat_lines = winback.category_lines(lines, cfg["offer"]["category"])
    hist = pd.DataFrame({
        "account_id": e["account_id"].to_numpy(), "s_flag": e["s_flag"].to_numpy(),
        "x": account_window_sum(lines, e["account_id"], pre_start, start).to_numpy(),
        "y": account_window_sum(lines, e["account_id"], start, end).to_numpy(),
        "y_cat": account_window_sum(cat_lines, e["account_id"], start, end).to_numpy(),
    })
    meta.update({"hist_window": [str(start.date()), str(end.date())],
                 "hist_window_overlaps_ramadan": overlaps_ramadan(start, end)})
    return hist, meta, scored0, meta0


def historical_frame(ds: dict, lines: pd.DataFrame, cfg: dict, t0, secret: bytes) -> tuple[pd.DataFrame, dict]:
    hist, meta, _, meta0 = historical_frame_full(ds, lines, cfg, t0, secret)
    meta["n_eligible_t0"] = meta0["n_eligible"]
    return hist, meta


def build_outcomes(lines: pd.DataFrame, assign_df: pd.DataFrame, cfg: dict, t0, post_days: int,
                   secret: bytes) -> pd.DataFrame:
    pre_start, start, end = outcome_window(cfg, t0, post_days)
    ids = lines.loc[lines["account_id"].notna(), "account_id"].unique()
    pid_map = pd.Series(pseudonymize(ids, secret), index=ids)
    lp = lines.loc[lines["account_id"].notna(), ["account_id", "ts", "contribution"]].copy()
    lp["account_pid"] = lp["account_id"].map(pid_map)
    pids = assign_df["account_pid"]
    y = account_window_sum(lp, pids, start, end, id_col="account_pid")
    x = account_window_sum(lp, pids, pre_start, start, id_col="account_pid")
    cost = cfg["offer"].get("variable_cost_per_assigned_account") or 0.0
    out = assign_df.copy()
    out["y"] = out["account_pid"].map(y).to_numpy()
    out["x"] = out["account_pid"].map(x).to_numpy()
    out["k"] = out["z_offer"] * float(cost)
    return out


def clear_caches() -> None:
    for cache in (_ACCT_CACHE, _VISIT_CACHE, _SIM_CACHE, _FAV_CACHE, _NEW_CACHE, _PROP_CACHE, _HIST_CACHE):
        cache.clear()
