"""Deals entered by hand from news reports (data/reported_deals.csv)."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import valuation as V  # noqa: E402

ROOKIE = {"gsis_id": "g1", "player": "A", "team": "Raiders", "is_active": True, "year_signed": 2023, "years": 4.0, "value": 4.3,
          "apy": 1.087, "guaranteed": 0.5, "contract_history": [
              {"team": "Raiders", "contract_type": "Drafted", "status": "Active", "year_signed": 2023.0, "yrs": 4.0, "apy": 1.087}]}
REPORTED = pd.DataFrame([{"gsis_id": "g1", "player": "A", "team": "Raiders", "year": 2026, "years": 3, "value": 20.0, "guaranteed_reported": 12.0}])


def test_reported_deal_is_added_without_a_full_guarantee():
    got = V.add_reported(pd.DataFrame([ROOKIE]), REPORTED)
    new = got.iloc[-1]
    assert len(got) == 2 and new.value == 20 and round(new.apy, 3) == 6.667
    assert pd.isna(new.guaranteed) and new.gtd_reported == 12 and pd.isna(got.iloc[0].gtd_reported)
    assert V.classify(new)[1] == "rookie_ext"


def test_reported_deal_steps_aside_for_the_real_record():
    real = {**ROOKIE, "year_signed": 2026, "years": 3.0, "value": 19.5, "apy": 6.5}
    assert list(V.add_reported(pd.DataFrame([ROOKIE, real]), REPORTED).value) == [4.3, 19.5]


def test_reported_deal_never_prices_another():
    c = pd.DataFrame([{"deal_type": "rookie_ext", "is_minimum": False, "age": 28.0, "prod_pct": 50.0, "gtd_reported": g} for g in (None, 12.0)])
    assert list(V.comp_pool(c).index) == [0]


def test_unknown_player_stops_the_build():
    with pytest.raises(ValueError):
        V.add_reported(pd.DataFrame([ROOKIE]), REPORTED.assign(gsis_id="nope"))
