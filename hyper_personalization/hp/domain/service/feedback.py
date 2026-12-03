from __future__ import annotations

import re

THEMES = {
    "harga": ["mahal", "harga", "murah", "kemahalan", "naik"],
    "stok": ["habis", "kosong", "stok", "tidak ada barang", "tidak tersedia"],
    "pelayanan": ["kasir", "pelayanan", "staf", "karyawan", "ramah", "jutek", "lama antri", "antri", "antre"],
    "kebersihan": ["kotor", "bersih", "bau", "jorok"],
    "promo": ["promo", "voucher", "diskon", "poin", "kupon"],
    "aplikasi": ["aplikasi", "app", "login", "error", "notifikasi", "member"],
    "kualitas_produk": ["busuk", "basi", "rusak", "kadaluarsa", "expired", "segar", "kualitas"],
}
NEGATIVE = ["tidak", "kecewa", "buruk", "jelek", "lama", "mahal", "kotor", "busuk", "basi", "rusak", "error", "habis",
            "kosong", "jutek", "parah", "lambat", "gagal", "bau"]
POSITIVE = ["bagus", "puas", "ramah", "cepat", "bersih", "segar", "murah", "mantap", "terima kasih", "suka", "baik"]
SENTIMENTS = ("positif", "negatif", "netral")


def _count(text: str, words: list[str]) -> int:
    return sum(len(re.findall(rf"\b{re.escape(w)}\b", text)) for w in words)


def classify_rules(text: str) -> dict:
    t = str(text or "").lower()
    scores = {k: _count(t, v) for k, v in THEMES.items()}
    theme = max(scores, key=scores.get) if max(scores.values()) > 0 else "lainnya"
    neg, pos = _count(t, NEGATIVE), _count(t, POSITIVE)
    sentiment = "negatif" if neg > pos else "positif" if pos > neg else "netral"
    return {"theme": theme, "sentiment": sentiment, "method": "aturan"}


def valid(result: dict) -> bool:
    return isinstance(result, dict) and result.get("theme") in (*THEMES, "lainnya") \
        and result.get("sentiment") in SENTIMENTS
