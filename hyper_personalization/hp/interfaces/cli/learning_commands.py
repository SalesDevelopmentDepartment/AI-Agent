from __future__ import annotations

import time
from pathlib import Path

from hp.application import (lco_service, learning_service, ledger_service, mom_service, nbo_service, portfolio_service,
                            ppi_service, supplier_report)
from hp.domain.contact import nba
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.security.secrets import get_secret
from hp.interfaces.cli import programs
from hp.interfaces.cli.common import to_json, write_text
from hp.interfaces.cli.engine_commands import _common, load_source


def storages(a) -> list:
    roots = [a.state] + list(a.peer or [])
    if not a.peer:
        sim = "simulation" in str(a.state)
        roots += [programs.state_dir(n, sim) for n in programs.EXTRA]
    return [FileEngineStorage(r) for r in dict.fromkeys(roots) if Path(r).is_dir()]


def cmd_learn_policy(a):
    t = time.time()
    gov = load_config(a.governance)
    _, lines, _ = load_source(a)
    secret = get_secret(allow_demo=True)
    df = learning_service.collect(storages(a), lines, gov)
    budget = gov.get("max_discount_liability_per_cycle_rp")
    res = learning_service.learn(df, gov, secret, learning_service.segment_sizes(lines, a.as_of), budget)
    out = Path(a.out)
    md = learning_service.report(res)
    write_text(out / "management__policy_learning.md", md)
    if res.get("available"):
        res["effect_table"].to_csv(out / "data_science__effect_table.csv", index=False)
        dest = Path(a.policy_out or nba.rules(gov).get("policy_file") or "outputs/policy/nba_policy.json")
        write_text(dest, to_json(learning_service.policy_payload(res, a.as_of)))
        print(f"Kebijakan NBA tersimpan -> {dest} (dipakai bila governance nba.mode = value atau adaptive)")
    print(md)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def cmd_executive(a):
    t = time.time()
    ds, lines, _ = load_source(a)
    secret = get_secret(allow_demo=True)
    st = storages(a)
    res = portfolio_service.cross_engine(st, lines, a.as_of, secret)
    pop = res.pop("population", None)
    clv_res = portfolio_service.clv_summary(lines, a.as_of, secret, pop)
    opt = portfolio_service.optout(st, ds["accounts"], a.as_of, a.window_days)
    gov = load_config(getattr(a, "governance", None) or "config/governance.json")
    benefit = ppi_service.benefit_preference(st, lines, ds.get("products"), gov)
    stages = lco_service.summary(lines, a.as_of, lco_service.rules(gov))
    book = ledger_service.build(st, res, gov)
    choice = nbo_service.decide(st, lines, a.as_of, gov)
    missions = mom_service.summary(lines, a.as_of, mom_service.rules(gov))
    md = (portfolio_service.report(res, clv_res, opt)
          + "\n".join(ledger_service.lines(book) + nbo_service.summary_lines(choice)
                      + ppi_service.benefit_lines(benefit) + lco_service.summary_lines(stages)
                      + mom_service.summary_lines(missions)) + "\n")
    out = Path(a.out)
    write_text(out / portfolio_service.REPORT_FILE, md)
    write_text(out / portfolio_service.RESULT_FILE, to_json({"cross_engine": res, "clv": clv_res, "optout": opt,
                                                             "benefit_preference": benefit, "lifecycle": stages,
                                                             "ledger": book, "nbo": choice, "missions": missions}))
    print(md)
    print(f"Selesai ({time.time() - t:.0f} detik) -> {out}")


def cmd_supplier_report(a):
    st = FileEngineStorage(a.state)
    promos = (load_config(a.config).get("supplier") or {}).get("promos") or []
    df = supplier_report.performance(st.load_state() or {}, promos)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / supplier_report.TABLE_FILE, index=False)
    md = supplier_report.report(df)
    write_text(out / supplier_report.REPORT_FILE, md)
    print(md)


def register(sub) -> None:
    s = sub.add_parser("learn-policy", help="UPL/NBA/BDT/OPT: belajar dari eksperimen selesai di semua mesin")
    _common(s, "outputs/shadow")
    s.add_argument("--peer", nargs="*", help="folder state mesin lain (default: semua mesin aksi)")
    s.add_argument("--out", default="outputs/policy")
    s.add_argument("--policy-out", default=None)
    s.set_defaults(f=cmd_learn_policy)
    s = sub.add_parser("executive", help="EXE/CPL: nilai kumulatif lintas mesin, CLV, dan opt-out per frekuensi kontak")
    _common(s, "outputs/shadow")
    s.add_argument("--peer", nargs="*")
    s.add_argument("--out", default="outputs/insight")
    s.add_argument("--window-days", type=int, default=91)
    s.set_defaults(f=cmd_executive)
    s = sub.add_parser("supplier-report", help="SUP: laporan kinerja per supplier dari mesin promo supplier")
    s.add_argument("--state", default="outputs/supplier")
    s.add_argument("--config", default="config/supplier_config.json")
    s.add_argument("--out", default="outputs/insight")
    s.set_defaults(f=cmd_supplier_report)
