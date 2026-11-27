from __future__ import annotations

import os


def get_secret(allow_demo: bool = False) -> bytes:
    s = os.environ.get("HP_HMAC_SECRET")
    if s:
        return s.encode()
    if allow_demo:
        return b"DEMO-SECRET-NOT-FOR-PRODUCTION"
    raise RuntimeError("Set environment variable HP_HMAC_SECRET (secret internal) sebelum assignment.")
