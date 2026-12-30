"""The home page's Newest deals list: ungraded veteran deals sit in date order with the graded ones."""
import csv
import json
import os
import re
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import players as PL  # noqa: E402
import render as R  # noqa: E402

OCONNELL = "10959-2026-raiders"


def deal(deal_id, player, team, apy, status="GRADED", **kw):
    ok = status == "GRADED"
    return {"deal_id": deal_id, "otc_id": deal_id.split("-")[0], "player": player, "team": team, "team_now": team, "position": "QB",
            "year_signed": 2026, "years": 3.0, "apy": apy, "status": status, "is_new": False,
            "player_grade": "B" if ok else None, "team_grade": "C" if ok else None, "verdict": "Fair deal" if ok else None, **kw}


GRADED = [deal("12190-2026-colts", "Spencer Shrader", "Colts", 5.2), deal("1-2026-lions", "Sam LaPorta", "Lions", 19.0)]
THIN = deal(OCONNELL, "Aidan O'Connell", "Raiders", 6.667, "THIN")


@pytest.fixture
def newest(tmp_path, monkeypatch):
    """Render the list from made-up deals without touching the real first-seen file."""
    def run(deals, dates=None, seen=None):
        monkeypatch.setattr(R, "FIRST_SEEN", str(tmp_path / "seen.json"))
        (tmp_path / "seen.json").write_text(json.dumps(seen or {"x-2020-y": "2020-03-01"}))
        if dates is not None:
            monkeypatch.setattr(R, "SIGNING_DATES", str(tmp_path / "dates.csv"))
            pd.DataFrame(dates, columns=["player", "team", "year", "date"]).to_csv(tmp_path / "dates.csv", index=False)
        c = pd.DataFrame(deals)
        monkeypatch.setattr(PL, "PAGE_OF", {d: (f"/players/{d}/", 2) for d in c.deal_id})
        g = c[c.status == "GRADED"]
        html = R.recent_deals(g, {d: f"/contracts/{d}/" for d in g.deal_id}, c[c.status.isin(R.UNGRADED)])
        return {re.search(r"<b>(.*?)</b>", a)[1].replace("&#x27;", "'"): a for a in re.findall(r'<a class="deal-row".*?</a>', html)}
    return run


def test_oconnell_sits_between_a_dec_29_and_a_dec_11_deal(newest):
    rows = newest(GRADED + [THIN], [("Spencer Shrader", "Colts", 2026, "2026-12-29"), ("Aidan O'Connell", "Raiders", 2026, "2026-12-23"),
                                    ("Sam LaPorta", "Lions", 2026, "2026-12-11")])
    assert list(rows) == ["Spencer Shrader", "Aidan O'Connell", "Sam LaPorta"]


def test_verified_dates_put_oconnell_first(newest):
    # Shrader signed Dec 19 (data/signing_dates.csv); Dec 29 was only the day a build first saw his deal.
    rows = newest(GRADED + [THIN])
    assert list(rows) == ["Aidan O'Connell", "Spencer Shrader", "Sam LaPorta"]
    assert [re.search(r"Dec \d+", r)[0] for r in rows.values()] == ["Dec 23", "Dec 19", "Dec 11"]


def test_ungraded_row_gives_the_reason_and_no_grade(newest):
    rows = newest(GRADED + [THIN])
    row = rows["Aidan O'Connell"]
    assert f'href="/players/{OCONNELL}/"' in row and PL.STATUS_NOTE["THIN"] in row
    assert "stamp" not in row and "chip" not in row and "None" not in row and "nan" not in row
    assert 'href="/contracts/12190-2026-colts/"' in rows["Spencer Shrader"] and rows["Spencer Shrader"].count("stamp sm") == 2


def test_only_new_veteran_deals_join(newest):
    skip = [deal(f"{i}-2026-jets", s, "Jets", 9.0, s) for i, s in enumerate(["ROOKIE", "MINIMUM", "TAG", "TENDER", "OPTION"], 50)]
    small = deal("60-2026-jets", "Small", "Jets", 1.5, "NO_DATA")
    old = deal("61-2025-jets", "Old", "Jets", 9.0, "THIN", year_signed=2025)
    assert list(newest(GRADED + [THIN, small, old] + skip)) == ["Aidan O'Connell", "Spencer Shrader", "Sam LaPorta"]


def test_a_spring_deal_is_not_news(newest):
    spring = deal("2952-2026-rams", "Aaron Donald", "Rams", 20.0, "NO_DATA")
    seen = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "first_seen.json")))
    assert list(newest(GRADED + [THIN, spring], seen=seen))[-1] == "Aaron Donald"


def test_signing_dates_are_unique_and_sourced():
    rows = list(csv.DictReader(open(R.SIGNING_DATES)))
    assert len({(r["player"], r["team"], r["year"]) for r in rows}) == len(rows)
    assert all(re.fullmatch(r"\d{4}-\d\d-\d\d", r["date"]) and r["source"].startswith("https://") for r in rows)
