from __future__ import annotations

import pandas as pd

from hp.interfaces.web.engines.promotion import PromotionEngineApp
from hp.interfaces.web.platform import Platform
from hp.interfaces.web.server import serve


def cmd_ui(a):
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    promotion = PromotionEngineApp(a.source, as_of, a.config, a.governance, a.state, a.assume_app_consent)
    serve(Platform({promotion.engine_id: promotion}), a.host, a.port)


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
    s.set_defaults(f=cmd_ui)
