"""Run the whole Fair Catch pipeline.

    python pipeline/build.py --cache cache --out site/data

Writes:
  deals.parquet            every analysed contract with grades (for checking)
  <out>/deals.json         compact list for the position boards
  <out>/deal/<id>.json     one file per contract page
  <out>/builder.json       the comp pool the deal builder uses in the browser
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import fetch  # noqa: E402
import production  # noqa: E402
import valuation  # noqa: E402


def analyse(cache):
    contracts = pd.read_parquet(os.path.join(cache, "contracts.parquet"))
    players = pd.read_parquet(os.path.join(cache, "players.parquet"))
    seasons = range(fetch.FIRST_SEASON, fetch.LAST_SEASON + 1)
    ap = os.path.join(os.path.dirname(__file__), "..", "data", "all_pro.csv")
    prod = production.build(cache, contracts, seasons, ap)
    c = valuation.prepare(contracts, players, prod)
    res = valuation.run(c)
    for col in ["status", "money_z", "money_ratio", "money_score", "player_score", "team_score", "player_grade",
                "team_grade", "verdict", "n_comps", "gtd_pct_rank", "cash_pct_rank",
                "flex_pct_rank"]:
        c[col] = c.deal_id.map(lambda d: res.get(d, {}).get(col))
    for k in ["apy_pct_lo", "apy_pct_mid", "apy_pct_hi", "n_eff", "spread"]:
        c["fair_" + k] = c.deal_id.map(lambda d: res.get(d, {}).get("fair", {}).get(k))
    for k in ["gtd_share", "years", "cash3_share"]:
        c["fair_" + k] = c.deal_id.map(lambda d: res.get(d, {}).get("fair", {}).get(k))
    c["comps"] = c.deal_id.map(lambda d: res.get(d, {}).get("comps"))
    return c, prod


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--out", default="site/data")
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args()
    if a.fetch:
        fetch.main(a.cache)
    c, prod = analyse(a.cache)
    keep = [x for x in c.columns if x not in ("season_history", "contract_history", "comps", "fair_gtd_share", "fair_years", "fair_cash3_share")]
    c[keep].to_parquet("deals.parquet")
    print(c[c.year_signed >= valuation.GRADED_FROM].status.value_counts())
