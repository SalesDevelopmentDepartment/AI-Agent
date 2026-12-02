from __future__ import annotations

import pandas as pd

from hp.application.ports import FeedbackSource, InventorySource
from hp.domain.guardrails.rules import (MIN_STOCKOUT_DAYS, harmful, rate_diff, relative_to_peers, stockout_harmful,
                                       store_stockout_change, systemic_stockout)

FEEDBACK = {"opt_out": "max_opt_out_rate_diff", "complaint": "max_complaint_rate_diff"}
BASELINE_DAYS = 28


def monitor(*, assignment: pd.DataFrame, test_skus: list[str], start, as_of, thresholds: dict,
            inventory: InventorySource | None, feedback: FeedbackSource | None) -> dict:
    start, end = pd.Timestamp(start), pd.Timestamp(as_of)
    result = {"as_of": str(end.date()), "metrics": {}, "suspend": [], "blocked_stores": [], "unmonitored": [],
              "stores": []}
    limit = thresholds.get("max_stockout_increase_test_skus")
    if not test_skus:
        result["not_applicable"] = ["stockout"]
    elif inventory is None:
        result["unmonitored"].append("stockout")
    elif end > start:
        baseline_start = start - pd.Timedelta(days=BASELINE_DAYS)
        per_store = store_stockout_change(inventory.daily(test_skus, baseline_start, end), test_skus,
                                          baseline_start, start, end)
        if len(per_store):
            result["metrics"]["stockout_increase_max"] = float(per_store["increase"].max())
            result["stores"] = per_store.sort_values("increase", ascending=False).head(20).to_dict("records")
            hit = stockout_harmful(per_store, limit)
            result["blocked_stores"] = sorted(per_store.loc[hit, "store_id"].astype(str).tolist())
            result["metrics"]["stores_stockout_above_limit"] = int((per_store["increase"] > limit).sum()) if limit is not None else 0
            result["metrics"]["stockout_peer_median"] = float(relative_to_peers(per_store)["peer_median"].iloc[0])
            result["systemic_stockout"] = systemic_stockout(per_store, limit)
    events = feedback.events(start, end) if feedback is not None and end > start else None
    for kind, key in FEEDBACK.items():
        if events is None:
            result["unmonitored"].append(kind)
            continue
        r = rate_diff(assignment, events, kind, start, end)
        if r is None:
            continue
        result["metrics"][f"{kind}_rate_diff"] = r["diff"]
        result["metrics"][f"{kind}_rate_diff_lower95"] = r["lower"]
        if harmful(r, thresholds.get(key)):
            result["suspend"].append(f"{key}: selisih {r['diff']:.4f} > {thresholds[key]} "
                                     f"(batas bawah 95% {r['lower']:.4f} > 0; penerima {r['treated_rate']:.2%}, "
                                     f"pembanding {r['control_rate']:.2%})")
    return result


def summary_lines(result: dict) -> list[str]:
    lines = [f"- Tanggal pemantauan: {result['as_of']}."]
    for k, v in result["metrics"].items():
        lines.append(f"- {k}: {v:.4f}")
    sysm = result.get("systemic_stockout") or {}
    if sysm.get("flag"):
        lines.append(f"- **Stockout sistemik**: median kenaikan stockout SKU uji di {sysm['n_stores']} toko "
                     f"{sysm['median']:.1%} melewati batas. Bisa berasal dari promo atau pasokan; toko tidak diblokir "
                     "massal, ditinjau bersama data penukaran.")
    if result["blocked_stores"]:
        lines.append("- Toko diblokir dari offer baru karena kenaikan porsi hari stockout SKU uji di atas median toko lain "
                     "melewati batas dan "
                     f"melampaui variasi harian toko itu selama baseline {BASELINE_DAYS} hari (satu sisi 95%, minimal "
                     f"{MIN_STOCKOUT_DAYS} hari data): "
                     f"{', '.join(result['blocked_stores'])}. Blokir dinilai ulang setiap hari.")
    if result["suspend"]:
        lines.append(f"- Pelanggaran yang menghentikan eksperimen: {'; '.join(result['suspend'])}.")
    if result["unmonitored"]:
        lines.append(f"- Belum terpantau karena sumber data belum tersedia: {', '.join(result['unmonitored'])}.")
    return lines
