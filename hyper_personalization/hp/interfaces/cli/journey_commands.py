from __future__ import annotations

import time
from pathlib import Path

from hp.application import journey_service
from hp.infrastructure.config.json_config import load_config
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import _common, load_source


def cmd_journey(a):
    t = time.time()
    _, lines, _ = load_source(a)
    r = journey_service.rules(load_config(a.governance))
    rank = journey_service.home_ranking(lines, a.as_of, r)
    out = Path(a.out) / journey_service.RANKING_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    rank.to_csv(out, index=False)
    print(f"{rank['account_id'].nunique():,} member, {len(rank):,} baris -> {out} ({time.time() - t:.0f} detik)")


def cmd_backtest_journey(a):
    t = time.time()
    _, lines, _ = load_source(a)
    res = journey_service.backtest(lines, a.as_of, journey_service.rules(load_config(a.governance)))
    out = Path(a.out)
    write_text(out / journey_service.RESULT_FILE, to_json(res))
    md = journey_service.report(res)
    write_text(out / journey_service.REPORT_FILE, md)
    print(md)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def register(sub) -> None:
    s = sub.add_parser("journey", help="JRN: urutan kategori beranda App per member")
    _common(s, "outputs/shadow")
    s.add_argument("--out", default="outputs/journey")
    s.set_defaults(f=cmd_journey)
    s = sub.add_parser("backtest-journey", help="JRN: backtest NDCG urutan beranda personal vs populer")
    _common(s, "outputs/shadow")
    s.add_argument("--out", default="outputs/backtest")
    s.set_defaults(f=cmd_backtest_journey)
