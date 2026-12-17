"""Backtest: would Fair Catch have called these deals right before they signed?

Two tests, both run "as of signing" using only deals from EARLIER league
years as comps (nothing from the same year or later):

1. Price test. How close was the fair midpoint to what the player actually
   signed for? Compared with a simple baseline: the median deal at his
   position in the four prior league years. If the formula doesn't beat the
   baseline, it isn't adding anything.

2. Held-up test. For deals signed 2019-2024, what happened next?
   - production in the two seasons after signing (per game, 0-100)
   - whether he was cut before the deal ran out (Over The Cap status
     "Terminated" while less than 70% of the money was earned)
   - "hindsight value": the fair price his after-signing production would
     have earned, divided by what he was paid. Over 1.0 means he delivered
     more than he cost.
   Then group by the verdict we would have stamped at signing. If the grades
   mean anything, BARGAIN deals should deliver more value per dollar than
   OVERPAID ones, and OVERPAID deals should get cut more often.
"""
import math

import numpy as np
import pandas as pd

import valuation as V

PRICE_TEST_YEARS = range(2019, 2027)
HELD_UP_YEARS = range(2019, 2025)   # need at least one full season after signing


def _status_of(row):
    for c in (row.contract_history if row.contract_history is not None else []):
        if c["year_signed"] == row.year_signed and abs((c["apy"] or 0) - row.apy) < 0.01:
            return c["status"], c.get("percent_earned")
    return None, None


HOLDOUT_FROM = 2023  # settings were picked on deals before this (pipeline/holdout.py)
_BT = {}


def run(c, prod, growth):
    pool = V.comp_pool(c)
    table = V.season_table(prod)
    last_season = int(prod.season.max())
    targets = pool[pool.year_signed.isin(PRICE_TEST_YEARS)]
    # No peeking: each test year's market growth is fit only on the years before it.
    growth = {y: V.market_growth(c[c.year_signed < y]) for y in PRICE_TEST_YEARS}
    _BT["ctx"] = (targets, pool, growth, table, last_season)
    rows = [r for r in V.pmap(_one, len(targets)) if r is not None]
    return pd.DataFrame(rows)


def _one(i):
    targets, pool, growth_by, table, last_season = _BT["ctx"]
    t = targets.iloc[i]
    growth = growth_by[int(t.year_signed)]
    if True:
        got = V.fair_for(t, pool, growth, prior_only=True)
        if got is None:
            return None
        comps, fr, _ = got
        g = V.grade(t, comps, fr)

        # baseline: median APY % of cap at the position, prior four league years
        base = pool[(pool.position == t.position) & (pool.year_signed < t.year_signed)
                    & (pool.year_signed >= t.year_signed - V.COMP_YEARS)].apy_pct.median()

        rec = {"deal_id": t.deal_id, "player": t.player, "position": t.position, "team": t.team,
               "year_signed": int(t.year_signed), "deal_type": t.deal_type, "age": t.age,
               "prod_pct": t.prod_pct, "apy": t.apy, "apy_pct": t.apy_pct,
               "fair_lo": fr["apy_pct_lo"], "fair_mid": fr["apy_pct_mid"], "fair_hi": fr["apy_pct_hi"],
               "baseline": base, "verdict": g["verdict"], "player_grade": g["player_grade"],
               "team_grade": g["team_grade"], "money_z": g["money_z"],
               "prior_pct": getattr(t, "prior_pct", np.nan), "prior_ago": getattr(t, "prior_ago", np.nan)}

        # Free agent projections don't know the length yet, so the scarcity
        # premium is measured against a length-blind fair price too.
        if t.deal_type == "free_agent":
            t2 = t.copy()
            t2["term"] = np.nan
            g2 = V.fair_for(t2, pool, growth, prior_only=True)
            rec["fair_mid_open"] = g2[1]["apy_pct_mid"] if g2 else np.nan

        # what happened next
        if t.year_signed in HELD_UP_YEARS:
            after = V.production_for(table, t.gsis_id, int(t.year_signed) + 2)
            rec["prod_after"] = after["quality"] if after["quality"] is not None else 0.0
            rec["games_after"] = sum(s["games"] for s in after["seasons"][:2])
            rec["seasons_after"] = sum(1 for s in after["seasons"][:2] if s["season"] <= last_season)
            status, earned = _status_of(t)
            rec["status"] = status
            rec["percent_earned"] = earned
            yrs = int(t.years) if pd.notna(t.years) else 1
            ran_out = t.year_signed + yrs - 1 < last_season
            rec["cut_early"] = bool(status in ("Terminated", "June 1 Terminated") and (earned or 0) < 0.7)
            rec["ran_out"] = bool(ran_out)
            # hindsight: price his after-signing production with the same comps
            ht = t.copy()
            ht["prod_pct"] = rec["prod_after"]
            hfr = V.market_checks(ht, V.fair_range(ht, comps, growth))
            rec["hindsight_fair"] = hfr["apy_pct_mid"]
            rec["hindsight_value"] = hfr["apy_pct_mid"] / t.apy_pct
        return rec


def summarize(bt):
    out = {}
    d = bt.copy()
    d["err"] = np.log(d.apy_pct / d.fair_mid)
    d["base_err"] = np.log(d.apy_pct / d.baseline)
    d["in_range"] = (d.apy_pct >= d.fair_lo) & (d.apy_pct <= d.fair_hi)
    d["within20"] = d.err.abs() <= math.log(1.2)
    d["base_within20"] = d.base_err.abs() <= math.log(1.2)
    big = d[d.apy >= 5]
    out["price"] = {
        "n": int(len(d)),
        "median_abs_err": float(np.expm1(d.err.abs().median())),
        "baseline_median_abs_err": float(np.expm1(d.base_err.abs().median())),
        "within20": float(d.within20.mean()),
        "baseline_within20": float(d.base_within20.mean()),
        "in_range": float(d.in_range.mean()),
        "n_big": int(len(big)),
        "big_median_abs_err": float(np.expm1(big.err.abs().median())),
        "big_baseline_median_abs_err": float(np.expm1(big.base_err.abs().median())),
        "big_within20": float(big.within20.mean()),
    }
    late = d[d.year_signed >= HOLDOUT_FROM]
    out["price"]["late_n"] = int(len(late))
    out["price"]["late_median_abs_err"] = float(np.expm1(late.err.abs().median())) if len(late) else float("nan")
    # a tougher yardstick: his last veteran contract, as a share of the cap
    if "prior_pct" in d:
        pp = d[d.prior_pct > 0]
        out["price"]["prior_n"] = int(len(pp))
        out["price"]["prior_ours"] = float(np.expm1(pp.err.abs().median())) if len(pp) else float("nan")
        out["price"]["prior_base"] = float(np.expm1(np.log(pp.apy_pct / pp.prior_pct).abs().median())) if len(pp) else float("nan")
    by_pos = d.groupby("position").agg(n=("err", "size"),
                                       err=("err", lambda e: float(np.expm1(e.abs().median()))),
                                       base=("base_err", lambda e: float(np.expm1(e.abs().median()))),
                                       within20=("within20", "mean"))
    out["by_position"] = by_pos.reset_index().to_dict("records")
    by_year = d.groupby("year_signed").agg(n=("err", "size"),
                                           err=("err", lambda e: float(np.expm1(e.abs().median()))),
                                           within20=("within20", "mean"))
    out["by_year"] = by_year.reset_index().to_dict("records")

    h = d[d.year_signed.isin(list(HELD_UP_YEARS)) & d.hindsight_value.notna()].copy()
    # Did the call hold up? Price his after-signing production the same way
    # and check the deal still sits on the same side of fair.
    hv = h.hindsight_value
    side = {"OVERPAID": hv < 1, "PLAYER-FRIENDLY": hv < 1, "FAIR": (hv >= 0.75) & (hv <= 1.33),
            "TEAM-FRIENDLY": hv > 1, "BARGAIN": hv > 1}
    h["held"] = False
    for v, m in side.items():
        h.loc[(h.verdict == v) & m, "held"] = True
    order = [v for _, v in V.VERDICTS]
    grp = h.groupby("verdict").agg(n=("deal_id", "size"),
                                   held=("held", "mean"),
                                   value=("hindsight_value", "median"),
                                   prod_before=("prod_pct", "median"),
                                   prod_after=("prod_after", "median"),
                                   cut_early=("cut_early", "mean"),
                                   earned=("percent_earned", "median"))
    grp = grp.reindex([v for v in order if v in grp.index])
    out["held_up"] = grp.reset_index().to_dict("records")
    out["held_up_n"] = int(len(h))
    out["held_overall"] = float(h.held.mean())
    # Chart data: predicted midpoint vs actual for every tested deal
    out["points"] = [[round(a, 3), round(b, 3), p, int(y)] for a, b, p, y in
                     d[["fair_mid", "apy_pct", "position", "year_signed"]].itertuples(index=False)]
    return out
