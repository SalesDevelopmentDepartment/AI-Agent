from __future__ import annotations

import pandas as pd

from hp.domain.service import feedback

SYSTEM = ("Anda mengklasifikasikan feedback pelanggan supermarket. Jawab hanya JSON dengan kunci theme dan sentiment. "
          f"theme salah satu dari: {', '.join([*feedback.THEMES, 'lainnya'])}. "
          f"sentiment salah satu dari: {', '.join(feedback.SENTIMENTS)}.")


def classify(texts: list[str], llm=None) -> pd.DataFrame:
    rows = []
    for t in texts:
        res = None
        if llm is not None:
            try:
                res = llm.chat_json(SYSTEM, str(t))
                res = {"theme": res.get("theme"), "sentiment": res.get("sentiment"), "method": "llm"}
            except Exception:
                res = None
        if res is None or not feedback.valid(res):
            res = feedback.classify_rules(t)
        rows.append({"text": t, **res})
    return pd.DataFrame(rows)


def summary(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["theme", "feedback", "negatif_share"])
    g = df.groupby("theme").agg(feedback=("text", "size"), negatif_share=("sentiment", lambda s: (s == "negatif").mean()))
    return g.sort_values("feedback", ascending=False).reset_index()


def staff_card(account_id: str, lines: pd.DataFrame, as_of, active: pd.DataFrame | None = None) -> dict:
    as_of = pd.Timestamp(as_of)
    w = lines[(lines["account_id"].astype(str) == str(account_id)) & (lines["ts"] < as_of)
              & (lines["ts"] >= as_of - pd.Timedelta(days=365))]
    if w.empty:
        return {"account_id": str(account_id), "available": False}
    visits = w["txn_id"].nunique()
    last = int((as_of.normalize() - w["ts"].max().normalize()).days)
    fav = w[w["net_sales"] > 0].groupby("category")["net_sales"].sum().sort_values(ascending=False).head(3)
    offers = []
    if active is not None and not active.empty:
        mine = active[active["account_id"].astype(str) == str(account_id)]
        offers = mine["receipt_message"].tolist() if "receipt_message" in mine else []
    band = "sering (2 kali seminggu atau lebih)" if visits >= 104 else "rutin (mingguan)" if visits >= 52 else \
        "bulanan" if visits >= 12 else "jarang"
    return {"account_id": str(account_id), "available": True, "frekuensi": band, "kunjungan_12_bulan": int(visits),
            "hari_sejak_kunjungan_terakhir": last, "kategori_favorit": [str(c) for c in fav.index],
            "voucher_aktif": offers}
