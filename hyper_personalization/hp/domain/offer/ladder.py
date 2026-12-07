from __future__ import annotations

import pandas as pd

from hp.domain.offer import arms
from hp.domain.targeting import sku_personal
from hp.domain.winback import policy as winback
from hp.domain.winback import segments

MESSAGE = segments.MESSAGE
WINBACK = "winback"
SKU = "sku"
REMINDER_CHANNEL = "in_app_notification"
SKU_DEFAULTS = {"ladder_days": 7}


def rules(gov: dict, cfg: dict) -> dict | None:
    if winback.is_winback(cfg) and cfg["eligibility"].get("min_lapse_ratio") is not None:
        r = segments.rules(gov)
        return {"kind": WINBACK, "days": int(r["ladder_days"] or 0), "min_voucher_rp": float(r["min_voucher_rp"]),
                "budget_rp": r["budget_per_cycle_rp"]}
    if sku_personal.is_sku(cfg):
        r = {**SKU_DEFAULTS, **(gov.get("promotion") or {})}
        return {"kind": SKU, "days": int(r["ladder_days"] or 0), "min_voucher_rp": 0.0, "budget_rp": None}
    return None


def days(gov: dict, cfg: dict) -> int:
    r = rules(gov, cfg)
    return r["days"] if r else 0


def as_message(pay: pd.DataFrame, kind: str) -> pd.DataFrame:
    out = pay.copy()
    out["discount_pct"] = 0
    out["max_units"] = 0
    out["arm"] = arms.MESSAGE_ONLY
    out["benefit"] = MESSAGE
    if kind == SKU:
        out["channel"] = REMINDER_CHANNEL
    return out


def away(lines: pd.DataFrame, cands: pd.DataFrame, kind: str, since, until) -> pd.Series:
    if kind == SKU:
        bought = sku_personal.pair_lines(lines, cands[["account_id", "sku"]], since, until)
        done = set(bought["account_id"].astype(str) + "|" + bought["sku"].astype(str))
        key = cands["account_id"].astype(str) + "|" + cands["sku"].astype(str)
        return ~key.isin(done)
    return segments.not_returned(lines, cands["account_id"], since, until)


def pick(cands: pd.DataFrame, r: dict) -> pd.DataFrame:
    c = cands.copy()
    if "allowance_rp" not in c:
        c["allowance_rp"] = 0.0
    if r["kind"] == WINBACK:
        return segments.ladder_pick(c, r["min_voucher_rp"], r["budget_rp"])
    return c.sort_values("score", ascending=False)
