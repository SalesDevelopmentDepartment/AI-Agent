from __future__ import annotations

import re


def slug(text: str, upper: bool = False) -> str:
    s = re.sub(r"[^0-9A-Za-z]+", "-", str(text)).strip("-")
    return (s.upper() if upper else s) or "X"
