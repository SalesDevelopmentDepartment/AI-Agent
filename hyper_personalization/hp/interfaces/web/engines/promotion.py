from __future__ import annotations

import os
import threading
import time
import traceback
from pathlib import Path

import pandas as pd

from hp.application import explain_service
from hp.application.governance_catalog import CATALOG, apply_overrides
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.config.governance_store import GovernanceStore
from hp.infrastructure.config.json_config import load_config
from hp.infrastructure.security.secrets import get_secret
from hp.interfaces.web import assurance_view, ledger_view, proof_view, runs


SIM_EXTRA = {"CMP": "outputs/simulation_complement", "DSC": "outputs/simulation_discovery",
             "BND": "outputs/simulation_bundle", "RPL": "outputs/simulation_replenishment",
             "LOY": "outputs/simulation_loyalty", "SUP": "outputs/simulation_supplier"}

class PromotionEngineApp:
    engine_id = "promotion"

    def __init__(self, source: str, as_of: str, config: str, governance: str, state_dir: str,
                 assume_app_consent: bool, synthetic_accounts: int = 6000,
                 sim_state: str = "outputs/simulation", proof_dir: str = "outputs/proof",
                 sim_winback_state: str = "outputs/simulation_winback"):
        self.source, self.as_of = source, pd.Timestamp(as_of)
        self.base_cfg = load_config(config)
        self.governance_path, self.gov_store = governance, GovernanceStore(governance)
        self.state_dir = Path(state_dir)
        self.sim_state, self.proof_dir = Path(sim_state), Path(proof_dir)
        self.sim_winback_state = Path(sim_winback_state)
        self.assume_app_consent, self.synthetic_accounts = assume_app_consent, synthetic_accounts
        self.secret = get_secret(allow_demo=True)
        self.started = time.time()
        self.status = {"state": "loading", "message": "Memuat data"}
        self.ds = self.lines = self.info = None
        self.baseline = self._overview = None
        self.lock = threading.Lock()

    def start(self) -> None:
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        try:
            if self.source == "pg":
                from hp.infrastructure.db.connections import pg_connect
                from hp.infrastructure.db.pg_dataset_repository import load_engine_dataset
                con = pg_connect(readonly=True)
                try:
                    from hp.interfaces.cli.programs import non_app_permille
                    self.ds, self.lines, self.info = load_engine_dataset(
                        con, self.as_of, assume_app_consent=self.assume_app_consent,
                        non_app_permille=non_app_permille(self.governance_path))
                finally:
                    con.close()
            else:
                from hp.infrastructure.synthetic.generator import generate
                self.ds = generate(n_accounts=self.synthetic_accounts, seed=11)
                self.lines, self.info = prepare_lines(self.ds["lines"], self.ds["products"])
                pos = self.lines["net_sales"] > 0
                self.info["identity_share_sales"] = float(
                    self.lines.loc[self.lines["identified"] & pos, "net_sales"].sum() / self.lines.loc[pos, "net_sales"].sum())
                self.info["population"] = "synthetic"
            self.status = {"state": "computing", "message": "Menghitung rencana mesin",
                           "loaded_seconds": round(time.time() - self.started)}
            self.overview()
            self.plan({})
            self.status = {**self.status, "state": "ready", "message": "Siap",
                           "ready_seconds": round(time.time() - self.started)}
        except Exception as e:
            self.status = {"state": "error", "message": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()}

    def _require_data(self) -> None:
        if self.ds is None:
            raise RuntimeError(self.status["message"])

    def governance(self) -> dict:
        return self.gov_store.load()

    def overview(self) -> dict:
        self._require_data()
        with self.lock:
            if self._overview is None:
                self._overview = explain_service.overview(self.ds, self.lines, self.info, self.as_of, self.base_cfg,
                                                          self.governance(), self.secret)
            return self._overview

    def plan(self, overrides: dict) -> dict:
        self._require_data()
        with self.lock:
            if self.baseline is None:
                self.baseline = explain_service.plan(self.ds, self.lines, self.base_cfg, self.governance(),
                                                     self.as_of, self.secret, info=self.info)
            if not overrides:
                return {"baseline": self.baseline, "scenario": self.baseline, "diff": [], "overrides": {}}
            gov = apply_overrides(self.governance(), overrides)
            scenario = explain_service.plan(self.ds, self.lines, self.base_cfg, gov, self.as_of, self.secret, info=self.info)
            return {"baseline": self.baseline, "scenario": scenario,
                    "diff": explain_service.compare(self.baseline, scenario), "overrides": overrides}

    def save_governance(self, overrides: dict, note: str, author: str | None = None) -> dict:
        new = apply_overrides(self.governance(), overrides)
        result = self.gov_store.save(new, note, author or os.environ.get("USERNAME") or os.environ.get("USER") or "unknown")
        if result["saved"]:
            with self.lock:
                self.baseline = self._overview = None
        return result

    def ledger(self) -> dict:
        self._require_data()
        return ledger_view.view(self.state_dir, self.lines, self.as_of, self.secret, self.governance())

    def summary(self) -> dict:
        out = {"state": self.status["state"], "message": self.status["message"], "source": self.source,
               "as_of": str(self.as_of.date()), "assume_app_consent": self.assume_app_consent}
        if self.baseline is not None:
            b = self.baseline
            passed = [c for c in b.get("candidates", []) if c.get("status") == "layak"]
            out["headline"] = {"status": b["status"], "category": b.get("category"),
                               "candidates": len(b.get("candidates", [])), "passed": len(passed),
                               "vouchers": (b.get("design_row") or {}).get("vouchers")}
        if self._overview is not None:
            f = {x["step"]: x["count"] for x in self._overview["funnel"]}
            out["audience"] = {"population": self._overview["funnel"][0]["count"], "eligible": f.get("Eligible"),
                               "target": next((v for k, v in f.items() if k.startswith("Terpilih")), None)}
        return out

    def handle(self, method: str, route: str, query: dict, body: dict):
        if method == "GET":
            routes = {
                "status": lambda: {**self.status, **self.summary()},
                "overview": self.overview,
                "plan": lambda: self.plan({}),
                "governance": lambda: {"values": self.governance(), "catalog": CATALOG, "history": self.gov_store.history()},
                "engine": lambda: runs.engine_overview(self.state_dir),
                "assurance": lambda: assurance_view.assurance(self.state_dir),
                "bia_backtest": lambda: assurance_view.bia_backtest(self.state_dir),
                "ledger": self.ledger,
                "proof": lambda: proof_view.view(self.proof_dir, self.sim_state, self.sim_winback_state, SIM_EXTRA),
                "run": lambda: runs.run_detail(self.state_dir, (query.get("name") or [""])[0]),
            }
        else:
            routes = {
                "plan": lambda: self.plan(body.get("overrides") or {}),
                "governance": lambda: self.save_governance(body.get("overrides") or {}, body.get("note") or "", body.get("author")),
            }
        if route not in routes:
            raise FileNotFoundError(route)
        return routes[route]()
