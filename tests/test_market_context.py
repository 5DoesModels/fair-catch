"""Market context on a player's page: clearly apart from the grades, and never part of them."""
import os
import re
import sys
from types import SimpleNamespace as Row

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import players as PL  # noqa: E402

HIM = "10959-2026-raiders"
ROWS = {HIM: Row(deal_id=HIM, player="Aidan O'Connell", team="Raiders", year_signed=2026, years=3.0, value=20.0, apy=20 / 3)}
for d in PL.CONTEXT[HIM]["deals"]:
    otc, year, team = d["deal_id"].split("-")
    ROWS[d["deal_id"]] = Row(deal_id=d["deal_id"], player=f"QB {otc}", team=team, year_signed=int(year), years=2.0, value=d["value"], apy=d["value"] / 2)


def test_it_says_it_is_not_a_grade_and_shows_none():
    html = PL.market_context(HIM, ROWS, {})
    assert "Market context, not a grade." in html and html.count("<tr>") == 1 + len(ROWS)
    assert not re.search(r'class="(stamp|grade|chip)', html)


def test_older_deals_are_restated_in_his_years_cap():
    html = PL.market_context(HIM, ROWS, {})
    assert re.search(r"QB 4804.*?\$6\.2M.*?\$6\.7M", html, re.S)  # $6.25M under 2025's cap


def test_it_goes_away_once_he_is_graded():
    assert PL.market_context(HIM, ROWS, {HIM: "/deals/x/"}) == "" and PL.market_context("1-2026-jets", ROWS, {}) == ""


def test_a_total_that_no_longer_matches_its_report_stops_the_build():
    d = PL.CONTEXT[HIM]["deals"][0]["deal_id"]
    with pytest.raises(ValueError):
        PL.market_context(HIM, {**ROWS, d: Row(**{**vars(ROWS[d]), "value": 99.0})}, {})


def test_every_comparison_has_one_source():
    deals = PL.CONTEXT[HIM]["deals"]
    assert len({d["deal_id"] for d in deals}) == len(deals) and all(d["source"].startswith("https://") for d in deals)
