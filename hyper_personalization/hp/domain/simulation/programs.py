from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.timing_channel.schedule import POS

DEFAULTS = {"reminder_log_odds": 0.15, "points_perceived_value": 0.6, "points_cost_ratio": 0.7,
            "bundle_attach": 0.5, "personal_timing_view_boost": 0.08, "promo_awareness": 1.0, "discovery_trial": 0.0}
TRIAL_FULL_PCT = 10.0


def _col(v: pd.DataFrame, name: str, default) -> pd.Series:
    return v[name] if name in v else pd.Series(default, index=v.index)


def terms(v: pd.DataFrame, scenario: dict) -> pd.DataFrame:
    p = {**DEFAULTS, **{k: scenario[k] for k in DEFAULTS if k in scenario}}
    pct = v["discount_pct"].astype(float).fillna(0.0)
    points = _col(v, "benefit", None).astype(str).eq("points").to_numpy()
    bundle = _col(v, "bundle_with", None).notna().to_numpy()
    personal = _col(v, "timing_arm", None).astype(str).eq("personal").to_numpy()
    lift_pct = np.where(points, pct * float(p["points_perceived_value"]), pct)
    cost_pct = np.where(points, pct * float(p["points_cost_ratio"]), pct)
    reminder = (pct.to_numpy() == 0)
    pos = _col(v, "channel", None).astype(str).eq(POS).to_numpy()
    sent = float(scenario["view_rate"]) * np.where(personal, 1.0 + float(p["personal_timing_view_boost"]), 1.0)
    view = np.where(pos, float(scenario.get("pos_view_rate", scenario["view_rate"])), sent)
    discovery = (_col(v, "program", None).astype(str).eq("discovery")
                 | _col(v, "source", None).astype(str).eq("discovery")).to_numpy()
    trial = np.where(discovery, float(p["discovery_trial"]) * np.minimum(1.0, pct.to_numpy() / TRIAL_FULL_PCT), 0.0)
    return pd.DataFrame({"lift_pct": lift_pct, "cost_pct": cost_pct, "reminder": reminder,
                         "attach": np.where(bundle, float(p["bundle_attach"]), 1.0),
                         "view_rate": np.clip(view, 0.0, 1.0), "trial": trial}, index=v.index)


def awareness(scenario: dict) -> float:
    return min(1.0, max(float(scenario.get("promo_awareness", DEFAULTS["promo_awareness"])), 0.05))


def reminder_lift(scenario: dict) -> float:
    m = float(scenario.get("slope_multiplier", 1.0))
    return float(np.exp(float(scenario.get("reminder_log_odds", DEFAULTS["reminder_log_odds"])) * m))
