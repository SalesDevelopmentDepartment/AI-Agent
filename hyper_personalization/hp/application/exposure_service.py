from __future__ import annotations

import pandas as pd

from hp.application.ports import DeliverySource, ExposureEventSource, RedemptionSource
from hp.domain.exposure.funnel import failure_flag, funnel


def _delivery(delivery: DeliverySource | None, voucher_ids: list[str]) -> tuple[set | None, set, int]:
    if delivery is None:
        return None, set(), 0
    st = delivery.status(voucher_ids)
    if st is None or st.empty:
        return None, set(), 0
    st["voucher_id"] = st["voucher_id"].astype(str)
    ok = set(st.loc[st["delivered"].astype(bool), "voucher_id"])
    failed = set(st.loc[~st["delivered"].astype(bool), "voucher_id"])
    return ok, failed, len(ok) + len(failed)


def _viewed(events: ExposureEventSource | None, experiment_id: str, start, end) -> set | None:
    if events is None:
        return None
    ev = events.events(experiment_id, start, end)
    if ev is None or ev.empty or not (ev["event_type"] == "viewed").any():
        return None
    return set(ev.loc[ev["event_type"] == "viewed", "voucher_id"].astype(str))


def _redeemed(redemption: RedemptionSource | None, experiment_id: str, start, end) -> set | None:
    if redemption is None:
        return None
    red = redemption.redemptions(experiment_id, start, end)
    if red is None:
        return None
    return set(red["account_id"].astype(str))


def measure(*, recipients: pd.DataFrame, control_ids, experiment_id: str, start, as_of, thresholds: dict,
            redemption: RedemptionSource | None, delivery: DeliverySource | None,
            events: ExposureEventSource | None) -> dict:
    start, end = pd.Timestamp(start), pd.Timestamp(as_of)
    rec = recipients.copy()
    rec["account_id"] = rec["account_id"].astype(str)
    rec["voucher_id"] = rec["voucher_id"].astype(str)
    delivered, failed, n_known = _delivery(delivery, rec["voucher_id"].tolist())
    viewed = _viewed(events, experiment_id, start, end)
    redeemed = _redeemed(redemption, experiment_id, start, end)
    table = funnel(rec, delivered, viewed, redeemed)
    unmonitored = [s for s, v in (("delivered", delivered), ("viewed", viewed), ("redeemed", redeemed)) if v is None]
    flag = failure_flag(len(failed), n_known, float(thresholds.get("max_delivery_failure_rate", 0.2)),
                        int(thresholds.get("min_known_vouchers", 30)))
    contamination = sorted(set(map(str, control_ids)) & redeemed) if redeemed is not None else []
    alerts = []
    if flag["flagged"]:
        alerts.append(f"Pengiriman voucher gagal {flag['rate']:.1%} dari {n_known:,} voucher yang tercatat di log "
                      f"sinkronisasi (batas {thresholds.get('max_delivery_failure_rate', 0.2):.0%}).")
    if contamination:
        alerts.append(f"Kontaminasi: {len(contamination):,} member kelompok pembanding menukar voucher eksperimen.")
    return {"as_of": str(end.date()), "funnel": table, "unmonitored": unmonitored,
            "delivery_known": n_known, "delivery_failure": flag, "failed_vouchers": sorted(failed),
            "contamination": contamination, "alerts": alerts}


def _rate(v) -> str:
    return "tidak terpantau" if v is None or pd.isna(v) else f"{v:.1%}"


def summary_lines(r: dict) -> list[str]:
    t = r["funnel"].iloc[0]
    lines = [f"- Funnel per {r['as_of']}: ditetapkan {int(t['assigned']):,} · terkirim {_rate(t['delivered_rate'])} · "
             f"dilihat {_rate(t['viewed_rate'])} · ditukar {_rate(t['redeemed_rate'])}."]
    lines += [f"- {a}" for a in r["alerts"]]
    if r["unmonitored"]:
        lines.append(f"- Belum terpantau karena sumber data belum tersedia: {', '.join(r['unmonitored'])}.")
    lines.append("- Analisis tetap ITT terhadap semua account yang diacak; funnel menjelaskan seberapa besar offer "
                 "benar-benar sampai ke penerima.")
    return lines
