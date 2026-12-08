from __future__ import annotations

import time
from pathlib import Path

from hp.application import ppi_service, substitute_service
from hp.infrastructure.config.json_config import load_config
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import _common, load_source


def _inventory(a):
    if a.source != "pg":
        return None
    from hp.infrastructure.db.pg_inventory_source import PgInventorySource
    return PgInventorySource()


def cmd_substitutes(a):
    t = time.time()
    ds, lines, _ = load_source(a)
    gov = load_config(a.governance)
    r = substitute_service.rules(gov)
    p = ppi_service.rules(gov)
    bt = substitute_service.backtest(lines, a.as_of, r, products=ds.get("products"), ppi=p) if p["enabled"] else {}
    use = bool((bt.get("ppi") or {}).get("passes"))
    alts = substitute_service.recommend(lines, a.as_of, r, _inventory(a), ds.get("products"), {**p, "use": use})
    alts = substitute_service.with_names(alts, ds.get("products"))
    out = Path(a.out) / substitute_service.ALT_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    alts.to_csv(out, index=False)
    print(f"{alts['account_id'].nunique():,} member, {len(alts):,} alternatif -> {out} ({time.time() - t:.0f} detik)")


def cmd_backtest_substitute(a):
    t = time.time()
    ds, lines, _ = load_source(a)
    gov = load_config(a.governance)
    res = substitute_service.backtest(lines, a.as_of, substitute_service.rules(gov), products=ds.get("products"),
                                      ppi=ppi_service.rules(gov))
    out = Path(a.out)
    write_text(out / substitute_service.RESULT_FILE, to_json(res))
    md = substitute_service.report(res)
    write_text(out / substitute_service.REPORT_FILE, md)
    print(md)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def register(sub) -> None:
    s = sub.add_parser("substitutes", help="SBS: alternatif SKU favorit per member")
    _common(s, "outputs/shadow")
    s.add_argument("--out", default="outputs/substitute")
    s.set_defaults(f=cmd_substitutes)
    s = sub.add_parser("backtest-substitute", help="SBS: backtest pasangan pengganti vs SKU populer")
    _common(s, "outputs/shadow")
    s.add_argument("--out", default="outputs/backtest")
    s.set_defaults(f=cmd_backtest_substitute)
