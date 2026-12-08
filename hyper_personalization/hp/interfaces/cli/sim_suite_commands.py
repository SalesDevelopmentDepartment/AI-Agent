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
from hp.interfaces.cli.sim_world_commands import MAIN, WORLD_STATE, cmd_sim_world_replay, roots_for
from hp.interfaces.cli.simulation_commands import _common


def collect(a, name: str, label: str, finished: bool) -> dict:
    base = str(Path(a.state_root) / name / MAIN)
    roots = {n: r for n, (r, _) in roots_for(a, base, replay=True).items()}
    states = {n: (FileEngineStorage(r).load_state() or {}) for n, r in roots.items() if Path(r).is_dir()}
    truth = files.load_truth(base)
    return suite.summarize(name, label, states, truth, roots, finished)


def cmd_sim_suite(a):
    t = time.time()
    cfg = load_config(a.sim_config)
    spec = cfg["suite"]
    names = a.scenario or list(spec["scenarios"])
    a.start, a.end = a.start or spec["start"], a.end or spec["end"]
    a.every_days = a.every_days or int(spec["every_days"])
    out = Path(a.suite_out)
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
        started = time.time()
        error = None
        try:
            cmd_sim_world_replay(run)
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            print(f"[{name}] GAGAL: {error}\n{traceback.format_exc()}", flush=True)
        label = (cfg["scenarios"].get(name) or {}).get("label", name)
        r = collect(a, name, label, error is None)
        r["error"], r["seconds"] = error, round(time.time() - started)
        r["checks"] = suite.checks(r, list((spec.get("expect") or {}).get(name) or ["engines_ran"]))
        results.append(r)
        write_text(out / suite.RESULT_FILE, to_json({"meta": _meta(a), "results": results}))
        write_text(out / suite.REPORT_FILE, suite.report(results, _meta(a)))
        print(f"[{name}] cek lolos {sum(c['ok'] for c in r['checks'])}/{len(r['checks'])} "
              f"({r['seconds']} dtk)", flush=True)
    print(f"Suite selesai ({time.time() - t:.0f} dtk) -> {out / suite.REPORT_FILE}", flush=True)


def _meta(a) -> dict:
    return {"start": str(a.start), "end": str(a.end), "every_days": int(a.every_days)}


def register(sub) -> None:
    s = sub.add_parser("sim-suite", help="SIMULASI: jalankan semua skenario suite dan tulis laporan verifikasi")
    _common(s)
    programs.add_args(s)
    s.add_argument("--scenario", action="append", default=None, help="skenario (default semua di config suite)")
    s.add_argument("--start", default=None, help="default dari config suite")
    s.add_argument("--end", default=None, help="default dari config suite")
    s.add_argument("--every-days", type=int, default=None)
    s.add_argument("--lookback-days", type=int, default=900)
    s.add_argument("--state-root", default=WORLD_STATE)
    s.add_argument("--project-until", default=None)
    s.add_argument("--keep-days", type=int, default=540)
    s.add_argument("--data-cache", default=f"{WORLD_STATE}/dataset_RESTRICTED.pkl")
    s.add_argument("--reuse-data", action="store_true", help="pakai data tersimpan di --data-cache sejak skenario pertama")
    s.add_argument("--prepare-only", action="store_true", help="hanya muat dan simpan data ke --data-cache, lalu berhenti")
    s.add_argument("--no-stock-history", action="store_true")
    s.add_argument("--out", default="outputs/sim_world", help="folder read model untuk UI")
    s.add_argument("--proof", default="outputs/proof")
    s.add_argument("--suite-out", default="outputs/sim_suite", help="folder laporan verifikasi suite")
    s.set_defaults(f=cmd_sim_suite)
