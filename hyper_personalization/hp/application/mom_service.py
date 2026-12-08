from __future__ import annotations

import json

import pandas as pd

from hp.domain.mission import basket

DEFAULTS = {"enabled": True, **basket.DEFAULTS}
_FIT: dict = {}


def rules(gov: dict) -> dict:
    return {**DEFAULTS, **(gov.get("mom") or {})}


def model(lines: pd.DataFrame, as_of, r: dict) -> dict | None:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()),
           json.dumps({k: v for k, v in r.items() if k in basket.DEFAULTS}, sort_keys=True))
    if key not in _FIT:
        if len(_FIT) > 12:
            _FIT.pop(next(iter(_FIT)))
        t = basket.trips(lines, as_of, int(r["lookback_days"]))
        res = basket.fit(t, r) if len(t) else None
        _FIT[key] = None if res is None else {"trips": t, **res}
    return _FIT[key]


def frame(lines: pd.DataFrame, as_of, r: dict | None) -> pd.DataFrame | None:
    if not r or not r.get("enabled") or lines is None or lines.empty:
        return None
    m = model(lines, as_of, r)
    return None if m is None else basket.features(m["trips"], m["labels"])


def summary(lines: pd.DataFrame, as_of, r: dict) -> dict:
    m = model(lines, as_of, r) if r.get("enabled") else None
    if m is None:
        return {"available": False, "min_trips": int(r["min_trips"])}
    return {"available": True, "as_of": str(pd.Timestamp(as_of).date()), "k": m["k"],
            "silhouette": round(m["silhouette"], 3), "trips": int(len(m["trips"])),
            "missions": basket.summary(m["trips"], m["labels"])}


def summary_lines(res: dict) -> list[str]:
    out = ["", "## Misi belanja (MOM)", ""]
    if not res.get("available"):
        return out + [f"- Tidur: transaksi member kurang dari {res.get('min_trips', 0):,}.".replace(",", ".")]
    out += [f"- {res['trips']:,} transaksi dikelompokkan ke {res['k']} misi (silhouette {res['silhouette']:.2f})."
            .replace(",", "."), "", "| Misi | Porsi | Belanja median | Item median | Jam ramai | Kategori utama |",
            "|---|---|---|---|---|---|"]
    out += [f"| {m['mission']} | {m['share']:.0%} | {_rp(m['spend_median'])} | {m['items_median']:.0f} | "
            f"{m['peak_hour']:02d}.00 | {', '.join(m['top'])} |" for m in res["missions"]]
    return out


def _rp(v: float) -> str:
    return f"Rp{v:,.0f}".replace(",", ".")
