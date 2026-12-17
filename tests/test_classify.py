"""Contract-event rules: tenders, offer sheets and superseded rows.

    python -m pytest tests
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import valuation as V  # noqa: E402

VAN_DEMARK_HISTORY = [
    {"team": "Colts", "contract_type": "UDFA", "status": "Terminated", "year_signed": 2022.0, "yrs": 3.0, "apy": 0.853333},
    {"team": "Bills", "contract_type": "Practice", "status": "Expired", "year_signed": 2022.0, "yrs": 1.0, "apy": 0.207},
    {"team": "Bills", "contract_type": "SFA", "status": "Expired", "year_signed": 2023.0, "yrs": 2.0, "apy": 0.837},
    {"team": "Bills", "contract_type": "ERFA", "status": "Expired", "year_signed": 2025.0, "yrs": 1.0, "apy": 1.03},
    {"team": "Vikings", "contract_type": "RFA", "status": "Active", "year_signed": 2026.0, "yrs": 1.0, "apy": 4.27},
]


def row(team, year, apy, years=1.0, active=False, hist=VAN_DEMARK_HISTORY):
    return pd.Series({"team": team, "year_signed": year, "apy": apy, "years": years,
                      "is_active": active, "contract_history": hist})


def test_offer_sheet_with_new_team_is_a_real_deal():
    # Vikings offer sheet the Bills declined to match: graded like a free agent signing
    assert V.classify(row("Vikings", 2026, 4.27, active=True))[1] == "free_agent"


def test_unsigned_tender_replaced_by_offer_sheet_is_dropped():
    # The Bills' $3.52M tender never became his contract
    assert V.classify(row("Bills", 2026, 3.52))[1] == "superseded"
    contracts = pd.DataFrame([row("Vikings", 2026, 4.27, active=True), row("Bills", 2026, 3.52)])
    kept = V.drop_superseded(contracts)
    assert list(kept.team) == ["Vikings"]


def test_tender_with_own_team_is_still_a_tender():
    hist = VAN_DEMARK_HISTORY[:4] + [{"team": "Bills", "contract_type": "RFA", "status": "Active",
                                      "year_signed": 2026.0, "yrs": 1.0, "apy": 3.52}]
    assert V.classify(row("Bills", 2026, 3.52, active=True, hist=hist))[1] == "tender"


def test_tender_moved_by_waiver_claim_is_still_a_tender():
    hist = [{"team": "Bears", "contract_type": "SFA", "status": "Expired", "year_signed": 2024.0, "yrs": 2.0, "apy": 0.9},
            {"team": "Lions", "contract_type": "RFA", "status": "Active", "year_signed": 2026.0, "yrs": 1.0, "apy": 3.52}]
    assert V.classify(row("Lions", 2026, 3.52, active=True, hist=hist))[1] == "tender"
