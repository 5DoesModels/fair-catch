"""Fair Catch WAR: wins above replacement, from production and position value.

Box scores can't measure every player's wins directly (no one has a clean
win measure for a guard or a safety), so Fair Catch uses the market to put
positions on one scale:

1. Value curve. For each position, what veteran deals pay at each level of
   production (weighted median APY as a share of the cap, by production band,
   forced to rise with production). Built from deals signed 2019 on.
2. Replacement level is what a team can find for the minimum any week of
   the year: a player at the 30th production percentile of his position.
3. A season's value above replacement is the curve at his production per game
   played minus the curve at replacement level, scaled by the share of games he
   played. Per game is the scale the curve is built on, and it leaves missed
   games to count once, through the share. Below replacement counts as zero, not negative.
4. Wins. A team of replacement players wins about 3 of 17 games, so a
   season's 32 teams produce 32 x (8.5 - 3) = 176 wins above replacement.
   Each season's total value above replacement is shared out to match that.

The result: WAR is on a wins scale, every position is comparable, and a
contract's cost can be read in wins (what the APY buys at that season's
price per win).
"""
import numpy as np
import pandas as pd

import valuation as V

REPLACEMENT_WINS = 3.0
TEAMS = 32
REPLACEMENT_PROD = 30  # production percentile a team can sign for the minimum
EDGES = [0, 10, 20, 30, 40, 50, 60, 70, 80, 85, 90, 95, 101]  # production bands, finer at the top


def value_curves(c):
    """Position -> APY % of cap at each production band (by production band)."""
    pool = V.comp_pool(c)
    pool = pool[pool.year_signed >= 2019]
    out = {}
    for pos, g in pool.groupby("position"):
        pts = []
        mids = []
        for lo, hi in zip(EDGES[:-1], EDGES[1:]):
            m = g[(g.prod_pct >= lo) & (g.prod_pct < hi)]
            pts.append(float(m.apy_pct.median()) if len(m) >= 4 else np.nan)
            mids.append(float(m.prod_pct.median()) if len(m) else (lo + hi) / 2)
        s = pd.Series(pts, index=mids).interpolate(limit_direction="both")
        vals = np.maximum.accumulate(s.fillna(s.min()).values)  # pay never falls as production rises
        xs = np.array(s.index, dtype=float)
        if xs[-1] < 100 and len(xs) > 1:  # carry the top slope on to 100, at most +15%
            top = vals[-1] + (vals[-1] - vals[-2]) * (100 - xs[-1]) / max(1.0, xs[-1] - xs[-2])
            xs = np.append(xs, 100.0)
            vals = np.append(vals, min(top, vals[-1] * 1.15))
        out[pos] = (xs, vals)
    return out


def curve_at(curves, pos, prod):
    if pos not in curves:
        return 0.0
    x, y = curves[pos]
    return float(np.interp(prod, x, y))


def season_war(prod, c):
    """Adds `war` to each player-season, plus a per-season `price_per_win`
    (share of the cap one win costs)."""
    curves = value_curves(c)
    p = prod.copy()
    p = p.sort_values("production_pct", kind="stable").drop_duplicates(["gsis_id", "season"], keep="last")
    share = (p.games / p.season_games.clip(lower=1)).clip(0, 1)
    rate = p.rate_pct.fillna(p.production_pct).fillna(0)
    val = [curve_at(curves, pos, pr) for pos, pr in zip(p.position, rate)]
    repl = np.array([curve_at(curves, pos, REPLACEMENT_PROD) for pos in p.position])
    p["value_pct"] = np.maximum(0.0, np.array(val) - repl) * share.values
    games = p.groupby("season").season_games.max()
    tot = p.groupby("season").value_pct.sum()
    wins = TEAMS * (games / 2 - REPLACEMENT_WINS * games / 17)
    ppw = (tot / wins).to_dict()          # % of cap per win, by season
    p["war"] = p.value_pct / p.season.map(ppw)
    return p[["gsis_id", "season", "war", "value_pct"]], ppw, curves


def war_lookup(sw):
    return {(g, int(s)): float(w) for g, s, w in sw[["gsis_id", "season", "war"]].itertuples(index=False)}


def contract_wins(apy_pct, year, ppw):
    """How many wins a contract's APY buys at that season's price per win,
    above a minimum-salary player."""
    y = year if year in ppw else max(ppw)
    vmin = V.VET_MIN_7.get(y, 1.2) / V.CAP.get(y, 300.0) * 100
    return max(0.0, apy_pct - vmin) / ppw[y]


def replacement_pct(curves, pos):
    """APY % of cap of a replacement-level player at this position."""
    return curve_at(curves, pos, REPLACEMENT_PROD)


# ------------------------------------------------------------------ site-wide state
# build sets these once; pages read them through the helpers below.
STATE = {"war": {}, "ppw": {}, "curves": {}, "games": {}}


def init(prod, c):
    sw, ppw, curves = season_war(prod, c)
    STATE["war"] = war_lookup(sw)
    STATE["ppw"] = ppw
    STATE["curves"] = curves
    STATE["games"] = prod.groupby("season").season_games.max().to_dict()
    return sw


def get(gsis, season):
    """His WAR that season, or None if he didn't play."""
    return STATE["war"].get((gsis, int(season)))


def ppw_for(year):
    p = STATE["ppw"]
    if not p:
        return None
    full = [y for y in p if STATE["games"].get(y, 17) >= 16]
    return p.get(year) if year in full else p[max(full)]


def win_price_m(year, cap_m=None):
    """Dollars (millions) one win above replacement costs that year, or at
    another cap (cap_m) when pricing deals for a year that hasn't started."""
    pp = ppw_for(year)
    cap = cap_m or V.CAP.get(year, V.CAP[max(V.CAP)])
    return pp * cap / 100 if pp else None


def wins_paid(apy_pct, year, pos):
    """Wins a year a contract pays for: its APY above what a replacement-level
    player at his position costs, at that year's price of a win."""
    pp = ppw_for(year)
    if not pp or apy_pct is None or pd.isna(apy_pct):
        return None
    return max(0.0, apy_pct - curve_at(STATE["curves"], pos, REPLACEMENT_PROD)) / pp


def wins_for_prod(pos, prod_pct, games_share=1.0, year=None):
    """WAR for a full season at this production level (a projection)."""
    if not STATE["curves"] or prod_pct is None or pd.isna(prod_pct):
        return None
    pp = ppw_for(year or max(STATE["ppw"]))
    v = max(0.0, curve_at(STATE["curves"], pos, prod_pct) - curve_at(STATE["curves"], pos, REPLACEMENT_PROD))
    return v * games_share / pp


def fmt(w, sign=False):
    if w is None or (isinstance(w, float) and np.isnan(w)):
        return "-"
    w = round(w, 1) + 0.0  # no "-0.0"
    return f"{w:+.1f}" if sign else f"{w:.1f}"
