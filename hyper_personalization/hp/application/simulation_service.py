from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from hp.domain.simulation import members, programs, response, synthetic_lines
from hp.domain.simulation.calibration import slope_for

VOUCHER_FILE = "simulation__vouchers_RESTRICTED.csv"
LABEL = "SIMULASI"


MAX_LIFT = 1e9


def lifts(v: pd.DataFrame, calibration: dict, scenario: dict, t: pd.DataFrame | None = None) -> np.ndarray:
    if scenario.get("max_conversion"):
        return np.full(len(v), MAX_LIFT)
    t = programs.terms(v, scenario) if t is None else t
    m = float(scenario["slope_multiplier"])
    keys = pd.DataFrame({"c": v["category"].to_numpy(), "d": t["lift_pct"].to_numpy(float)}).drop_duplicates()
    table = {(c, d): response.odds_lift(slope_for(calibration, c), d, m) for c, d in keys.itertuples(index=False)}
    out = np.array([table[(c, float(d))] for c, d in zip(v["category"], t["lift_pct"])], dtype=float)
    return np.where(t["reminder"].to_numpy(bool), programs.reminder_lift(scenario), out)


def simulate(v: pd.DataFrame, calibration: dict, scenario: dict, u: dict) -> pd.DataFrame:
    t = programs.terms(v, scenario)
    return response.respond(v, lifts(v, calibration, scenario, t), scenario, u, t)


class SimulatedWorld:
    def __init__(self, scenario: dict, calibration: dict, seed: int,
                 payloads: Callable[[], list[tuple[str, pd.DataFrame]]], storage=None,
                 home: pd.Series | None = None):
        self.scenario, self.calibration, self.seed = scenario, calibration, int(seed)
        self.payloads, self.storage, self.home = payloads, storage, home
        self.outcomes = pd.DataFrame()
        self._final: dict[str, pd.DataFrame] = {}

    def _cached(self, run: str) -> pd.DataFrame | None:
        if run in self._final:
            return self._final[run]
        if self.storage is None:
            return None
        try:
            f = self.storage.read_frame(run, VOUCHER_FILE, dtype={"account_id": "string", "voucher_id": "string",
                                                                   "real_store": "string"})
        except FileNotFoundError:
            return None
        f["real_ts"] = pd.to_datetime(f["real_ts"])
        self._final[run] = f
        return f

    def vouchers(self, run: str, pay: pd.DataFrame, lines: pd.DataFrame, as_of) -> pd.DataFrame:
        hit = self._cached(run)
        if hit is not None:
            return hit
        v = members.voucher_frame(pay, lines, as_of)
        if len(v) and pd.Timestamp(as_of) > pd.to_datetime(pay["valid_to"]).max() + pd.Timedelta(days=1):
            self._final[run] = v
            if self.storage is not None:
                self.storage.write(run, {VOUCHER_FILE: v})
        return v

    def augment(self, lines: pd.DataFrame, as_of) -> pd.DataFrame:
        frames, outs = [], []
        for run, pay in self.payloads():
            if pay.empty or pd.Timestamp(pay["valid_from"].min()) >= pd.Timestamp(as_of):
                continue
            v = self.vouchers(run, pay, lines, as_of)
            o = simulate(v, self.calibration, self.scenario, response.hashed_draws(v["voucher_id"].astype(str), self.seed))
            o["experiment_id"] = v["experiment_id"].to_numpy()
            o["category"] = v["category"].to_numpy()
            o["valid_from"] = pd.to_datetime(v["valid_from"]).to_numpy()
            frames.append(synthetic_lines.build(v, o, self.home, as_of))
            outs.append(o)
        self.outcomes = pd.concat(outs, ignore_index=True) if outs else pd.DataFrame()
        frames = [f for f in frames if len(f)]
        if not frames:
            return lines.assign(simulated=False) if "simulated" not in lines else lines
        extra = pd.concat(frames, ignore_index=True)
        base = lines.assign(simulated=False) if "simulated" not in lines else lines
        return pd.concat([base, extra[base.columns]], ignore_index=True)

    def sources(self) -> dict:
        return {"redemption": SimRedemption(self), "exposure_events": SimExposureEvents(self),
                "delivery": SimDelivery(self)}

    def summary(self) -> dict:
        o = self.outcomes
        if o.empty:
            return {"vouchers": 0}
        return {"vouchers": int(len(o)), "delivered": int(o["delivered"].sum()), "viewed": int(o["viewed"].sum()),
                "redeemed": int(o["redeemed"].sum()), "incremental": int(o["incremental"].sum()),
                "subsidized": int(o["subsidized"].sum()), "discount_rp": float(o["discount_rp"].sum()),
                "contribution_delta_rp": float(o["contribution_delta"].sum())}


COUNTS = ("vouchers", "delivered", "viewed", "redeemed", "incremental", "subsidized")


def _totals(o: pd.DataFrame, done: pd.Series) -> dict:
    return {"vouchers": int(len(o)), "delivered": int(o["delivered"].sum()), "viewed": int(o["viewed"].sum()),
            "redeemed": int((o["redeemed"] & done).sum()), "incremental": int((o["incremental"] & done).sum()),
            "subsidized": int((o["subsidized"] & done).sum()),
            "discount_rp": float(o["discount_rp"].where(done, 0.0).sum()),
            "contribution_delta_rp": float(o["contribution_delta"].where(done, 0.0).sum())}


def daily_row(outcomes: pd.DataFrame, as_of, scenario: str) -> dict:
    row = {"as_of": str(pd.Timestamp(as_of).date()), "scenario": scenario, "label": LABEL}
    if outcomes.empty:
        return row | {k: 0 for k in COUNTS} | {"discount_rp": 0.0, "contribution_delta_rp": 0.0, "experiments": []}
    done = outcomes["event_ts"].notna() & (outcomes["event_ts"] < pd.Timestamp(as_of))
    exps = [{"experiment_id": str(e), "category": str(g["category"].iloc[0]),
             "valid_from": str(pd.Timestamp(g["valid_from"].min()).date()), **_totals(g, done.loc[g.index])}
            for e, g in outcomes.groupby("experiment_id", sort=False)]
    return row | _totals(outcomes, done) | {"experiments": exps}


def _window(o: pd.DataFrame, experiment_id: str, col: str, start, end) -> pd.DataFrame:
    if o.empty:
        return o
    o = o[o["experiment_id"] == experiment_id]
    return o[(o[col] >= pd.Timestamp(start)) & (o[col] < pd.Timestamp(end))]


class SimRedemption:
    def __init__(self, world: SimulatedWorld):
        self.world = world

    def redemptions(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        o = _window(self.world.outcomes, experiment_id, "event_ts", start, end)
        if o.empty:
            return pd.DataFrame(columns=["account_id", "date", "units", "discount"])
        o = o[o["redeemed"]]
        return pd.DataFrame({"account_id": o["account_id"].astype(str), "date": o["event_ts"].dt.normalize(),
                             "units": 1.0, "discount": o["discount_rp"]})


class SimExposureEvents:
    def __init__(self, world: SimulatedWorld):
        self.world = world

    def events(self, experiment_id: str, start, end) -> pd.DataFrame | None:
        o = _window(self.world.outcomes, experiment_id, "valid_from", pd.Timestamp.min, end)
        parts = [pd.DataFrame({"account_pid": "", "voucher_id": o.loc[m, "voucher_id"], "event_type": kind,
                               "event_ts": ts[m]})
                 for kind, m, ts in (("delivered", o["delivered"], o["valid_from"]),
                                     ("viewed", o["viewed"], o["valid_from"] + pd.Timedelta(hours=20)),
                                     ("redeemed", o["redeemed"], o["event_ts"]))] if not o.empty else []
        ev = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(
            columns=["account_pid", "voucher_id", "event_type", "event_ts"])
        return ev[(ev["event_ts"] >= pd.Timestamp(start)) & (ev["event_ts"] < pd.Timestamp(end))]


class SimDelivery:
    def __init__(self, world: SimulatedWorld):
        self.world = world

    def status(self, voucher_ids: list[str]) -> pd.DataFrame | None:
        o = self.world.outcomes
        if o.empty:
            return None
        o = o[o["voucher_id"].astype(str).isin(set(map(str, voucher_ids)))]
        return pd.DataFrame({"voucher_id": o["voucher_id"].astype(str), "delivered": o["delivered"], "attempts": 1})
