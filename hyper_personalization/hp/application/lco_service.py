from __future__ import annotations

import json

import pandas as pd

from hp.domain.lifecycle import stage

DEFAULTS = {"enabled": True, **stage.DEFAULTS, "routing": {"enabled": True, "z": 1.96}}
_PROF: dict = {}


def rules(gov: dict) -> dict:
    g = gov.get("lco") or {}
    return {**DEFAULTS, **g, "routing": {**DEFAULTS["routing"], **(g.get("routing") or {})}}


def profile(lines: pd.DataFrame, as_of, r: dict) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()),
           json.dumps({k: v for k, v in r.items() if k in stage.DEFAULTS}, sort_keys=True))
    if key not in _PROF:
        if len(_PROF) > 24:
            _PROF.pop(next(iter(_PROF)))
        _PROF[key] = stage.profile(lines, as_of, r)
    return _PROF[key]


def frame(lines: pd.DataFrame, as_of, r: dict | None) -> pd.DataFrame | None:
    if not r or not r.get("enabled") or lines is None or lines.empty:
        return None
    p = profile(lines, as_of, r)
    return None if p.empty else stage.features(p)


def stages(lines: pd.DataFrame, as_of, r: dict) -> pd.Series:
    p = profile(lines, as_of, r)
    return p["stage"].astype(str) if len(p) else pd.Series(dtype=object)


def summary(lines: pd.DataFrame, as_of, r: dict, days: int = 91) -> dict:
    as_of = pd.Timestamp(as_of)
    now = profile(lines, as_of, r)
    if now.empty:
        return {"available": False}
    before = profile(lines, as_of - pd.Timedelta(days=days), r)
    t = stage.transitions(before, now)
    o = as_of - pd.Timedelta(days=days)
    fut = lines.loc[(lines["ts"] >= o) & (lines["ts"] < as_of) & lines["account_id"].notna(), "account_id"]
    return {"available": True, "as_of": str(as_of.date()), "distribution": stage.distribution(now),
            "transitions": {a: {b: int(t.loc[a, b]) for b in t.columns} for a in t.index},
            "validity": stage.validity(before, fut.astype(str).unique()), "days": int(days)}


def summary_lines(res: dict) -> list[str]:
    out = ["", "## Tahap pelanggan (LCO)", ""]
    if not res.get("available"):
        return out + ["- Belum ada data transaksi member."]
    d = res["distribution"]
    total = max(sum(d.values()), 1)
    out += ["| Tahap | Member | Porsi |", "|---|---|---|"]
    out += [f"| {s} | {n:,} | {n / total:.0%} |".replace(",", ".") for s, n in d.items()]
    t = res["transitions"]
    up = sum(t[a][b] for a in (stage.DECLINING, stage.LAPSED) for b in (stage.GROWING, stage.MATURE))
    down = sum(t[a][b] for a in (stage.NEW, stage.GROWING, stage.MATURE) for b in (stage.DECLINING, stage.LAPSED))
    out.append(f"- {res['days']} hari terakhir: {down:,} member turun ke menurun/hilang, {up:,} member pulih ke "
               f"tumbuh/matang.".replace(",", "."))
    v = res.get("validity") or {}
    if v.get("return_rate"):
        rr = ", ".join(f"{k} {x:.0%}" for k, x in v["return_rate"].items())
        out.append(f"- Uji tahap: porsi yang belanja lagi dalam {res['days']} hari: {rr}"
                   f"{'' if v['ordered'] else ' (urutan matang > menurun > hilang belum terpenuhi)'}.")
    return out
