"""Forecasts saved before a deal is listed."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import candidate as C  # noqa: E402
import forecast as F  # noqa: E402

LOCKED = {"test_year": 2027, "locked": "2026-12-23"}


def rows(*prices):
    return pd.DataFrame({"gsis_id": [f"p{i}" for i in range(len(prices))], "kind": "re_sign", "term": 2, "price": prices, "corrected": prices})


def test_a_stand_in_knows_nothing_about_the_new_deal():
    old = {"year_signed": 2024, "apy": 5.0}
    c = pd.DataFrame({"gsis_id": ["waiting", "signed", "signed", "retired", "long"], "year_signed": [2024, 2024, 2027, 2015, 2020],
                      "is_active": [True, False, True, False, True], "apy": 5.0, "value": 10.0, "years": 2.0, "guaranteed": 1.0,
                      "season_history": None, "contract_history": [[old, {"year_signed": 2027, "apy": 9.0}], [old], [old], None, None]})
    d = F.next_deals(c, 2027).set_index("gsis_id")
    assert sorted(d.index) == ["long", "waiting"]
    assert d.loc["waiting", "contract_history"] == [old]
    assert (d.year_signed == 2027).all() and (d.apy < 0.01).all()


def test_forecasts_are_kept_and_checked(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "RECEIPTS", str(tmp_path / "receipts"))
    (tmp_path / "contracts.parquet").write_bytes(b"data")
    to = str(tmp_path / "private")

    def run(day, prices):
        monkeypatch.setattr(F, "make", lambda *a: (prices, prices[["gsis_id"]], prices, {}))
        F.save(str(tmp_path), to, day, LOCKED)

    run("2027-01-10", rows(1.0, 2.0))
    run("2027-02-10", rows(1.0, 3.0))
    run("2027-03-10", rows(1.0, 3.0))
    kept = C.saved(to, 2027)
    assert list(zip(kept.gsis_id, kept.price, kept.made)) == [("p0", 1.0, "2027-01-10"), ("p1", 2.0, "2027-01-10"), ("p1", 3.0, "2027-02-10")]

    deals = pd.DataFrame({"gsis_id": ["p1", "never saved"], "deal_type": "re_sign", "term": 2.0, "fair_mid": 9.0, "apy_pct": 4.0})
    assert C.beforehand(deals, kept).fair_mid.tolist() == [3.0]

    with pytest.raises(SystemExit, match="never replaced"):
        run("2027-02-10", rows(5.0))
    (tmp_path / "private" / "2027" / "2027-01-10" / "prices.csv.gz").write_bytes(b"edited")
    with pytest.raises(SystemExit, match="has changed"):
        C.saved(to, 2027)
