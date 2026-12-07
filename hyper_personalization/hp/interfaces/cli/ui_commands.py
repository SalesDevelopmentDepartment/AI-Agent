from __future__ import annotations

import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from hp.infrastructure.vcs.git_activity import GitActivity
from hp.interfaces.cli import programs
from hp.interfaces.web.engines.program import ProgramEngineApp
from hp.interfaces.web.engines.promotion import PromotionEngineApp
from hp.interfaces.web.engines.winback import WinbackEngineApp
from hp.interfaces.web.platform import Platform
from hp.interfaces.web.server import serve
from hp.interfaces.web.sim_world_view import SimWorldApp

UI_PROGRAMS = ("complement", "discovery")


def _pull(targets: dict[str, str]) -> None:
    from hp.application.state_backup_service import sync
    from hp.infrastructure.db.connections import pg_connect
    from hp.infrastructure.persistence.state_mirror import LocalTree, PgFileStore
    con = pg_connect(readonly=True)
    try:
        for name, root in targets.items():
            source = PgFileStore(con, name)
            if source.hashes():
                sync(source, LocalTree(root))
    finally:
        con.close()


def _follow_production(state: str, every: int, mirror: str, extra: dict[str, str]) -> None:
    from hp.interfaces.cli.ops_commands import restore_state
    target = SimpleNamespace(state=state, ops=str(Path(state).parent / "ops"), mirror=mirror)
    extra = {k: v for k, v in extra.items() if k != mirror and Path(v).resolve() != Path(state).resolve()}

    def loop():
        while True:
            for label, job in (("status produksi", lambda: restore_state(target, force=True)),
                               ("simulasi dan bukti", lambda: _pull(extra))):
                try:
                    job()
                except Exception as e:
                    print(f"Gagal menarik {label}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            time.sleep(every)

    threading.Thread(target=loop, daemon=True).start()


def cmd_ui(a):
    if a.state_from_pg:
        _follow_production(a.state, a.sync_every, a.pg_mirror, {"simulation": a.sim_state, "proof": a.proof,
                                                                  "simulation_winback": a.sim_winback_state,
                                                                  "sim_world": a.sim_world})
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    promotion = PromotionEngineApp(a.source, as_of, a.config, a.governance, a.state, a.assume_app_consent,
                                   sim_state=a.sim_state, proof_dir=a.proof,
                                   sim_winback_state=a.sim_winback_state)
    engines = {promotion.engine_id: promotion}
    if not a.no_winback and Path(a.winback_config).is_file():
        winback = WinbackEngineApp(promotion, a.winback_config, a.sim_winback_state)
        engines[winback.engine_id] = winback
    for name in a.program_page or UI_PROGRAMS:
        spec = programs.EXTRA.get(name)
        if spec and name != "winback" and Path(spec["config"]).is_file():
            engines[name] = ProgramEngineApp(name, promotion, spec["config"], programs.state_dir(name, False))
    activity = None if a.no_git else GitActivity(a.repo, fetch_every=a.sync_every, auto_pull=a.auto_pull)
    actions = ["promotion", *programs.EXTRA]
    serve(Platform(engines, activity, a.team, SimWorldApp(a.sim_world), programs.retired(a.governance), actions),
          a.host, a.port, frozenset(a.editor))


def register(sub) -> None:
    s = sub.add_parser("ui", help="platform UI untuk semua mesin keputusan")
    s.add_argument("--source", choices=["pg", "synthetic"], default="pg")
    s.add_argument("--as-of", help="tanggal keputusan (default hari ini)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--state", default="outputs/shadow", help="folder state mesin promosi")
    s.add_argument("--sim-state", default="outputs/simulation", help="folder status run harian mode simulasi")
    s.add_argument("--proof", default="outputs/proof", help="folder laporan pembuktian sim-proof")
    s.add_argument("--sim-world", default="outputs/sim_world", help="folder read model Simulasi")
    s.add_argument("--sim-winback-state", default="outputs/simulation_winback",
                   help="folder status mesin win-back mode simulasi")
    s.add_argument("--winback-config", default="config/winback_config.json", help="konfigurasi mesin win-back (WBK)")
    s.add_argument("--no-winback", action="store_true", help="jangan tampilkan mesin win-back")
    s.add_argument("--program-page", action="append", default=None,
                   help="mesin aksi lain yang diberi halaman (default: complement, discovery)")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--assume-app-consent", action="store_true")
    s.add_argument("--team", default="config/team.json", help="penanggung jawab modul")
    s.add_argument("--repo", default=".", help="repo git untuk membaca progres tim")
    s.add_argument("--editor", action="append", default=[], help="IP lain yang boleh menyimpan perubahan governance")
    s.add_argument("--auto-pull", action="store_true", help="perbarui salinan server dari main secara otomatis (fast-forward)")
    s.add_argument("--sync-every", type=int, default=120, help="detik antar sinkronisasi dengan remote")
    s.add_argument("--state-from-pg", action="store_true",
                   help="tarik status mesin, simulasi, dan laporan pembuktian dari cadangan PostgreSQL secara berkala")
    s.add_argument("--pg-mirror", choices=["promotion", "simulation"], default="promotion",
                   help="cadangan yang ditarik --state-from-pg")
    s.add_argument("--no-git", action="store_true", help="matikan pembacaan progres dari git")
    s.set_defaults(f=cmd_ui)
