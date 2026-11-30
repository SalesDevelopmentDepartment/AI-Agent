import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hp.application.dataset_service import build_targeting
from hp.application.decision_engine import DecisionEngine
from hp.domain.contact.policy import CAPPED, LOCKED, blocked, cap_breaches, free_slot, slot_of
from hp.domain.sales.transactions import prepare_lines
from hp.infrastructure.persistence.file_engine_storage import FileEngineStorage
from hp.infrastructure.synthetic import generator as synthetic
from hp.interfaces.web.assurance_view import assurance

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "config/pilot_config.json").read_text(encoding="utf-8"))
GOV = {**json.loads((ROOT / "config/governance.json").read_text(encoding="utf-8")), "min_plausible_effect_to_mde": 0.0}
SECRET = b"contact-policy"
PAYLOAD = "app_team__offer_payload_RESTRICTED.csv"


@pytest.fixture(scope="module")
def world():
    ds = synthetic.generate(n_accounts=1500, seed=5)
    lines, info = prepare_lines(ds["lines"], ds["products"])
    return ds, lines, info


def _big(df):
    df = df.copy()
    df["y"] = df["y"] + df["z_offer"] * np.where(df["s_flag"] == 1, 300000.0, 0.0)
    return df


def test_cap_and_active_offer_block_members():
    offers = pd.DataFrame({"account_id": ["a", "a", "b", "c"], "start": ["2026-05-01", "2026-05-15", "2026-05-15", "2026-03-01"],
                           "end": ["2026-05-15", "2026-05-29", "2026-05-29", "2026-03-15"], "source": "x"})
    b = blocked(offers, offers, "2026-05-20", max_offers=2, window_days=28)
    assert b["a"] == CAPPED and b["b"] == LOCKED and "c" not in b.index
    assert "b" not in blocked(offers, offers, "2026-05-20", 2, 28, one_action=False).index
    assert cap_breaches(offers, 1, 28) == 1 and cap_breaches(offers, 2, 28) == 0


def test_slots_are_stable_balanced_and_allocated_in_order():
    ids = [f"M{i}" for i in range(4000)]
    s = slot_of(ids, SECRET, 4)
    assert (s == slot_of(ids, SECRET, 4)).all() and set(s) == {0, 1, 2, 3}
    assert np.bincount(s).min() > 900 and (slot_of(ids, SECRET, 1) == 0).all()
    assert free_slot([], 3) == 0 and free_slot([0, 1], 3) == 2 and free_slot([0], 1) is None


def test_exclusion_applies_only_on_its_own_date(world):
    ds, lines, _ = world
    cfg = copy.deepcopy(BASE)
    base, _ = build_targeting(ds, lines, cfg, "2026-04-06", SECRET)
    pick = base.loc[base["eligible"], "account_id"].astype(str).head(50)
    cp = {"as_of": "2026-04-06", "blocked": pd.Series(LOCKED, index=pick.to_numpy()), "key": "t"}
    now, _ = build_targeting({**ds, "contact_policy": cp}, lines, cfg, "2026-04-06", SECRET)
    hit = now["account_id"].astype(str).isin(pick)
    assert not now.loc[hit, "eligible"].any() and (now.loc[hit, "ineligible_reason"] == LOCKED).all()
    later, _ = build_targeting({**ds, "contact_policy": cp}, lines, cfg, "2026-04-07", SECRET)
    assert later.loc[later["account_id"].astype(str).isin(pick), "eligible"].sum() > 0


def test_production_and_new_experiment_never_share_members(world, tmp_path):
    ds, lines, info = world
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), GOV, SECRET)
    eng.step(ds, lines, info, "2026-04-06", _big)
    eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    p = eng.state["production"][0]
    day = pd.Timestamp(p["since"]) + pd.Timedelta(days=28)
    r = eng.step(ds, lines, info, day)
    prod = pd.read_csv(Path(p["rollout_runs"][-1]) / PAYLOAD, dtype={"account_id": str})
    assert len(prod) > 0 and p["current_rollout"] == str(day.date())
    if r["action"] == "LAUNCH":
        _, mp = eng.ctx.assignment()
        assert not set(mp["account_id"].astype(str)) & set(prod["account_id"])
    c = eng.state["contact"]
    assert c["breaches"] == 0 and c["members_locked"] > 0 and c["max_offers_member"] <= c["max_offers_per_window"]
    view = assurance(tmp_path)["contact"]
    assert view["members_locked"] == c["members_locked"] and set(view["locked_by"]) == set(c["locked_by"])


def test_experiment_members_are_skipped_by_production_rollout(world, tmp_path):
    ds, lines, info = world
    gov = {**GOV, "contact_policy": {**GOV["contact_policy"], "max_offers_per_window": 1}}
    eng = DecisionEngine(FileEngineStorage(tmp_path), copy.deepcopy(BASE), gov, SECRET)
    eng.step(ds, lines, info, "2026-04-06", _big)
    first = eng.state["contacts"][0]
    assert first["n"] > 0 and first["ref"].endswith("cohort 1")
    eng.step(ds, lines, info, eng.state["active"]["c1_end"], _big)
    p = eng.state["production"][0]
    prod = pd.read_csv(Path(p["rollout_runs"][-1]) / PAYLOAD, dtype={"account_id": str})
    assert eng.state["contact"]["breaches"] == 0 and len(prod) > 0
