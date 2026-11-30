from __future__ import annotations

import time
import traceback

import pandas as pd

SEVERE = {"DATA_STALE": "Data transaksi terlambat; mesin menahan peluncuran, evaluasi, dan rollout",
          "DELIVERY_ALERT": "Pengiriman voucher gagal di atas batas",
          "CONTAMINATION": "Kelompok pembanding menerima offer",
          "DRIFT_ALERT": "Distribusi fitur produksi bergeser melewati batas",
          "PRODUCTION_STOP": "Kebijakan produksi dihentikan",
          "CONTACT_CAP_BREACH": "Batas frekuensi kontak terlampaui",
          "GUARDRAIL_STOCKOUT_SYSTEMIC": "Stockout SKU uji naik serentak di banyak toko"}
SEVERE_DECISIONS = {"SUSPEND_GUARDRAIL", "STOP_NEGATIVE"}
NOTABLE = {"LAUNCH", "LAUNCH_COHORT2", "DECISION", "PRODUCTION_ROLLOUT", "HOLDOUT_EVAL", "PORTFOLIO_EVAL",
           "DATA_RECOVERED", "GUARDRAIL_STORE_BLOCK", "PRODUCTION_STORE_BLOCK"}
SAFE_KEYS = ("experiment_id", "category", "decision", "verdict", "recipients", "stores", "lag_days", "through", "reason")


class StepFailed(Exception):
    pass


def source_problems(counts: dict) -> list[str]:
    return [name for name, n in counts.items() if not n]


def require_sources(counts: dict, user: str) -> None:
    missing = source_problems(counts)
    if missing:
        raise StepFailed(f"Sumber terbaca 0 baris oleh {user}: {', '.join(missing)}. Periksa policy RLS untuk role ini "
                         "(sql/postgres/00_grants_for_dba.sql) atau ETL harian. Refresh dibatalkan agar tabel mesin tidak kosong.")


def require_engine_data(n_accounts: int, n_lines: int) -> None:
    if not n_accounts or not n_lines:
        raise StepFailed(f"Data mesin kosong: {n_accounts} member, {n_lines} baris transaksi. Mesin tidak dijalankan; "
                         "periksa policy RLS dan isi tabel sumber.")


def run_steps(steps: list, log) -> dict:
    out = {"started": pd.Timestamp.now().isoformat(timespec="seconds"), "steps": [], "ok": True}
    for name, fn in steps:
        t = time.time()
        try:
            result = fn()
            status = "skipped" if isinstance(result, dict) and result.get("skipped") else "ok"
            row = {"step": name, "status": status, "seconds": round(time.time() - t, 1), "detail": result}
        except Exception as e:
            row = {"step": name, "status": "failed", "seconds": round(time.time() - t, 1),
                   "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc(limit=3)}
            out["ok"] = False
        out["steps"].append(row)
        log(row)
        if row["status"] == "failed":
            break
    out["finished"] = pd.Timestamp.now().isoformat(timespec="seconds")
    return out


def _brief(e: dict) -> str:
    parts = [f"{k}={e[k]}" for k in SAFE_KEYS if k in e and e[k] not in (None, [], "")]
    return ", ".join(str(p) for p in parts)


def alerts(run: dict, new_events: list[dict]) -> list[dict]:
    out = [{"level": "error", "title": f"Langkah harian gagal: {s['step']}", "body": s["error"]}
           for s in run["steps"] if s["status"] == "failed"]
    for e in new_events:
        ev = e.get("event")
        if ev in SEVERE:
            out.append({"level": "warning", "title": SEVERE[ev], "body": f"{e.get('date')} {ev} {_brief(e)}".strip()})
        elif ev == "DECISION" and e.get("decision") in SEVERE_DECISIONS:
            out.append({"level": "warning", "title": f"Keputusan mesin: {e['decision']}",
                        "body": f"{e.get('date')} {_brief(e)}"})
    return out


def digest(run: dict, new_events: list[dict], as_of) -> dict:
    notable = [f"- {e.get('date')} {e.get('event')} {_brief(e)}".rstrip() for e in new_events if e.get("event") in NOTABLE]
    steps = ", ".join(f"{s['step']} {s['status']} ({s['seconds']} dtk)" for s in run["steps"])
    body = "\n".join([f"Langkah: {steps}"] + (notable or ["- Tidak ada keputusan baru."]))
    return {"level": "info", "title": f"Ringkasan harian mesin {pd.Timestamp(as_of).date()}", "body": body}
