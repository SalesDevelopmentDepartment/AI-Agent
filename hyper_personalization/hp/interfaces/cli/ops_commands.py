from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from hp.application import ops_service
from hp.application.member_sync_service import sync_members
from hp.infrastructure.db.connections import mssql_connect, pg_connect
from hp.infrastructure.db.member_repository import MssqlMemberSource, PostgresMemberSink
from hp.infrastructure.ops.notifier import Notifier
from hp.infrastructure.ops.run_lock import AlreadyRunning, RunLock
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.interfaces.cli.engine_commands import build_engine, load_source, sources_for

RUNS_FILE = "runs.jsonl"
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


def _engine_step(a, as_of: pd.Timestamp, prev: dict):
    if prev.get("last_step") == str(as_of.date()) and not a.force:
        return {"skipped": True, "reason": f"mesin sudah dijalankan untuk {as_of.date()}"}
    a.as_of = str(as_of.date())
    engine = build_engine(a.state, a.config, a.governance, sources=sources_for(a))
    ds, lines, info = load_source(a)
    ops_service.require_engine_data(len(ds["accounts"]), len(lines))
    return engine.step(ds, lines, info, as_of)


def cmd_daily(a):
    as_of = pd.Timestamp(a.as_of).normalize() if a.as_of else pd.Timestamp.now().normalize()
    ops = Path(a.ops)
    notifier = Notifier(ops / "alerts")
    prev = FileEngineStorage(a.state).load_state() or {}
    before = prev.get("history", [])
    steps = []
    if not a.skip_sync:
        steps.append(("sync_member", _sync_member))
    if not a.skip_refresh:
        steps.append(("refresh_tables", lambda: _refresh(as_of)))
    steps.append(("engine", lambda: _engine_step(a, as_of, prev)))
    try:
        with RunLock(ops / "daily.lock"):
            run = ops_service.run_steps(steps, lambda row: print(json.dumps(
                {k: v for k, v in row.items() if k != "trace"}, ensure_ascii=False, default=str), flush=True))
    except AlreadyRunning as e:
        notifier.send({"level": "warning", "title": "Run harian dilewati", "body": str(e)})
        print(e)
        return
    after = (FileEngineStorage(a.state).load_state() or {}).get("history", [])
    new_events = after[len(before):] if len(after) >= len(before) else after
    run["as_of"] = str(as_of.date())
    run["alerts"] = [notifier.send(x) | {"title": x["title"]} for x in ops_service.alerts(run, new_events)]
    if a.digest:
        notifier.send(ops_service.digest(run, new_events, as_of))
    ops.mkdir(parents=True, exist_ok=True)
    with (ops / RUNS_FILE).open("a", encoding="utf-8") as h:
        h.write(json.dumps(run, ensure_ascii=False, default=str) + "\n")
    print(f"Selesai: {'berhasil' if run['ok'] else 'GAGAL'}, {len(run['alerts'])} alert, kanal {notifier.channels()}")
    if not run["ok"]:
        raise SystemExit(1)


def cmd_alert_test(a):
    n = Notifier(Path(a.ops) / "alerts")
    print(json.dumps({"channels": n.channels(), "sent": n.send(
        {"level": "info", "title": "Uji alert", "body": "Pesan uji dari mesin hyper-personalization."})}, ensure_ascii=False))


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
    s.set_defaults(f=cmd_daily, source="pg", data=None)
    s = sub.add_parser("alert-test", help="kirim pesan uji ke kanal alert yang dikonfigurasi")
    s.add_argument("--ops", default="outputs/ops")
    s.set_defaults(f=cmd_alert_test)
