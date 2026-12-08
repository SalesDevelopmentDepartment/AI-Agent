from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from hp.domain.simulation import members, pressure, programs, response, synthetic_lines, truth
from hp.domain.simulation.calibration import slope_for

VOUCHER_FILE = "simulation__vouchers_RESTRICTED.csv"
LABEL = "SIMULASI"
DEFAULT_SEND_HOUR = 19
VIEW_SPREAD_HOURS = 48


MAX_LIFT = 1e9


def lifts(v: pd.DataFrame, calibration: dict, scenario: dict, t: pd.DataFrame | None = None) -> np.ndarray:
    if scenario.get("max_conversion"):
        return np.full(len(v), MAX_LIFT)
    t = programs.terms(v, scenario) if t is None else t
    m = float(scenario["slope_multiplier"])
    f = response.heterogeneity(v["p0"].to_numpy(float) if "p0" in v else np.ones(len(v)), scenario)
    keys = pd.DataFrame({"c": v["category"].to_numpy(), "d": t["lift_pct"].to_numpy(float), "f": f}).drop_duplicates()
    aware = programs.awareness(scenario)
    table = {(c, d, k): response.odds_lift(slope_for(calibration, c) / aware, d, m * k)
             for c, d, k in keys.itertuples(index=False)}
    out = np.array([table[(c, float(d), float(k))] for c, d, k in zip(v["category"], t["lift_pct"], f)], dtype=float)
    return np.where(t["reminder"].to_numpy(bool), programs.reminder_lift(scenario), out)


def simulate(v: pd.DataFrame, calibration: dict, scenario: dict, u: dict) -> pd.DataFrame:
    t = programs.terms(v, scenario)
    return response.respond(v, lifts(v, calibration, scenario, t), scenario, u, t)


def view_times(v: pd.DataFrame, o: pd.DataFrame, u: np.ndarray) -> pd.Series:
    day = pd.to_datetime(v["send_date"], errors="coerce") if "send_date" in v else pd.Series(pd.NaT, index=v.index)
    day = day.fillna(pd.to_datetime(v["valid_from"]))
    hour = pd.to_numeric(v["send_hour"], errors="coerce") if "send_hour" in v else pd.Series(np.nan, index=v.index)
    hour = hour.fillna(DEFAULT_SEND_HOUR).to_numpy(float)
    ts = day.to_numpy() + ((hour + np.floor(u * VIEW_SPREAD_HOURS)) * 3600).astype("timedelta64[s]")
    ts = pd.Series(pd.to_datetime(ts), index=v.index)
    ev = pd.to_datetime(o["event_ts"]).set_axis(v.index)
    early = o["incremental"].to_numpy(bool) & ev.notna().to_numpy() & (ev < ts).to_numpy()
    ts = ts.where(~early, ev - pd.Timedelta(hours=1))
    return ts.where(o["viewed"].to_numpy(bool))


def simulate_world(v: pd.DataFrame, calibration: dict, scenario: dict, seed: int) -> pd.DataFrame:
    p = pressure.params(scenario)
    u = response.hashed_draws(v["voucher_id"].astype(str), seed)
    contacts = pressure.prior_contacts(v, int(p["pressure_window_days"]))
    t = programs.terms(v, scenario)
    t["view_rate"] = np.clip(t["view_rate"].to_numpy(float) * pressure.view_factor(contacts, p), 0.0, 1.0)
    o = response.respond(v, lifts(v, calibration, scenario, t), scenario, u, t)
    o.index = v.index
    fb = pressure.feedback(v, o["delivered"].to_numpy(bool), contacts, p, u["optout"], u["complaint"])
    o = pd.concat([o, fb], axis=1)
    o["view_ts"] = view_times(v, o, u["viewtime"])
    for c in ("experiment_id", "category", "program", "run"):
        o[c] = v[c].to_numpy() if c in v else None
    o["valid_from"] = pd.to_datetime(v["valid_from"]).to_numpy()
    return o.reset_index(drop=True)


class SimulatedWorld:
    def __init__(self, scenario: dict, calibration: dict, seed: int,
                 payloads: Callable[[], list[tuple[str, pd.DataFrame]]], storage=None,
                 home: pd.Series | None = None, costs: dict | None = None):
        self.scenario, self.calibration, self.seed = scenario, calibration, int(seed)
        self.payloads, self.storage, self.home = payloads, storage, home
        self.costs = costs or {}
        self.outcomes = pd.DataFrame()
        self.truth = pd.DataFrame(columns=truth.COLUMNS)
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
        parts = []
        for run, pay in self.payloads():
            if pay.empty or pd.Timestamp(pay["valid_from"].min()) >= pd.Timestamp(as_of):
                continue
            v = self.vouchers(run, pay, lines, as_of)
            if len(v):
                tag = {c: pay[c].iloc[0] for c in ("program",) if c in pay and c not in v}
                parts.append(v.assign(run=run, **tag))
        base = lines.assign(simulated=False) if "simulated" not in lines else lines
        if not parts:
            self.outcomes, self.truth = pd.DataFrame(), pd.DataFrame(columns=truth.COLUMNS)
            return base
        v = pd.concat(parts, ignore_index=True)
        o = simulate_world(v, self.calibration, self.scenario, self.seed)
        self.outcomes = o
        self.truth = truth.build(v, o, self.costs)
        extra = synthetic_lines.build(v, o, self.home, as_of)
        if extra.empty:
            return base
        return pd.concat([base, extra[base.columns]], ignore_index=True)

    def opted_out(self, as_of) -> set[str]:
        o = self.outcomes
        if o.empty or "opted_out" not in o:
            return set()
        m = o["opted_out"].to_numpy(bool) & (pd.to_datetime(o["optout_ts"]) < pd.Timestamp(as_of)).to_numpy()
        return set(o.loc[m, "account_id"].astype(str))

    def apply_consent(self, ds: dict, as_of) -> dict:
        gone = self.opted_out(as_of)
        if not gone or "marketing_consent" not in ds["accounts"]:
            return ds
        acc = ds["accounts"].copy()
        acc.loc[acc["account_id"].astype(str).isin(gone), "marketing_consent"] = False
        return {**ds, "accounts": acc}

    def sources(self) -> dict:
        return {"redemption": SimRedemption(self), "exposure_events": SimExposureEvents(self),
                "delivery": SimDelivery(self), "feedback": SimFeedback(self)}

    def summary(self) -> dict:
        o = self.outcomes
        if o.empty:
            return {"vouchers": 0}
        return {"vouchers": int(len(o)), "delivered": int(o["delivered"].sum()), "viewed": int(o["viewed"].sum()),
                "redeemed": int(o["redeemed"].sum()), "incremental": int(o["incremental"].sum()),
                "subsidized": int(o["subsidized"].sum()), "discount_rp": float(o["discount_rp"].sum()),
                "contribution_delta_rp": float(o["contribution_delta"].sum()),
                "opted_out": int(o["opted_out"].sum()) if "opted_out" in o else 0}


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
        if not o.empty:
            seen = pd.to_datetime(o["view_ts"]) if "view_ts" in o else o["valid_from"] + pd.Timedelta(hours=20)
            seen = seen.fillna(o["valid_from"] + pd.Timedelta(hours=20))
        parts = [pd.DataFrame({"account_pid": "", "voucher_id": o.loc[m, "voucher_id"], "event_type": kind,
                               "event_ts": ts[m]})
                 for kind, m, ts in (("delivered", o["delivered"], o["valid_from"]),
                                     ("viewed", o["viewed"], seen),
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


class SimFeedback:
    def __init__(self, world: SimulatedWorld):
        self.world = world

    def events(self, start, end) -> pd.DataFrame:
        o = self.world.outcomes
        cols = ["kind", "account_id", "date"]
        if o.empty or "opted_out" not in o:
            return pd.DataFrame(columns=cols)
        o = o[o["opted_out"].to_numpy(bool)]
        ts = pd.to_datetime(o["optout_ts"])
        o, ts = o[(ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end))], ts[(ts >= pd.Timestamp(start)) & (ts < pd.Timestamp(end))]
        rows = [pd.DataFrame({"kind": "opt_out", "account_id": o["account_id"].astype(str), "date": ts.dt.normalize()})]
        c = o["complaint"].to_numpy(bool)
        rows.append(pd.DataFrame({"kind": "complaint", "account_id": o.loc[c, "account_id"].astype(str),
                                  "date": ts[c].dt.normalize()}))
        return pd.concat(rows, ignore_index=True)[cols]
