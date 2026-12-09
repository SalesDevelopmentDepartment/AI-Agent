from __future__ import annotations

import json
from pathlib import Path

EXTRA = {
    "winback": {"label": "win-back (WBK)", "config": "config/winback_config.json"},
    "complement": {"label": "pelengkap (CMP)", "config": "config/complement_config.json"},
    "discovery": {"label": "discovery (DSC)", "config": "config/discovery_config.json"},
    "bundle": {"label": "bundle (BND)", "config": "config/bundle_config.json"},
    "replenishment": {"label": "pengingat beli ulang (RPL)", "config": "config/replenishment_config.json"},
    "loyalty": {"label": "poin loyalty (LOY)", "config": "config/loyalty_config.json"},
    "supplier": {"label": "promo supplier (SUP)", "config": "config/supplier_config.json"},
    "availability": {"label": "pemulihan stok (AVR)", "config": "config/availability_config.json"},
}
MIRRORS = [m for name in EXTRA for m in (name, f"simulation_{name}")]


def state_dir(name: str, simulate: bool) -> str:
    return f"outputs/simulation_{name}" if simulate else f"outputs/{name}"


def mirror(name: str, simulate: bool) -> str:
    return f"simulation_{name}" if simulate else name


def _gov(governance: str | None) -> dict:
    if not governance:
        return {}
    try:
        return json.loads(Path(governance).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def train_permille(governance: str | None) -> int:
    return int((_gov(governance or "config/governance.json").get("prm_ml") or {}).get("train_non_app_permille") or 0)


def non_app_permille(governance: str | None) -> int:
    v = (_gov(governance or "config/governance.json").get("member_population") or {}).get("non_app_permille")
    return 1000 if v is None else int(v)


def _nba(governance: str | None) -> dict:
    return _gov(governance).get("nba") or {}


def retired(governance: str | None) -> set[str]:
    return set(_gov(governance).get("retired_programs") or [])


def queue_order(governance: str | None) -> list[str]:
    nba = _nba(governance)
    first = [n for n in nba.get("queue") or [] if n in EXTRA] if nba.get("mode") == "queue" else []
    return first + [n for n in EXTRA if n not in first]


def run_order(governance: str | None) -> list[str]:
    nba = _nba(governance)
    queue = [n for n in nba.get("queue") or [] if n == "promotion" or n in EXTRA] if nba.get("mode") == "queue" else []
    return queue + [n for n in ("promotion", *EXTRA) if n not in queue]


def active(a) -> dict[str, tuple[str, str]]:
    sim = bool(getattr(a, "simulate", None))
    out = {}
    gone = retired(getattr(a, "governance", None))
    for name in queue_order(getattr(a, "governance", None)):
        spec = EXTRA[name]
        if getattr(a, f"no_{name}", True) or name in gone:
            continue
        config = getattr(a, f"{name}_config", None) or spec["config"]
        if not Path(config).is_file():
            continue
        out[name] = (getattr(a, f"{name}_state", None) or state_dir(name, sim), config)
    return out


def add_args(s) -> None:
    for name, spec in EXTRA.items():
        flag = name.replace("_", "-")
        s.add_argument(f"--{flag}-config", default=spec["config"], help=f"konfigurasi mesin {spec['label']}")
        s.add_argument(f"--{flag}-state", default=None,
                       help=f"folder status mesin {spec['label']} (default outputs/{name}, simulasi outputs/simulation_{name})")
        s.add_argument(f"--no-{flag}", action="store_true", help=f"jangan jalankan mesin {spec['label']}")
