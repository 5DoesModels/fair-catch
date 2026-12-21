"""Our own value and verdict.

    python -m pytest tests
"""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import own_value as OV  # noqa: E402


def test_older_and_hurt_players_give_back_less():
    young = OV.share(25, 1.0, True)
    assert young > OV.share(28, 1.0, True) > OV.share(32, 1.0, True)
    assert OV.share(28, 1.0, False) > OV.share(28, 0.7, False)
    assert OV.SHARE_LIMITS[0] <= OV.share(40, 0.2, False)
    assert OV.share(20, 1.0, True) <= OV.SHARE_LIMITS[1]


def test_verdict_cut_points():
    assert [OV.verdict(r)[0] for r in (0.8, 0.9, 1.0, 1.1, 1.2, 1.25, 1.26, 3)] == [
        "good", "good", "worth", "worth", "risky", "risky", "bad", "bad"]


def test_market_price_never_changes_what_we_would_pay():
    a = OV.judge(10, 20, 320, 26, 0.95, True)
    b = OV.judge(10, 60, 320, 26, 0.95, True)
    assert a["value"] == pytest.approx(b["value"])
    assert a["key"] == "good" and b["key"] == "bad"


def test_small_deals_get_no_verdict():
    assert OV.judge(OV.FIT["min_pct"] - 0.01, 5, 320, 26, 1.0, True) is None


def test_better_verdicts_paid_off_more_often():
    odds = [OV.odds(k)[0] for k in ("good", "worth", "risky", "bad")]
    assert odds == sorted(odds, reverse=True)
    assert sum(o["n"] for o in OV.FIT["odds"].values()) == OV.FIT["tested"]
    assert OV.FIT["miss_ours"] < OV.FIT["miss_going_rate"]


def test_the_test_never_looks_ahead():
    """Changing how the newest deals turned out can't change the verdicts."""
    import fit_value as F
    d = pd.DataFrame([dict(year=y, age=24 + i % 9, availability=0.8 + (i % 3) / 10, first=i % 2 == 0,
                           rate=5 + i % 5, price=6.0, gave=5.0 - (i % 9) / 3) for y in range(2017, 2023) for i in range(20)])
    changed = d.assign(gave=d.gave.where(d.year < 2021, 0.0))
    assert list(F.test(d).key) == list(F.test(changed).key)
