"""Fits and tests our own value (own_value.py) on past deals.

    python3 pipeline/fit_value.py --cache cache --last 2025

--last is the last complete season. Every past deal is priced with only the
deals signed before it. What it gave back is, for each of its first three
seasons, the price of a player who played that well, times the share of games
he played, divided by the share a typical player on a deal this size plays.
The test judges each year with a fit on deals whose three seasons had already
been played by then.
Writes data/own_value.json.
"""
import argparse
import datetime as dt
import json

import numpy as np
import pandas as pd

import build
import own_value as OV
import valuation as V

MIN_PCT = 2.0       # smallest going rate judged, as a share of the cap
FIRST_TEST = 2020   # the first year with three finished seasons to learn from
SEASONS = 3
PAID_OFF = 0.9      # gave back at least 90% of the price
RIDGE = 8.0


def _rates(t, pool, g):
    """Going rate for staying and for leaving, before he signed."""
    first = pd.isna(t.prior_pct)
    out = []
    for kind in ("rookie_ext" if first else "re_sign", "free_agent"):
        u = t.copy()
        u["deal_type"] = kind
        got = V.fair_for(u, pool, g, prior_only=True)
        out.append(got[1]["apy_pct_mid"] if got else np.nan)
    return first, float(np.nanmean(out)) if not all(np.isnan(out)) else np.nan


def _returns(t, pool, g, table, last):
    """(production value, share of games) for each season of the deal so far."""
    base = t.copy()
    base["prior_pct"], base["anchor_pct"], base["released_recent"] = np.nan, np.nan, False
    out = []
    length = int(t.years) if pd.notna(t.years) else 1
    for s in range(int(t.year_signed), int(t.year_signed) + max(1, min(length, SEASONS))):
        if s > last:
            break
        r = table.get((t.gsis_id, s))
        rate, games, of = (r[0], r[2], r[3]) if r is not None else (np.nan, 0, 17)
        if not games:
            out.append((0.0, 0.0))
            continue
        if pd.isna(rate):
            continue
        base["prod_pct"] = max(float(rate), 1.0)
        got = V.fair_for(base, pool, g, prior_only=True)
        if got:
            out.append((got[1]["apy_pct_mid"], min(1.0, games / of)))
    return out


def _one(i):
    T, pool, growth, table, last = _JOB
    t = T.iloc[i]
    g = growth[int(t.year_signed)]
    first, rate = _rates(t, pool, g)
    if not rate >= MIN_PCT:
        return None
    seasons = _returns(t, pool, g, table, last)
    if not seasons:
        return None
    before = table.get((t.gsis_id, int(t.year_signed) - 1))
    played = min(1.0, before[2] / before[3]) if before is not None else 0.0
    return {"player": t.player, "position": t.position, "year": int(t.year_signed), "age": float(t.age),
            "availability": float(t.availability), "first": bool(first), "played": played, "rate": rate, "price": float(t.apy_pct),
            "games": float(np.mean([s[1] for s in seasons])), "gave": float(np.mean([a * b for a, b in seasons]))}


def past_deals(c, prod, last):
    global _JOB  # shared with the worker processes
    pool = V.comp_pool(c)
    growth = {y: V.market_growth(c[c.year_signed < y]) for y in range(V.GRADED_FROM, last + 1)}
    T = pool[pool.year_signed.between(V.GRADED_FROM, last) & (pool.apy_pct >= 1.0)]
    _JOB = (T, pool, growth, V.season_table(prod), last)
    return pd.DataFrame([d for d in V.pmap(_one, len(T)) if d])


def fit(d):
    """The share given back (ridge regression) and the chance of paying off
    (ridge logistic regression, with the price against the going rate added)."""
    z = np.array([OV.features(*r) for r in d[["age", "availability", "first", "played"]].itertuples(index=False)])
    w = np.sqrt(d.rate.values)
    ridge = np.eye(z.shape[1]) * RIDGE
    ridge[0, 0] = 0
    share = np.linalg.solve((z.T * w) @ z + ridge, (z.T * w) @ (d.gave / d.rate).clip(upper=1.6).values)
    x = np.array([OV.features(*r) + [2 * np.log(p / q)] for *r, p, q in
                  d[["age", "availability", "first", "played", "price", "rate"]].itertuples(index=False)])
    y = (d.gave / d.price >= PAID_OFF).values.astype(float)
    ridge = np.eye(x.shape[1]) * RIDGE
    ridge[0, 0] = 0
    b = np.zeros(x.shape[1])
    for _ in range(25):
        p = 1 / (1 + np.exp(-x @ b))
        b += np.linalg.solve((x.T * (p * (1 - p))) @ x + ridge, x.T @ (y - p) - ridge @ b)
    return {"share_coef": [round(float(v), 4) for v in share], "coef": [round(float(v), 4) for v in b[:-1]], "price_coef": round(float(-2 * b[-1]), 4)}


def test(d):
    """Judge each year's deals with only what was known that spring."""
    out = []
    for y in range(FIRST_TEST, int(d.year.max()) + 1):
        te = d[d.year == y].copy()
        f = fit(d[d.year <= y - SEASONS])
        te["chance"] = [OV.chance(r.price / r.rate, r.age, r.availability, r.first, r.played, f) for r in te.itertuples()]
        te["value"] = [r.rate * OV.share(r.age, r.availability, r.first, r.played, f) for r in te.itertuples()]
        out.append(te)
    t = pd.concat(out)
    t["back"] = t.gave / t.price
    t["key"] = [OV.verdict(p)[0] for p in t.chance]
    return t


def main(cache, last):
    c, prod, *_ = build.analyse(cache)
    save(past_deals(c, prod, last), last)


def save(d, last):
    typical = float(d.games.mean())
    d["gave"] /= typical
    t = test(d)
    out = {"made": dt.date.today().isoformat(), "last_season": last, "min_pct": MIN_PCT,
           "deals": len(d), "typical_games": round(typical, 3), **fit(d),
           "tested": len(t), "test_years": [FIRST_TEST, int(t.year.max())],
           "miss_ours": round(float((t.value - t.gave).abs().mean()), 3),
           "miss_going_rate": round(float((t.rate - t.gave).abs().mean()), 3),
           "odds": {k: {"n": int(len(g)), "paid_off": int((g.back >= PAID_OFF).sum()), "typical_back": round(float(g.back.median()), 2)}
                    for k, g in ((v[1], t[t.key == v[1]]) for v in OV.VERDICTS)}}
    with open(OV.PATH, "w") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    print(json.dumps(out, indent=1))
    return t


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--last", type=int, required=True)
    a = ap.parse_args()
    main(a.cache, a.last)
