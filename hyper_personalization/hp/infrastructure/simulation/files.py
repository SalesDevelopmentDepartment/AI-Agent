from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from hp.domain.simulation.truth import PROGRAMS, TRUTH_FILE

PAYLOAD_FILE = "app_team__offer_payload_RESTRICTED.csv"
CALIBRATION_FILE = "simulation_calibration.json"
MARKER_FILE = "SIMULASI.md"
LEDGER_FILE = "simulation_daily.jsonl"
MARKER_TEXT = ("# SIMULASI\n\nFolder ini berisi keputusan mesin dalam mode simulasi. Respons member direkayasa oleh "
               "model simulasi. Paket tindakan di folder ini tidak boleh dikirim ke member.\n")


def program_of(root) -> str:
    name = Path(root).name
    return next((p for p in PROGRAMS if p != "promotion" and name.endswith("_" + p)), "promotion")


def run_payloads(root) -> list[tuple[str, pd.DataFrame]]:
    out, program = [], program_of(root)
    for p in sorted(Path(root).glob(f"*/{PAYLOAD_FILE}")):
        pay = pd.read_csv(p, dtype={"account_id": "string", "voucher_id": "string"})
        out.append((str(p.parent), pay.assign(program=program)))
    return out


def save_truth(root, frame: pd.DataFrame) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    frame.to_csv(Path(root) / TRUTH_FILE, index=False)


def load_truth(root) -> pd.DataFrame | None:
    p = Path(root) / TRUTH_FILE
    if not p.exists():
        return None
    f = pd.read_csv(p, dtype={"account_id": "string", "voucher_id": "string", "experiment_id": "string"})
    for c in ("valid_from", "valid_to", "view_ts", "event_ts", "optout_ts"):
        f[c] = pd.to_datetime(f[c])
    return f


def load_calibration(root) -> dict | None:
    p = Path(root) / CALIBRATION_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_calibration(root, calibration: dict) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / CALIBRATION_FILE).write_text(json.dumps(calibration, indent=2, ensure_ascii=False), encoding="utf-8")


def mark(root) -> None:
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / MARKER_FILE).write_text(MARKER_TEXT, encoding="utf-8")


def load_ledger(root) -> list[dict]:
    p = Path(root) / LEDGER_FILE
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def append_ledger(root, row: dict) -> None:
    rows = [r for r in load_ledger(root) if r.get("as_of") != row["as_of"]] + [row]
    rows.sort(key=lambda r: r["as_of"])
    Path(root).mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (Path(root) / LEDGER_FILE).write_text(text, encoding="utf-8")
