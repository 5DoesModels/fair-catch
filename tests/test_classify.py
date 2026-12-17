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


SIMMONS_HISTORY = [
    {"team": "Titans", "contract_type": "Extension", "year_signed": 2023.0, "yrs": 4.0, "apy": 23.5},
    {"team": "Titans", "contract_type": "Extension", "status": "Traded", "year_signed": 2026.0, "yrs": 3.0, "apy": 35.276},
    {"team": "Bears", "contract_type": "Extension", "status": "Active", "year_signed": 2026.0, "yrs": 3.0, "apy": 35.276},
]


def test_trade_does_not_change_a_deals_id():
    # Over The Cap relabels a traded player's deal "CHI/TEN" (or "TEN/CHI"); the id stays the signing team's
    before = V.deal_key(7810, 2026, "Titans", row("Titans", 2026, 35.276, 3.0, True, SIMMONS_HISTORY))
    for code in ("CHI/TEN", "TEN/CHI"):
        r = row(code, 2026, 35.276, 3.0, True, SIMMONS_HISTORY)
        assert V.deal_key(7810, 2026, code, r) == before == "7810-2026-titans"
        assert V.team_now(r) == "Bears"


def test_second_listing_after_trade_maps_to_signing_team():
    # Dexter Lawrence's 2023 Giants deal, listed again under the Bengals after his trade
    hist = [{"team": "Giants", "contract_type": "Extension", "year_signed": 2023.0, "yrs": 4.0, "apy": 22.5},
            {"team": "Bengals", "contract_type": "Extension", "year_signed": 2026.0, "yrs": 1.0, "apy": 28.0}]
    assert V.deal_key(7808, 2023, "Bengals", row("Bengals", 2023, 22.5, 4.0, False, hist)) == "7808-2023-giants"
    assert V.deal_key(7808, 2026, "Bengals", row("Bengals", 2026, 28.0, 1.0, True, hist)) == "7808-2026-bengals"


def test_deal_carried_to_the_trade_year_is_not_a_new_deal():
    # Amani Hooker's 2025 Titans extension, listed again as a 2026 Bills deal after his trade
    hist = [{"team": "Titans", "contract_type": "Extension", "status": "Traded", "year_signed": 2025.0, "yrs": 3.0, "apy": 13.5},
            {"team": "Bills", "contract_type": "Extension", "status": "Active", "year_signed": 2026.0, "yrs": 3.0, "apy": 13.5}]
    bills = row("Bills", 2026, 13.5, 3.0, True, hist)
    assert V.signing_year(bills) == 2025
    assert V.team_now(row("Titans", 2025, 13.5, 3.0, False, hist)) == "Bills"

