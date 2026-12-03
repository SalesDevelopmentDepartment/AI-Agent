from __future__ import annotations

import re

import pandas as pd

URGENT = {
    "keamanan_pangan": ["keracunan", "sakit perut", "muntah", "diare", "alergi", "ada ulat", "belatung", "beling"],
    "uang_poin": ["uang hilang", "saldo hilang", "poin hilang", "terpotong dua kali", "double charge", "penipuan",
                  "tidak dikembalikan", "refund"],
    "reputasi": ["viral", "sosmed", "media sosial", "lapor", "ylki", "polisi", "pengacara", "somasi"],
    "keselamatan": ["terjatuh", "jatuh", "terluka", "licin", "kecelakaan"],
}
PRIORITY = {"keamanan_pangan": 1, "keselamatan": 1, "uang_poin": 2, "reputasi": 2, "negatif_berulang": 3,
            "klasifikasi_ragu": 4}


def flags(text: str) -> list[str]:
    t = str(text or "").lower()
    return [k for k, words in URGENT.items() if any(re.search(rf"\b{re.escape(w)}\b", t) for w in words)]


def queue(df: pd.DataFrame, rules_df: pd.DataFrame | None = None, repeat_min: int = 3) -> pd.DataFrame:
    rows = []
    neg = df[df["sentiment"] == "negatif"]
    hot = set(neg["theme"].value_counts()[lambda s: s >= repeat_min].index)
    for i, r in df.iterrows():
        reasons = flags(r["text"])
        if r["sentiment"] == "negatif" and r["theme"] in hot and r["theme"] != "lainnya":
            reasons.append("negatif_berulang")
        if rules_df is not None and r.get("method") == "llm":
            rr = rules_df.loc[i]
            if rr["theme"] != r["theme"] and rr["theme"] != "lainnya":
                reasons.append("klasifikasi_ragu")
        if reasons:
            rows.append({"text": r["text"], "theme": r["theme"], "sentiment": r["sentiment"],
                         "priority": min(PRIORITY[x] for x in reasons), "reasons": ",".join(reasons)})
    out = pd.DataFrame(rows, columns=["text", "theme", "sentiment", "priority", "reasons"])
    return out.sort_values(["priority", "theme"], kind="stable").reset_index(drop=True)
