from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.preference import ppi
from hp.domain.ml import return_propensity, return_timing, uplift_model
from hp.domain.winback import segments
from hp.domain.winback.policy import STILL_ACTIVE

WILL_RETURN = "will_return_without_offer"
UNLIKELY_RETURN = "unlikely_to_return"
UPLIFT_NONE = "no_predicted_uplift"
SURVIVAL, RULE = "survival", "aturan"
NOT_LAPSED_REASONS = (STILL_ACTIVE, segments.NOT_LAPSED)


def _timing(elig: pd.DataFrame, fr: pd.DataFrame, t: dict, secret: bytes) -> pd.Index:
    ids = elig["account_id"].astype(str)
    inside = hmac_uniform(ids.to_numpy(), secret, "wbk|timing") < float(t["share_members"])
    pool = ids[inside & elig["ineligible_reason"].isin(NOT_LAPSED_REASONS).to_numpy()]
    x = fr.reindex(pd.Index(pool)).dropna(subset=["interval_shrunk"])
    x = x[return_timing.regular(x, t["rules"])]
    d = return_timing.due(t["model"], x, t["rules"])
    return d.index[d["due"].to_numpy(bool)] if len(d) else pd.Index([])


def _tier(fr: pd.DataFrame, ids: pd.Index, ref: pd.Index) -> np.ndarray:
    v = fr["contribution_365"]
    pos = v.reindex(ref).dropna()
    pos = pos[pos > 0]
    if len(pos) < 3:
        return np.full(len(ids), segments.TIERS[1], dtype=object)
    lo, hi = np.quantile(pos, [1 / 3, 2 / 3])
    x = v.reindex(ids).fillna(0.0).to_numpy()
    return np.where(x >= hi, segments.TIERS[0], np.where(x >= lo, segments.TIERS[1], segments.TIERS[2])).astype(object)


def apply(lines: pd.DataFrame, as_of, elig: pd.DataFrame, catf: pd.DataFrame, ml: dict, secret: bytes,
          full_gain: float, pp: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    r = ml["rules"]
    fr = return_propensity.frame(lines, as_of, r["shrink_k"])
    elig, catf = elig.copy(), catf.copy()
    eid, cid = elig["account_id"].astype(str), catf["account_id"].astype(str)
    catf["source"] = RULE
    rule_ok = pd.Index(eid[elig["eligible"].to_numpy(bool)])
    t = ml.get("timing") or {}
    if t.get("used") and t.get("model") is not None:
        flip = _timing(elig, fr, {**t, "rules": r["timing"]}, secret)
        hit = eid.isin(flip).to_numpy()
        elig.loc[hit, ["eligible", "ineligible_reason"]] = [True, ""]
        on = cid.isin(flip).to_numpy()
        catf.loc[on, "source"] = SURVIVAL
        catf.loc[on, "segment"] = _tier(fr, pd.Index(cid[on]), rule_ok) + "|" + SURVIVAL
        catf.loc[on, "overdue_ratio"] = float(full_gain)
    model = ml.get("propensity_model")
    if model is None or not ml.get("phase"):
        return elig, catf
    pool = pd.Index(eid[elig["eligible"].to_numpy(bool)]).difference(pd.Index(cid[catf["source"] == SURVIVAL]))
    x = ppi.join(fr.reindex(pool).dropna(subset=["interval_shrunk"]), pp)
    p = pd.Series(return_propensity.predict(model, x), index=x.index) if len(x) else pd.Series(dtype=float)
    high, low = p[p > float(r["p_max"])].index, p[p < float(r["p_min"])].index
    elig.loc[eid.isin(high).to_numpy(), ["eligible", "ineligible_reason"]] = [False, WILL_RETURN]
    elig.loc[eid.isin(low).to_numpy(), ["eligible", "ineligible_reason"]] = [False, UNLIKELY_RETURN]
    score = catf["affinity"].to_numpy(float) * (1.0 - cid.map(p).fillna(0.0).to_numpy())
    if ml.get("uplift") is not None and len(x):
        u = pd.Series(uplift_model.predict(ml["uplift"], x), index=x.index)
        explore = hmac_uniform(u.index.to_numpy(), secret, "wbk|uplift|explore") < float(r["uplift_explore_share"])
        none = u.index[(u.to_numpy() <= 0) & ~explore]
        hit = eid.isin(none).to_numpy() & elig["eligible"].to_numpy(bool)
        elig.loc[hit, ["eligible", "ineligible_reason"]] = [False, UPLIFT_NONE]
        score = cid.map(u.rank(pct=True)).fillna(0.0).to_numpy()
        catf["uplift"] = cid.map(u).to_numpy()
    surv = (catf["source"] == SURVIVAL).to_numpy()
    catf["p_return"] = cid.map(p).to_numpy()
    catf["affinity"] = np.where(surv, catf["affinity"].to_numpy(float), score)
    catf["overdue_ratio"] = float(full_gain)
    return elig, catf
