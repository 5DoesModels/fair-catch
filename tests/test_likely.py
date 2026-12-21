"""Likely price and next year's cap.

    python -m pytest tests
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import likely as LK  # noqa: E402
import valuation as V  # noqa: E402

ENTRY = {"projections": [{"apy": 27}, {"apy": 30}], "also": [{"text": "up to $40M"}]}


def test_likely_is_halfway_to_the_average_projection():
    assert LK.price(27.5, ENTRY) == pytest.approx(28.0)


def test_no_projection_means_no_likely_price():
    assert LK.price(20, None) is None
    assert LK.price(20, {"projections": [], "also": ENTRY["also"]}) is None


def test_headline_fair_takes_the_better_offer():
    x = {"stay": (7, 8.6, 10), "free_agent": (4, 6, 8)}
    fair, path = LK.headline_fair(x, 320)
    assert path == "stay" and fair == pytest.approx(27.52)
    assert LK.headline_fair({"free_agent": (4, 6, 8)}, 320)[1] == "free_agent"


def test_read_says_which_side_it_favors():
    assert LK.read(33, 30)[0] == "Favors the player"
    assert LK.read(27, 30)[0] == "Favors the team"
    assert LK.read(30.5, 30)[0] == "About fair"


def test_cap_uses_the_official_number_first(monkeypatch):
    assert V.cap_for(2026) == 301.2
    assert V.cap_for(2027) == 320.0
    assert V.cap_for(2028) > 320.0
    monkeypatch.setitem(V.CAP, 2027, 322.0)
    assert V.cap_for(2027) == 322.0


def test_projection_file_is_complete():
    d = LK.load(2027)
    assert d["class"] == 2027 and d["players"]
    for e in d["players"].values():
        assert e["projections"], e["player"]
        for p in e["projections"] + e["also"]:
            assert p["url"].startswith("https://") and p["name"] and p["date"] >= "2026-09-01"
        assert all(p["apy"] > 0 for p in e["projections"])
