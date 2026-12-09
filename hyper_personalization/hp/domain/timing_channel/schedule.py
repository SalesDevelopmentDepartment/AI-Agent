from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.experiment.randomization import hmac_uniform

PERSONAL = "personal"
FIXED = "fixed"
PUSH = "push"
IN_APP = "in_app_offer"
POS = "pos_voucher"
DEFAULTS = {"enabled": True, "personal_share": 0.5, "fixed_hour": 9, "lead_days": 1, "lookback_days": 180,
            "channels": {PUSH: {"cost_rp": 0.0, "max_per_window": 4, "window_days": 28},
                         IN_APP: {"cost_rp": 0.0, "max_per_window": None, "window_days": 28},
                         POS: {"cost_rp": 0.0, "max_per_window": None, "window_days": 28}}}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("timing_channel") or {})}


def habits(lines: pd.DataFrame, ids, as_of, lookback_days: int = 180) -> pd.DataFrame:
    as_of = pd.Timestamp(as_of)
    ids = pd.Index(pd.Series(list(ids), dtype=str).unique())
    w = lines[(lines["ts"] < as_of) & (lines["ts"] >= as_of - pd.Timedelta(days=lookback_days))
              & lines["account_id"].astype(str).isin(ids)]
    trips = w.groupby(["account_id", "txn_id"])["ts"].min().reset_index()
    trips["account_id"] = trips["account_id"].astype(str)
    trips["day"] = trips["ts"].dt.normalize()
    days = trips[["account_id", "day"]].drop_duplicates().sort_values(["account_id", "day"])
    gap = days.groupby("account_id")["day"].diff().dt.days
    out = pd.DataFrame(index=ids)
    out["last_visit"] = days.groupby("account_id")["day"].max()
    out["interval_days"] = gap.groupby(days["account_id"]).median()
    out["hour"] = trips.groupby("account_id")["ts"].agg(lambda s: int(s.dt.hour.mode().iloc[0]))
    return out


def schedule(pay: pd.DataFrame, accounts: pd.DataFrame, lines: pd.DataFrame, as_of, exp_id: str, secret: bytes,
             r: dict) -> pd.DataFrame:
    if pay.empty:
        return pay.assign(timing_arm=pd.Series(dtype=object), send_date=pd.Series(dtype=object),
                          send_hour=pd.Series(dtype=int))
    out = pay.copy()
    ids = out["account_id"].astype(str)
    h = habits(lines, ids, as_of, int(r["lookback_days"])).reindex(ids)
    start, end = pd.to_datetime(out["valid_from"]), pd.to_datetime(out["valid_to"])
    nxt = pd.to_datetime(h["last_visit"]).to_numpy() + pd.to_timedelta(h["interval_days"].fillna(7.0).to_numpy(), unit="D")
    personal_day = pd.Series(nxt - pd.Timedelta(days=int(r["lead_days"])), index=out.index)
    personal_day = personal_day.fillna(start).clip(lower=start, upper=end - pd.Timedelta(days=1)).where(end > start, start)
    personal = hmac_uniform(ids.to_numpy(), secret, f"{exp_id}|tch") < float(r["personal_share"])
    out["timing_arm"] = np.where(personal, PERSONAL, FIXED)
    out["send_date"] = np.where(personal, personal_day.dt.strftime("%Y-%m-%d"), start.dt.strftime("%Y-%m-%d"))
    hour = h["hour"].fillna(r["fixed_hour"]).astype(int).to_numpy()
    out["send_hour"] = np.where(personal, hour, int(r["fixed_hour"]))
    acc = accounts.assign(account_id=accounts["account_id"].astype(str)).set_index("account_id")
    reach = (acc["push_opt_in"].astype(bool) & acc["valid_device_token"].astype(bool)).reindex(ids).fillna(False)
    app = (acc["app_active"].astype(bool).reindex(ids).fillna(False) if "app_active" in acc
           else pd.Series(True, index=ids))
    base = out["channel"] if "channel" in out else pd.Series(IN_APP, index=out.index)
    out["channel"] = np.where(reach.to_numpy(bool), PUSH,
                              np.where(app.to_numpy(bool), base.fillna(IN_APP).to_numpy(object), POS))
    return out


def apply_caps(pay: pd.DataFrame, recent: pd.DataFrame, r: dict) -> pd.DataFrame:
    if pay.empty or "channel" not in pay:
        return pay
    out = pay.copy()
    push = (r.get("channels") or {}).get(PUSH) or {}
    cap = push.get("max_per_window")
    out["push_capped"] = False
    if cap is not None and len(recent):
        n = recent[recent["channel"] == PUSH].groupby(recent["account_id"].astype(str)).size()
        over = (out["channel"] == PUSH) & (out["account_id"].astype(str).map(n).fillna(0) >= int(cap))
        out.loc[over, "channel"] = IN_APP
        out.loc[over, "push_capped"] = True
    return out


def channel_cost(pay: pd.DataFrame, r: dict) -> dict:
    ch = r.get("channels") or {}
    counts = pay["channel"].value_counts().to_dict() if "channel" in pay else {}
    cost = {c: float(n) * float((ch.get(c) or {}).get("cost_rp") or 0.0) for c, n in counts.items()}
    return {"counts": {k: int(v) for k, v in counts.items()}, "cost_rp": cost, "total_rp": float(sum(cost.values()))}


def summary_line(pay: pd.DataFrame) -> str:
    if pay.empty or "timing_arm" not in pay:
        return ""
    n_personal = int((pay["timing_arm"] == PERSONAL).sum())
    n_push = int((pay["channel"] == PUSH).sum())
    n_pos = int((pay["channel"] == POS).sum())
    capped = int(pay["push_capped"].sum()) if "push_capped" in pay else 0
    extra = f" {capped:,} member dialihkan ke in-app karena sudah mencapai batas push per periode." if capped else ""
    return (f"- **Waktu & kanal (TCH)**: {n_personal:,} dari {len(pay):,} voucher dikirim pada jadwal personal "
            f"(`send_date`, `send_hour`), sisanya pada jadwal tetap; {n_push:,} lewat push, {n_pos:,} sebagai voucher kasir "
            f"untuk member tanpa app, sisanya in-app.{extra} "
            "App team mengirim sesuai kolom ini.\n")


def arm_effect(pay: pd.DataFrame, redeemed_ids) -> dict:
    if pay.empty or "timing_arm" not in pay:
        return {"available": False}
    red = pay["account_id"].astype(str).isin(set(map(str, redeemed_ids)))
    rows = {}
    for arm in (PERSONAL, FIXED):
        m = (pay["timing_arm"] == arm).to_numpy()
        n, k = int(m.sum()), int(red[m].sum())
        rows[arm] = {"n": n, "redeemed": k, "rate": k / n if n else None}
    p1, p0 = rows[PERSONAL]["rate"], rows[FIXED]["rate"]
    if p1 is None or p0 is None:
        return {"available": False, "arms": rows}
    se = float(np.sqrt(p1 * (1 - p1) / rows[PERSONAL]["n"] + p0 * (1 - p0) / rows[FIXED]["n"]))
    diff = p1 - p0
    return {"available": True, "arms": rows, "diff": diff, "ci": [diff - 1.96 * se, diff + 1.96 * se]}
