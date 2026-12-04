from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from hp.application import ops_service, state_backup_service
from hp.application.member_sync_service import sync_members
from hp.application.simulation_service import daily_row
from hp.infrastructure.db.connections import mssql_connect, pg_connect
from hp.infrastructure.db.member_repository import MssqlMemberSource, PostgresMemberSink
from hp.application import foundation_service
from hp.infrastructure.ops.notifier import Notifier
from hp.infrastructure.ops.run_lock import AlreadyRunning, RunLock
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.persistence.state_mirror import LocalTree, PgFileStore
from hp.infrastructure.simulation import files as sim_files
from hp.interfaces.cli.engine_commands import build_engine, load_source, sources_for
from hp.interfaces.cli import programs
from hp.interfaces.cli.simulation_commands import SIM_STATE, world_for

RUNS_FILE = "runs.jsonl"
ENGINE_MIRROR = "promotion"
SIM_MIRROR = "simulation"
WORLD_MIRROR = "sim_world"
OPS_MIRROR = "ops"
ENGINE_STATE = "outputs/engine"
VISIBILITY_SQL = {
    "core.fact_sales": "SELECT count(*) FROM (SELECT 1 FROM core.fact_sales WHERE date_key BETWEEN %(k_from)s AND %(k_to)s LIMIT 1) x",
    "core.fact_inventory_daily": "SELECT count(*) FROM (SELECT 1 FROM core.fact_inventory_daily "
                                 "WHERE date_key BETWEEN %(k_inv)s AND %(k_to)s LIMIT 1) x",
    "core.dim_store": "SELECT count(*) FROM (SELECT 1 FROM core.dim_store LIMIT 1) x",
    "public.dim_member": "SELECT count(*) FROM (SELECT 1 FROM public.dim_member WHERE is_active LIMIT 1) x",
}


def _sync_member():
    if not os.environ.get("HP_MSSQL_HOST"):
        return {"skipped": True, "reason": "HP_MSSQL_HOST belum di-set"}
    ms = mssql_connect()
    try:
        pg = pg_connect()
        try:
            return sync_members(MssqlMemberSource(ms), PostgresMemberSink(pg), full_load=True)
        finally:
            pg.close()
    finally:
        ms.close()


def _key(ts: pd.Timestamp) -> int:
    return int(ts.strftime("%Y%m%d"))


def _check_sources(con, as_of: pd.Timestamp) -> dict:
    y = as_of - pd.Timedelta(days=1)
    params = {"k_from": _key(y - pd.Timedelta(days=7)), "k_to": _key(y), "k_inv": _key(y - pd.Timedelta(days=14))}
    counts = {}
    with con.cursor() as cur:
        for name, sql in VISIBILITY_SQL.items():
            cur.execute(sql, params)
            counts[name] = int(cur.fetchone()[0])
    ops_service.require_sources(counts, os.environ.get("HP_PG_USER", "pengguna ini"))
    return counts


def _refresh(as_of: pd.Timestamp):
    y = as_of - pd.Timedelta(days=1)
    quarter = as_of.year * 10 + (as_of.month - 1) // 3 + 1
    calls = [("CALL ml_stg.sp_hp_refresh_identity_map(%s, %s)",
              (int((y - pd.Timedelta(days=7)).strftime("%Y%m%d")), int(y.strftime("%Y%m%d")))),
             ("CALL ml_stg.sp_hp_refresh_member_profile(%s)", (as_of.date(),)),
             ("CALL ml_stg.sp_hp_refresh_member_division_quarter(%s)", (quarter,))]
    con = pg_connect()
    try:
        _check_sources(con, as_of)
        with con.cursor() as cur:
            for sql, params in calls:
                cur.execute(sql, params)
        con.commit()
    finally:
        con.close()
    return {"procedures": len(calls), "quarter": quarter}


def _extra(a) -> dict:
    return programs.active(a)


def _data(a, as_of: pd.Timestamp, cache: dict) -> dict:
    if "lines" not in cache:
        a.as_of = str(as_of.date())
        ds, lines, info = load_source(a)
        ops_service.require_engine_data(len(ds["accounts"]), len(lines))
        world = None
        if getattr(a, "simulate", None):
            extra = [st for st, _ in _extra(a).values()]
            world = world_for(a.state, a.sim_config, a.simulate, ds, lines, as_of, extra_roots=extra,
                              governance=a.governance)
            lines = world.augment(lines, as_of)
            ds = world.apply_consent(ds, as_of)
            sim_files.save_truth(a.state, world.truth)
        cache.update(ds=ds, lines=lines, info=info, world=world)
    return cache


def _program_step(a, as_of: pd.Timestamp, cache: dict, state: str, config: str, peers: tuple):
    if (FileEngineStorage(state).load_state() or {}).get("last_step") == str(as_of.date()) and not a.force:
        return {"skipped": True, "reason": f"mesin sudah dijalankan untuk {as_of.date()}"}
    c = _data(a, as_of, cache)
    src = sources_for(a) | (c["world"].sources() if c["world"] else {})
    engine = build_engine(state, config, a.governance, sources=src, peers=tuple(FileEngineStorage(p) for p in peers),
                          programs=("promotion", *_extra(a)))
    out = engine.step(c["ds"], c["lines"], c["info"], as_of)
    return out | {"status": engine.state.get("status")}


def _engine_step(a, as_of: pd.Timestamp, cache: dict):
    out = _program_step(a, as_of, cache, a.state, a.config, tuple(st for st, _ in _extra(a).values()))
    world = cache.get("world")
    if world is not None and not out.get("skipped"):
        sim_files.append_ledger(a.state, daily_row(world.outcomes, as_of, a.simulate)
                                | {"action": out.get("action"), "status": out.get("status")})
        out = {**out, "simulasi": {"skenario": a.simulate, **world.summary()}}
    return out


def _world_step(a, as_of: pd.Timestamp, cache: dict):
    from hp.interfaces.cli.sim_world_commands import publish, roots_for
    world = cache.get("world")
    truth = world.truth if world is not None else sim_files.load_truth(a.state)
    if truth is None:
        return {"skipped": True, "reason": "file kebenaran simulasi belum ada"}
    out = publish(a, a.simulate, roots_for(a, a.state, replay=False), as_of, truth)
    return {"read_model": str(out)}


def _extra_step(a, as_of: pd.Timestamp, cache: dict, name: str):
    extra = _extra(a)
    state, config = extra[name]
    peers = (a.state,) + tuple(st for n, (st, _) in extra.items() if n != name)
    return _program_step(a, as_of, cache, state, config, peers)


def _mirror(a) -> str:
    return getattr(a, "mirror", None) or (SIM_MIRROR if getattr(a, "simulate", None) else ENGINE_MIRROR)


def _trees(a) -> dict:
    trees = {_mirror(a): LocalTree(a.state), OPS_MIRROR: LocalTree(a.ops, include={RUNS_FILE})}
    if getattr(a, "simulate", None):
        trees[WORLD_MIRROR] = LocalTree(getattr(a, "sim_world", None) or "outputs/sim_world")
    for name, (state, _) in _extra(a).items():
        trees[programs.mirror(name, bool(getattr(a, "simulate", None)))] = LocalTree(state)
    return trees


def _engine_mirrors(a) -> tuple:
    return tuple(k for k in _trees(a) if k != OPS_MIRROR)


def backup_state(a, only: tuple | None = None) -> dict:
    con = pg_connect()
    try:
        out = {name: state_backup_service.sync(tree, PgFileStore(con, name))
               for name, tree in _trees(a).items() if only is None or name in only}
        con.commit()
        return out
    finally:
        con.close()


def restore_state(a, force: bool = False) -> dict:
    con = pg_connect(readonly=True)
    try:
        trees = _trees(a)
        if not force:
            state_backup_service.guard_restore(trees[_mirror(a)], PgFileStore(con, _mirror(a)))
        return {name: state_backup_service.sync(PgFileStore(con, name), tree) for name, tree in trees.items()}
    finally:
        con.close()


MERCH_WEEKDAY = 0


def _merch_weekly(a, as_of: pd.Timestamp, cache: dict, notifier) -> dict:
    c = _data(a, as_of, cache)
    files, meta = foundation_service.run_merch(c["lines"], as_of, c["ds"].get("products"))
    out = Path("outputs/insight") / f"{as_of:%Y-%m-%d}_merch"
    out.mkdir(parents=True, exist_ok=True)
    for f, df in files.items():
        df.to_csv(out / f, index=False)
    (out / "management__merch_insight.md").write_text(meta["report"], encoding="utf-8")
    body = (f"{meta['alerts']} kategori berubah signifikan: " + "; ".join(meta["top"])) if meta["alerts"] else \
        "Tidak ada kategori yang berubah signifikan minggu ini."
    sent = notifier.send({"level": "info", "title": "Insight mingguan Merchandising (MIN)",
                          "body": body + f"\nLaporan lengkap: {out / 'management__merch_insight.md'}"})
    return {"alerts": meta["alerts"], "sent": sent}


def cmd_daily(a):
    as_of = pd.Timestamp(a.as_of).normalize() if a.as_of else pd.Timestamp.now().normalize()
    if getattr(a, "simulate", None) and a.state == ENGINE_STATE:
        a.state = SIM_STATE
    ops = Path(a.ops)
    notifier = Notifier(ops / "alerts")
    extra = _extra(a)
    states = [a.state] + [st for st, _ in extra.values()]
    before = {st: (FileEngineStorage(st).load_state() or {}).get("history", []) for st in states}
    cache: dict = {}
    steps = []
    if not a.skip_sync:
        steps.append(("sync_member", _sync_member))
    if not a.skip_refresh:
        steps.append(("refresh_tables", lambda: _refresh(as_of)))
    steps.append(("engine", lambda: _engine_step(a, as_of, cache)))
    for name in extra:
        steps.append((name, lambda n=name: _extra_step(a, as_of, cache, n)))
    if getattr(a, "simulate", None):
        steps.append(("sim_world", lambda: _world_step(a, as_of, cache)))
    done = (FileEngineStorage(a.state).load_state() or {}).get("last_step") == str(as_of.date()) and not a.force
    if as_of.day_of_week == MERCH_WEEKDAY and not done and not getattr(a, "simulate", None)             and not getattr(a, "skip_insight", False):
        steps.append(("merch_insight", lambda: _merch_weekly(a, as_of, cache, notifier)))
    if not getattr(a, "skip_backup", False):
        steps.append(("backup_state", lambda: backup_state(a, only=_engine_mirrors(a))))
    try:
        with RunLock(ops / "daily.lock"):
            run = ops_service.run_steps(steps, lambda row: print(json.dumps(
                {k: v for k, v in row.items() if k != "trace"}, ensure_ascii=False, default=str), flush=True))
    except AlreadyRunning as e:
        notifier.send({"level": "warning", "title": "Run harian dilewati", "body": str(e)})
        print(e)
        return
    new_events = []
    for st in states:
        after = (FileEngineStorage(st).load_state() or {}).get("history", [])
        new_events += after[len(before[st]):] if len(after) >= len(before[st]) else after
    run["as_of"] = str(as_of.date())
    tag = (lambda x: x | {"title": f"[SIMULASI] {x['title']}"}) if getattr(a, "simulate", None) else (lambda x: x)
    run["alerts"] = [notifier.send(tag(x)) | {"title": tag(x)["title"]} for x in ops_service.alerts(run, new_events)]
    if a.digest:
        notifier.send(tag(ops_service.digest(run, new_events, as_of)))
    ops.mkdir(parents=True, exist_ok=True)
    with (ops / RUNS_FILE).open("a", encoding="utf-8") as h:
        h.write(json.dumps(run, ensure_ascii=False, default=str) + "\n")
    if not getattr(a, "skip_backup", False):
        try:
            backup_state(a, only=(OPS_MIRROR,))
        except Exception as e:
            notifier.send({"level": "warning", "title": "Cadangan riwayat run gagal", "body": f"{type(e).__name__}: {e}"})
    print(f"Selesai: {'berhasil' if run['ok'] else 'GAGAL'}, {len(run['alerts'])} alert, kanal {notifier.channels()}")
    if not run["ok"]:
        raise SystemExit(1)


def cmd_alert_test(a):
    n = Notifier(Path(a.ops) / "alerts")
    print(json.dumps({"channels": n.channels(), "sent": n.send(
        {"level": "info", "title": "Uji alert", "body": "Pesan uji dari mesin hyper-personalization."})}, ensure_ascii=False))


def cmd_state_backup(a):
    print(json.dumps(backup_state(a), ensure_ascii=False))


def cmd_state_restore(a):
    try:
        print(json.dumps(restore_state(a, force=a.force), ensure_ascii=False))
    except state_backup_service.NewerLocalState as e:
        print(e)
        raise SystemExit(1)


def register(sub) -> None:
    s = sub.add_parser("daily", help="run harian: sinkron member, refresh tabel mesin, langkah mesin, alert")
    s.add_argument("--as-of", default=None, help="default hari ini")
    s.add_argument("--state", default="outputs/engine")
    s.add_argument("--ops", default="outputs/ops")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--activation", default="config/activation.json")
    s.add_argument("--assume-app-consent", action="store_true")
    s.add_argument("--skip-sync", action="store_true")
    s.add_argument("--skip-refresh", action="store_true")
    s.add_argument("--force", action="store_true", help="jalankan mesin walau hari ini sudah dijalankan")
    s.add_argument("--digest", action="store_true", help="kirim ringkasan harian selain alert")
    s.add_argument("--skip-backup", action="store_true", help="jangan salin status mesin ke PostgreSQL")
    s.add_argument("--skip-insight", action="store_true", help="jangan kirim insight mingguan Merchandising (MIN) hari Senin")
    s.add_argument("--simulate", default=None, metavar="SKENARIO",
                   help="mode simulasi: respons member direkayasa, status di outputs/simulation (nol/pesimis/dasar/optimis)")
    s.add_argument("--sim-config", default="config/simulation.json")
    s.add_argument("--sim-world", default="outputs/sim_world", help="folder read model Dunia Simulasi untuk UI")
    programs.add_args(s)
    s.set_defaults(f=cmd_daily, source="pg", data=None)
    s = sub.add_parser("alert-test", help="kirim pesan uji ke kanal alert yang dikonfigurasi")
    s.add_argument("--ops", default="outputs/ops")
    s.set_defaults(f=cmd_alert_test)
    for name, fn, text in (("state-backup", cmd_state_backup, "salin status mesin dan riwayat run ke PostgreSQL"),
                           ("state-restore", cmd_state_restore, "kembalikan status mesin dari cadangan PostgreSQL")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--state", default="outputs/engine")
        s.add_argument("--ops", default="outputs/ops")
        s.add_argument("--mirror", choices=[ENGINE_MIRROR, SIM_MIRROR, *programs.MIRRORS], default=ENGINE_MIRROR)
        if name == "state-restore":
            s.add_argument("--force", action="store_true", help="timpa walau status lokal lebih baru")
        s.set_defaults(f=fn)
