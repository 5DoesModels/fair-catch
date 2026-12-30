"""Wins above replacement.

    python -m pytest tests
"""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import war as W  # noqa: E402


def test_missed_games_count_once(monkeypatch):
    """Two players equally good per game: half the games is half the wins, not less."""
    monkeypatch.setattr(W, "value_curves", lambda c: {"QB": ([0, 30, 100], [0, 1, 15])})
    prod = pd.DataFrame([
        dict(gsis_id="full", season=2024, position="QB", games=16, season_games=16, rate_pct=90.0, production_pct=90.0),
        dict(gsis_id="half", season=2024, position="QB", games=8, season_games=16, rate_pct=90.0, production_pct=55.0),
        dict(gsis_id="no rate", season=2024, position="QB", games=16, season_games=16, rate_pct=None, production_pct=90.0),
        dict(gsis_id="fill-in", season=2024, position="QB", games=16, season_games=16, rate_pct=20.0, production_pct=20.0)])
    war = W.war_lookup(W.season_war(prod, None)[0])
    assert war["half", 2024] == pytest.approx(war["full", 2024] / 2)
    assert war["no rate", 2024] == pytest.approx(war["full", 2024])
    assert war["fill-in", 2024] == 0
    assert sum(war.values()) == pytest.approx(W.TEAMS * (16 / 2 - W.REPLACEMENT_WINS * 16 / 17))
