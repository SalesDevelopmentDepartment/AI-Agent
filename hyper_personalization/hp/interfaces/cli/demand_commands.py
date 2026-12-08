from __future__ import annotations

import time
from pathlib import Path

from hp.application import demand_service
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import _common, load_source


def cmd_demand_forecast(a):
    t = time.time()
    ds, lines, _ = load_source(a)
    res, out = demand_service.run(lines, a.as_of, a.weeks)
    lost = demand_service.lost_demand(lines, ds.get("stockout"), a.as_of)
    dest = Path(a.out)
    sku = res.pop("sku_forecast", None)
    write_text(dest / demand_service.RESULT_FILE, to_json(res))
    if sku is not None and len(sku):
        sku.to_csv(dest / demand_service.SKU_FORECAST_FILE, index=False)
    if len(out):
        out.to_csv(dest / demand_service.FORECAST_FILE, index=False)
    if len(lost):
        lost.to_csv(dest / demand_service.LOST_FILE, index=False)
    md = demand_service.report(res) + "\n".join(demand_service.lost_lines(lost)) + ("\n" if len(lost) else "")
    write_text(dest / demand_service.REPORT_FILE, md)
    print(md)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {dest}")


def register(sub) -> None:
    s = sub.add_parser("demand-forecast", help="PUR: sinyal permintaan kategori x toko x minggu untuk Purchasing")
    _common(s, "outputs/shadow")
    s.add_argument("--weeks", type=int, default=4)
    s.add_argument("--out", default="outputs/demand")
    s.set_defaults(f=cmd_demand_forecast)
