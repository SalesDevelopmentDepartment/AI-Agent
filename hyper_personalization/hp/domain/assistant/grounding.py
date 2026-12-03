from __future__ import annotations

import re

PRICE = re.compile(r"rp\s?\.?\s?([\d.,]+)", re.I)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).lower()).strip()


def _prices(text: str) -> set[int]:
    out = set()
    for m in PRICE.findall(text):
        digits = re.sub(r"[^\d]", "", m.split(",")[0])
        if digits:
            out.add(int(digits))
    return out


def _overlap(name: str, answer: str, share: float = 0.6) -> bool:
    words = [w for w in re.findall(r"\w+", name) if len(w) > 2]
    return bool(words) and sum(w in answer for w in words) / len(words) >= share


def check(answer: str, items: list[dict], catalog_names: list[str] | None = None) -> dict:
    a = _norm(answer)
    names = [_norm(i.get("produk", "")) for i in items if i.get("produk")]
    mentioned = [n for n in names if n and _overlap(n, a)]
    allowed = {int(round(i["harga_rata_rata"])) for i in items if i.get("harga_rata_rata")}
    bad_prices = sorted(p for p in _prices(answer) if not any(abs(p - q) <= max(100, 0.02 * q) for q in allowed))
    foreign = []
    if catalog_names:
        own = set(names)
        foreign = [n for n in (_norm(c) for c in catalog_names) if len(n) > 8 and n not in own and n in a][:5]
    grounded = not bad_prices and not foreign and (bool(mentioned) or not names)
    return {"grounded": grounded, "mentioned": len(mentioned), "facts": len(names), "bad_prices": bad_prices,
            "foreign_products": foreign}
