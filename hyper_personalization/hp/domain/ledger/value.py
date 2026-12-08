from __future__ import annotations

TIERS = {"model": "Peluang (model)", "experiment": "Efek eksperimen", "production": "Terukur di produksi",
         "finance": "Tervalidasi Finance", "run_rate": "Run-rate tahunan"}
DAYS_PER_YEAR = 365


def experiments(registry: list[dict]) -> dict:
    done = [e for e in registry if (e.get("result") or {}).get("est") is not None]
    scaled = [e for e in done if e.get("status") == "produksi" or (e.get("result") or {}).get("decision") ==
              "SCALE_UP_CONTROLLED"]
    proj = [(e.get("evaluation") or {}).get("projection") for e in scaled]
    proj = [p for p in proj if p]
    return {"done": len(done), "scaled": len(scaled), "running": sum(1 for e in registry if not e.get("result")),
            "projection": {k: float(sum(p[k] for p in proj)) for k in ("conservative_rp", "estimate_rp", "optimistic_rp")}
            if proj else None}


def run_rate(production: dict | None) -> dict | None:
    if not production or not production.get("days"):
        return None
    k = DAYS_PER_YEAR / float(production["days"])
    inc = production["incremental_total"]
    return {"est": float(inc["est"]) * k, "ci": [float(inc["ci"][0]) * k, float(inc["ci"][1]) * k]}


def finance(validated: list[dict], program: str | None = None) -> float | None:
    rows = [v for v in validated or [] if program is None or v.get("program") == program]
    return float(sum(float(v.get("validated_rp") or 0.0) for v in rows)) if rows else None


def net_value(run: dict | None, cost: float | None) -> dict | None:
    if run is None:
        return None
    c = float(cost or 0.0)
    return {"est": run["est"] - c, "conservative": run["ci"][0] - c, "cost": c, "cost_set": cost is not None}


def overlap(engines: dict, total: dict | None) -> float | None:
    if not total or not engines:
        return None
    s = sum(float(e["incremental_total"]["est"]) for e in engines.values())
    return s - float(total["incremental_total"]["est"])
