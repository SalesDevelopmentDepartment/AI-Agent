from __future__ import annotations

import copy
import time
import traceback
from pathlib import Path

from hp.application.sim_world import suite
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.simulation import files
from hp.interfaces.cli import programs
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.sim_world_commands import MAIN, cmd_sim_world_replay, roots_for
from hp.interfaces.cli.simulation_commands import _common

FOLDERS = {"state_root": "outputs/sim_suite_state", "out": "outputs/sim_suite_world",
           "data_cache": "outputs/sim_suite_state/dataset_RESTRICTED.pkl", "suite_out": "outputs/sim_suite"}


def settle(a) -> tuple[dict, list[str]]:
    cfg = load_config(a.sim_config)
    spec = cfg["suite"]
    a.start, a.end = a.start or spec["start"], a.end or spec["end"]
    a.every_days = a.every_days or int(spec["every_days"])
    keys = {"state_root": "state_root", "out": "out", "data_cache": "data_cache", "suite_out": "report"}
    for attr, key in keys.items():
        if getattr(a, attr, None) is None:
            setattr(a, attr, spec.get(key) or FOLDERS[attr])
    return cfg, list(a.scenario or spec["scenarios"])


def collect(a, cfg: dict, name: str, finished: bool, error: str | None = None, seconds: int | None = None) -> dict:
    base = str(Path(a.state_root) / name / MAIN)
    roots = {n: r for n, (r, _) in roots_for(a, base, replay=True).items()}
    states = {n: (FileEngineStorage(r).load_state() or {}) for n, r in roots.items() if Path(r).is_dir()}
    label = (cfg["scenarios"].get(name) or {}).get("label", name)
    r = suite.summarize(name, label, states, files.load_truth(base), roots, finished and bool(states))
    r["error"], r["seconds"] = error, seconds
    expect = (cfg["suite"].get("expect") or {}).get(name) or ["engines_ran"]
    r["checks"] = suite.checks(r, list(expect))
    return r


def _meta(a) -> dict:
    return {"start": str(a.start), "end": str(a.end), "every_days": int(a.every_days)}


def write(a, results: list[dict]) -> Path:
    out = Path(a.suite_out)
    write_text(out / suite.RESULT_FILE, to_json({"meta": _meta(a), "results": results}))
    write_text(out / suite.REPORT_FILE, suite.report(results, _meta(a)))
    return out / suite.REPORT_FILE


def cmd_sim_suite(a):
    t = time.time()
    cfg, names = settle(a)
    if a.prepare_only:
        run = copy.copy(a)
        run.scenario = names[:1]
        cmd_sim_world_replay(run)
        return
    results = []
    for i, name in enumerate(names):
        run = copy.copy(a)
        run.scenario = [name]
        run.reuse_data = a.reuse_data or i > 0
        started, error = time.time(), None
        try:
            cmd_sim_world_replay(run)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            print(f"[{name}] GAGAL: {error}\n{traceback.format_exc()}", flush=True)
        r = collect(a, cfg, name, error is None, error, round(time.time() - started))
        results.append(r)
        write(a, results)
        print(f"[{name}] cek lolos {sum(c['ok'] for c in r['checks'])}/{len(r['checks'])} ({r['seconds']} dtk)",
              flush=True)
    print(f"Suite selesai ({time.time() - t:.0f} dtk) -> {Path(a.suite_out) / suite.REPORT_FILE}", flush=True)


def cmd_sim_suite_report(a):
    cfg, names = settle(a)
    failed = set(a.failed or [])
    results = [collect(a, cfg, n, n not in failed, "lihat log skenario" if n in failed else None) for n in names]
    path = write(a, results)
    print(suite.report(results, _meta(a)))
    print(f"Laporan verifikasi -> {path}", flush=True)


def _folders(s) -> None:
    s.add_argument("--state-root", default=None, help="default dari config suite")
    s.add_argument("--out", default=None, help="folder read model, default dari config suite")
    s.add_argument("--suite-out", default=None, help="folder laporan verifikasi, default dari config suite")


def register(sub) -> None:
    s = sub.add_parser("sim-suite", help="SIMULASI: jalankan semua skenario suite berurutan dan tulis laporan verifikasi")
    _common(s)
    programs.add_args(s)
    s.add_argument("--scenario", action="append", default=None, help="skenario (default semua di config suite)")
    s.add_argument("--start", default=None, help="default dari config suite")
    s.add_argument("--end", default=None, help="default dari config suite")
    s.add_argument("--every-days", type=int, default=None)
    s.add_argument("--lookback-days", type=int, default=900)
    s.add_argument("--project-until", default=None)
    s.add_argument("--keep-days", type=int, default=540)
    s.add_argument("--data-cache", default=None, help="default dari config suite")
    s.add_argument("--reuse-data", action="store_true", help="pakai data tersimpan di --data-cache sejak skenario pertama")
    s.add_argument("--prepare-only", action="store_true", help="hanya muat dan simpan data ke --data-cache, lalu berhenti")
    s.add_argument("--no-stock-history", action="store_true")
    s.add_argument("--proof", default="outputs/proof")
    _folders(s)
    s.set_defaults(f=cmd_sim_suite)
    s = sub.add_parser("sim-suite-report", help="SIMULASI: susun laporan verifikasi dari hasil skenario suite yang ada")
    s.add_argument("--sim-config", default="config/simulation.json")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    programs.add_args(s)
    s.add_argument("--scenario", action="append", default=None)
    s.add_argument("--failed", action="append", default=None, help="skenario yang gagal dijalankan")
    s.add_argument("--start", default=None)
    s.add_argument("--end", default=None)
    s.add_argument("--every-days", type=int, default=None)
    s.add_argument("--data-cache", default=None)
    _folders(s)
    s.set_defaults(f=cmd_sim_suite_report)
