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
    assert OV.share(25, 1.0, True, 1.0) > OV.share(28, 1.0, True, 1.0) > OV.share(32, 1.0, True, 1.0)
    assert OV.share(28, 1.0, False, 1.0) > OV.share(28, 0.7, False, 1.0)
    assert OV.share(28, 1.0, False, 1.0) > OV.share(28, 1.0, False, 0.5)


def test_verdict_cut_points():
    assert [OV.verdict(p)[0] for p in (0.9, 0.65, 0.64, 0.5, 0.49, 0.4, 0.39, 0)] == [
        "good", "good", "worth", "worth", "risky", "risky", "bad", "bad"]


def test_a_higher_price_is_less_likely_to_pay_off():
    who = (27, 0.9, True, 0.9)
    assert OV.chance(0.7, *who) > OV.chance(1.0, *who) > OV.chance(1.5, *who)


def test_market_price_never_changes_what_we_would_pay():
    a = OV.judge(10, 15, 320, 26, 0.95, True, 1.0)
    b = OV.judge(10, 60, 320, 26, 0.95, True, 1.0)
    assert a["value"] == pytest.approx(b["value"])
    assert a["key"] == "good" and b["key"] == "bad"


def test_small_deals_get_no_verdict():
    assert OV.judge(OV.FIT["min_pct"] - 0.01, 5, 320, 26, 1.0, True, 1.0) is None


def test_better_verdicts_paid_off_more_often():
    odds = [OV.odds(k)[0] for k in ("good", "worth", "risky", "bad")]
    assert odds == sorted(odds, reverse=True)
    assert sum(o["n"] for o in OV.FIT["odds"].values()) == OV.FIT["tested"]
    assert OV.hit_rate()[0] > 0.6
    assert OV.FIT["miss_ours"] < OV.FIT["miss_going_rate"]


def test_the_test_never_looks_ahead():
    """Changing how the newest deals turned out can't change the verdicts."""
    import fit_value as F
    d = pd.DataFrame([dict(year=y, age=24 + i % 9, availability=0.8 + (i % 3) / 10, first=i % 2 == 0, played=0.6 + (i % 5) / 10,
                           rate=5 + i % 5, price=6.0, gave=5.0 - (i % 9) / 3) for y in range(2017, 2023) for i in range(20)])
    changed = d.assign(gave=d.gave.where(d.year < 2020, 0.0))
    assert list(F.test(d).key) == list(F.test(changed).key)


def test_the_unsigned_test_is_reported_on_its_own():
    right, no, n = OV.unsigned()
    odds = OV.FIT["unsigned"]["odds"]
    assert n == sum(odds[k]["n"] for k in ("good", "worth", "bad")) == OV.FIT["unsigned"]["sided"]
    assert no < right < OV.hit_rate()[0]
    assert 0.5 < OV.always_no() < OV.hit_rate()[0]


def test_close_call_names_the_price_that_changes_the_verdict():
    who, close = (27, 0.9, True, 0.9), 0
    for i in range(60, 160):
        x = i / 100
        now = OV.verdict(OV.chance(x, *who))[1]
        near = {OV.verdict(OV.chance(x * m, *who))[1] for m in (1.0499, 1 / 1.0499)}
        got = OV.close_call(x, *who)
        assert (got is not None) == (near != {now})
        if got:
            close += 1
            other, k = got
            step = 1.0001 if k > 1 else 1 / 1.0001
            assert OV.verdict(OV.chance(x * k * step, *who))[1] == other != now
    assert 0 < close < 60
