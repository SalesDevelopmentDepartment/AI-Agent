from __future__ import annotations

from hp.application.decision_engine import DecisionEngine
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.security.secrets import get_secret
from hp.interfaces.cli.common import load_prepared, to_json


def build_engine(state_dir, config, governance, allow_demo_secret: bool = False) -> DecisionEngine:
    return DecisionEngine(FileEngineStorage(state_dir), load_config(config), load_config(governance),
                          get_secret(allow_demo=allow_demo_secret))


def cmd_run(a):
    engine = build_engine(a.state, a.config, a.governance)
    ds, lines, info = load_prepared(a.data)
    print(to_json(engine.step(ds, lines, info, a.as_of)))


def register(sub) -> None:
    s = sub.add_parser("run", help="satu langkah decision engine")
    s.add_argument("--data", required=True)
    s.add_argument("--as-of", required=True)
    s.add_argument("--state", default="outputs/engine")
    s.add_argument("--config", default="config/pilot_config.json")
    s.add_argument("--governance", default="config/governance.json")
    s.set_defaults(f=cmd_run)
