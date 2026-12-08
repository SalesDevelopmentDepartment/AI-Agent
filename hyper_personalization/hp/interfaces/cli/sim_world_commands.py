from __future__ import annotations

import copy
import json
import pickle
import shutil
import time
from pathlib import Path

import pandas as pd

from hp.application.sim_world import read_model, time_machine
from hp.application.simulation_service import daily_row
from hp.domain.simulation import adoption
from hp.domain.simulation import projection as projection_lib
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.security.secrets import get_secret
from hp.infrastructure.simulation import files
from hp.interfaces.cli import programs
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import build_engine, sources_for
from hp.interfaces.cli.simulation_commands import SIM_STATE, _common, _load, scenario, world_for

WORLD_STATE = "outputs/sim_world_state"
WORLD_MIRROR = "sim_world"
MAIN = "mesin"


def roots_for(a, base: str, replay: bool) -> dict[str, tuple[str, str]]:
    out = {"promotion": (base, a.config)}
    for name, (state, config) in programs.active(a).items():
        out[name] = (f"{base}_{name}" if replay else state, config)
    order = programs.run_order(getattr(a, "governance", None))
    return {n: out[n] for n in order if n in out}


def governance_override(a, name: str, sc: dict):
    queue = sc.get("nba_queue") or []
    if not queue:
        return a
    gov = load_config(a.governance)
    nba = gov.get("nba") or {}
    rest = [n for n in nba.get("queue") or [] if n not in queue]
    gov["nba"] = {**nba, "mode": "queue", "queue": [*queue, *rest]}
    path = Path(a.state_root) / name / "governance.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(gov, ensure_ascii=False, indent=2))
    out = copy.copy(a)
    out.governance = str(path)
    return out


def _states(roots: dict[str, tuple[str, str]]) -> dict[str, dict]:
    return {name: FileEngineStorage(root).load_state() or {} for name, (root, _) in roots.items()}


def publish(a, name: str, roots: dict[str, tuple[str, str]], as_of, truth: pd.DataFrame,
            projection: dict | None = None) -> Path:
    cfg = load_config(a.sim_config)
    main = roots["promotion"][0]
    world, members = read_model.build(
        {n: r for n, (r, _) in roots.items()}, truth, _states(roots), name, cfg["scenarios"][name], as_of,
        get_secret(allow_demo=True), files.load_ledger(main), files.load_calibration(main),
        getattr(a, "proof", None) or "outputs/proof", int(getattr(a, "every_days", 7) or 7), projection)
    out = getattr(a, "out", None) or getattr(a, "sim_world", None) or read_model.ROOT
    return read_model.write(Path(out) / name, world, members)


def supplier_override(a, name: str, sc: dict):
    promos = sc.get("supplier_promos") or []
    if not promos:
        return a
    cfg = load_config(a.supplier_config if getattr(a, "supplier_config", None) else programs.EXTRA["supplier"]["config"])
    cfg["supplier"] = {**(cfg.get("supplier") or {}),
                       "promos": [{**p, "valid_from": str(a.start), "valid_to": str(a.end)} for p in promos]}
    path = Path(a.state_root) / name / "supplier_config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(cfg, ensure_ascii=False, indent=2))
    out = copy.copy(a)
    out.supplier_config = str(path)
    return out


def _replay_one(a, name: str, ds, lines, info, projection: dict | None = None) -> Path:
    sc = load_config(a.sim_config)["scenarios"][name]
    a = governance_override(supplier_override(a, name, sc), name, sc)
    base = str(Path(a.state_root) / name / MAIN)
    roots = roots_for(a, base, replay=True)
    for root, _ in roots.values():
        if Path(root).exists():
            shutil.rmtree(root)
    extra = [r for n, (r, _) in roots.items() if n != "promotion"]
    world = world_for(base, a.sim_config, name, ds, lines[lines["date"] < pd.Timestamp(a.start)], a.start,
                      extra_roots=extra, governance=a.governance)
    src = (sources_for(a) if a.source == "pg" and not a.project_until else {}) | world.sources()
    names = ("promotion", *[n for n in roots if n != "promotion"])
    engines = [(n, build_engine(r, c, a.governance, allow_demo_secret=True, sources=src,
                                peers=tuple(FileEngineStorage(o) for m, (o, _) in roots.items() if m != n),
                                programs=names)) for n, (r, c) in roots.items()]
    t = time.time()

    def on_day(day, sec, out):
        files.append_ledger(base, daily_row(world.outcomes, day, name) | {"programs": out})
        busy = {n: o["action"] for n, o in out.items() if o["action"] not in ("WAIT", None)}
        print(f"[{name}] {day:%Y-%m-%d} {sec:5.0f} dtk  {to_json(busy) if busy else '-'}", flush=True)

    r = time_machine.run(world, engines, ds, lines, info, a.start, a.end, a.every_days, on_day)
    files.save_truth(base, world.truth)
    write_text(Path(base) / "world_replay.json", to_json(r))
    out = publish(a, name, roots, a.end, world.truth, projection)
    print(f"[{name}] selesai {time.time() - t:.0f} dtk -> {out}", flush=True)
    return out


def _stock_history(a) -> pd.DataFrame | None:
    if a.source != "pg" or getattr(a, "no_stock_history", False):
        return None
    from hp.infrastructure.db.connections import pg_connect
    from hp.infrastructure.db.pg_dataset_repository import load_stockout_history
    con = pg_connect(readonly=True)
    try:
        hist = load_stockout_history(con, time_machine.days(a.start, a.end, a.every_days))
    finally:
        con.close()
    print(f"Riwayat stok kosong: {hist['date'].nunique()} tanggal, {len(hist):,} pasangan toko-SKU", flush=True)
    return hist


def _cached_load(a, real_end: str):
    cache = Path(a.data_cache) if a.data_cache else None
    if cache is not None and cache.exists() and a.reuse_data:
        print(f"Memakai data tersimpan {cache}", flush=True)
        with cache.open("rb") as h:
            return pickle.load(h)
    data = _load(a, real_end, a.lookback_days)
    hist = _stock_history(a)
    if hist is not None:
        data = ({**data[0], "stockout_history": hist}, *data[1:])
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open("wb") as h:
            pickle.dump(data, h, protocol=pickle.HIGHEST_PROTOCOL)
    return data


def cmd_sim_world_replay(a):
    t = time.time()
    cfg = load_config(a.sim_config)
    names = a.scenario or [cfg["daily_scenario"]]
    for n in names:
        scenario(cfg, n)
    real_end = a.end if not a.project_until else str(pd.Timestamp.today().normalize().date())
    ds, lines, info = _cached_load(a, real_end)
    if getattr(a, "prepare_only", False):
        print(f"Data disiapkan ({time.time() - t:.0f} dtk): {len(lines):,} line -> {a.data_cache}", flush=True)
        return
    print(f"Data dimuat ({time.time() - t:.0f} dtk): {len(lines):,} line s.d. {lines['date'].max():%Y-%m-%d}",
          flush=True)
    if a.project_until:
        keep = pd.Timestamp(a.start) - pd.Timedelta(days=a.keep_days)
        lines = lines[lines["date"] >= keep].reset_index(drop=True)
        a.end = a.project_until
    plain = None
    for n in names:
        factor = float(cfg["scenarios"][n].get("adoption_factor") or 1)
        world_ds, world_lines, grown = ds, lines, None
        if factor > 1:
            accounts, world_lines, grown = adoption.grow(ds["accounts"], lines, factor, int(cfg["seed"]))
            world_ds = {**ds, "accounts": accounts}
            print(f"[{n}] adopsi App {factor:g}x: {grown['synthetic_members']:,} member rekaan, {len(world_lines):,} line",
                  flush=True)
        projection = None
        if a.project_until:
            if factor > 1 or plain is None:
                done = projection_lib.extend(world_lines, a.project_until, int(cfg["seed"]))
                if factor <= 1:
                    plain = done
            else:
                done = plain
            world_lines, projection = done
            projection = {**projection, "adoption": grown} if grown else projection
            print(f"[{n}] proyeksi {projection['data_end']} s.d. {projection['until']}: "
                  f"{projection['projected_lines']:,} line", flush=True)
        _replay_one(a, n, world_ds, world_lines, info, projection)
        del world_lines
    print(f"Simulasi selesai ({time.time() - t:.0f} dtk) -> {a.out}")


def cmd_sim_world_build(a):
    cfg = load_config(a.sim_config)
    name, _ = scenario(cfg, a.scenario)
    state = str(Path(a.state_root) / name / MAIN) if a.replay else a.state
    roots = roots_for(a, state, replay=a.replay)
    truth = files.load_truth(state)
    if truth is None:
        raise SystemExit(f"File kebenaran belum ada di {state}. Jalankan hp daily --simulate atau sim-world-replay.")
    prev = read_model.load(name, getattr(a, "out", None) or read_model.ROOT) or {}
    as_of = a.as_of or (prev.get("as_of") if a.replay else None) or str(pd.Timestamp.today().normalize().date())
    out = publish(a, name, roots, as_of, truth, prev.get("projection") if a.replay else None)
    print(f"Read model simulasi -> {out}")


class _Scoped:
    def __init__(self, store, prefix: str):
        self.store, self.prefix = store, prefix.rstrip("/") + "/"

    def hashes(self) -> dict[str, str]:
        return {k[len(self.prefix):]: v for k, v in self.store.hashes().items() if k.startswith(self.prefix)}

    def read(self, path: str) -> bytes:
        return self.store.read(self.prefix + path)

    def write(self, path: str, data: bytes) -> None:
        self.store.write(self.prefix + path, data)

    def remove(self, paths: list[str]) -> None:
        self.store.remove([self.prefix + p for p in paths])


def push(con, out, names: list[str]) -> dict:
    from hp.application.state_backup_service import sync
    from hp.infrastructure.persistence.state_mirror import LocalTree, PgFileStore
    store = PgFileStore(con, WORLD_MIRROR)
    return {n: sync(LocalTree(Path(out) / n), _Scoped(store, n)) for n in names if (Path(out) / n).is_dir()}


def cmd_sim_world_push(a):
    from hp.infrastructure.db.connections import pg_connect
    names = a.scenario or sorted(p.name for p in Path(a.out).iterdir() if (p / "sim_world.json").is_file())
    con = pg_connect()
    try:
        r = push(con, a.out, names)
        con.commit()
    finally:
        con.close()
    print(to_json(r))


def _out(s) -> None:
    s.add_argument("--out", default=read_model.ROOT, help="folder read model untuk UI")
    s.add_argument("--proof", default="outputs/proof", help="folder hasil sim-proof (pembanding strategi)")


def register(sub) -> None:
    s = sub.add_parser("sim-world-replay", help="SIMULASI: putar ulang semua mesin bersama")
    _common(s)
    programs.add_args(s)
    s.add_argument("--scenario", action="append", default=None, help="skenario (boleh diulang, default dari config)")
    s.add_argument("--start", required=True)
    s.add_argument("--end", required=True)
    s.add_argument("--every-days", type=int, default=7)
    s.add_argument("--lookback-days", type=int, default=900)
    s.add_argument("--state-root", default=WORLD_STATE)
    s.add_argument("--project-until", default=None,
                   help="proyeksi: perpanjang data nyata sampai tanggal ini (pola belanja member diputar ke depan)")
    s.add_argument("--keep-days", type=int, default=540, help="hari data nyata sebelum --start yang disimpan di memori")
    s.add_argument("--data-cache", default=f"{WORLD_STATE}/dataset_RESTRICTED.pkl",
                   help="simpan data yang dimuat agar run berikutnya tidak bergantung pada database")
    s.add_argument("--reuse-data", action="store_true", help="pakai data tersimpan di --data-cache")
    s.add_argument("--prepare-only", action="store_true", help="hanya muat dan simpan data ke --data-cache, lalu berhenti")
    s.add_argument("--no-stock-history", action="store_true",
                   help="jangan muat riwayat stok kosong per tanggal (AVR akan tidur di simulasi)")
    _out(s)
    s.set_defaults(f=cmd_sim_world_replay)
    s = sub.add_parser("sim-world-push", help="SIMULASI: kirim read model Simulasi ke PostgreSQL agar UI menariknya")
    s.add_argument("--scenario", action="append", default=None, help="skenario yang dikirim (default semua yang ada)")
    _out(s)
    s.set_defaults(f=cmd_sim_world_push)
    s = sub.add_parser("sim-world-build", help="SIMULASI: susun ulang read model UI dari run harian simulasi")
    s.add_argument("--sim-config", default="config/simulation.json")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--state", default=SIM_STATE)
    s.add_argument("--replay", action="store_true", help="baca hasil sim-world-replay di --state-root")
    s.add_argument("--state-root", default=WORLD_STATE)
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--scenario", default=None)
    s.add_argument("--as-of", default=None)
    s.add_argument("--every-days", type=int, default=7)
    programs.add_args(s)
    _out(s)
    s.set_defaults(f=cmd_sim_world_build)
