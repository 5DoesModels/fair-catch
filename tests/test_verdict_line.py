"""The sentence under a contract's name has to agree with its price and verdict."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import render  # noqa: E402
import valuation as V  # noqa: E402


def deal(ratio, money, p=0.0, t=0.0, team="Chiefs"):
    return SimpleNamespace(money_ratio=ratio, money_score=money, p_struct=p, t_struct=t, team=team,
                           verdict=V.verdict(money + 0.5 * (p - t)))


def test_market_price_with_team_terms_credits_the_terms():
    r = deal(0.98, 48, p=-15, t=15)
    assert r.verdict == "TEAM-FRIENDLY"
    assert render.verdict_line(r) == "Close to market price, but the terms favor the Chiefs."


def test_terms_that_favor_the_player():
    assert render.verdict_line(deal(1.02, 52, p=15, t=-15)).endswith("the terms favor his side.")


def test_price_and_terms_that_agree():
    assert render.verdict_line(deal(0.85, 38, p=-10, t=10)) == "The price leans toward the Chiefs, and the terms push it further."


def test_fair_only_because_the_terms_even_it_out():
    assert render.verdict_line(deal(0.7, 30, p=10, t=-10)) == "The price favors the Chiefs, but the terms even it out."
    assert render.verdict_line(deal(1.4, 70, p=-10, t=10)) == "The price favors his side, but the terms even it out."


def test_fair_but_well_off_the_middle_says_so():
    assert "above the middle" in render.verdict_line(deal(1.2, 62))
    assert "below the middle" in render.verdict_line(deal(0.8, 38))


@pytest.mark.parametrize("ratio,money", [(2.0, 92), (1.4, 72), (1.0, 50), (0.7, 25), (0.4, 8)])
def test_price_alone_keeps_the_plain_line(ratio, money):
    r = deal(ratio, money)
    assert render.verdict_line(r) == render.VERDICT_LINE[r.verdict]


def test_traded_player_does_not_name_a_team():
    assert "the team" in render.verdict_line(deal(0.98, 48, p=-15, t=15, team="Colts/Chiefs"))
