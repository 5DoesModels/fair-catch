"""The lower-priced contract correction, locked before any 2027 deal is signed.

Our prices for the cheapest deals ran high from 2023 to 2026. This correction shifts
each price by how far off prices in its band were over the last three years. It looked
better on past deals, but not by enough to rule out luck, so it changes nothing on the
site. It gets one test on deals signed in the 2027 league year.

data/candidates/cheap-deals-2027.json holds the locked numbers and the pass rule.
Never edit or refit it. pipeline/forecast.py saves both prices for each player before his
deal is listed, and those saved prices decide the test. Prices worked out afterwards are
printed beside them as a check. To score it, on or after its score_after date:
  1. Check out a commit with its method_version, so prices come from the same formula.
  2. Add only the official 2027 cap, minimum salary and tender amounts to valuation.py,
     and 2027 to PRICE_TEST_YEARS in backtest.py.
  3. python pipeline/build.py --fetch --cache cache --out site/public
  4. python pipeline/candidate.py PRIVATE_FOLDER   (where forecast.py saved its files)
"""
import glob
import hashlib
import json
import os
import sys
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import valuation as V  # noqa: E402

PATH = os.path.join(os.path.dirname(__file__), "..", "data", "candidates", "cheap-deals-2027.json")
RECEIPTS = os.path.join(os.path.dirname(__file__), "..", "data", "forecasts")


def band(mid, edges):
    """Which price band (share of the cap) each of our prices falls in."""
    return pd.cut(mid, edges, labels=False)


def shifts(d, year, edges, back, shrink):
    """The recipe: each band's median log miss over the `back` years before `year`,
    pulled toward zero when the band has few deals."""
    d = d[(d.year_signed < year) & (d.year_signed >= year - back)]
    g = np.log(d.apy_pct / d.fair_mid).groupby(band(d.fair_mid, edges)).agg(["median", "size"])
    s = g["median"] * g["size"] / (g["size"] + shrink)
    return [float(s.get(i, 0.0)) for i in range(len(edges) - 1)]


def score(d, f):
    """Typical miss with and without the locked shifts, on the same deals."""
    r = f["rule"]
    now = np.log(d.apy_pct / d.fair_mid).values
    new = now - np.array(f["shifts"])[band(d.fair_mid, f["edges"]).astype(int)]
    now, new = np.abs(now), np.abs(new)
    miss = lambda x: float(np.expm1(np.median(x)) * 100)
    groups = list(d.reset_index(drop=True).groupby("gsis_id", dropna=False).indices.values())
    rng = np.random.default_rng(r["seed"])
    draws = []
    for _ in range(r["resamples"]):
        i = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        draws.append(miss(new[i]) - miss(now[i]))
    lo, hi = np.percentile(draws, [2.5, 97.5])
    change = miss(new) - miss(now)
    return {"deals": len(d), "players": len(groups), "miss_now": miss(now), "miss_new": miss(new), "change": change,
            "low": float(lo), "high": float(hi), "passes": bool(change <= -r["min_gain"] and hi < 0)}


def saved(folder, year):
    """Every saved forecast, oldest first, after checking each file against its receipt."""
    rows = []
    for path in sorted(glob.glob(os.path.join(RECEIPTS, str(year), "*.json"))):
        with open(path) as f:
            receipt = json.load(f)
        for name, want in receipt["files"].items():
            file = os.path.join(folder, str(year), receipt["made"], name)
            with open(file, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != want:
                    sys.exit(f"{file} has changed since it was saved.")
        rows.append(pd.read_csv(os.path.join(folder, str(year), receipt["made"], "prices.csv.gz")).assign(made=receipt["made"]))
    return pd.concat(rows, ignore_index=True) if rows else None


def beforehand(d, prices):
    """Each deal with the newest price saved for its kind and length in place of the later one."""
    last = prices.drop_duplicates(["gsis_id", "kind", "term"], keep="last").rename(columns={"kind": "deal_type"})
    d = d.drop(columns="fair_mid").merge(last, on=["gsis_id", "deal_type", "term"])
    return d.rename(columns={"price": "fair_mid"})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Say where the saved forecasts are: python pipeline/candidate.py PRIVATE_FOLDER")
    f = json.load(open(PATH))
    if V.METHOD_VERSION != f["method_version"]:
        sys.exit(f"Prices now come from method {V.METHOD_VERSION}, not {f['method_version']}. See the steps at the top of this file.")
    if date.today().isoformat() < f["score_after"]:
        sys.exit(f"Too early: the one test is on or after {f['score_after']}.")
    ids = pd.read_parquet("deals.parquet", columns=["deal_id", "gsis_id", "term"])
    d = pd.read_parquet("backtest.parquet").merge(ids, on="deal_id", how="left")
    d = d[d.year_signed == f["test_year"]]
    if d.empty:
        sys.exit(f"No {f['test_year']} deals in backtest.parquet. See the steps at the top of this file.")
    prices = saved(sys.argv[1], f["test_year"])
    if prices is None:
        sys.exit("No forecasts were saved before these deals.")
    before = beforehand(d, prices)
    print(f"Decides the test: prices saved beforehand, for {len(before)} of {len(d)} deals")
    print(json.dumps(score(before, f), indent=1))
    print("Check only: every deal, priced afterwards")
    print(json.dumps(score(d, f), indent=1))
