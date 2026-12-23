"""The same data gives the same grades on any computer.

    python -m pytest tests

Sorting with ties left open lets the computer's processor pick the order. On
Dec 22, 2026 that changed 120 grades between two builds of the same data.
"""
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import production as P  # noqa: E402
import valuation as V  # noqa: E402

DEALS = pd.DataFrame(
    [("a", 2019, "CB", 9.0, 3.0), ("a", 2021, "S", 2.0, 2.0), ("a", 2021, "CB", 1.0, 1.0),
     ("b", 2021, "LB", 1.0, 1.0), ("b", 2021, "ED", 1.0, 1.0),
     ("c", 2020, "LG", 5.0, 5.0)],
    columns=["gsis_id", "year_signed", "position", "value", "apy"])


def test_row_order_never_changes_a_position():
    want = P.position_on(DEALS)
    for seed in range(20):
        assert P.position_on(DEALS.sample(frac=1, random_state=seed)) == want


def test_two_positions_in_one_year():
    a = P.position_on(DEALS)["a"]
    assert P.pos_for(a, 2020, "FS") == "CB"  # only the 2019 deal counts yet
    assert P.pos_for(a, 2021, "CB") == "CB"  # the roster settles it
    assert P.pos_for(a, 2021, "FS") == "S"
    assert P.pos_for(a, 2021, "WR") == "S"   # it can't, so the bigger deal does
    assert P.pos_for(a, 2023) == "S"
    assert P.pos_for(None, 2021) is None


def test_roster_never_overrides_a_single_contract():
    assert P.pos_for(P.position_on(DEALS)["c"], 2021, "T") == "LG"


def test_last_digit_noise_never_moves_a_price():
    v = np.array([1.0, 1.1, 1.1, 1.1, 2.0])
    w = np.array([0.1, 0.9, 0.2, 0.5, 0.4])
    noisy = v + np.array([0, 2e-16, -2e-16, 0, 0])
    qs = np.linspace(0.05, 0.95, 19)
    assert np.allclose(V.wquantile(v, w, qs), V.wquantile(noisy, w, qs), atol=1e-12)


def test_every_one_column_sort_keeps_ties_in_order():
    loose = []
    for name in sorted(os.listdir(os.path.join(HERE, "..", "pipeline"))):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(HERE, "..", "pipeline", name)) as f:
            for i, line in enumerate(f, 1):
                one = re.search(r"\.sort_values\((?!\[)|np\.argsort\(", line)
                if one and 'kind="stable"' not in line:
                    loose.append(f"{name}:{i}")
    assert not loose, f'add kind="stable" to: {", ".join(loose)}'
