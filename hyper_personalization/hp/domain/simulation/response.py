from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

SALTS = ("delivery", "view", "redeem", "convert", "timing", "optout", "complaint", "viewtime")


def hashed_uniform(keys, seed: int, salt: str) -> np.ndarray:
    return np.array([int.from_bytes(hashlib.sha256(f"{seed}|{salt}|{k}".encode()).digest()[:8], "big") / 2.0 ** 64
                     for k in keys], dtype=float)


def hashed_draws(keys, seed: int) -> dict:
    return {s: hashed_uniform(keys, seed, s) for s in SALTS}


def random_draws(n: int, rng: np.random.Generator) -> dict:
    return {s: rng.random(n) for s in SALTS}


RARE_BUYER_P0 = 0.2


def heterogeneity(p0: np.ndarray, scenario: dict) -> np.ndarray:
    h = float(scenario.get("heterogeneity", 0.0) or 0.0)
    if h <= 0:
        return np.ones(len(p0), dtype=float)
    p0 = np.asarray(p0, dtype=float)
    return np.where(p0 < float(scenario.get("rare_buyer_p0", RARE_BUYER_P0)), 1.0 + h, max(1.0 - h / 2.0, 0.0))


def odds_lift(slope: float, discount_pct: float, multiplier: float) -> float:
    return float(np.exp(max(slope, 0.0) * multiplier * discount_pct / 100.0))


def conversion(p0: np.ndarray, lift: float) -> np.ndarray:
    p0 = np.clip(np.asarray(p0, dtype=float), 1e-4, 0.98)
    odds = lift * p0 / (1 - p0)
    p1 = odds / (1 + odds)
    return np.clip((p1 - p0) / (1 - p0), 0.0, 1.0)


def respond(v: pd.DataFrame, lift, params: dict, u: dict, terms: pd.DataFrame | None = None) -> pd.DataFrame:
    pct = (terms["cost_pct"].to_numpy(float) if terms is not None else v["discount_pct"].to_numpy(float)) / 100.0
    cap_units = v["max_units"].to_numpy(float)
    view_rate = terms["view_rate"].to_numpy(float) if terms is not None else float(params["view_rate"])
    attach = terms["attach"].to_numpy(float) if terms is not None else 1.0
    delivered = u["delivery"] >= float(params["delivery_failure_rate"])
    viewed = delivered & (u["view"] < view_rate)
    anyway = v["real_buy"].to_numpy(bool)
    redeem_anyway = viewed & anyway & (u["redeem"] < float(params["redeem_if_buying"]))
    trial = terms["trial"].to_numpy(float) if terms is not None and "trial" in terms else 0.0
    chance = np.clip(conversion(v["p0"].to_numpy(float), lift) * attach + trial, 0.0, 1.0)
    incremental = viewed & ~anyway & (u["convert"] < chance)
    real_value = v["real_value"].fillna(0.0).to_numpy(float)
    real_price = v["real_unit_price"].fillna(v["unit_price"]).to_numpy(float)
    ticket, price, margin = (v[c].to_numpy(float) for c in ("ticket", "unit_price", "margin"))
    disc_anyway = pct * np.minimum(real_value, cap_units * real_price)
    disc_inc = pct * np.minimum(ticket, cap_units * price)
    if "max_discount_rp" in v:
        cap_rp = v["max_discount_rp"].fillna(np.inf).to_numpy(float)
        disc_anyway, disc_inc = np.minimum(disc_anyway, cap_rp), np.minimum(disc_inc, cap_rp)
    trip_net = float(params["new_trip_share"]) * np.maximum(v["trip_net"].to_numpy(float) - ticket, 0.0)
    trip_contrib = trip_net * v["trip_margin"].to_numpy(float)
    pull_net = float(params["pull_forward_share"]) * ticket
    pull = pull_net * margin
    inc_contrib = ticket * margin - disc_inc + trip_contrib - pull
    days = v["valid_days"].to_numpy(float)
    inc_ts = pd.to_datetime(v["valid_from"]) + pd.to_timedelta(np.floor(u["timing"] * days) * 86400 + 43200, unit="s")
    out = pd.DataFrame({
        "voucher_id": v["voucher_id"].to_numpy(), "account_id": v["account_id"].to_numpy(),
        "delivered": delivered, "viewed": viewed, "redeemed": redeem_anyway | incremental,
        "incremental": incremental, "subsidized": redeem_anyway,
        "discount_rp": np.where(redeem_anyway, disc_anyway, np.where(incremental, disc_inc, 0.0)),
        "inc_ticket": np.where(incremental, ticket, 0.0), "inc_trip_net": np.where(incremental, trip_net, 0.0),
        "inc_trip_contrib": np.where(incremental, trip_contrib, 0.0), "pull_contrib": np.where(incremental, pull, 0.0),
        "pull_net": np.where(incremental, pull_net, 0.0),
        "event_ts": np.where(incremental, inc_ts, pd.to_datetime(v["real_ts"])),
        "contribution_delta": np.where(redeem_anyway, -disc_anyway, np.where(incremental, inc_contrib, 0.0)),
    })
    out["event_ts"] = pd.to_datetime(out["event_ts"])
    return out
