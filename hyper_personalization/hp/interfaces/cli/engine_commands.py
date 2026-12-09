from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from hp.application import bia_backtest_service, replay_service
from hp.application.decision_engine import DecisionEngine
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.db.connections import pg_connect
from hp.infrastructure.db.exposure_sources import MssqlDeliverySource, PgExposureEventSource, PgRedemptionSource
from hp.infrastructure.db.pg_dataset_repository import load_engine_dataset
from hp.infrastructure.db.pg_inventory_source import PgInventorySource
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.runtime.code_version import code_version
from hp.infrastructure.security.secrets import get_secret
from hp.interfaces.cli import programs
from hp.interfaces.cli.common import load_prepared, to_json, write_text


def build_engine(state_dir, config, governance, allow_demo_secret: bool = False, sources: dict | None = None,
                 peers: tuple = (), programs: tuple = ()) -> DecisionEngine:
    return DecisionEngine(FileEngineStorage(state_dir), load_config(config), load_config(governance),
                          get_secret(allow_demo=allow_demo_secret), code_version=code_version(), peers=peers,
                          programs=programs,
                          **(sources or {}))


def sources_for(a) -> dict:
    if a.source != "pg":
        return {}
    out = {"inventory": PgInventorySource(), "exposure_events": PgExposureEventSource(),
           "redemption": PgRedemptionSource(load_config(a.activation))}
    if os.environ.get("HP_MSSQL_HOST"):
        out["delivery"] = MssqlDeliverySource()
    return out


def load_source(a):
    if a.source == "pg":
        con = pg_connect(readonly=True)
        try:
            return load_engine_dataset(con, a.as_of, assume_app_consent=a.assume_app_consent,
                                       train_permille=programs.train_permille(getattr(a, "governance", None)),
                                       non_app_permille=programs.non_app_permille(getattr(a, "governance", None)))
        finally:
            con.close()
    return load_prepared(a.data)


def cmd_run(a):
    engine = build_engine(a.state, a.config, a.governance, sources=sources_for(a))
    ds, lines, info = load_source(a)
    print(to_json(engine.step(ds, lines, info, a.as_of)))


def cmd_shadow(a):
    t = time.time()
    ds, lines, info = load_source(a)
    print(f"Data dimuat ({time.time() - t:.0f} detik): {len(ds['accounts']):,} member, {len(lines):,} line")
    if Path(a.state).exists():
        shutil.rmtree(a.state)
    engine = build_engine(a.state, a.config, a.governance, allow_demo_secret=True, sources=sources_for(a))
    t = time.time()
    result = engine.step(ds, lines, info, a.as_of)
    print(f"Perencanaan selesai ({time.time() - t:.0f} detik)")
    print(to_json({"shadow": True, "dieksekusi": False, "data_quality": info, "keputusan": result}))


def cmd_backtest_bia(a):
    t = time.time()
    _, lines, _ = load_source(a)
    r = bia_backtest_service.run(lines, a.as_of)
    out = Path(a.out)
    write_text(out / bia_backtest_service.RESULT_FILE, to_json(r))
    report = bia_backtest_service.report(r)
    write_text(out / bia_backtest_service.REPORT_FILE, report)
    print(report)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def _print_step(day, sec, status, out) -> None:
    keep = {k: v for k, v in out.items() if k in ("action", "decision", "experiment_id", "evaluate_on", "next_check",
                                                   "until", "through", "lag_days")}
    print(f"{day.date()} {sec:5.0f} detik  {status:<15} {json.dumps(keep, ensure_ascii=False, default=str)}", flush=True)


def cmd_replay(a):
    t = time.time()
    a.as_of = a.end
    ds, lines, info = load_source(a)
    print(f"Data dimuat ({time.time() - t:.0f} detik): {len(lines):,} line s.d. {lines['date'].max():%Y-%m-%d}")
    if Path(a.state).exists():
        shutil.rmtree(a.state)
    engine = build_engine(a.state, a.config, a.governance, allow_demo_secret=True, sources=sources_for(a))
    r = replay_service.replay(engine, ds, lines, info, a.start, a.end, a.every_days, a.inject_effect, _print_step)
    report = replay_service.report(r)
    write_text(Path(a.state) / "replay_summary.json", to_json(r))
    write_text(Path(a.state) / "management__replay.md", report)
    print(report)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {a.state}")


def _common(s, default_state: str, as_of: bool = True) -> None:
    s.add_argument("--source", choices=["csv", "pg"], default="pg")
    s.add_argument("--data", help="folder CSV kanonik (untuk --source csv)")
    if as_of:
        s.add_argument("--as-of", required=True)
    s.add_argument("--state", default=default_state)
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--activation", default="config/activation.json", help="promo_id POS per eksperimen")
    s.add_argument("--assume-app-consent", action="store_true",
                   help="anggap semua member aktif menyetujui penawaran selama consent di DB kosong (menunggu konfirmasi legal)")


def register(sub) -> None:
    s = sub.add_parser("run", help="satu langkah decision engine")
    _common(s, "outputs/engine")
    s.set_defaults(f=cmd_run)
    s = sub.add_parser("shadow", help="rencana mesin pada data nyata tanpa eksekusi")
    _common(s, "outputs/shadow")
    s.set_defaults(f=cmd_shadow)
    s = sub.add_parser("backtest-bia", help="backtest Buy It Again vs rekomendasi populer")
    _common(s, "outputs/shadow")
    s.add_argument("--out", default="outputs/backtest")
    s.set_defaults(f=cmd_backtest_bia)
    s = sub.add_parser("replay", help="jalankan mesin hari demi hari pada data historis tanpa eksekusi")
    _common(s, "outputs/replay", as_of=False)
    s.add_argument("--start", required=True)
    s.add_argument("--end", required=True, help="tanggal terakhir; data dimuat s.d. sehari sebelumnya")
    s.add_argument("--every-days", type=int, default=1)
    s.add_argument("--inject-effect", type=float, default=None,
                   help="simulasi: tambahkan efek Rp per member target treatment ke outcome eksperimen")
    s.set_defaults(f=cmd_replay)
