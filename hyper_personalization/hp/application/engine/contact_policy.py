from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application import lco_service
from hp.application.engine import nbo_gate
from hp.application.engine.context import MAPPING_FILE, EngineContext
from hp.domain.contact import arbitration, nba
from hp.domain.contact.policy import OTHER_SLOT, active_locks, blocked, cap_breaches, free_slot, offer_counts, slot_of

PAYLOAD = "app_team__offer_payload_RESTRICTED.csv"
RESERVED_UNTIL = pd.Timestamp("2200-01-01")
DEFAULTS = {"max_offers_per_window": 2, "window_days": 28, "one_action_at_a_time": True, "experiment_slots": 1}


def rules(ctx: EngineContext) -> dict:
    return {**DEFAULTS, **(ctx.gov.get("contact_policy") or {})}


def record_offer(ctx: EngineContext, run: str, pay: pd.DataFrame, ref: str) -> None:
    if pay.empty:
        return
    book = ctx.state.setdefault("contacts", [])
    book.append({"run": run, "ref": ref, "start": str(pay["valid_from"].min()), "end": str(pay["valid_to"].max()),
                 "n": int(len(pay))})
    r = rules(ctx)
    keep_from = pd.Timestamp(pay["valid_from"].min()) - pd.Timedelta(days=2 * int(r["window_days"]))
    live = _reserved_until(ctx.state)
    ctx.state["contacts"] = [b for b in book if pd.Timestamp(b["end"]) >= keep_from or b["run"] in live]


def _reserved_until(state: dict) -> dict:
    return {p["rollout_runs"][-1]: RESERVED_UNTIL for p in state.get("production", []) if p.get("rollout_runs")}


def books(ctx: EngineContext) -> list[tuple]:
    out = [(ctx.storage, ctx.state)]
    for peer in ctx.peers:
        state = peer.load_state()
        if state:
            out.append((peer, state))
    return out


def offers(ctx: EngineContext) -> pd.DataFrame:
    parts = []
    for storage, state in books(ctx):
        reserved = _reserved_until(state)
        for b in state.get("contacts", []):
            p = storage.read_frame(b["run"], PAYLOAD, dtype={"account_id": "string"})
            end = pd.to_datetime(p["valid_to"]) + pd.Timedelta(days=1)
            if b["run"] in reserved:
                end = end.clip(lower=reserved[b["run"]])
            parts.append(pd.DataFrame({"account_id": p["account_id"].astype(str), "start": p["valid_from"],
                                       "end": end.dt.strftime("%Y-%m-%d"), "source": b["ref"]}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["account_id", "start", "end", "source"])


def channel_history(ctx: EngineContext, as_of, window_days: int) -> pd.DataFrame:
    since = pd.Timestamp(as_of) - pd.Timedelta(days=int(window_days))
    parts = []
    for storage, state in books(ctx):
        for b in state.get("contacts", []):
            if pd.Timestamp(b["end"]) < since:
                continue
            p = storage.read_frame(b["run"], PAYLOAD, dtype={"account_id": "string"})
            if "channel" not in p:
                continue
            day = pd.to_datetime(p["send_date"] if "send_date" in p else p["valid_from"])
            keep = (day >= since) & (day <= pd.Timestamp(as_of))
            parts.append(pd.DataFrame({"account_id": p.loc[keep, "account_id"].astype(str), "channel": p.loc[keep, "channel"]}))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["account_id", "channel"])


def locks(ctx: EngineContext, as_of, offer_rows: pd.DataFrame) -> pd.DataFrame:
    parts = [offer_rows]
    for storage, state in books(ctx):
        a = state.get("active")
        if not a:
            continue
        mp = storage.read_frame(a["plan_dir"], MAPPING_FILE, dtype={"account_id": "string"})
        parts.append(pd.DataFrame({"account_id": mp["account_id"].astype(str), "start": a["t0_c1"],
                                   "end": str((pd.Timestamp(as_of) + pd.Timedelta(days=1)).date()),
                                   "source": a["experiment_id"]}))
    return pd.concat(parts, ignore_index=True)


def load_policy(path: str) -> dict | None:
    p = Path(path) if path else None
    return json.loads(p.read_text(encoding="utf-8")) if p is not None and p.is_file() else None


def nba_plan(ctx: EngineContext) -> dict | None:
    r = nba.rules(ctx.gov)
    if not ctx.peers or not r["enabled"]:
        return None
    known = ctx.programs or [ctx.program] + [s.get("program") for _, s in books(ctx)[1:] if s.get("program")]
    plan = {**r, "programs": sorted(set(known) | {ctx.program})}
    chosen = nbo_gate.plan(ctx, plan)
    if chosen is not None:
        return {**chosen, "lco": lco_service.rules(ctx.gov)}
    if nba.is_queue(r):
        return plan
    learned = load_policy(r.get("policy_file") or "") if r.get("mode") in ("value", "adaptive") else None
    if learned:
        if r["mode"] == "adaptive" and learned.get("nba_weights"):
            plan["weights"] = {k: float(v) for k, v in learned["nba_weights"].items() if float(v) > 0}
        plan["segment_weights"] = learned.get("segment_weights") or {}
        plan["segmentation"] = learned.get("segmentation") or "rfm"
        plan["lco"] = lco_service.rules(ctx.gov)
        plan["policy_as_of"] = learned.get("as_of")
    shares = nba.shares(r["weights"], plan["programs"])
    return plan if len(shares) > 1 and ctx.program in shares else None


def apply(ctx: EngineContext, ds: dict, as_of, slot: int | None = None, own: str | None = None) -> dict:
    r = rules(ctx)
    rows = offers(ctx)
    lk = locks(ctx, as_of, rows)
    b = blocked(lk[lk["source"] != own], rows, as_of, int(r["max_offers_per_window"]), int(r["window_days"]),
                bool(r["one_action_at_a_time"]))
    plan = nba_plan(ctx)
    if slot is not None and int(r["experiment_slots"]) > 1 and plan is None:
        ids = ds["accounts"]["account_id"].astype(str)
        other = ids[slot_of(ids, ctx.secret, int(r["experiment_slots"])) != slot]
        b = pd.concat([b, pd.Series(OTHER_SLOT, index=other[~other.isin(b.index)].to_numpy(), dtype=object)])
    key = f"{pd.Timestamp(as_of).date()}|{len(b)}|{int(pd.util.hash_pandas_object(b.sort_index(), index=True).sum()) if len(b) else 0}"
    out = {**ds, "contact_policy": {"as_of": str(pd.Timestamp(as_of).date()), "blocked": b, "key": key}}
    arb = arbitration.rules(ctx.gov)
    if ctx.peers and arb["enabled"]:
        out["arbitration"] = arb
    if plan is not None:
        out["nba"] = plan
    pe = ctx.gov.get("propensity_exclusion") or {}
    if pe.get("enabled"):
        out["propensity_exclusion"] = pe
    return out


def allocate_slot(ctx: EngineContext) -> int:
    used = [(state.get("active") or {}).get("slot") for _, state in books(ctx)]
    return free_slot([s for s in used if s is not None], int(rules(ctx)["experiment_slots"])) or 0


def monitor(ctx: EngineContext, as_of) -> dict:
    r = rules(ctx)
    rows = offers(ctx)
    cap, win = int(r["max_offers_per_window"]), int(r["window_days"])
    counts = offer_counts(rows, as_of, win)
    breaches = cap_breaches(rows, cap, win)
    lk = active_locks(locks(ctx, as_of, rows), as_of)
    out = {"as_of": str(pd.Timestamp(as_of).date()), "max_offers_per_window": cap, "window_days": win,
           "one_action_at_a_time": bool(r["one_action_at_a_time"]), "experiment_slots": int(r["experiment_slots"]),
           "members_contacted": int(len(counts)), "members_at_cap": int((counts >= cap).sum()),
           "max_offers_member": int(counts.max()) if len(counts) else 0,
           "members_locked": int(lk["account_id"].nunique()) if len(lk) else 0,
           "locked_by": {str(k): int(v) for k, v in lk.groupby("source")["account_id"].nunique().items()} if len(lk) else {},
           "breaches": breaches}
    prev = (ctx.state.get("contact") or {}).get("breaches", 0)
    if breaches and not prev:
        ctx.log(as_of, "CONTACT_CAP_BREACH", members=breaches, max_offers_per_window=cap, window_days=win)
    ctx.state["contact"] = out
    return out
