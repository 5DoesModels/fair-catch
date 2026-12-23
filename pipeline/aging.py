"""Age curves: how production changes with age at each position.

The delta method: take every player who played at least 8 games in two
seasons in a row, and record how his per-game production changed from one
age to the next. Average those changes by age, then add them up into a curve.
The curve's high point is the position's peak age.

Players who get cut or retire after a bad year don't show up in the next
season, so curves like this flatter older players a little. That's a known
bias of the method, and a reason contract lengths here stay conservative.
"""
import numpy as np
import pandas as pd

import valuation as V

MIN_GAMES = 8
MIN_PAIRS = 25
AGES = range(22, 37)


def curves(prod, players):
    dob = dict(players.dropna(subset=["gsis_id", "birth_date"])[["gsis_id", "birth_date"]].values)
    p = prod[(prod.games >= MIN_GAMES) & prod.rate_pct.notna()][["gsis_id", "season", "position", "rate_pct"]]
    p = p.sort_values("production_pct" if "production_pct" in p else "rate_pct", kind="stable").drop_duplicates(["gsis_id", "season"])
    nxt = p.rename(columns={"rate_pct": "rate_next"}).assign(season=lambda d: d.season - 1)[["gsis_id", "season", "rate_next"]]
    pairs = p.merge(nxt, on=["gsis_id", "season"])
    pairs["age"] = [V.age_at(dob.get(g), s) for g, s in zip(pairs.gsis_id, pairs.season)]
    pairs = pairs.dropna(subset=["age"])
    pairs["a"] = pairs.age.astype(float).round().astype(int)
    pairs["d"] = pairs.rate_next - pairs.rate_pct
    out = {}
    for pos, g in pairs.groupby("position"):
        by = g.groupby("a").d.agg(["mean", "size"])
        deltas = {}
        for a in AGES:
            # pool neighbouring ages when a single age is thin
            win = by.loc[[x for x in (a - 1, a, a + 1) if x in by.index]]
            row = by.loc[a] if a in by.index else None
            if row is not None and row["size"] >= MIN_PAIRS:
                deltas[a] = float(row["mean"])
            elif len(win) and win["size"].sum() >= MIN_PAIRS:
                deltas[a] = float(np.average(win["mean"], weights=win["size"]))
            else:
                deltas[a] = np.nan
        s = pd.Series(deltas).interpolate(limit_direction="both").fillna(-3.0)
        # gentle smoothing, then add up: level[a+1] = level[a] + delta[a]
        s = s.rolling(3, center=True, min_periods=1).mean()
        level, cur = {}, 0.0
        for a in AGES:
            level[a] = cur
            cur += s[a]
        level[max(AGES) + 1] = cur
        peak = max(level, key=level.get)
        base = level[peak]
        out[pos] = {"level": {a: round(v - base, 2) for a, v in level.items()}, "peak": peak,
                    "n": int(len(g))}
    return out


def project(curve, age, rate, seasons=6):
    """Projected per-game production for the next seasons from this age."""
    lv = curve["level"]
    a0 = int(round(age))
    a0 = min(max(a0, min(lv)), max(lv))
    out = []
    for k in range(seasons):
        a = min(a0 + k, max(lv))
        out.append((a, max(0.0, min(100.0, rate + lv[a] - lv[a0]))))
    return out


def smart_years(curve, age, rate, comp_years, drop=12.0):
    """Years until projected production falls more than `drop` points below
    today's, kept inside the range comparable deals ran."""
    proj = project(curve, age, rate, 7)
    good = 0
    for a, v in proj:
        if v >= rate - drop:
            good += 1
        else:
            break
    lo, hi = max(1, round(comp_years[0])), max(1, round(comp_years[2]))
    return int(min(max(good, lo), hi)), proj
