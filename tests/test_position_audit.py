"""Wrong positions are corrected from depth charts, rosters and snap counts, and nothing else moves."""
import inspect
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import build  # noqa: E402
import position_audit as A  # noqa: E402

TE, NONE = ({("TE",): 17}, "TE", "TE"), (None, None, None)


def test_higgins_is_a_tight_end():
    assert A.right_position("WR", TE, TE) == "TE"
    assert A.right_position("TE", TE, TE) is None
    f = pd.read_csv(A.FIXES)
    assert set(f[f.player == "Elijah Higgins"].position) == {"TE"}


def test_a_player_who_signed_to_switch_keeps_the_new_position():
    # Onwenu: right guard one year, right tackle the next
    assert A.right_position("RT", ({("RG",): 17}, "G", "G"), ({("RT",): 15}, "T", "T")) is None
    assert A.right_position("WR", TE, NONE) is None  # the season he signed for hasn't begun


def test_one_source_is_not_enough():
    assert A.right_position("WR", (None, "TE", "TE"), (None, "TE", "TE")) is None  # no depth chart
    assert A.right_position("WR", TE, ({("TE",): 17}, "TE", "WR")) is None         # snap counts agree with the listing


def test_sides_of_the_line_are_not_swapped():
    left = ({("LG",): 17}, "G", "G")
    assert A.right_position("RG", left, left) is None


def test_one_id_shared_by_two_men_is_skipped_and_hill_is_left_alone():
    c = pd.DataFrame({"gsis_id": ["1", "1", "2", "00-0033357"], "otc_id": [1, 2, 3, 4], "player": list("aabh"),
                      "year_signed": [2021] * 4, "position": ["WR"] * 4})
    seen = {y: {g: TE[0] for g in c.gsis_id} for y in (2020, 2021)}
    labels = {y: {g: "TE" for g in c.gsis_id} for y in (2020, 2021)}
    assert list(A.audit(c, seen, labels, labels).player) == ["b"]


FIXES = pd.DataFrame({"gsis_id": ["1", "2"], "year": [2024, 2024], "listed": ["WR", "C"], "position": ["TE", "LG"], "moved_to_listed": [None, 2025]})


def test_a_deal_is_graded_where_he_played_when_he_signed():
    c = pd.DataFrame({"gsis_id": ["1", "2"], "year_signed": [2024, 2024], "position": ["WR", "C"], "value": 1.0, "apy": 1.0})
    assert list(A.today(c, FIXES).position) == ["TE", "C"]  # he's a center now
    signed, history = A.at_signing(c, FIXES)
    assert list(signed.position) == ["TE", "LG"]
    assert history[history.gsis_id == "2"][["year_signed", "position"]].values.tolist() == [[2024, "LG"], [2025, "C"]]


def test_a_fix_steps_aside_once_the_contract_data_changes():
    c = pd.DataFrame({"gsis_id": ["1"], "year_signed": [2024], "position": ["FB"]})
    assert list(A.today(c, FIXES).position) == ["FB"]


def test_locked_forecasts_read_the_original_positions():
    assert "position_audit" not in inspect.getsource(build.read)
