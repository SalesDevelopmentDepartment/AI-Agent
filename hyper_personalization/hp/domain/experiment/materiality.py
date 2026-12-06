from __future__ import annotations

CODE = "STOP_IMMATERIAL"
SCALE_UP = "SCALE_UP_CONTROLLED"
DAYS_PER_YEAR = 365


def project(primary: dict, n_targets: float, rollout_days: float, holdout_share: float = 0.0,
            days: int = DAYS_PER_YEAR) -> dict:
    lo, hi = primary["ci"]
    recipients = float(n_targets) * (1.0 - float(holdout_share or 0.0))
    rollouts = days / float(rollout_days) if rollout_days else 0.0
    k = recipients * rollouts
    return {"days": days, "rollouts": rollouts, "recipients_per_rollout": recipients,
            "conservative_rp": float(lo) * k, "estimate_rp": float(primary["est"]) * k, "optimistic_rp": float(hi) * k}


def apply(code: str, proj: dict | None, min_annual_rp: float | None) -> str:
    if code != SCALE_UP or proj is None or min_annual_rp is None:
        return code
    return CODE if proj["conservative_rp"] < float(min_annual_rp) else code


def _rp(v: float) -> str:
    return ("-" if v < 0 else "") + f"Rp{abs(v):,.0f}".replace(",", ".")


def lines_md(proj: dict, min_annual_rp: float | None) -> list[str]:
    limit = (f"batas layak manajemen {_rp(float(min_annual_rp))} per tahun" if min_annual_rp is not None
             else "batas layak manajemen belum ditetapkan (governance materiality.min_annual_net_rp), aturan belum aktif")
    return [f"- Bila diteruskan: {proj['recipients_per_rollout']:,.0f} member prioritas per putaran, "
            f"{proj['rollouts']:.1f} putaran per tahun.",
            f"- Margin bersih setahun: hati-hati {_rp(proj['conservative_rp'])}, taksiran {_rp(proj['estimate_rp'])}, "
            f"optimis {_rp(proj['optimistic_rp'])} (dari rentang keyakinan efek per member).",
            f"- Dibanding {limit}."]
