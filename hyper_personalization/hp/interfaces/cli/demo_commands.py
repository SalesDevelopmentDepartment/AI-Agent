from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from hp.application import dataset_service
from hp.application.readiness_service import run_readiness
from hp.application.reports.evaluation_report import render_report
from hp.application.reports.power_report import power_report
from hp.application.reports.readiness_report import render
from hp.domain.customer.features import account_features
from hp.domain.customer.segmentation import rfm_segments
from hp.domain.experiment import power
from hp.domain.experiment.decision import decide
from hp.domain.experiment.estimation import estimate
from hp.domain.experiment.randomization import assign, balance_check
from hp.domain.recommendation import buy_it_again
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.security.secrets import get_secret
from hp.infrastructure.synthetic.generator import generate, inject_effect
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import build_engine


def cmd_demo_tools(a):
    cfg = load_config(a.config)
    out = Path(a.out)
    secret = get_secret(allow_demo=True)
    demo = cfg["demo"]
    rng = np.random.default_rng(demo["seed"])
    print("[1/8] Generate data sintetis ...")
    ds = generate(n_accounts=demo["n_accounts"], seed=demo["seed"])
    lines, info = prepare_lines(ds["lines"], ds["products"])
    t0 = pd.Timestamp(demo["t0"])

    print("[2/8] Phase 0 readiness ...")
    m, gates = run_readiness(ds, lines, info, cfg, t0, secret)
    write_text(out / "01_phase0_report.md", render(m, gates, "Phase 0 Readiness Report (DATA SINTETIS)"))
    if any(g["status"] == "FAIL" for g in gates):
        print("      Catatan: gate blocker FAIL. Pada data nyata pilot berhenti di sini; demo tetap lanjut.")

    print("[3/8] RFM segments + Buy It Again offline eval ...")
    seg = rfm_segments(account_features(lines, t0))
    bia = buy_it_again.evaluate(lines, t0 - pd.Timedelta(days=14))
    bia["rfm_segment_counts"] = seg["segment"].value_counts().to_dict()
    write_text(out / "02_baseline_bia_rfm.json", to_json(bia))

    print("[4/8] Targeting Policy v1 ...")
    scored, meta = dataset_service.build_targeting(ds, lines, cfg, t0, secret)
    write_text(out / "03_targeting_meta.json", to_json(meta))

    print("[5/8] Power & MDE dari jendela historis ...")
    hist, hmeta = dataset_service.historical_frame(ds, lines, cfg, t0, secret)
    md, _, _ = power_report(hist, cfg, [meta["n_eligible"]] + demo["project_N"])
    sc = demo["mc_scenario"]
    mc = power.monte_carlo_power(hist, cfg["design"]["selected"], demo["project_N"][0], cfg["targeting"]["top_share"],
                                 sc["tau_h"], sc["tau_l"], cfg["offer"]["variable_cost_per_assigned_account"],
                                 cfg["analysis"]["alpha"], cfg["analysis"]["n_stages"], n_sims=sc["n_sims"], seed=1)
    md += (f"\n## Validasi Monte Carlo (resampling account historis)\n\nSkenario ILUSTRATIF tau_H={sc['tau_h']:,}, "
           f"tau_L={sc['tau_l']:,}, N={mc['N']:,}, desain={mc['design']}: power primary = "
           f"{mc['power_primary_net_positive']:.2f}, power delta_HL = {mc['power_delta_HL_positive']:.2f} "
           f"({mc['n_sims']} simulasi)\n\nJendela historis: {hmeta['hist_window']} (overlap Ramadan: "
           f"{hmeta['hist_window_overlaps_ramadan']})\n")
    write_text(out / "04_power_report.md", md)

    print("[6/8] Assignment HMAC + balance check ...")
    asg = assign(scored[scored["eligible"]], cfg["design"]["selected"], cfg["experiment_id"], secret,
                 meta["policy_version"], str(t0.date()))
    asg.to_csv(out / "05_experiment_assignment.csv", index=False)
    outc = dataset_service.build_outcomes(lines, asg, cfg, t0, meta["derived_post_days"], secret)
    bal = balance_check(asg, outc[["account_pid", "x"]], ["x"])
    write_text(out / "05_balance_check.md", "# Balance check (pre-period contribution, |SMD| > 0.1 perlu diperiksa)\n\n```\n"
               + bal.to_string(index=False) + "\n```\n")

    print("[7/8] Simulasi outcome (efek disuntikkan, sintetis) ...")
    inj = demo["injected_effect"]
    outc["y"] = inject_effect(outc["y"].to_numpy(), outc["z_offer"].to_numpy(), outc["s_flag"].to_numpy(),
                              inj["tau_h"], inj["tau_l"], rng)
    outc.to_csv(out / "06_outcomes_synthetic.csv", index=False)

    print("[8/8] Evaluasi + keputusan ...")
    an = cfg["analysis"]
    cap = float(np.quantile(hist["y"], an["winsor_quantile"]))
    res = estimate(outc, an["alpha"], an["n_stages"], an["n_stages"], cap, an.get("n_bootstrap", 0))
    dec = decide(res["primary"], an["hurdle_per_account"], an["target_ci_halfwidth"], [], an["n_stages"], an["n_stages"])
    write_text(out / "07_evaluation_report.md", render_report(res, dec, "Evaluasi Eksperimen (DATA SINTETIS)")
               + f"\nEfek yang disuntikkan (kebenaran sintetis): tau_H={inj['tau_h']:,}, tau_L={inj['tau_l']:,}\n")
    print(f"\nSelesai. Keputusan demo: {dec['code']}")


def cmd_engine_demo(a):
    demo = load_config(a.demo_config)["demo"]
    if Path(a.state).exists():
        shutil.rmtree(a.state)
    engine = build_engine(a.state, a.config, a.governance, allow_demo_secret=True)
    print("Generate data sintetis ...")
    ds = generate(n_accounts=a.accounts, seed=demo["seed"])
    lines, info = prepare_lines(ds["lines"], ds["products"])
    rng = np.random.default_rng(demo["seed"])
    inj = demo["injected_effect"]

    def transform(df):
        df = df.copy()
        df["y"] = inject_effect(df["y"].to_numpy(), df["z_offer"].to_numpy(), df["s_flag"].to_numpy(),
                                inj["tau_h"], inj["tau_l"], rng)
        return df

    t, end = pd.Timestamp(a.start), lines["ts"].max().normalize()
    while t <= end:
        r = engine.step(ds, lines, info, t, outcome_transform=transform)
        if r["action"] != "WAIT":
            print(f"{t:%Y-%m-%d}  {r['action']:<16} {r.get('decision') or r.get('experiment_id') or r.get('reasons') or ''}")
        t += pd.Timedelta(days=7)
    print(f"\nEfek sintetis yang disuntikkan: tau_H={inj['tau_h']:,}, tau_L={inj['tau_l']:,}")
    print(f"State & paket tindakan: {a.state}")


def register(sub) -> None:
    s = sub.add_parser("demo-tools")
    s.add_argument("--config", default="config/demo_config.json")
    s.add_argument("--out", default="outputs/demo_tools")
    s.set_defaults(f=cmd_demo_tools)
    s = sub.add_parser("demo", help="simulasi mesin otonom pada data sintetis")
    s.add_argument("--state", default="outputs/engine_demo")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--demo-config", default="config/demo_config.json")
    s.add_argument("--accounts", type=int, default=12000)
    s.add_argument("--start", default="2026-04-06")
    s.set_defaults(f=cmd_engine_demo)
