"""The locked lower-priced contract correction."""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import candidate as C  # noqa: E402


def test_the_locked_numbers_have_not_changed():
    with open(C.PATH, "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == "bdf581a4065a8bd70b231a79f36f5c1b5da4fa02ab9630f8fad4b9b08b020534"


def deals(lean, n=400):
    """Deals that sign at `lean` times our price when it's under 1% of the cap, and near it otherwise."""
    rng = np.random.default_rng(1)
    mid = rng.choice([0.5, 5.0], n)
    noise = np.exp(rng.normal(0, 0.05, n))
    return pd.DataFrame({"gsis_id": [str(i // 2) for i in range(n)], "year_signed": 2024 + np.arange(n) % 4,
                         "fair_mid": mid, "apy_pct": mid * noise * np.where(mid < 1, lean, 1.0)})


def test_the_recipe_never_uses_the_year_it_predicts():
    d = deals(0.8)
    changed = d.assign(apy_pct=d.apy_pct.where(d.year_signed < 2027, 99.0))
    assert C.shifts(d, 2027, [0, 1, 40], 3, 50) == C.shifts(changed, 2027, [0, 1, 40], 3, 50)
    assert C.shifts(d, 2027, [0, 1, 40], 3, 0)[0] == pytest.approx(np.log(0.8), abs=0.02)


def test_the_pass_rule():
    f = json.load(open(C.PATH))
    assert C.score(deals(float(np.exp(f["shifts"][0]))), f)["passes"]
    worse = C.score(deals(1.2), f)
    assert worse["change"] > 0 and not worse["passes"]
