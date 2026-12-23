"""The "Players like him" list shows the closest recent signers by age and production.

It used to be the deals behind the price, which count an extension 15% beside an
open-market deal. So Puka Nacua (production 98) was shown beside Romeo Doubs (80),
and Jaxon Smith-Njigba (97) was missing."""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import offseason as O  # noqa: E402


def pool(*rows):
    cols = ["player", "age", "prod_pct", "deal_type", "year_signed", "apy_pct", "position"]
    d = pd.DataFrame([list(r) + ["WR"] * (len(cols) - len(r)) for r in rows], columns=cols)
    return d.assign(gsis_id=d.player, deal_id=d.player + d.year_signed.astype(str))


STAR = ("Star extension", 24.5, 97.0, "rookie_ext", 2026, 14.0)
MARKET = ("Open market", 26.4, 80.0, "free_agent", 2026, 5.6)


def names(p, **k):
    return list(O.closest_players("WR", 26.3, 98.0, p, 2027, **k).player)


def test_a_star_on_an_extension_beats_a_distant_open_market_deal():
    assert names(pool(MARKET, STAR))[0] == "Star extension"


def test_pay_never_changes_the_list():
    rich = pool(MARKET, STAR)
    assert names(rich) == names(rich.assign(apy_pct=[50.0, 0.1]))


def test_only_his_position_and_the_last_four_league_years():
    p = pool(STAR, ("Too old", 26.3, 98.0, "re_sign", 2023, 9.0), ("Later", 26.3, 98.0, "re_sign", 2028, 9.0),
             ("Corner", 26.3, 98.0, "re_sign", 2026, 9.0, "CB"))
    assert names(p) == ["Star extension"]


def test_each_player_once_and_never_himself():
    p = pool(STAR, STAR[:4] + (2025, 9.0), ("Himself", 26.3, 98.0, "re_sign", 2026, 9.0))
    assert names(p, exclude=["Himself"]) == ["Star extension"]


def test_distant_players_drop_off_once_three_are_shown():
    near = [(f"Near {i}", 26.0, 96.0, "re_sign", 2026, 9.0) for i in range(3)]
    far = ("Far", 26.0, 60.0, "re_sign", 2026, 9.0)
    assert "Far" not in names(pool(*near, far))
    assert "Far" in names(pool(*near[:2], far))
