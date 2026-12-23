"""Pricing cuts the deal pool once per position to save time. The cut must pick the
same deals as filtering the whole pool, and must never leak from one pool to another."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import valuation as V  # noqa: E402


def make_pool(seed, n=400):
    r = np.random.default_rng(seed)
    return pd.DataFrame({
        "deal_id": [f"{seed}-{i}" for i in range(n)], "player": "Someone",
        "position": r.choice(["LT", "RT", "LG", "QB"], n), "year_signed": r.integers(2018, 2027, n),
        "age": r.uniform(23, 34, n), "prod_pct": r.uniform(20, 99, n),
        "deal_type": r.choice(["free_agent", "re_sign", "rookie_ext"], n), "draft_round": r.integers(1, 8, n).astype(float),
        "prior_pct": r.uniform(1, 9, n), "term": r.integers(1, 6, n), "starter_last": r.uniform(0, 1, n),
        "apy_pct": r.uniform(1, 15, n), "gtd_share": r.uniform(0, 100, n), "years": r.integers(1, 6, n),
        "cash3_share": r.uniform(40, 100, n), "out_year": 1.0})


def expected(t, pool, prior_only):
    y, near = t.year_signed, [t.position, V.SIBLINGS.get(t.position, t.position)]
    if prior_only:
        years = (pool.year_signed < y) & (pool.year_signed >= y - V.COMP_YEARS)
    else:
        years = (pool.year_signed <= y) & (pool.year_signed > y - V.COMP_YEARS) & (pool.deal_id != t.deal_id)
    return set(pool[years & pool.position.isin(near)].deal_id)


def test_only_deals_from_the_right_years_and_positions_count():
    pool, checked = make_pool(1), 0
    for i in range(0, 400, 13):
        t = pool.iloc[i]
        for prior_only in (False, True):
            got = V.comp_weights(t, pool, age_bw=1e6, prod_bw=1e6, prior_only=prior_only)
            can_count = expected(t, pool, prior_only)
            found = set(got.deal_id)
            assert found <= can_count
            assert t.deal_id not in found
            # his closest matches always carry real weight, so none may go missing
            twins = pool[(pool.position == t.position) & (pool.deal_type == t.deal_type) & (pool.term == t.term)
                         & (pool.draft_round.map(V.draft_band) == V.draft_band(t.draft_round))
                         & ((pool.starter_last >= V.STARTER_CUT) == (t.starter_last >= V.STARTER_CUT))]
            assert set(twins.deal_id) & can_count <= found
            checked += len(set(twins.deal_id) & can_count)
            if prior_only:
                assert (got.year_signed < t.year_signed).all()
    assert checked >= 40  # the comparison above really ran


def test_two_pools_never_mix():
    a, b = make_pool(1), make_pool(2)
    t = a.iloc[0]
    V.comp_weights(t, a)
    assert all(d.startswith("2-") for d in V.comp_weights(t, b).deal_id)
