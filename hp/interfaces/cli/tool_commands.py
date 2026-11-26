from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.application import dataset_service
from hp.application.readiness_service import run_readiness
from hp.application.reports.evaluation_report import render_report
from hp.application.reports.power_report import power_report
from hp.application.reports.readiness_report import render
from hp.domain.experiment.decision import decide
from hp.domain.experiment.estimation import estimate
from hp.domain.experiment.randomization import assign
from hp.domain.recommendation import buy_it_again
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.persistence.csv_dataset import save_dataset
from hp.infrastructure.security.secrets import get_secret
from hp.infrastructure.synthetic.generator import generate
from hp.interfaces.cli.common import load_prepared, to_json, write_text


def cmd_synth(a):
    ds = generate(n_accounts=a.accounts, seed=a.seed)
    save_dataset(ds, a.out)
    print(f"Data sintetis: {len(ds['lines']):,} line -> {a.out}")


def cmd_phase0(a):
    cfg = load_config(a.config)
    ds, lines, info = load_prepared(a.data)
    m, gates = run_readiness(ds, lines, info, cfg, a.as_of, get_secret(allow_demo=True))
    out = Path(a.out)
    write_text(out / "phase0_report.md", render(m, gates))
    write_text(out / "phase0_metrics.json", to_json({"metrics": m, "gates": gates}))


def cmd_target(a):
    cfg = load_config(a.config)
    ds, lines, _ = load_prepared(a.data)
    scored, meta = dataset_service.build_targeting(ds, lines, cfg, a.as_of, get_secret())
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scored.to_csv(out / "targeting_RESTRICTED.csv", index=False)
    write_text(out / "targeting_meta.json", to_json(meta))


def cmd_power(a):
    cfg = load_config(a.config)
    ds, lines, _ = load_prepared(a.data)
    hist, meta = dataset_service.historical_frame(ds, lines, cfg, a.as_of, get_secret(allow_demo=True))
    sizes = [int(v) for v in a.N.split(",")] if a.N else [int(meta["n_eligible"])]
    md, _, _ = power_report(hist, cfg, sizes)
    write_text(Path(a.out) / "power_report.md", md + f"\nJendela historis: {meta['hist_window']} "
                                                      f"(overlap Ramadan: {meta['hist_window_overlaps_ramadan']})\n")


def cmd_assign(a):
    cfg = load_config(a.config)
    scored = pd.read_csv(a.targeting, dtype={"account_id": "string", "household_id": "string"})
    meta = json.loads(Path(a.meta).read_text(encoding="utf-8"))
    e = scored[scored["eligible"]]
    df = assign(e, cfg["design"].get("selected"), cfg["experiment_id"], get_secret(), meta["policy_version"],
                a.assigned_at, unit_col=cfg.get("randomization_unit", "account_id"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "experiment_assignment.csv", index=False)
    print(f"  -> {out / 'experiment_assignment.csv'} ({len(df):,} account, offer: {int(df['z_offer'].sum()):,})")


def cmd_outcomes(a):
    cfg = load_config(a.config)
    ds, lines, _ = load_prepared(a.data)
    asg = pd.read_csv(a.assignment)
    meta = json.loads(Path(a.meta).read_text(encoding="utf-8"))
    out = dataset_service.build_outcomes(lines, asg, cfg, a.t0, meta["derived_post_days"], get_secret())
    out.to_csv(a.out, index=False)
    print(f"  -> {a.out}")


def cmd_evaluate(a):
    an = load_config(a.config)["analysis"]
    df = pd.read_csv(a.input)
    res = estimate(df, an["alpha"], an["n_stages"], a.stage, an.get("winsor_cap"), an.get("n_bootstrap", 0))
    dec = decide(res["primary"], an.get("hurdle_per_account"), an.get("target_ci_halfwidth"),
                 list(a.guardrail_breach or []), a.stage, an["n_stages"], an.get("min_effect_of_interest"))
    out = Path(a.out)
    write_text(out / "evaluation_report.md", render_report(res, dec))
    write_text(out / "evaluation_result.json", to_json({"result": res, "decision": dec}))


def cmd_bia(a):
    _, lines, _ = load_prepared(a.data)
    write_text(Path(a.out) / "buy_it_again_eval.json", to_json(buy_it_again.evaluate(lines, a.as_of)))


def register(sub) -> None:
    s = sub.add_parser("synth")
    s.add_argument("--out", default="data/synthetic")
    s.add_argument("--accounts", type=int, default=4000)
    s.add_argument("--seed", type=int, default=7)
    s.set_defaults(f=cmd_synth)
    for name, fn in (("phase0", cmd_phase0), ("target", cmd_target), ("power", cmd_power), ("bia", cmd_bia)):
        s = sub.add_parser(name)
        s.add_argument("--data", required=True)
        s.add_argument("--as-of", required=True)
        s.add_argument("--out", default=f"outputs/{name}")
        if name != "bia":
            s.add_argument("--config", default="config/pilot_config.json")
        if name == "power":
            s.add_argument("--N", help="daftar N populasi, mis. 15000,30000")
        s.set_defaults(f=fn)
    s = sub.add_parser("assign")
    s.add_argument("--targeting", required=True)
    s.add_argument("--meta", required=True)
    s.add_argument("--assigned-at", required=True)
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--out", default="outputs/assign")
    s.set_defaults(f=cmd_assign)
    s = sub.add_parser("outcomes")
    s.add_argument("--data", required=True)
    s.add_argument("--assignment", required=True)
    s.add_argument("--meta", required=True)
    s.add_argument("--t0", required=True)
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--out", default="outputs/outcomes.csv")
    s.set_defaults(f=cmd_outcomes)
    s = sub.add_parser("evaluate")
    s.add_argument("--input", required=True)
    s.add_argument("--stage", type=int, default=1)
    s.add_argument("--guardrail-breach", action="append")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--out", default="outputs/evaluate")
    s.set_defaults(f=cmd_evaluate)
