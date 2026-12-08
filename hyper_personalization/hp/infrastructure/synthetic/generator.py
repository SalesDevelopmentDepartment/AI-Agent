from __future__ import annotations

import numpy as np
import pandas as pd

from hp.domain.shared.calendar import ramadan_periods


CATEGORY_SPECS = {
    "coffee": (25, 45000, 0.22),
    "dairy": (30, 22000, 0.18),
    "bakery": (20, 15000, 0.30),
    "rice_staples": (25, 70000, 0.10),
    "snacks": (40, 12000, 0.28),
    "beverages": (35, 9000, 0.25),
    "household": (35, 35000, 0.20),
    "personal_care": (30, 28000, 0.27),
}


def generate(n_accounts: int = 4000, n_stores: int = 8, start: str = "2024-11-01",
             end: str = "2026-10-31", seed: int = 7, anon_trip_share: float = 0.35) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    span = (end_ts - start_ts).days + 1
    cats = list(CATEGORY_SPECS)
    C = len(cats)

    rows, offsets, sizes, off = [], [], [], 0
    prices, margins = [], []
    for c in cats:
        n, price, margin = CATEGORY_SPECS[c]
        offsets.append(off); sizes.append(n); off += n
        p = np.round(rng.lognormal(np.log(price), 0.35, n), -2)
        m = np.clip(margin + rng.normal(0, 0.04, n), 0.03, 0.5)
        prices.append(p); margins.append(m)
        for j in range(n):
            rows.append((f"{c[:3].upper()}-{j + 1:03d}", c, f"BRAND-{c[:3].upper()}-{rng.integers(1, 6)}"))
    products = pd.DataFrame(rows, columns=["sku", "category", "brand"])
    products["supplier"] = products["brand"].str.replace("BRAND-", "SUP-", regex=False)
    products["source_type"] = np.where(products["brand"].str.endswith("-5"), "IMPORT", "LOCAL")
    price_arr, margin_arr = np.concatenate(prices), np.concatenate(margins)
    offsets, sizes = np.array(offsets), np.array(sizes)
    sku_arr = products["sku"].to_numpy()
    n_skus = len(products)

    stores = np.array([f"S{i + 1:02d}" for i in range(n_stores)])
    carry = rng.random((n_stores, n_skus)) < 0.92
    si, kj = np.nonzero(carry)
    store_sku = pd.DataFrame({"store_id": stores[si], "sku": sku_arr[kj]})

    n = n_accounts
    ids = np.array([f"A{i + 1:06d}" for i in range(n)])
    join_off = np.where(rng.random(n) < 0.7, 0, rng.integers(0, int(span * 0.8), n))
    churn = rng.random(n) < 0.12
    churn_off = np.minimum(np.where(churn, join_off + rng.integers(30, span, n), span), span)
    home = rng.integers(0, n_stores, n)
    app = rng.random(n) < 0.45
    push = app & (rng.random(n) < 0.7)
    token = push & (rng.random(n) < 0.92)
    consent = rng.random(n) < 0.85
    rate = rng.gamma(2.0, 0.05, n)
    prefs = rng.dirichlet(np.full(C, 0.6), n)
    fav = offsets[None, :, None] + (rng.random((n, C, 2)) * sizes[None, :, None]).astype(int)

    accounts = pd.DataFrame({
        "account_id": ids, "household_id": ids,
        "join_date": (start_ts + pd.to_timedelta(join_off, unit="D")).strftime("%Y-%m-%d"),
        "home_store_id": stores[home], "app_active": app, "push_opt_in": push,
        "valid_device_token": token, "marketing_consent": consent,
    })

    ram = [((s - start_ts).days, (e - start_ts).days + 1) for s, e, _ in ramadan_periods()]
    t_acc, t_day = [], []
    for i in range(n):
        a0, a1 = int(join_off[i]), int(churn_off[i])
        if a1 <= a0:
            continue
        d = [rng.integers(a0, a1, rng.poisson(rate[i] * (a1 - a0)))]
        for s_off, e_off in ram:
            lo, hi = max(a0, s_off), min(a1, e_off)
            if hi > lo:
                d.append(rng.integers(lo, hi, rng.poisson(0.3 * rate[i] * (hi - lo))))
        d = np.concatenate(d)
        t_acc.append(np.full(len(d), i)); t_day.append(d)
    t_acc, t_day = np.concatenate(t_acc), np.concatenate(t_day)
    n_anon = int(len(t_acc) * anon_trip_share / (1 - anon_trip_share))
    all_acc = np.concatenate([t_acc, np.full(n_anon, -1)])
    all_day = np.concatenate([t_day, rng.integers(0, span, n_anon)])
    NT = len(all_acc)
    ident = all_acc >= 0
    acc0 = np.maximum(all_acc, 0)
    store_idx = np.where(ident & (rng.random(NT) < 0.85), home[acc0], rng.integers(0, n_stores, NT))
    minutes = rng.integers(8 * 60, 22 * 60, NT)

    n_lines = 1 + rng.poisson(2.5, NT)
    lt = np.repeat(np.arange(NT), n_lines)
    L = len(lt)
    l_acc = all_acc[lt]
    l_ident = l_acc >= 0
    l_acc0 = np.maximum(l_acc, 0)
    cdf = np.where(l_ident[:, None], prefs[l_acc0], prefs.mean(0)[None, :]).cumsum(1)
    cat_idx = np.minimum((rng.random(L)[:, None] > cdf).sum(1), C - 1)
    use_fav = l_ident & (rng.random(L) < 0.65)
    fav_pick = fav[l_acc0, cat_idx, rng.integers(0, 2, L)]
    rand_pick = offsets[cat_idx] + (rng.random(L) * sizes[cat_idx]).astype(int)
    sku_idx = np.where(use_fav, fav_pick, rand_pick)

    qty = (1 + rng.poisson(0.3, L)).astype(float)
    unit_price = price_arr[sku_idx] * (1 + rng.normal(0, 0.02, L))
    gross = qty * unit_price
    promo = rng.random(L) < 0.05
    discount = np.where(promo, 0.10 * gross, 0.0)
    supplier = np.where(promo & (rng.random(L) < 0.5), 0.5 * discount, 0.0)
    net_sales = gross - discount
    cogs = gross * (1 - margin_arr[sku_idx])
    sign = np.where(rng.random(L) < 0.008, -1.0, 1.0)
    qty, net_sales, cogs, discount, supplier = (x * sign for x in (qty, net_sales, cogs, discount, supplier))
    cogs[rng.random(L) < 0.04] = np.nan

    txn_ids = np.char.add("T", np.char.zfill(np.arange(NT).astype(str), 9))
    lines = pd.DataFrame({
        "txn_id": txn_ids[lt],
        "ts": start_ts + pd.to_timedelta(all_day[lt], unit="D") + pd.to_timedelta(minutes[lt], unit="m"),
        "store_id": stores[store_idx[lt]],
        "account_id": pd.array(np.where(l_ident, ids[l_acc0], None), dtype="string"),
        "sku": sku_arr[sku_idx],
        "qty": qty, "net_sales": np.round(net_sales), "discount_total": np.round(discount),
        "supplier_funding": np.round(supplier), "cogs": np.round(cogs),
    })
    dup = lines.sample(frac=0.001, random_state=seed)
    lines = pd.concat([lines, dup], ignore_index=True).sort_values("ts", kind="stable").reset_index(drop=True)
    store_attrs = pd.DataFrame({"store_id": stores,
                                "region": np.where(np.arange(n_stores) % 4 == 3, "LOMBOK", "BALI"),
                                "store_type": np.array(["MARKET", "EXPRESS", "GOURMET", "MARKET"])[np.arange(n_stores) % 4]})
    out_rng = np.random.default_rng(seed + 101)
    stockout = store_sku[out_rng.random(len(store_sku)) < 0.1].reset_index(drop=True)
    stock_date = pd.Timestamp(lines["ts"].max()).normalize() + pd.Timedelta(days=1)
    return {"accounts": accounts, "products": products, "store_sku": store_sku, "lines": lines, "stores": store_attrs,
            "stockout": stockout, "stock_date": stock_date}


def inject_effect(y: np.ndarray, z: np.ndarray, s: np.ndarray, tau_h: float, tau_l: float,
                  rng: np.random.Generator, noise_sd_frac: float = 1.0) -> np.ndarray:
    mean = np.where(s == 1, tau_h, tau_l)
    eff = mean + rng.normal(0, noise_sd_frac * np.abs(mean) + 1e-9, len(y))
    return y + z * eff
