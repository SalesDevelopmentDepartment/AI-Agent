"""Bangun data ILUSTRASI untuk halaman Ringkasan simulasi.

Ini BUKAN hasil run mesin. Data dasar (jumlah member, belanja, margin, gate mesin) diambil dari data nyata di
baseline.json; respons member terhadap voucher memakai asumsi terbuka di asumsi.json. Timeline dihitung dengan
ledger simulasi proyek (hp.domain.simulation.ledger) dari tabel voucher per member, sama seperti run sungguhan.

    .venv/Scripts/python.exe scripts/ilustrasi/build.py
    uv run hp ui --source synthetic --sim-world outputs/sim_world_ilustrasi
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from hp.domain.simulation import ledger  # noqa: E402
from hp.domain.simulation.truth import COLUMNS  # noqa: E402

HERE = Path(__file__).resolve().parent
LABEL = "ILUSTRASI"
RUNNABLE = ("PRM", "CMP", "WBK", "AVR")
ORDER = ("PRM", "CMP", "WBK", "AVR", "BND", "LOY", "SUP")
PROGRAM = {"PRM": "promotion", "CMP": "complement", "WBK": "winback", "AVR": "availability", "BND": "bundle",
           "LOY": "loyalty", "SUP": "supplier"}
SLUG = {"PRM": "SKU-PERSONAL", "CMP": "PRODUK-BARU", "WBK": "SEMUA-KATEGORI", "AVR": "PEMULIHAN-STOK"}
OUTCOME = {"inc": "Belanja karena penawaran", "sub": "Memang akan belanja, memakai voucher",
           "seen": "Dilihat, tidak dipakai", "unseen": "Tidak dilihat", "lost": "Tidak terkirim"}


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def rp_text(v: float) -> str:
    sign = "−" if v < 0 else "+"
    return f"{sign}Rp{abs(v):,.0f}".replace(",", ".")


def comma(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def members_text(n: float) -> str:
    return f"{n / 1e6:.2f} juta".replace(".", ",") if n >= 1e6 else f"{round(n / 1000):,} ribu".replace(",", ".")


class Basis:
    def __init__(self, base: dict):
        self.base = base
        self.margin = float(base["margin"])
        self.basket = {k: base["sales_365"][k] / base["trips_365"][k] for k in ("app", "non_app")}

    def pool(self, kind: str) -> tuple[int, int]:
        p = self.base["pools"][kind]
        return int(p["app"]), int(p["non_app"])

    def app_share(self, kind: str) -> float:
        app, non = self.pool(kind)
        return app / (app + non)

    def k(self, kind: str, f: float) -> float:
        app, non = self.pool(kind)
        return (app + non) * f / app

    def gate_rows(self, code: str, kind: str, f: float) -> list[dict]:
        thr, k = float(self.base["gate_threshold"]), self.k(kind, f)
        out = []
        for r in self.base["gate"][code]["rows"]:
            ratio = r["detectability_ratio"] * math.sqrt(k)
            fail = r["status"] if r["status"] != "layak" else "efek realistis tidak terdeteksi (rasio < batas)"
            out.append({**r, "n_eligible": float(round(r["n_eligible"] * k)), "MDE_theta_H": r["MDE_theta_H"] / math.sqrt(k),
                        "detectability_ratio": ratio, "status": "layak" if ratio >= thr else fail})
        return out

    def factor_needed(self, code: str, kind: str) -> float | None:
        rows = self.base["gate"][code]["rows"]
        if not rows:
            return None
        best = max(r["detectability_ratio"] for r in rows)
        app, non = self.pool(kind)
        return app / ((app + non) * best ** 2) * float(self.base["gate_threshold"]) ** 2


def pick(rows: list[dict]) -> dict | None:
    ok = [r for r in rows if r["status"] == "layak"]
    return min(ok, key=lambda r: r["discount_pct"]) if ok else None


def scope_value(m: dict, basis: Basis, app_share: float) -> float:
    if m["nilai_lingkup_rp"] is not None:
        return float(m["nilai_lingkup_rp"])
    return app_share * basis.basket["app"] + (1 - app_share) * basis.basket["non_app"]


def expected_per_voucher(m: dict, u: dict, basis: Basis, kind: str, d: float, scale: float = 1.0) -> dict:
    a = basis.app_share(kind)
    view = (1 - u["gagal_terkirim"]) * (a * u["dilihat_app"] + (1 - a) * u["dilihat_kasir"])
    basket = a * basis.basket["app"] + (1 - a) * basis.basket["non_app"]
    T, p0, delta = scope_value(m, basis, a), m["peluang_memang_beli"], m["tambahan_beli"] * scale
    inc = view * delta * (1 - u["porsi_hanya_dimajukan"]) * (T + m["porsi_kunjungan_baru"] * basket) * m["pengali_lanjutan"]
    cost = view * (p0 * u["pakai_bila_memang_belanja"] + delta) * d / 100 * T
    return {"inc_sales": inc, "cost": cost, "net": inc * basis.margin - cost}


def run_rate(m: dict, u: dict, basis: Basis, kind: str, row: dict, scale: float = 1.0) -> dict:
    e = expected_per_voucher(m, u, basis, kind, row["discount_pct"], scale)
    per_wave = row["n_eligible"] * m["porsi_target"] * (1 - u["holdout_produksi"])
    waves = 365 / m["siklus_hari"]
    return {"vouchers": per_wave * waves, "per_wave": per_wave, "waves": waves,
            **{k: v * per_wave * waves for k, v in e.items()}, "per_voucher_net": e["net"]}


def mass_promo(a: dict, u: dict, basis: Basis, f: float) -> dict:
    mp = a["promo_massal"]
    app, non = basis.pool("buyers")
    share = app / (app + non)
    view = (1 - u["gagal_terkirim"]) * (share * u["dilihat_app"] + (1 - share) * u["dilihat_kasir"])
    basket = share * basis.basket["app"] + (1 - share) * basis.basket["non_app"]
    viewers = (app + non) * f * view * mp["gelombang_per_tahun"]
    inc = viewers * mp["tambahan_beli"] * (1 - u["porsi_hanya_dimajukan"]) * basket
    cost = viewers * (mp["peluang_memang_belanja"] * u["pakai_bila_memang_belanja"] + mp["tambahan_beli"]) * mp["diskon_pct"] / 100 * basket
    return {"inc_sales": inc, "cost": cost, "net": inc * basis.margin - cost, "members": (app + non) * f}


def waves_for(m: dict, u: dict, start: pd.Timestamp, end: pd.Timestamp, n_elig: float) -> list[tuple]:
    t0 = start + pd.Timedelta(weeks=m["mulai_minggu"])
    test = n_elig * m["porsi_target"] * u["porsi_uji_diberi_voucher"]
    out = [(t0, 1, test, "uji"), (t0 + pd.Timedelta(weeks=u["minggu_ke_evaluasi_1"]), 2, test, "uji")]
    prod = t0 + pd.Timedelta(weeks=u["minggu_ke_keputusan"])
    while prod < end - pd.Timedelta(days=13):
        out.append((prod, 3, n_elig * m["porsi_target"] * (1 - u["holdout_produksi"]), "produksi"))
        prod += pd.Timedelta(days=m["siklus_hari"])
    return out


def voucher_rows(code: str, m: dict, u: dict, basis: Basis, kind: str, row: dict, ids: np.ndarray, app: np.ndarray,
                 start: pd.Timestamp, end: pd.Timestamp, exp_id: str, rng: np.random.Generator) -> pd.DataFrame:
    frames = []
    d = float(row["discount_pct"])
    for w, (vf, cohort, n, _) in enumerate(waves_for(m, u, start, end, row["n_eligible"])):
        sel = rng.choice(len(ids), size=min(int(round(n)), len(ids)), replace=False)
        who, is_app = ids[sel], app[sel]
        k = len(who)
        delivered = rng.random(k) >= u["gagal_terkirim"]
        viewed = delivered & (rng.random(k) < np.where(is_app, u["dilihat_app"], u["dilihat_kasir"]))
        p0, delta = m["peluang_memang_beli"], m["tambahan_beli"]
        anyway = rng.random(k) < p0
        sub = viewed & anyway & (rng.random(k) < u["pakai_bila_memang_belanja"])
        inc = viewed & ~anyway & (rng.random(k) < delta / (1 - p0))
        red = sub | inc
        bask = np.where(is_app, basis.basket["app"], basis.basket["non_app"]) * rng.lognormal(-0.06, 0.35, k)
        T = bask if m["nilai_lingkup_rp"] is None else m["nilai_lingkup_rp"] * rng.lognormal(-0.08, 0.4, k)
        disc = np.where(red, d / 100 * T, 0.0)
        sales = np.where(inc, (1 - u["porsi_hanya_dimajukan"]) * (T + m["porsi_kunjungan_baru"] * bask) * m["pengali_lanjutan"], 0.0)
        contrib = sales * basis.margin
        vt = vf + pd.Timedelta(days=13)
        hours = pd.to_timedelta(rng.integers(8, 21, k), unit="h")
        view_ts = pd.Series(vf + pd.to_timedelta(rng.integers(0, 4, k), unit="D") + hours).where(viewed)
        event_ts = pd.Series(vf + pd.to_timedelta(rng.integers(1, 14, k), unit="D") + hours).where(red)
        opt = delivered & (rng.random(k) < u["opt_out_per_penawaran"])
        frames.append(pd.DataFrame({
            "program": PROGRAM[code], "code": code, "experiment_id": exp_id, "cohort": cohort,
            "voucher_id": [f"{code}-{w:03d}-{i:06d}" for i in range(k)], "account_id": who,
            "category": rng.choice(m["kategori"], k), "arm": "voucher", "benefit": "discount",
            "channel": np.where(is_app, "in_app_offer", "pos_voucher"), "discount_pct": d,
            "valid_from": vf, "valid_to": vt, "contacts_window": 0, "delivered": delivered, "viewed": viewed,
            "view_ts": view_ts, "redeemed": red, "incremental": inc, "subsidized": sub, "event_ts": event_ts,
            "opted_out": opt, "complaint": opt & (rng.random(k) < 0.1),
            "optout_ts": pd.Series(vf + pd.Timedelta(days=3), index=range(k)).where(opt),
            "discount_rp": disc, "points_cost_rp": 0.0, "channel_cost_rp": 0.0, "supplier_funding_rp": 0.0,
            "inc_sales_rp": sales, "inc_contribution_rp": contrib, "true_net_rp": contrib - disc}))
    return pd.concat(frames, ignore_index=True)[COLUMNS] if frames else pd.DataFrame(columns=COLUMNS)


def scale_context(ctx: dict, k: float) -> dict:
    ctx = json.loads(json.dumps(ctx))
    lco = ctx["lco"]["summary"]
    lco["distribution"] = {s: round(v * k) for s, v in lco["distribution"].items()}
    sow = ctx["sow"]["features"]
    sow["members"] = round(sow["members"] * k)
    for t in sow.get("top", []):
        t["members"] = round(t["members"] * k)
    mom = ctx["mom"]["summary"]
    mom["trips"] = round(mom["trips"] * k)
    for x in mom.get("missions", []):
        x["trips"] = round(x["trips"] * k)
    return ctx


def scenario(a: dict, basis: Basis, sc: dict, f: float, members: int, rng: np.random.Generator) -> dict:
    u, start = a["umum"], pd.Timestamp(a["mulai"])
    end = start + pd.Timedelta(weeks=a["minggu"])
    A = int(round(sum(basis.pool("active")) * f))
    L = int(round(sum(basis.pool("lapsed")) * f))
    ids = {"active": np.array([f"M-{i:07d}" for i in range(A)]), "lapsed": np.array([f"M-{A + i:07d}" for i in range(L)])}
    plan, frames, events = {}, [], []
    for code in ORDER:
        m = a["mesin"][code]
        kind = m["kelompok"]
        rows = basis.gate_rows(code, kind, f)
        row = pick(rows) if code in RUNNABLE else None
        need = basis.factor_needed(code, kind)
        plan[code] = {"rows": rows, "row": row, "kind": kind, "need": need}
        if row is None:
            best = max((r["detectability_ratio"] for r in rows), default=None)
            if code == "SUP" or best is None:
                text = f"Tertahan · {m['catatan_tertahan']}"
            elif need <= a["batas_tambah_member"]:
                text = f"Tertahan · rasio efek/MDE {comma(best)} < 1,00 · butuh ±{members_text(need * basis.base['members_active'])} member"
            else:
                text = f"Tertahan · rasio efek/MDE {comma(best)} < 1,00 · {m['catatan_tertahan']}"
            events.append({"date": str(start.date()), "program": code, "event": "NO_GO", "text": text, "tone": "warn",
                           "experiment_id": None})
            continue
        pool = ids[kind][: min(len(ids[kind]), int(row["n_eligible"]))]
        app = rng.random(len(pool)) < basis.app_share(kind)
        exp_id = f"PEPITO-{code}-01-C01-{SLUG[code]}"
        t = voucher_rows(code, m, u, basis, kind, row, pool, app, start, end, exp_id, rng)
        frames.append(t)
        t0 = start + pd.Timedelta(weeks=m["mulai_minggu"])
        ev1, dec = t0 + pd.Timedelta(weeks=u["minggu_ke_evaluasi_1"]), t0 + pd.Timedelta(weeks=u["minggu_ke_keputusan"])
        c1 = t[t["cohort"] == 1]
        est1 = float(c1["true_net_rp"].sum() / max(len(c1), 1))
        tests = t[t["cohort"] < 3]
        est = float(tests["true_net_rp"].sum() / max(len(tests), 1))
        plan[code].update({"exp_id": exp_id, "t0": t0, "ev1": ev1, "dec": dec, "est": est, "n_test": int((t["cohort"] == 1).sum())})
        events += [
            {"date": str(t0.date()), "program": code, "event": "LAUNCH", "tone": "info", "experiment_id": exp_id,
             "text": f"Uji dimulai · {m['nama']} · {row['discount_pct']:.0f}% · {row['n_eligible']:,.0f} member".replace(",", ".") + f" · rasio {comma(row['detectability_ratio'])}"},
            {"date": str(ev1.date()), "program": code, "event": "EVALUATE_STAGE1", "tone": "info", "experiment_id": exp_id,
             "text": f"Evaluasi 1 · {exp_id} · {rp_text(est1)}/member · Lanjut gelombang 2"},
            {"date": str(ev1.date()), "program": code, "event": "LAUNCH_COHORT2", "tone": "info", "experiment_id": exp_id,
             "text": f"Gelombang 2 dikirim · {exp_id}"},
            {"date": str(dec.date()), "program": code, "event": "DECISION", "tone": "good", "experiment_id": exp_id,
             "text": f"Diperluas ke produksi · {m['nama']} · {rp_text(est)}/member"}]
    truth = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    for c in ("program", "code", "experiment_id", "category", "arm", "benefit", "channel", "account_id"):
        truth[c] = truth[c].astype("category")
    dates = [start + pd.Timedelta(weeks=i) for i in range(a["minggu"] + 1)]
    timeline = [ledger.snapshot(truth, d) for d in dates]
    for snap in timeline:
        snap["programs"] = {k: v for k, v in snap["programs"].items()}
    events.sort(key=lambda e: (e["date"], ORDER.index(e["program"])))
    return {"truth": truth, "timeline": timeline, "events": events, "plan": plan, "end": dates[-1], "A": A, "L": L}


def engines_block(a: dict, basis: Basis, res: dict, f: float, end: pd.Timestamp) -> tuple[dict, dict]:
    u, engines, status = a["umum"], {}, {}
    ctx = scale_context(basis.base["context"], basis.k("active", f))
    for code in ORDER:
        p, m = res["plan"][code], a["mesin"][code]
        row = p["row"]
        exps, prod = [], []
        if row is not None:
            rr, low = run_rate(m, u, basis, p["kind"], row), run_rate(m, u, basis, p["kind"], row, u["respons_konservatif"])
            high = run_rate(m, u, basis, p["kind"], row, u["respons_optimis"])
            projection = {"estimate_rp": rr["net"], "conservative_rp": low["net"], "optimistic_rp": high["net"],
                          "recipients_per_rollout": rr["per_wave"], "rollouts": rr["waves"]}
            decided = p["dec"] <= end
            exps.append({"experiment_id": p["exp_id"], "category": row["category"], "registered_at": str(p["t0"].date()),
                         "status": "selesai" if decided else "eksperimen", "decision": "SCALE_UP_CONTROLLED" if decided else None,
                         "decided_at": str(p["dec"].date()) if decided else None, "est": p["est"], "ci": None,
                         "discount_pct": row["discount_pct"], "ml_phase": None, "evaluation": {"projection": projection}})
            if decided:
                prod.append({"experiment_id": p["exp_id"], "role": "juara", "ml_phase": None, "since": str(p["dec"].date()),
                             "est": p["est"]})
            status[code] = "PRODUCTION" if decided else "RUNNING_STAGE2"
        else:
            status[code] = "NO_GO"
        engines[code] = {"program": PROGRAM[code], "status": status[code], "active": None, "experiments": exps,
                         "production": prod, "candidates": {"date": a["mulai"], "rows": p["rows"]}, **ctx,
                         "nbo": {"active": False, "reason": "ilustrasi: belum dimodelkan", "checked": str(end.date())},
                         "excluded": {}}
    return engines, status


def sample_members(truth: pd.DataFrame, rng: np.random.Generator, n: int = 40) -> list[dict]:
    if truth.empty:
        return []
    t = truth.copy()
    t["account_id"] = t["account_id"].astype(str)
    picks = []
    for flag, count in (("incremental", 16), ("subsidized", 10), ("viewed", 8), ("delivered", 6)):
        pool = t.loc[t[flag].astype(bool), "account_id"].unique()
        pool = [x for x in pool if x not in picks]
        if len(pool):
            picks += list(rng.choice(pool, size=min(count, len(pool)), replace=False))
    out = []
    for mid in picks[:n]:
        g = t[t["account_id"] == mid].sort_values("valid_from").head(8)
        offers = []
        for r in g.itertuples(index=False):
            key = "inc" if r.incremental else "sub" if r.subsidized else "seen" if r.viewed else "unseen" if r.delivered else "lost"
            offers.append({"program": str(r.code), "category": str(r.category), "discount_pct": float(r.discount_pct), "arm": None,
                           "benefit": "discount", "channel": str(r.channel), "valid_from": str(pd.Timestamp(r.valid_from).date()),
                           "valid_to": str(pd.Timestamp(r.valid_to).date()), "contacts_window": 0,
                           "viewed_at": None if pd.isna(r.view_ts) else pd.Timestamp(r.view_ts).strftime("%Y-%m-%d %H:%M"),
                           "outcome": OUTCOME[key],
                           "purchase_at": None if pd.isna(r.event_ts) else pd.Timestamp(r.event_ts).strftime("%Y-%m-%d %H:%M"),
                           "opted_out": bool(r.opted_out), "net_rp": float(r.true_net_rp), "discount_rp": float(r.discount_rp)})
        net = sum(o["net_rp"] for o in offers)
        best = next((o["outcome"] for o in offers if o["outcome"] == OUTCOME["inc"]), offers[-1]["outcome"])
        out.append({"member": mid, "story": best, "priority": True, "score": float(rng.random()), "net_rp": net, "offers": offers})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "outputs" / "sim_world_ilustrasi"))
    args = ap.parse_args()
    a, base = load("asumsi.json"), load("baseline.json")
    basis, u = Basis(base), a["umum"]
    rng = np.random.default_rng(a["seed"])
    M0 = base["members_active"]
    unlock = []
    for code in ORDER:
        m = a["mesin"][code]
        need = basis.factor_needed(code, m["kelompok"])
        best = max((r["detectability_ratio"] for r in base["gate"][code]["rows"]), default=None)
        unlock.append({"code": code, "name": m["nama"], "ratio_app_only": best,
                       "ratio_now": None if best is None else best * math.sqrt(basis.k(m["kelompok"], 1.0)),
                       "factor_needed": need, "members_needed": None if need is None else need * M0,
                       "feasible": need is not None and need <= a["batas_tambah_member"],
                       "note": m.get("catatan_tertahan"), "how": m.get("cara")})
    done = []
    for sc in a["skenario"]:
        f = float(sc["faktor_member"]) if "faktor_member" in sc else basis.factor_needed(sc["buka_mesin"], a["mesin"][sc["buka_mesin"]]["kelompok"])
        step = a["pembulatan_member"]
        members = M0 if f == 1.0 else int(math.ceil(M0 * f / step) * step)
        f = members / M0
        res = scenario(a, basis, sc, f, members, rng)
        last = res["timeline"][-1]["total"]
        running = [c for c in ORDER if res["plan"][c]["row"] is not None]
        rr = {c: run_rate(a["mesin"][c], u, basis, res["plan"][c]["kind"], res["plan"][c]["row"]) for c in running}
        low = {c: run_rate(a["mesin"][c], u, basis, res["plan"][c]["kind"], res["plan"][c]["row"], u["respons_konservatif"]) for c in running}
        high = {c: run_rate(a["mesin"][c], u, basis, res["plan"][c]["kind"], res["plan"][c]["row"], u["respons_optimis"]) for c in running}
        done.append({"sc": sc, "f": f, "members": members, "res": res, "summary": {
            "name": sc["name"], "label": sc["label"], "members": members, "factor": f,
            "engines": {c: {"ratio": max((r["detectability_ratio"] for r in res["plan"][c]["rows"]), default=None),
                            "pass": res["plan"][c]["row"] is not None,
                            "discount_pct": (res["plan"][c]["row"] or {}).get("discount_pct"),
                            "n_eligible": (res["plan"][c]["row"] or {}).get("n_eligible")} for c in ORDER},
            "running": running,
            "year1": {"inc_sales": last["inc_sales_rp"], "net": last["true_net_rp"], "cost": last["cost_rp"],
                      "vouchers": last["vouchers"], "members_reached": last["members"]},
            "run_rate": {k: sum(r[k] for r in rr.values()) for k in ("inc_sales", "net", "cost", "vouchers")},
            "run_rate_by_engine": {c: {k: rr[c][k] for k in ("inc_sales", "net", "cost", "vouchers", "per_voucher_net")} for c in running},
            "conservative": {k: sum(r[k] for r in low.values()) for k in ("inc_sales", "net", "cost")},
            "optimistic": {k: sum(r[k] for r in high.values()) for k in ("inc_sales", "net", "cost")},
            "mass": mass_promo(a, u, basis, f)}})
        print(f"{sc['name']}: {members:,} member, mesin jalan {running}, tahun 1 sales {last['inc_sales_rp'] / 1e9:.2f} M, "
              f"margin bersih {last['true_net_rp'] / 1e9:.2f} M")
    app_b, non_b = basis.pool("buyers")
    illustration = {
        "note": "Data ilustrasi: dibangun dari data member dan transaksi nyata ditambah asumsi respons member yang terbuka. Bukan hasil run mesin.",
        "basis": {"data_end": base["data_end"], "sumber": base["sumber"], "members_active": M0, "members_app": base["members_app"],
                  "buyers": app_b + non_b, "active_pool": sum(basis.pool("active")), "lapsed_pool": sum(basis.pool("lapsed")),
                  "member_sales_365": sum(base["sales_365"].values()), "store_sales_365": base["store_sales_365"],
                  "margin": basis.margin, "basket_app": basis.basket["app"], "basket_non_app": basis.basket["non_app"]},
        "scenarios": [d["summary"] for d in done], "unlock": unlock,
        "assumptions": {"umum": u, "mesin": {c: a["mesin"][c] for c in RUNNABLE}, "promo_massal": a["promo_massal"]},
    }
    out_root = Path(args.out)
    keep = {d["sc"]["name"] for d in done}
    if out_root.is_dir():
        for p in out_root.iterdir():
            if p.is_dir() and p.name not in keep and (p / "sim_world.json").is_file():
                shutil.rmtree(p)
    for d in done:
        res, f = d["res"], d["f"]
        engines, status = engines_block(a, basis, res, f, res["end"])
        world = {
            "label": LABEL, "scenario": d["sc"]["name"],
            "scenario_label": f"{d['sc']['label']} · {members_text(d['members'])}",
            "as_of": str(res["end"].date()), "generated_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
            "programs": [{"code": c, "name": a["mesin"][c]["nama"]} for c in ORDER],
            "assumptions": {"delivery_failure_rate": u["gagal_terkirim"], "view_rate": u["dilihat_app"],
                            "pos_view_rate": u["dilihat_kasir"], "redeem_if_buying": u["pakai_bila_memang_belanja"],
                            "pull_forward_share": u["porsi_hanya_dimajukan"]},
            "calibration": base["calibration"], "status": status,
            "projection": {"data_end": base["data_end"], "until": str(res["end"].date()), "members": d["members"],
                           "established_members": res["A"]},
            "timeline": res["timeline"], "events": res["events"],
            "measured": {"evaluations": [], "decisions": [], "accuracy": None, "coverage": None, "judged": 0},
            "comparison": None, "engines": engines, "illustration": {**illustration, "current": d["sc"]["name"]},
        }
        folder = out_root / d["sc"]["name"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "sim_world.json").write_text(json.dumps(world, ensure_ascii=False, default=str), encoding="utf-8")
        members = sample_members(res["truth"], rng)
        (folder / "members.json").write_text(json.dumps({"label": LABEL, "members": members}, ensure_ascii=False, default=str),
                                             encoding="utf-8")
    print(f"Ditulis ke {out_root}")


if __name__ == "__main__":
    main()
