from __future__ import annotations

import re

INTENTS = ("cari_produk", "beli_lagi", "penawaran", "lainnya")
REORDER = ["biasa", "lagi", "langganan", "yang sama", "kemarin", "rutin", "habis"]
OFFERS = ["promo", "diskon", "voucher", "poin", "potongan", "murah"]
FILLER = ["saya", "aku", "mau", "ingin", "butuh", "cari", "carikan", "beli", "ada", "tolong", "dong", "ya", "yang",
          "untuk", "buat", "apa", "apakah", "tidak", "nggak", "gak", "kak", "min"]


def _has(text: str, words: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


def parse_rules(question: str) -> dict:
    t = str(question or "").lower()
    if _has(t, OFFERS):
        intent = "penawaran"
    elif _has(t, REORDER):
        intent = "beli_lagi"
    elif t.strip():
        intent = "cari_produk"
    else:
        intent = "lainnya"
    words = [w for w in re.findall(r"[a-z0-9]+", t) if w not in FILLER and w not in REORDER and w not in OFFERS]
    return {"intent": intent, "query": " ".join(words) or t.strip(), "method": "aturan"}


def valid(result: dict) -> bool:
    return isinstance(result, dict) and result.get("intent") in INTENTS and isinstance(result.get("query"), str)
