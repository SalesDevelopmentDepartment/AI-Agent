from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from hp.application import foundation_service as fs
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import _common, load_source


def _save(out: Path, name: str, files: dict, meta: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for f, df in files.items():
        if isinstance(df, pd.DataFrame):
            df.to_csv(out / f, index=False)
    report = meta.pop("report")
    write_text(out / f"management__{name}.md", report)
    write_text(out / f"{name}.json", to_json(meta))
    print(report)


def _runner(name: str, fn):
    def cmd(a):
        t = time.time()
        ds, lines, _ = load_source(a)
        res = fn(ds, lines, a.as_of)
        files, meta = res if isinstance(res, tuple) else ({}, res)
        _save(Path(a.out), name, files, dict(meta))
        print(f"Selesai ({time.time() - t:.0f} detik) -> {a.out}")
    return cmd


COMMANDS = {
    "affinity": ("AFF: afinitas member dan hubungan pelengkap/substitusi antar kategori",
                 lambda ds, lines, d: fs.run_affinity(lines, d)),
    "backtest-timing": ("TIM: backtest prediksi tanggal beli berikutnya", lambda ds, lines, d: fs.run_timing(lines, d)),
    "clv": ("CLV: penurunan frekuensi dan nilai 90 hari per member", lambda ds, lines, d: fs.run_clv(lines, d)),
    "backtest-propensity": ("PRP: backtest model peluang beli vs skor mesin",
                            lambda ds, lines, d: fs.run_propensity(lines, d)),
    "segments": ("SEG: K-Means dibanding RFM", lambda ds, lines, d: fs.run_segments(lines, d)),
    "merch-insight": ("MIN: perubahan kategori signifikan untuk Merchandising",
                      lambda ds, lines, d: fs.run_merch(lines, d, ds.get("products"))),
    "store-insight": ("STO: pola pelanggan dan peluang lokal per toko",
                      lambda ds, lines, d: fs.run_store(lines, ds["accounts"], d, ds)),
}


def register(sub) -> None:
    for name, (text, fn) in COMMANDS.items():
        s = sub.add_parser(name, help=text)
        _common(s, "outputs/shadow")
        s.add_argument("--out", default="outputs/insight")
        s.set_defaults(f=_runner(name.replace("-", "_"), fn))
