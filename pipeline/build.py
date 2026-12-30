"""Run the whole Fair Catch pipeline and build the website.

    python pipeline/build.py --fetch --cache cache --out site/public

Writes:
  deals.parquet           every analysed contract with grades (for checking)
  <out>/                  the static website, ready for Cloudflare
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import fetch  # noqa: E402
import position_audit  # noqa: E402
import production  # noqa: E402
import render  # noqa: E402
import valuation  # noqa: E402


REPORTED = os.path.join(os.path.dirname(__file__), "..", "data", "reported_deals.csv")
NAME_FIX = {"Matt Stafford": "Matthew Stafford"}


def read(cache):
    """The downloaded contracts, cleaned, with the player list."""
    contracts = pd.read_parquet(os.path.join(cache, "contracts.parquet"))
    # One spelling per player: "Michael Pittman, Jr." and "Michael Pittman Jr."
    # are the same man, and he is better known by his full first name.
    contracts["player"] = (contracts.player.str.replace(r",\s*(Jr\.|Sr\.|II|III|IV)$", r" \1", regex=True)
                           .replace(NAME_FIX))
    # Two-team codes after a trade: current team last ("IND/KC" for Josh Downs).
    contracts["team"] = contracts.apply(valuation.current_last, axis=1)
    contracts = valuation.drop_superseded(contracts)
    return contracts, pd.read_parquet(os.path.join(cache, "players.parquet"))


def measure(cache, contracts, players, history=None):
    """Every contract with what he brought into it, and the production table.
    history: the contracts that say where he played each season, when that differs."""
    seasons = range(fetch.FIRST_SEASON, fetch.LAST_SEASON + 1)
    ap = os.path.join(os.path.dirname(__file__), "..", "data", "all_pro.csv")
    prod = production.build(cache, contracts if history is None else history, seasons, ap)
    return valuation.prepare(contracts, players, prod), prod


def analyse(cache):
    contracts, players = read(cache)
    # Only here, not in read(): the locked 2027 forecasts use read() and stay as they were.
    contracts = valuation.add_reported(contracts, pd.read_csv(REPORTED))
    contracts = position_audit.today(contracts)
    signed, history = position_audit.at_signing(contracts)
    c, prod = measure(cache, signed, players, history)
    growth = valuation.market_growth(c)
    res = valuation.run(c, growth=growth)
    for col in ["status", "money_z", "money_ratio", "money_score", "player_score", "team_score", "player_grade",
                "team_grade", "verdict", "n_comps", "gtd_pct_rank", "cash_pct_rank",
                "flex_pct_rank", "p_struct", "t_struct", "net"]:
        c[col] = c.deal_id.map(lambda d: res.get(d, {}).get(col))
    for k in ["apy_pct_lo", "apy_pct_mid", "apy_pct_hi", "n_eff", "spread"]:
        c["fair_" + k] = c.deal_id.map(lambda d: res.get(d, {}).get("fair", {}).get(k))
    for k in ["gtd_share", "years", "cash3_share"]:
        c["fair_" + k] = c.deal_id.map(lambda d: res.get(d, {}).get("fair", {}).get(k))
    c["comps"] = c.deal_id.map(lambda d: res.get(d, {}).get("comps"))
    return c, prod, res, players, growth, contracts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--out", default="site/public")
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    os.environ["FC_CACHE"] = a.cache
    if a.fetch:
        fetch.main(a.cache)
    c, prod, res, players, growth, contracts = analyse(a.cache)
    keep = [x for x in c.columns if x not in ("season_history", "contract_history", "comps", "fair_gtd_share", "fair_years", "fair_cash3_share")]
    c[keep].to_parquet("deals.parquet")
    print(c[c.year_signed >= valuation.GRADED_FROM].status.value_counts())
    import backtest  # noqa: E402
    bt = backtest.run(c, prod, growth)
    bt.to_parquet("backtest.parquet")
    info = render.generate(c, res, prod, players, growth, a.out, contracts, bt=bt)
    print("wrote", info["pages"], "pages to", a.out)
