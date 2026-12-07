from __future__ import annotations

import hashlib
import hmac

import pandas as pd

from hp.domain.simulation.truth import realized

KINDS = (("incremental", "Belanja karena penawaran"), ("subsidized", "Memang akan belanja, memakai voucher"),
         ("opted_out", "Berhenti menerima penawaran"), ("viewed", "Melihat, tidak memakai"),
         ("multi", "Menerima dari beberapa mesin"))
PER_KIND = 5


def pseudonym(secret: bytes, account_id: str) -> str:
    return "M-" + hmac.new(secret, f"sim-world-ui|{account_id}".encode(), hashlib.sha256).hexdigest()[:6].upper()


def outcome(r) -> str:
    if not r["delivered"]:
        return "Tidak terkirim"
    if r["incremental"]:
        return "Belanja karena penawaran"
    if r["subsidized"]:
        return "Memang akan belanja, memakai voucher"
    if r["viewed"]:
        return "Dilihat, tidak dipakai"
    return "Tidak dilihat"


def _ts(v) -> str | None:
    return None if pd.isna(v) else pd.Timestamp(v).strftime("%Y-%m-%d %H:%M")


def _pick(t: pd.DataFrame, secret: bytes) -> list[tuple[str, str]]:
    per = t.groupby("account_id").agg(incremental=("incremental", "any"), subsidized=("subsidized", "any"),
                                      opted_out=("opted_out", "any"), viewed=("viewed", "any"),
                                      programs=("code", "nunique"))
    per["multi"] = per["programs"] > 1
    per["key"] = [pseudonym(secret, a) for a in per.index]
    per = per.sort_values("key")
    chosen, seen = [], set()
    for kind, label in KINDS:
        for a in per.index[per[kind].to_numpy(bool)]:
            if a in seen:
                continue
            chosen.append((a, label))
            seen.add(a)
            if sum(1 for _, x in chosen if x == label) >= PER_KIND:
                break
    return chosen


def build(truth: pd.DataFrame, assign: pd.DataFrame, as_of, secret: bytes) -> list[dict]:
    t = realized(truth, as_of)
    if t.empty:
        return []
    score = assign.drop_duplicates("account_id", keep="last").set_index("account_id") if len(assign) else None
    out = []
    for account, label in _pick(t, secret):
        g = t[t["account_id"] == account].sort_values("valid_from")
        s = score.loc[account] if score is not None and account in score.index else None
        out.append({
            "member": pseudonym(secret, account), "story": label,
            "priority": None if s is None else bool(s.get("s_flag") == 1),
            "score": None if s is None or pd.isna(s.get("targeting_score")) else float(s["targeting_score"]),
            "net_rp": float(g["true_net_rp"].sum()),
            "offers": [{"program": r["code"], "category": r["category"], "discount_pct": float(r["discount_pct"]),
                        "sku": None if "sku" not in r or pd.isna(r["sku"]) or not str(r["sku"]) else str(r["sku"]),
                        "arm": None if pd.isna(r["arm"]) else str(r["arm"]),
                        "benefit": None if pd.isna(r["benefit"]) else str(r["benefit"]),
                        "channel": str(r["channel"]), "valid_from": _ts(r["valid_from"])[:10],
                        "valid_to": _ts(r["valid_to"])[:10], "contacts_window": int(r["contacts_window"]),
                        "viewed_at": _ts(r["view_ts"]) if r["viewed"] else None,
                        "outcome": outcome(r), "purchase_at": _ts(r["event_ts"]) if r["redeemed"] else None,
                        "opted_out": bool(r["opted_out"]), "net_rp": float(r["true_net_rp"]),
                        "discount_rp": float(r["discount_rp"] + r["points_cost_rp"])}
                       for _, r in g.iterrows()]})
    return out
