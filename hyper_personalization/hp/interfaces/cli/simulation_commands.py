from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

import pandas as pd

from hp.application import proof_service, replay_service
from hp.application.state_backup_service import sync
from hp.application.reports import proof_report
from hp.application.simulation_service import SimulatedWorld, daily_row
from hp.domain.sales.transactions import prepare_lines
from hp.domain.simulation.calibration import promo_response
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.db.connections import pg_connect
from hp.infrastructure.db.pg_dataset_repository import load_engine_dataset
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.persistence.state_mirror import LocalTree, PgFileStore
from hp.infrastructure.security.secrets import get_secret
from hp.infrastructure.simulation import files
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.cli import programs
from hp.interfaces.cli.common import load_prepared, to_json, write_text
from hp.interfaces.cli.engine_commands import _print_step, build_engine, sources_for

SIM_STATE = "outputs/simulation"
PROOF_MIRROR = "proof"
PROOF_PROGRAMS = ("complement", "discovery")
PROOF_FILES = {"proof_result.json", "management__bukti_simulasi.md"}


def scenario(cfg: dict, name: str | None) -> tuple[str, dict]:
    name = name or cfg["daily_scenario"]
    if name not in cfg["scenarios"]:
        raise SystemExit(f"Skenario '{name}' tidak ada. Pilihan: {', '.join(cfg['scenarios'])}")
    return name, cfg["scenarios"][name]


def calibration(state, lines, as_of, cfg: dict) -> dict:
    cal = files.load_calibration(state)
    every = int(cfg.get("calibration_refresh_days", 28))
    if cal and pd.Timestamp(as_of) - pd.Timestamp(cal["as_of"]) < pd.Timedelta(days=every):
        return cal
    cal = promo_response(lines, as_of, int(cfg.get("calibration_lookback_days", 365)),
                         default_slope=float(cfg.get("default_slope", 2.0)))
    files.save_calibration(state, cal)
    return cal


def channel_costs(governance: str) -> dict:
    try:
        return (load_config(governance).get("timing_channel") or {}).get("channels") or {}
    except FileNotFoundError:
        return {}


def world_for(state: str, sim_config: str, name: str | None, ds: dict, lines, as_of,
              extra_roots: list[str] = (), governance: str = "config/governance.json") -> SimulatedWorld:
    cfg = load_config(sim_config)
    _, sc = scenario(cfg, name)
    for root in (state, *extra_roots):
        files.mark(root)
    home = ds["accounts"].set_index(ds["accounts"]["account_id"].astype(str))["home_store_id"].astype(str)
    return SimulatedWorld(sc, calibration(state, lines, as_of, cfg), int(cfg["seed"]),
                          lambda: [p for r in (state, *extra_roots) for p in files.run_payloads(r)],
                          FileEngineStorage(state), home, channel_costs(governance))


def _load(a, as_of, lookback_days: int):
    if a.source == "synthetic":
        ds = synthetic.generate(n_accounts=a.synthetic_accounts, seed=5)
        lines, info = prepare_lines(ds["lines"], ds["products"])
        return ds, lines, info
    if a.source == "csv":
        return load_prepared(a.data)
    con = pg_connect(readonly=True)
    try:
        return load_engine_dataset(con, as_of, lookback_days=lookback_days, assume_app_consent=a.assume_app_consent,
                                   train_permille=programs.train_permille(getattr(a, "governance", None)),
                                   non_app_permille=programs.non_app_permille(getattr(a, "governance", None)))
    finally:
        con.close()


def cmd_sim_replay(a):
    t = time.time()
    name, _ = scenario(load_config(a.sim_config), a.scenario)
    a.state = a.state or f"outputs/sim_replay_{name}"
    ds, lines, info = _load(a, a.end, a.lookback_days)
    print(f"Data dimuat ({time.time() - t:.0f} detik): {len(lines):,} line s.d. {lines['date'].max():%Y-%m-%d}")
    if Path(a.state).exists():
        shutil.rmtree(a.state)
    world = world_for(a.state, a.sim_config, name, ds, lines[lines["date"] < pd.Timestamp(a.start)], a.start)
    src = sources_for(a) if a.source == "pg" else {}
    engine = build_engine(a.state, a.config, a.governance, allow_demo_secret=True, sources=src | world.sources())
    def prepare(seen, day):
        out = world.augment(seen, day)
        files.append_ledger(a.state, daily_row(world.outcomes, day, name) | {"status": engine.state.get("status")})
        return out

    r = replay_service.replay(engine, ds, lines, info, a.start, a.end, a.every_days, None, _print_step,
                              prepare=prepare)
    r["simulation"] = {"scenario": name, **world.summary()}
    report = "\n".join([f"> **SIMULASI** skenario {name}: respons member direkayasa, bukan kampanye nyata.", ""]
                       + replay_service.summary_lines(r)
                       + [f"- Voucher simulasi: {r['simulation'].get('vouchers', 0):,}, dilihat "
                          f"{r['simulation'].get('viewed', 0):,}, ditukar {r['simulation'].get('redeemed', 0):,} "
                          f"(tambahan {r['simulation'].get('incremental', 0):,}, subsidi "
                          f"{r['simulation'].get('subsidized', 0):,})"]) + "\n"
    write_text(Path(a.state) / "replay_summary.json", to_json(r))
    write_text(Path(a.state) / "management__replay.md", report)
    print(report)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {a.state}")


def cmd_sim_proof(a):
    t = time.time()
    cfg = load_config(a.sim_config)
    if a.scenario:
        cfg["scenarios"] = {k: v for k, v in cfg["scenarios"].items() if k in a.scenario}
    if a.seeds:
        cfg["proof"]["seeds"] = a.seeds
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    ds, lines, info = _load(a, as_of, a.lookback_days)
    print(f"Data dimuat ({time.time() - t:.0f} detik): {len(lines):,} line s.d. {lines['date'].max():%Y-%m-%d}",
          flush=True)
    base, gov = load_config(a.config), load_config(a.governance)
    pc = cfg["proof"]
    dates = proof_service.starts(lines, base["windows"]["treatment_days"], int(pc["start_every_days"]),
                                 int(a.starts or pc["max_starts"]))
    cal = promo_response(lines, dates[0], int(cfg.get("calibration_lookback_days", 365)),
                         default_slope=float(cfg.get("default_slope", 2.0)))
    def say(m: str) -> None:
        print(f"{time.time() - t:6.0f} dtk  {m}", flush=True)

    secret = get_secret(allow_demo=True)
    res = proof_service.run(ds, lines, base, gov, secret, cfg, cal, dates, on_progress=say)
    if not a.no_winback and Path(a.winback_config).is_file():
        res["winback"] = proof_service.run(ds, lines, load_config(a.winback_config), gov, secret, cfg, cal, dates,
                                           on_progress=lambda m: say(f"WBK {m}"))
    for name in a.proof_program or PROOF_PROGRAMS:
        spec = programs.EXTRA.get(name)
        if spec and name != "winback" and Path(spec["config"]).is_file():
            res.setdefault("programs", {})[name] = proof_service.run(
                ds, lines, load_config(spec["config"]), gov, secret, cfg, cal, dates,
                on_progress=lambda m, n=name: say(f"{n} {m}"))
    out = Path(a.out)
    write_text(out / "proof_result.json", json.dumps(res, indent=2, ensure_ascii=False, default=str))
    md = proof_report.render(res)
    write_text(out / "management__bukti_simulasi.md", md)
    print(md)
    if a.source == "pg" and not a.no_backup:
        print(f"Cadangan ke PostgreSQL: {backup_proof(out)}")
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def backup_proof(out: Path) -> dict | str:
    try:
        con = pg_connect()
        try:
            r = sync(LocalTree(out, include=PROOF_FILES), PgFileStore(con, PROOF_MIRROR))
            con.commit()
            return r
        finally:
            con.close()
    except Exception as e:
        return f"gagal ({type(e).__name__}: {e}); laporan tetap tersimpan di {out}"


def cmd_sim_calibrate(a):
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    cfg = load_config(a.sim_config)
    ds, lines, info = _load(a, as_of, int(cfg.get("calibration_lookback_days", 365)) + 7)
    cal = promo_response(lines, as_of, int(cfg.get("calibration_lookback_days", 365)),
                         default_slope=float(cfg.get("default_slope", 2.0)))
    files.save_calibration(a.state, cal)
    print(to_json(cal))


def _common(s) -> None:
    s.add_argument("--source", choices=["pg", "csv", "synthetic"], default="pg")
    s.add_argument("--data", help="folder CSV kanonik (untuk --source csv)")
    s.add_argument("--synthetic-accounts", type=int, default=3000)
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--activation", default="config/activation.json")
    s.add_argument("--sim-config", default="config/simulation.json")
    s.add_argument("--assume-app-consent", action="store_true")


def register(sub) -> None:
    s = sub.add_parser("sim-replay", help="SIMULASI: jalankan mesin hari demi hari dengan respons member rekaan")
    _common(s)
    s.add_argument("--scenario", default=None, help="nol, pesimis, dasar, optimis (default dari config)")
    s.add_argument("--start", required=True)
    s.add_argument("--end", required=True)
    s.add_argument("--every-days", type=int, default=1)
    s.add_argument("--lookback-days", type=int, default=900)
    s.add_argument("--state", default=None)
    s.set_defaults(f=cmd_sim_replay)
    s = sub.add_parser("sim-proof", help="SIMULASI: bandingkan mesin dengan strategi promosi lain untuk management")
    _common(s)
    s.add_argument("--as-of", default=None)
    s.add_argument("--scenario", action="append", default=None, help="batasi skenario (boleh diulang)")
    s.add_argument("--seeds", type=int, default=None)
    s.add_argument("--starts", type=int, default=None)
    s.add_argument("--lookback-days", type=int, default=900)
    s.add_argument("--out", default="outputs/proof")
    s.add_argument("--no-backup", action="store_true", help="jangan cadangkan laporan ke PostgreSQL")
    s.add_argument("--winback-config", default="config/winback_config.json", help="konfigurasi mesin win-back (WBK)")
    s.add_argument("--no-winback", action="store_true", help="laporan tanpa mesin win-back")
    s.add_argument("--proof-program", action="append", default=None,
                   help="mesin aksi tambahan di laporan (default: complement, discovery)")
    s.set_defaults(f=cmd_sim_proof)
    s = sub.add_parser("sim-calibrate", help="SIMULASI: kalibrasi respons member dari promo historis")
    _common(s)
    s.add_argument("--as-of", default=None)
    s.add_argument("--state", default=SIM_STATE)
    s.set_defaults(f=cmd_sim_calibrate)
