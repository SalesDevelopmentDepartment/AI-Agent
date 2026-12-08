from __future__ import annotations

import json

import pandas as pd

from hp.domain.planning.rules import top_categories
from hp.domain.targeting import new_product
from hp.domain.wallet import sow

DEFAULTS = {"enabled": True, "lookback_days": 365, "min_days": 3, "peers": 50, "dims": 20, "min_members": 200,
            "min_gap_share": 0.1, "category_choice": {"enabled": True, "horizon_days": 56, "challenger_share": 0.2}}
_WALLET: dict = {}
_FEAT: dict = {}
_OPTS: dict = {}


def rules(gov: dict) -> dict:
    g = gov.get("sow") or {}
    return {**DEFAULTS, **g, "category_choice": {**DEFAULTS["category_choice"], **(g.get("category_choice") or {})}}


def wallet(lines: pd.DataFrame, as_of, s: dict) -> sow.Wallet:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), int(s["lookback_days"]), int(s["min_days"]),
           int(s["peers"]), int(s["dims"]), int(s["min_members"]))
    if key not in _WALLET:
        if len(_WALLET) > 12:
            _WALLET.pop(next(iter(_WALLET)))
        _WALLET[key] = sow.wallet(lines, as_of, int(s["lookback_days"]), int(s["min_days"]), int(s["peers"]),
                                  int(s["dims"]), int(s["min_members"]))
    return _WALLET[key]


def frame(lines: pd.DataFrame, as_of, s: dict | None) -> pd.DataFrame | None:
    if not s or not s.get("enabled") or lines is None or lines.empty:
        return None
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), json.dumps(s, sort_keys=True))
    if key not in _FEAT:
        if len(_FEAT) > 24:
            _FEAT.pop(next(iter(_FEAT)))
        wl = wallet(lines, as_of, s)
        _FEAT[key] = None if wl.empty else sow.features(wl, float(s["min_gap_share"]))
    return _FEAT[key]


def options(lines: pd.DataFrame, as_of, r_np: dict, s: dict) -> pd.DataFrame:
    key = (id(lines), len(lines), str(pd.Timestamp(as_of).date()), json.dumps(r_np, sort_keys=True),
           json.dumps(s, sort_keys=True))
    if key not in _OPTS:
        if len(_OPTS) > 6:
            _OPTS.clear()
        wl = wallet(lines, as_of, s)
        if wl.empty:
            _OPTS[key] = pd.DataFrame(columns=new_product.OPTION_COLUMNS)
        else:
            look = int(r_np["lookback_days"])
            cats = top_categories(lines, as_of, r_np.get("max_categories"), look)
            _OPTS[key] = new_product.options(lines, as_of, r_np, cats, wl.actual, None, sow.choice_scores(wl))
    return _OPTS[key]


def by_category(lines: pd.DataFrame, as_of, s: dict, top: int = 10) -> pd.DataFrame:
    return sow.by_category(wallet(lines, as_of, s), top)


def summary_lines(lines: pd.DataFrame, as_of, s: dict, top: int = 5) -> list[str]:
    wl = wallet(lines, as_of, s)
    if wl.empty:
        return [f"- Belum aktif: member dengan minimal {int(s['min_days'])} hari belanja kurang dari "
                f"{int(s['min_members']):,}."]
    out = [f"- {len(wl.actual):,} member dibandingkan dengan {wl.peers} member serupa.".replace(",", "."),
           "", "| Urutan | Kategori | Member di bawah kelompoknya |", "|---|---|---|"]
    out += [f"| {i} | {r.category} | {int(r.members):,} |".replace(",", ".")
            for i, r in enumerate(sow.by_category(wl, top).itertuples(), 1)]
    return out
