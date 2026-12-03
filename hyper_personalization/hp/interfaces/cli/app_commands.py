from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.application import app_event_service
from hp.infrastructure.db.connections import pg_connect
from hp.infrastructure.security.secrets import get_secret
from hp.interfaces.cli.instore_commands import storages


def cmd_import_app_events(a):
    raw = pd.read_csv(a.input, dtype=str)
    res = app_event_service.import_events(raw, list(storages(a.simulate, a.state).values()), get_secret(), pg_connect)
    bad = res.pop("rejected_rows")
    if len(bad):
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        bad.to_csv(out / f"app_events_rejected_{Path(a.input).stem}.csv", index=False)
    print(f"{res['rows']:,} baris: {res['valid']:,} valid, {res['inserted']:,} tersimpan, {res['duplicates']:,} duplikat, "
          f"{res['rejected']:,} ditolak {res['rejected_reasons']}")


def register(sub) -> None:
    s = sub.add_parser("import-app-events", help="APP: impor file event voucher App ke ml_stg.hp_offer_exposure (docs/12)")
    s.add_argument("--input", required=True, help="CSV event: voucher_id, event_type, event_ts, channel, event_key")
    s.add_argument("--state", default=None, help="folder status mesin promosi (default outputs/engine)")
    s.add_argument("--simulate", action="store_true")
    s.add_argument("--out", default="outputs/app_events")
    s.set_defaults(f=cmd_import_app_events)
