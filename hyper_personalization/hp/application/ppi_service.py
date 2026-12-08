from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score

from hp.application import lco_service, mom_service, sow_service
from hp.application.engine.context import MAPPING_FILE, OUTCOME_FILE
from hp.domain.preference import ppi
from hp.domain.lifecycle import stage
from hp.domain.mission import basket
from hp.domain.wallet import sow

DEFAULTS = {"enabled": True, "min_auc_gain": 0.005, "lookback_days": 365, "pack_min_coverage": ppi.PACK_MIN_COVERAGE,
            "sku_choice": {"enabled": True, "horizon_days": 28, "challenger_share": 0.2}}
_FRAME: dict = {}
_COVER: dict = {}


def rules(gov: dict) -> dict:
    g = gov.get("ppi") or {}
    return {**DEFAULTS, **g, "sku_choice": {**DEFAULTS["sku_choice"], **(g.get("sku_choice") or {})},
            "sow": sow_service.rules(gov), "lco": lco_service.rules(gov), "mom": mom_service.rules(gov)}


def pack_on(lines: pd.DataFrame, products: pd.DataFrame, as_of, r: dict) -> tuple[bool, float]:
    key = (id(lines), len(lines), id(products), str(pd.Timestamp(as_of).date()))
    if key not in _COVER:
        if len(_COVER) > 16:
            _COVER.clear()
        _COVER[key] = ppi.pack_coverage(lines, products, as_of, int(r["lookback_days"]))
    c = _COVER[key]
    return c >= float(r["pack_min_coverage"]), c


def frame(lines: pd.DataFrame, products: pd.DataFrame | None, as_of, r: dict | None) -> pd.DataFrame | None:
    if not r or not r.get("enabled") or products is None or lines is None or lines.empty:
        return None
    pack, _ = pack_on(lines, products, as_of, r)
    key = (id(lines), len(lines), id(products), str(pd.Timestamp(as_of).date()), pack, int(r["lookback_days"]))
    if key not in _FRAME:
        if len(_FRAME) > 24:
            _FRAME.pop(next(iter(_FRAME)))
        _FRAME[key] = ppi.features(lines, products, as_of, int(r["lookback_days"]), pack)
    return _FRAME[key]


def shared(lines: pd.DataFrame, products, as_of, p: dict | None) -> pd.DataFrame | None:
    parts = [frame(lines, products, as_of, p), sow_service.frame(lines, as_of, (p or {}).get("sow")),
             lco_service.frame(lines, as_of, (p or {}).get("lco")), mom_service.frame(lines, as_of, (p or {}).get("mom"))]
    parts = [x for x in parts if x is not None]
    if not parts:
        return None
    out = parts[0]
    for x in parts[1:]:
        out = ppi.join(out, x)
    return out


def origin_date(as_of, r: dict, k: int) -> pd.Timestamp:
    return pd.Timestamp(as_of) - pd.Timedelta(days=int(r["horizon_days"]) + int(k) * int(r["origin_step_days"]))


def enrich(df: pd.DataFrame, lines: pd.DataFrame, products, as_of, r: dict) -> pd.DataFrame:
    p = r.get("ppi")
    if df.empty or shared(lines, products, as_of, p) is None:
        return df
    parts = []
    for k, g in df.groupby("origin", sort=False):
        parts.append(ppi.join(g, shared(lines, products, origin_date(as_of, r, k), p)))
    return pd.concat(parts)


def enrich_dates(df: pd.DataFrame, col: str, lines: pd.DataFrame, products, p: dict | None) -> pd.DataFrame:
    if df.empty or col not in df or shared(lines, products, df[col].iloc[0], p) is None:
        return df.drop(columns=[col], errors="ignore")
    parts = [ppi.join(g, shared(lines, products, d, p)) for d, g in df.groupby(col, sort=False)]
    return pd.concat(parts).drop(columns=[col])


def ppi_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in ppi.BASE + [ppi.PACK] if c in df.columns]


def sow_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in sow.COLS if c in df.columns]


def lco_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in stage.COLS if c in df.columns]


def mom_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in basket.COLS if c in df.columns]


GROUPS = (("ppi", ppi_cols), ("sow", sow_cols), ("lco", lco_cols), ("mom", mom_cols))
ALL = ppi.BASE + [ppi.PACK] + sow.COLS + stage.COLS + basket.COLS


def compare(df: pd.DataFrame, base: list[str], extra: list[str], fit, n_boot: int = 200) -> dict:
    test, train = df[df["origin"] == 0], df[df["origin"] > 0]
    y = test["y"].to_numpy(int)
    pb = fit(train, base).predict_proba(test[base].to_numpy(float))[:, 1]
    pe = fit(train, base + extra).predict_proba(test[base + extra].to_numpy(float))[:, 1]
    gain = float(roc_auc_score(y, pe) - roc_auc_score(y, pb))
    rng = np.random.default_rng(7)
    diffs = []
    for _ in range(int(n_boot)):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        diffs.append(roc_auc_score(y[i], pe[i]) - roc_auc_score(y[i], pb[i]))
    lo, hi = (np.quantile(diffs, [0.025, 0.975]) if diffs else (np.nan, np.nan))
    return {"gain": gain, "ci": [float(lo), float(hi)], "brier_without": float(brier_score_loss(y, pb)),
            "brier_with": float(brier_score_loss(y, pe))}


def fit_best(df: pd.DataFrame, base: list[str], fit, validate, r: dict) -> tuple:
    p = r.get("ppi") or {}
    val = validate(df, base)
    chosen, cols, infos = val, list(base), {}
    for name, pick in GROUPS:
        extra = pick(df)
        info = {"used": False, "available": bool(extra)}
        if extra and chosen.get("ok"):
            c = compare(df, cols, extra, fit)
            use = bool(c["gain"] >= float(p.get("min_auc_gain", 0.005)) and c["ci"][0] > 0
                       and c["brier_with"] <= c["brier_without"])
            info.update(auc_without=chosen["auc"], auc_with=chosen["auc"] + c["gain"], gain=c["gain"], gain_ci=c["ci"],
                        used=use, features=extra)
            if use:
                chosen, cols = validate(df, cols + extra), cols + extra
        infos[name] = info
    chosen = {**chosen, **infos}
    chosen["usable"] = bool(chosen.get("ok") and chosen["auc"] >= float(r["min_auc"]))
    if chosen.get("ok") and not chosen["usable"]:
        chosen["reason"] = f"AUC {chosen['auc']:.3f} di bawah batas {float(r['min_auc']):.2f}"
    if not chosen["usable"]:
        return None, chosen
    m = fit(df, cols)
    m.hp_cols = cols
    return m, chosen


def uplift_best(df: pd.DataFrame, base: list[str], fold, min_per_arm: int, um) -> tuple[list[str], dict]:
    v = um.validate(df, fold, min_per_arm, base)
    gap = lambda x: float(x.get("top_half_effect", 0.0)) - float(x.get("bottom_half_effect", 0.0))
    cols, infos = list(base), {}
    for name, pick in GROUPS:
        extra = pick(df)
        if not extra or not v.get("ok"):
            infos[name] = {"used": False, "available": bool(extra)}
            continue
        vp = um.validate(df, fold, min_per_arm, cols + extra)
        use = bool(vp.get("ok") and gap(vp) > gap(v))
        infos[name] = {"used": use, "available": True, "gap_without": gap(v), "gap_with": gap(vp) if vp.get("ok") else None}
        if use:
            v, cols = vp, cols + extra
    return cols, {**v, **infos}


def uses(model) -> bool:
    if model is None:
        return False
    cols = model.get("cols") if isinstance(model, dict) else getattr(model, "hp_cols", None)
    return bool(cols) and any(c in ALL for c in cols)


def for_models(models, lines: pd.DataFrame, products, as_of, p: dict | None) -> pd.DataFrame | None:
    return shared(lines, products, as_of, p) if any(uses(m) for m in models) else None


GROUP_LABEL = {"ppi": "fitur preferensi (PPI)", "sow": "fitur celah belanja (SOW)", "lco": "fitur tahap pelanggan (LCO)",
               "mom": "fitur misi belanja (MOM)"}


def summary(val: dict | None, group: str = "ppi") -> str | None:
    i = (val or {}).get(group) or {}
    if not i.get("available"):
        return None
    state = "dipakai" if i.get("used") else "tidak dipakai"
    if i.get("auc_with") is not None:
        return f"{GROUP_LABEL[group]} {state}: AUC {i['auc_without']:.3f} tanpa vs {i['auc_with']:.3f} dengan"
    if i.get("gap_with") is not None:
        return f"{GROUP_LABEL[group]} di uplift {state}"
    return None


def benefit_preference(storages, lines: pd.DataFrame, products, gov: dict) -> dict:
    p = rules(gov)
    found = {}
    for st in storages:
        state = st.load_state() or {}
        prog = state.get("program") or "promotion"
        if prog not in ("promotion", "loyalty"):
            continue
        done = [e for e in state.get("registry", []) if e.get("result") and (e.get("learning") or {}).get("outcomes_run")]
        if done:
            found[prog] = (st, done)
    if set(found) != {"promotion", "loyalty"}:
        missing = sorted({"promotion", "loyalty"} - set(found))
        return {"awake": False, "reason": "menunggu uji selesai dari: " + ", ".join(
            {"promotion": "PRM", "loyalty": "LOY"}[m] for m in missing)}
    rows = []
    for prog, (st, done) in found.items():
        for e in done:
            lr = e["learning"]
            out = st.read_frame(lr["outcomes_run"], OUTCOME_FILE)
            mp = st.read_frame(lr["plan_dir"], MAPPING_FILE, dtype={"account_id": "string"})
            d = out.merge(mp[["account_pid", "account_id"]], on="account_pid")
            pp = frame(lines, products, e["registered_at"], p)
            if pp is None:
                continue
            d = d.assign(tier=d["account_id"].astype(str).map(ppi.tier(pp["price_index"])).fillna("menengah"),
                         promo=np.where(d["account_id"].astype(str).map(pp["promo_rel"]).fillna(0.0) > 0,
                                        "gemar promo", "jarang promo"), net=d["y"] - d["k"], program=prog)
            rows.append(d[["program", "tier", "promo", "z_offer", "net"]])
    df = pd.concat(rows) if rows else pd.DataFrame()
    if df.empty:
        return {"awake": False, "reason": "hasil uji belum bisa dihubungkan ke fitur preferensi"}
    res = []
    for (prog, seg), g in pd.concat([df.assign(seg=df["promo"]), df.assign(seg=df["tier"])]).groupby(["program", "seg"]):
        t, c = g.loc[g["z_offer"] == 1, "net"], g.loc[g["z_offer"] == 0, "net"]
        if len(t) < 30 or len(c) < 30:
            continue
        est = float(t.mean() - c.mean())
        se = float(np.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c)))
        res.append({"program": prog, "segment": seg, "est": est, "ci": [est - 1.96 * se, est + 1.96 * se],
                    "n": int(len(g))})
    out = pd.DataFrame(res)
    pref = {}
    for seg, g in out.groupby("segment") if len(out) else []:
        if set(g["program"]) == {"promotion", "loyalty"}:
            a, b = g.set_index("program").loc["loyalty"], g.set_index("program").loc["promotion"]
            pref[seg] = ("poin" if a["ci"][0] > b["est"] else "diskon" if b["ci"][0] > a["est"] else "belum jelas")
    return {"awake": True, "segments": res, "preference": pref}


def benefit_lines(res: dict) -> list[str]:
    if not res.get("awake"):
        return ["", "## Preferensi jenis benefit (PPI)", "", f"- Belum aktif: {res.get('reason')}."]
    out = ["", "## Preferensi jenis benefit (PPI)", "", "| Kelompok | Program | Margin bersih / member | CI 95% |",
           "|---|---|---|---|"]
    out += [f"| {r['segment']} | {'LOY (poin)' if r['program'] == 'loyalty' else 'PRM (diskon)'} | Rp{r['est']:,.0f} | "
            f"Rp{r['ci'][0]:,.0f} s.d. Rp{r['ci'][1]:,.0f} |" for r in res["segments"]]
    out += [f"- {k}: {v}." for k, v in res["preference"].items()]
    return out
