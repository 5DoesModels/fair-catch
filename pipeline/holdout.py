"""Held-out test: are the settings tuned to the deals they're tested on?

Fair Catch's settings were picked by backtesting on every deal since 2019.
This re-picks the main settings using only deals signed 2019 to DEV_TO
(coordinate search over the grid below, one setting at a time), freezes
them, and scores both those settings and the site's own settings on the
deals signed after DEV_TO, which the search never sees.

Each deal is priced as in the backtest: comps from earlier league years only,
market growth fit only on earlier years. Miss = |log(signed / fair middle)|;
typical miss = median, reported as a percent.

    python pipeline/holdout.py --cache cache      # about an hour on 4 cores
Writes data/holdout.json, which the track record page reads. Re-run it when
the settings change.
"""
import argparse
import json
import math
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import valuation as V  # noqa: E402

DEV_TO = 2022
YEARS = range(2019, 2027)
GRID = {"RECENCY": [0.5, 0.6, 0.7, 0.8, 0.9], "PROD_BW": [6, 8, 10, 13, 16],
        "LEN_DECAY": [0.2, 0.4, 0.6, 0.8, 1.0], "PRIOR_WEIGHT": [0.0, 0.2, 0.35, 0.5],
        "PRIOR_FADE": [0.6, 0.8, 1.0], "MODEL2_W": [0.0, 0.15, 0.25, 0.4],
        "ANCHOR_WEIGHT": [0.0, 0.15, 0.3, 0.45], "MAX_SLOPE": [0.01, 0.025, 0.04],
        "FIRST_DEAL_W": [0.3, 0.5, 0.75, 1.0]}
_CTX = {}


def _one(i):
    targets, pool, growth = _CTX["ctx"]
    t = targets.iloc[i]
    got = V.fair_for(t, pool, growth[int(t.year_signed)], prior_only=True)
    if got is None:
        return None
    return int(t.year_signed), math.log(t.apy_pct / got[1]["apy_pct_mid"])


def evaluate(settings):
    old = {k: getattr(V, k) for k in settings}
    for k, v in settings.items():
        setattr(V, k, v)
    V._M2.clear()
    try:
        r = [x for x in V.pmap(_one, len(_CTX["ctx"][0])) if x is not None]
    finally:
        for k, v in old.items():
            setattr(V, k, v)
    d = pd.DataFrame(r, columns=["y", "e"])
    miss = lambda m: float(np.expm1(d[m].e.abs().median()))
    w20 = lambda m: float((d[m].e.abs() <= math.log(1.2)).mean())
    dev, test = d.y <= DEV_TO, d.y > DEV_TO
    return {"dev": miss(dev), "test": miss(test), "test_within20": w20(test),
            "n_dev": int(dev.sum()), "n_test": int(test.sum())}


def run(c, log=print):
    pool = V.comp_pool(c)
    growth = {y: V.market_growth(c[c.year_signed < y]) for y in YEARS}
    _CTX["ctx"] = (pool[pool.year_signed.isin(list(YEARS))], pool, growth)
    site = {k: getattr(V, k) for k in GRID}
    site_r = evaluate(site)
    log("site settings", site_r)
    best, best_dev = dict(site), site_r["dev"]
    for k, vals in GRID.items():
        for v in vals:
            if v == best[k]:
                continue
            trial = dict(best, **{k: v})
            r = evaluate(trial)
            log(k, v, r)
            if r["dev"] < best_dev - 1e-4:
                best, best_dev = trial, r["dev"]
    locked = evaluate(best)
    log("locked on dev", best, locked)
    return {"run": date.today().isoformat(), "method": V.METHOD_VERSION, "dev_years": [min(YEARS), DEV_TO],
            "test_years": [DEV_TO + 1, max(YEARS)], "grid": GRID, "site": site, "site_result": site_r,
            "locked": best, "locked_result": locked}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    a = ap.parse_args()
    os.environ["FC_CACHE"] = a.cache
    import build
    c = build.analyse(a.cache)[0]
    out = run(c)
    path = os.path.join(os.path.dirname(__file__), "..", "data", "holdout.json")
    with open(path, "w") as f:
        json.dump(out, f, indent=1)
    print("wrote", path)
