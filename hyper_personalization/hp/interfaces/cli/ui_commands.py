from __future__ import annotations

import pandas as pd

from hp.infrastructure.vcs.git_activity import GitActivity
from hp.interfaces.web.engines.promotion import PromotionEngineApp
from hp.interfaces.web.platform import Platform
from hp.interfaces.web.server import serve


def cmd_ui(a):
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    promotion = PromotionEngineApp(a.source, as_of, a.config, a.governance, a.state, a.assume_app_consent)
    activity = None if a.no_git else GitActivity(a.repo, fetch_every=a.sync_every, auto_pull=a.auto_pull)
    serve(Platform({promotion.engine_id: promotion}, activity, a.team), a.host, a.port, frozenset(a.editor))


def register(sub) -> None:
    s = sub.add_parser("ui", help="platform UI untuk semua mesin keputusan")
    s.add_argument("--source", choices=["pg", "synthetic"], default="pg")
    s.add_argument("--as-of", help="tanggal keputusan (default hari ini)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--state", default="outputs/shadow", help="folder state mesin promosi")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.add_argument("--assume-app-consent", action="store_true")
    s.add_argument("--team", default="config/team.json", help="penanggung jawab modul")
    s.add_argument("--repo", default=".", help="repo git untuk membaca progres tim")
    s.add_argument("--editor", action="append", default=[], help="IP lain yang boleh menyimpan perubahan governance")
    s.add_argument("--auto-pull", action="store_true", help="perbarui salinan server dari main secara otomatis (fast-forward)")
    s.add_argument("--sync-every", type=int, default=120, help="detik antar sinkronisasi dengan remote")
    s.add_argument("--no-git", action="store_true", help="matikan pembacaan progres dari git")
    s.set_defaults(f=cmd_ui)
