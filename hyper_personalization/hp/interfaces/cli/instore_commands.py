from __future__ import annotations

from pathlib import Path

import pandas as pd

from hp.application import pos_service
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.interfaces.cli import programs


def storages(simulate: bool, main_state: str | None = None) -> dict:
    main = main_state or ("outputs/simulation" if simulate else "outputs/engine")
    out = {"promotion": main}
    out.update({name: programs.state_dir(name, simulate) for name in programs.EXTRA})
    return {k: FileEngineStorage(v) for k, v in out.items() if Path(v).exists()}


def cmd_pos_offers(a):
    as_of = a.as_of or str(pd.Timestamp.today().normalize().date())
    offers = pos_service.active_offers(storages(a.simulate, a.state), as_of)
    out = Path(a.out) / pos_service.POS_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    offers.to_csv(out, index=False)
    print(f"{len(offers):,} voucher aktif per {as_of} dari {offers['source'].nunique() if len(offers) else 0} mesin -> {out}")


def register(sub) -> None:
    s = sub.add_parser("pos-offers", help="STR: voucher aktif per member untuk POS dan struk digital")
    s.add_argument("--as-of", default=None)
    s.add_argument("--state", default=None, help="folder status mesin promosi (default outputs/engine)")
    s.add_argument("--simulate", action="store_true", help="baca folder status mode simulasi")
    s.add_argument("--out", default="outputs/pos")
    s.set_defaults(f=cmd_pos_offers)
