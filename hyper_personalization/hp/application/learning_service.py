from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application import lco_service
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE
from hp.domain.contact import nba
from hp.domain.customer.features import account_features
from hp.domain.customer.segmentation import rfm_segments
from hp.domain.experiment.randomization import hmac_uniform
from hp.domain.learning import bandit, effects, optimizer, uplift

POLICY_FILE = "nba_policy.json"
DEFAULTS = {"min_arm": 30, "explore": 0.1, "thompson_floor": 0.05, "max_weight_step": 0.25, "holdout_share": 0.3}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("learning") or {})}


def _segments(lines: pd.DataFrame, as_of, cache: dict) -> pd.Series:
    key = str(pd.Timestamp(as_of).date())
    if key not in cache:
        seg = rfm_segments(account_features(lines, pd.Timestamp(as_of)))
        cache[key] = seg.set_index(seg["account_id"].astype(str))["segment"].astype(str)
    return cache[key]


def _propensity(info: dict, seg: pd.Series, program: str) -> pd.Series:
    if not info:
        return pd.Series(float("nan"), index=seg.index)
    base = info.get("propensity")
    sw, progs = info.get("segment_weights") or {}, info.get("programs") or []
    per = {s: nba.shares(w, progs).get(program) for s, w in sw.items()}
    return seg.map(per).fillna(base).astype(float)


def collect(storages, lines: pd.DataFrame, gov: dict | None = None) -> pd.DataFrame:
    parts, cache = [], {}
    lr_ = lco_service.rules(gov or {})
    for st in storages:
        state = st.load_state() or {}
        for e in state.get("registry", []):
            lr = e.get("learning") or {}
            if not lr.get("outcomes_run") or not lr.get("plan_dir"):
                continue
            out = Path(lr["outcomes_run"]) / OUTCOME_FILE
            mp = Path(lr["plan_dir"]) / MAPPING_FILE
            if not out.is_file() or not mp.is_file():
                continue
            df = pd.read_csv(out).merge(pd.read_csv(mp, dtype={"account_id": "string"}), on="account_pid", how="left")
            alloc = Path(lr["plan_dir"]) / "nba_allocation.json"
            info = json.loads(alloc.read_text(encoding="utf-8")) if alloc.is_file() else {}
            seg = df["account_id"].astype(str).map(_segments(lines, e["registered_at"], cache)).fillna("unknown")
            stg = df["account_id"].astype(str).map(lco_service.stages(lines, e["registered_at"], lr_)).fillna("unknown")
            prop = _propensity(info, stg if info.get("segmentation") == "lifecycle" else seg, lr["program"])
            parts.append(df.assign(program=lr["program"], experiment_id=e["experiment_id"],
                                   discount_pct=lr.get("discount_pct"), propensity=prop, segment=seg, stage=stg))
    cols = ["account_pid", "account_id", "z_offer", "y", "x", "k", "program", "experiment_id", "discount_pct",
            "propensity", "segment", "stage"]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=cols)


def learn(df: pd.DataFrame, gov: dict, secret: bytes, segment_sizes: pd.Series | None = None,
          budget: float | None = None) -> dict:
    r = rules(gov)
    prior = nba.rules(gov)["weights"]
    if df.empty:
        return {"available": False, "experiments": 0}
    table = effects.segment_table(df, int(r["min_arm"]))
    programs = sorted(set(prior) | set(df["program"]))
    seg_weights = effects.best_by_segment(table, programs, float(r["explore"]))
    default = nba.shares(prior, programs)
    off = effects.ips(df, seg_weights, default)
    est = effects.program_estimates(df)
    ts = bandit.thompson_shares(est, {p: prior.get(p, 0.0) for p in programs}, floor=float(r["thompson_floor"]))
    weights = bandit.blend({p: default.get(p, 0.0) for p in programs}, ts, float(r["max_weight_step"]))
    hold = hmac_uniform(df["account_pid"].astype(str).to_numpy(), secret, "learning|uplift") < float(r["holdout_share"])
    score = table.groupby("segment")["value"].max().to_dict() if len(table) else {}
    upl = uplift.compare(df, hold, score)
    opt = _optimize(df, int(r["min_arm"]), segment_sizes, budget)
    route = stage_routing(df, programs, default, off, r, lco_service.rules(gov))
    return {"available": True, "experiments": int(df["experiment_id"].nunique()), "members": int(len(df)),
            "effect_table": table, "segment_weights": route["segment_weights"] if route["active"] else seg_weights,
            "segmentation": "lifecycle" if route["active"] else "rfm", "stage_routing": route, "ips": off,
            "program_estimates": est, "thompson_shares": ts, "nba_weights": weights, "uplift": upl,
            "discount_plan": opt}


def stage_routing(df: pd.DataFrame, programs, default: dict, rfm_ips: dict, r: dict, lr: dict) -> dict:
    off = {"active": False, "available": False, "segment_weights": {}}
    if not lr.get("enabled") or not lr["routing"].get("enabled") or "stage" not in df:
        return {**off, "reason": "dimatikan"}
    d = df.assign(segment=df["stage"].astype(str))
    table = effects.segment_table(d, int(r["min_arm"]))
    if table.empty:
        return {**off, "reason": "belum ada tahap dengan cukup perlakuan dan kontrol"}
    weights = effects.best_by_segment(table, programs, float(r["explore"]))
    ips = effects.ips(d, weights, default)
    if not ips.get("available"):
        return {**off, "reason": "peluang alokasi tidak tercatat", "table": table}
    low = ips["value_target"] - float(lr["routing"]["z"]) * ips["se_target"]
    rival = rfm_ips.get("value_target", float("-inf")) if rfm_ips.get("available") else float("-inf")
    active = bool(low > ips["value_logged"] and ips["value_target"] > rival)
    reason = ("lebih baik dari undian sekarang dan dari segmen RFM" if active else
              "batas bawah nilai belum melebihi undian sekarang" if low <= ips["value_logged"] else
              "segmen RFM memberi nilai lebih tinggi")
    return {"active": active, "available": True, "segment_weights": weights, "ips": ips, "lower": low,
            "table": table, "reason": reason}


def _optimize(df: pd.DataFrame, min_arm: int, sizes: pd.Series | None, budget: float | None) -> dict:
    promo = df[df["discount_pct"].notna()]
    if promo.empty or sizes is None or not budget:
        return {"available": False}
    t = effects.segment_table(promo.assign(program=promo["discount_pct"]), min_arm)
    if t.empty:
        return {"available": False}
    face = (promo[promo["z_offer"] == 1].groupby("discount_pct")["k"].mean()).to_dict()
    opts = optimizer.options_from_table(t.rename(columns={"program": "discount_pct"}), sizes, face)
    plan = optimizer.discount_plan(opts, budget)
    return {"available": True, "plan": plan, "value": float(plan["value"].sum()), "cost": float(plan["cost"].sum()),
            "greedy_value": optimizer.greedy(opts, budget), "budget": float(budget)}


def policy_payload(res: dict, as_of) -> dict:
    return {"as_of": str(pd.Timestamp(as_of).date()), "segment_weights": res["segment_weights"],
            "segmentation": res.get("segmentation") or "rfm",
            "nba_weights": res["nba_weights"], "experiments": res["experiments"]}


def load_policy(path) -> dict | None:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def report(res: dict) -> str:
    if not res.get("available"):
        return ("# Pembelajaran kebijakan (UPL, NBA, BDT, OPT)\n\nBelum ada eksperimen selesai dengan outcome tersimpan. "
                "Mesin memakai bobot governance.\n")
    md = ["# Pembelajaran kebijakan (UPL, NBA, BDT, OPT)", "",
          f"Dari {res['experiments']} eksperimen selesai ({res['members']:,} member acak).", "",
          "## Tabel efek per segmen × mesin (nilai bersih per member)", "",
          "| Mesin | Segmen | Perlakuan | Kontrol | Nilai | SE |", "|---|---|---|---|---|---|"]
    md += [f"| {t.program} | {t.segment} | {t.n_t:,} | {t.n_c:,} | {t.value:,.0f} | {t.se:,.0f} |"
           for t in res["effect_table"].itertuples()]
    o = res["ips"]
    if o.get("available"):
        md += ["", "## Evaluasi off-policy (IPS)", "",
               f"Nilai per member kebijakan saat ini {o['value_logged']:,.0f} (SE {o['se_logged']:,.0f}); kebijakan berbasis "
               f"nilai per segmen diperkirakan {o['value_target']:,.0f} (SE {o['se_target']:,.0f}), "
               f"ukuran sampel efektif {o['effective_n']:,.0f}."]
    md += _routing_md(res.get("stage_routing") or {})
    md += ["", "## Bobot alokasi NBA (Thompson sampling, langkah dibatasi)", "", "| Mesin | Peluang terbaik | Bobot baru |",
           "|---|---|---|"]
    md += [f"| {p} | {res['thompson_shares'].get(p, 0):.1%} | {w:.1%} |" for p, w in res["nba_weights"].items()]
    u = res["uplift"]
    if u.get("available"):
        md += ["", "## Uplift per member (T-learner) vs tabel segmen", "",
               f"Koefisien Qini pada data uji ({u['n_test']:,} member): T-learner {u['qini_model']:,.0f}, tabel segmen "
               f"{u['qini_segment']:,.0f}. Yang dipakai: **{'T-learner' if u['winner'] == 't_learner' else 'tabel segmen'}**."]
    p = res["discount_plan"]
    if p.get("available"):
        md += ["", "## Diskon per segmen dalam plafon (OPT)", "",
               f"Anggaran Rp{p['budget']:,.0f}: nilai optimal Rp{p['value']:,.0f} (heuristik Rp{p['greedy_value']:,.0f}), "
               f"biaya Rp{p['cost']:,.0f}.", "", "| Segmen | Diskon | Member | Nilai | Biaya |", "|---|---|---|---|---|"]
        md += [f"| {x.segment} | {x.discount_pct:g}% | {x.members:,} | {x.value:,.0f} | {x.cost:,.0f} |"
               for x in p["plan"].itertuples()]
    return "\n".join(md) + "\n"


def _routing_md(rt: dict) -> list[str]:
    md = ["", "## Pengarahan mesin per tahap pelanggan (LCO)", ""]
    if not rt.get("available"):
        return md + [f"- Tidur: {rt.get('reason', 'belum ada data')}."]
    o = rt["ips"]
    md.append(f"- {'Aktif' if rt['active'] else 'Tidur'}: {rt['reason']}. Nilai per member kebijakan per tahap "
              f"{o['value_target']:,.0f} (batas bawah {rt['lower']:,.0f}) vs undian sekarang {o['value_logged']:,.0f}.")
    md += ["", "| Tahap | Mesin terbaik | Bobot |", "|---|---|---|"]
    md += [f"| {s} | {max(w, key=w.get)} | {max(w.values()):.0%} |" for s, w in rt["segment_weights"].items()]
    return md


def segment_sizes(lines: pd.DataFrame, as_of) -> pd.Series:
    seg = rfm_segments(account_features(lines, pd.Timestamp(as_of)))
    return seg["segment"].astype(str).value_counts()
