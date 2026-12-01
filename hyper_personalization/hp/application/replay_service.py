from __future__ import annotations

import time
from collections import Counter

import numpy as np
import pandas as pd

QUIET = {"WAIT"}


def injected_effect(rp_per_member: float):
    def transform(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, float(rp_per_member), 0.0)
        return df
    return transform


def replay(engine, ds: dict, lines: pd.DataFrame, info: dict, start, end, every_days: int = 1,
           inject_rp: float | None = None, on_step=None, prepare=None) -> dict:
    transform = injected_effect(inject_rp) if inject_rp else None
    actions, slowest = Counter(), (None, 0.0)
    for day in pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq=f"{every_days}D"):
        t = time.time()
        seen = lines[lines["date"] < day]
        out = engine.step(ds, prepare(seen, day) if prepare else seen, info, day, transform)
        sec = time.time() - t
        actions[out["action"]] += 1
        if sec > slowest[1]:
            slowest = (str(day.date()), sec)
        if on_step and out["action"] not in QUIET:
            on_step(day, sec, engine.state["status"], out)
    s = engine.state
    events = Counter(h["event"] for h in s["history"])
    return {"start": str(pd.Timestamp(start).date()), "end": str(pd.Timestamp(end).date()),
            "injected_effect_rp": inject_rp, "actions": dict(actions), "events": dict(events),
            "status": s["status"], "active": (s.get("active") or {}).get("experiment_id"),
            "production": [{"experiment_id": p["experiment_id"], "category": p["category"], "since": p["since"],
                            "rollouts": len(p.get("rollout_runs", [])),
                            "holdout": (p.get("holdout_results") or [{}])[-1].get("verdict")}
                           for p in s.get("production", [])],
            "production_ended": [p["experiment_id"] for p in s.get("production_ended", [])],
            "excluded": s.get("excluded", {}), "portfolio": (s.get("portfolio") or {}).get("verdict"),
            "contact": s.get("contact"), "slowest_step": {"date": slowest[0], "seconds": round(slowest[1], 1)}}


def summary_lines(r: dict) -> list[str]:
    lines = [f"# Replay mesin {r['start']} s.d. {r['end']}", ""]
    if r["injected_effect_rp"]:
        lines.append(f"- **Simulasi:** efek buatan Rp{r['injected_effect_rp']:,.0f} per member target treatment "
                     "ditambahkan ke outcome eksperimen. Evaluasi global holdout memakai transaksi asli.")
    lines += [f"- Status akhir: {r['status']}" + (f", eksperimen berjalan {r['active']}" if r["active"] else ""),
              f"- Aksi: {', '.join(f'{k} {v}' for k, v in sorted(r['actions'].items()))}",
              f"- Peristiwa: {', '.join(f'{k} {v}' for k, v in sorted(r['events'].items()))}",
              f"- Kategori dikeluarkan: {', '.join(r['excluded']) or 'tidak ada'}"]
    for p in r["production"]:
        lines.append(f"- Produksi {p['experiment_id']}: sejak {p['since']}, {p['rollouts']} rollout, "
                     f"holdout terakhir {p['holdout'] or 'belum dievaluasi'}")
    if r["production_ended"]:
        lines.append(f"- Produksi dihentikan: {', '.join(r['production_ended'])}")
    if r["portfolio"]:
        lines.append(f"- Portofolio vs global holdout: {r['portfolio']}")
    c = r.get("contact")
    if c:
        lines.append(f"- Contact policy: {c['members_locked']:,} member terkunci, offer terbanyak per member "
                     f"{c['max_offers_member']}, pelanggaran batas {c['breaches']}")
    lines.append(f"- Langkah terlama: {r['slowest_step']['date']} ({r['slowest_step']['seconds']} detik)")
    return lines


def report(r: dict) -> str:
    return "\n".join(summary_lines(r)) + "\n"
