from __future__ import annotations

import pandas as pd

from hp.application import lco_service, learning_service
from hp.domain.contact import nba, nbo
from hp.domain.learning import effects

SEGMENTATIONS = (("rfm", "segment"), ("lifecycle", "stage"))


def rules(gov: dict) -> dict:
    return {**nbo.DEFAULTS, **(gov.get("nbo") or {})}


def sizes(lines: pd.DataFrame, as_of, gov: dict, kind: str) -> pd.Series:
    if kind == "lifecycle":
        return lco_service.stages(lines, as_of, lco_service.rules(gov)).value_counts()
    return learning_service.segment_sizes(lines, as_of)


def candidate(df: pd.DataFrame, kind: str, col: str, lines, as_of, gov: dict, r: dict) -> dict:
    if col not in df:
        return {"kind": kind, "available": False, "reason": "segmen tidak tercatat"}
    d = df.assign(segment=df[col].astype(str))
    table = effects.segment_table(d, int(r["min_arm"]))
    progs = nbo.evidence(table)
    if len(progs) < int(r["min_programs"]):
        return {"kind": kind, "available": False, "programs": progs,
                "reason": f"baru {len(progs)} mesin punya bukti per segmen (syarat {int(r['min_programs'])})"}
    weights = nbo.policy(table, progs, float(r["explore_share"]), bool(r["allow_no_action"]))
    logged = nba.shares(nba.rules(gov)["weights"], progs)
    v = nbo.value(table, weights, logged, sizes(lines, as_of, gov, kind), float(r["z"]))
    return {"kind": kind, "available": bool(v.get("available")), "programs": progs, "weights": weights,
            "value": v, "table": table.to_dict("records"),
            "reason": "" if v.get("available") else "ukuran segmen tidak tersedia"}


def decide(storages, lines: pd.DataFrame, as_of, gov: dict) -> dict:
    r = rules(gov)
    if not r["enabled"]:
        return {"active": False, "reason": "dimatikan di governance"}
    df = learning_service.collect(storages, lines, gov)
    if df.empty:
        return {"active": False, "reason": "belum ada eksperimen selesai dengan outcome tersimpan"}
    cands = [candidate(df, k, c, lines, as_of, gov, r) for k, c in SEGMENTATIONS]
    ok = [c for c in cands if c["available"]]
    if not ok:
        return {"active": False, "reason": cands[0]["reason"], "experiments": int(df["experiment_id"].nunique())}
    best = max(ok, key=lambda c: c["value"]["lower"])
    active = best["value"]["lower"] > 0
    return {"active": bool(active), "segmentation": best["kind"], "weights": best["weights"],
            "programs": best["programs"], "value": best["value"], "experiments": int(df["experiment_id"].nunique()),
            "explore_share": float(r["explore_share"]),
            "reason": ("nilai per member lebih tinggi dari alokasi sekarang (batas bawah > 0)" if active else
                       "batas bawah selisih nilai belum di atas nol"),
            "candidates": [{k: v for k, v in c.items() if k in ("kind", "available", "value", "reason")} for c in cands]}


def summary_lines(res: dict) -> list[str]:
    out = ["", "## Pemilihan aksi terbaik per member (NBO)", ""]
    if not res.get("value"):
        return out + [f"- Tidur: {res.get('reason')}."]
    v = res["value"]
    out.append(f"- {'Aktif' if res['active'] else 'Tidur'}: {res['reason']}. Segmen: "
               f"{'tahap pelanggan' if res['segmentation'] == 'lifecycle' else 'RFM'}; {res['experiments']} eksperimen.")
    out.append(f"- Nilai bersih per member: kebijakan NBO Rp{v['value_policy']:,.0f} vs alokasi sekarang "
               f"Rp{v['value_logged']:,.0f}; selisih Rp{v['diff']:,.0f} (batas bawah Rp{v['lower']:,.0f}).".replace(",", "."))
    out += ["", "| Segmen | Aksi utama | Porsi |", "|---|---|---|"]
    for s, w in res["weights"].items():
        k = max(w, key=w.get)
        out.append(f"| {s} | {'tanpa aksi' if k == nbo.NONE else k} | {w[k]:.0%} |")
    out.append(f"- {res['explore_share']:.0%} member tetap diacak ke semua mesin untuk pengukuran.")
    return out
