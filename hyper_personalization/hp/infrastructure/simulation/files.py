from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

PAYLOAD_FILE = "app_team__offer_payload_RESTRICTED.csv"
CALIBRATION_FILE = "simulation_calibration.json"
MARKER_FILE = "SIMULASI.md"
MARKER_TEXT = ("# SIMULASI\n\nFolder ini berisi keputusan mesin dalam mode simulasi. Respons member direkayasa oleh "
               "model simulasi. Paket tindakan di folder ini tidak boleh dikirim ke member.\n")


def run_payloads(root) -> list[tuple[str, pd.DataFrame]]:
    out = []
    for p in sorted(Path(root).glob(f"*/{PAYLOAD_FILE}")):
        out.append((str(p.parent), pd.read_csv(p, dtype={"account_id": "string", "voucher_id": "string"})))
    return out


def load_calibration(root) -> dict | None:
    p = Path(root) / CALIBRATION_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_calibration(root, calibration: dict) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / CALIBRATION_FILE).write_text(json.dumps(calibration, indent=2, ensure_ascii=False), encoding="utf-8")


def mark(root) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / MARKER_FILE).write_text(MARKER_TEXT, encoding="utf-8")
