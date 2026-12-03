import numpy as np
import pandas as pd

from hp.domain.offer import arms


def test_split_is_stable_and_sets_arm_terms():
    pay = pd.DataFrame({"account_id": [f"a{i}" for i in range(2000)], "discount_pct": 10, "max_units": 1,
                        "benefit": "points"})
    a = arms.split(pay, {"message_only": 0.3}, b"s", "E1")
    assert a.equals(arms.split(pay, {"message_only": 0.3}, b"s", "E1"))
    m = a["arm"] == arms.MESSAGE_ONLY
    assert abs(m.mean() - 0.3) < 0.04 and (a.loc[m, "discount_pct"] == 0).all() and (a.loc[~m, "discount_pct"] == 10).all()
    v = arms.split(pay, {"voucher": 0.5}, b"s", "E1")
    assert set(v.loc[v["arm"] == arms.VOUCHER, "benefit"]) == {"discount"} and set(v.loc[v["arm"] == arms.BASE, "benefit"]) == {"points"}
    assert (arms.split(pay, None, b"s", "E1")["arm"] == arms.BASE).all()


def test_compare_arms_against_control():
    rng = np.random.default_rng(2)
    n = 3000
    pid = [f"p{i}" for i in range(n)]
    z = np.r_[np.ones(2000, int), np.zeros(1000, int)]
    arm = pd.Series(["utama"] * 1000 + ["message_only"] * 1000, index=pid[:2000])
    lift = np.r_[np.full(1000, 5000.0), np.full(1000, 1000.0), np.zeros(1000)]
    x = rng.gamma(2, 20000, n)
    df = pd.DataFrame({"account_pid": pid, "z_offer": z, "x": x, "y": 0.9 * x + lift + rng.normal(0, 3000, n), "k": 0.0})
    r = arms.compare(df, arm)
    assert r["available"] and r["arms"]["utama"]["est"] > r["arms"]["message_only"]["est"]
    md = "\n".join(arms.lines_md(r))
    assert "pesan tanpa voucher" in md and "berbeda nyata" in md
