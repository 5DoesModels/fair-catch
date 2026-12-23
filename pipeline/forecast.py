"""Save what we'd say about every player's next contract before he signs it.

    python pipeline/build.py --fetch --cache cache --out site/public   # downloads the data
    python pipeline/forecast.py --cache cache --to PRIVATE_FOLDER

The forecasts come from Over The Cap data, so they stay in a private folder and are never
committed. Each run adds PRIVATE_FOLDER/<year>/<date>/ and never changes an earlier one:
  prices.csv.gz   our price and the locked correction's price (share of the cap) for each
                  kind of deal and each length, since neither is known until he signs
  players.csv.gz  what we knew about him: age, production, last contract and so on
  comps.csv.gz    the past deals those prices came from
  growth.json     how fast each position's market was growing
It also writes a receipt, data/forecasts/<year>/<date>.json, with a fingerprint of each file.
Commit and push the receipt the same day: that shows the forecasts existed then and haven't
changed since, without showing them.
Only rows that changed since the last run are saved, so a player's newest row is his
current forecast. A player is left out once his new deal is listed, so his newest row
was always made without it. pipeline/candidate.py scores these rows.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
from datetime import date

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import build  # noqa: E402
import candidate  # noqa: E402
import valuation as V  # noqa: E402

KINDS = ("free_agent", "re_sign", "rookie_ext")
TERMS = (1, 2, 3, 4, 5)  # V.prepare's "term": an extension counts one year more than its new years
KEY = ["gsis_id", "kind", "term"]
KNOWN = ["gsis_id", "player", "position", "team_code", "age", "prod_pct", "availability", "proven_elite", "starter_last",
         "draft_round", "prior_pct", "prior_ago", "released_recent", "anchor_pct"]
COMPS = V.COMP_COLS + ["proven_elite", "availability"]
_RUN = {}


def next_deals(contracts, year):
    """One stand-in contract signed in `year` for everyone with a current deal, or one from
    the last five years, who hasn't signed yet. The same code measures it as a real signing."""
    real = contracts[contracts.gsis_id.notna()]
    signed = set(real[real.year_signed >= year].gsis_id)
    last = real[((real.year_signed >= year - 5) | real.is_active) & ~real.gsis_id.isin(signed)].sort_values("year_signed", kind="stable")
    d = last.drop_duplicates("gsis_id", keep="last").copy()
    # a different tiny amount each, so two players with one name aren't merged as duplicates
    d["apy"] = d["value"] = 1e-6 * np.arange(1, len(d) + 1)
    d["contract_history"] = [None if h is None else [x for x in h if (x["year_signed"] or 0) < year] for h in d.contract_history]
    return d.assign(year_signed=year, years=1.0, guaranteed=0.0, is_active=True, season_history=None)


def _price(i):
    t = _RUN["targets"].iloc[i].copy()
    out = []
    for kind in KINDS:
        for term in TERMS:
            t["deal_type"], t["term"] = kind, term
            got = V.fair_for(t, _RUN["pool"], _RUN["growth"], prior_only=True)
            if got:
                out.append((t.gsis_id, kind, term, got[1]["apy_pct_mid"]))
    return out


def price(targets, pool, growth, locked):
    """Every kind and length for each player, as the price test would price it."""
    V._MARKETS.clear(), V._M2.clear()
    _RUN.update(targets=targets, pool=pool, growth=growth)
    d = pd.DataFrame([r for rows in V.pmap(_price, len(targets)) for r in rows], columns=KEY + ["price"])
    shift = np.array(locked["shifts"])[candidate.band(d.price, locked["edges"]).astype(int)]
    d["corrected"] = (d.price * np.exp(shift)).round(4)
    return d.assign(price=d.price.round(4))


def make(cache, year, locked):
    contracts, players = build.read(cache)
    contracts = contracts[contracts.year_signed <= year]
    ahead = next_deals(contracts, year)
    c, _ = build.measure(cache, pd.concat([contracts[contracts.year_signed < year], ahead], ignore_index=True), players)
    past = c[c.year_signed < year]
    t = c[(c.year_signed == year) & c.age.notna() & (c.prod_pct > 0)]
    pool = V.comp_pool(past)
    growth = V.market_growth(past)
    return price(t, pool, growth, locked), t[KNOWN], pool.loc[pool.year_signed >= year - V.MODEL2_YEARS, COMPS], growth


def changed(new, old, key):
    """The rows of `new` that aren't already the newest saved row for their key."""
    if old is None:
        return new
    old = old.drop_duplicates(key, keep="last")[list(new.columns)]
    text = lambda d: pd.read_csv(io.StringIO(d.to_csv(index=False)), dtype=str, keep_default_na=False).agg("|".join, axis=1)
    return new[~text(new).isin(set(text(old))).values]


def pack(d):
    """A table as compressed CSV, the same bytes every time."""
    return gzip.compress(d.to_csv(index=False).encode(), mtime=0)


def save(cache, to, today, locked):
    year = locked["test_year"]
    folder, receipt = os.path.join(to, str(year), today), os.path.join(candidate.RECEIPTS, str(year), today + ".json")
    if os.path.exists(folder) or os.path.exists(receipt):
        sys.exit(f"{today} is already saved. Forecasts are never replaced.")
    prices, known, comps, growth = make(cache, year, locked)
    new = changed(prices, candidate.saved(to, year), KEY)
    if new.empty:
        print("Nothing changed since the last saved forecast.")
        return
    files = {"prices.csv.gz": pack(new), "players.csv.gz": pack(known[known.gsis_id.isin(new.gsis_id)]),
             "comps.csv.gz": pack(comps), "growth.json": json.dumps(growth, indent=1).encode()}
    os.makedirs(folder)
    for name, data in files.items():
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
    with open(os.path.join(cache, "contracts.parquet"), "rb") as f:
        source = hashlib.sha256(f.read()).hexdigest()
    commit = subprocess.run(["git", "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"], cwd=os.path.dirname(os.path.abspath(__file__)),
                            capture_output=True, text=True, check=True).stdout.strip()
    os.makedirs(os.path.dirname(receipt), exist_ok=True)
    with open(receipt, "w") as f:
        json.dump({"made": today, "method_version": V.METHOD_VERSION, "commit": commit, "correction_locked": locked["locked"],
                   "contracts_sha256": source, "players_priced": int(prices.gsis_id.nunique()), "players_saved": int(new.gsis_id.nunique()),
                   "files": {n: hashlib.sha256(d).hexdigest() for n, d in files.items()}}, f, indent=1)
        f.write("\n")
    print(f"Saved {len(new):,} prices for {new.gsis_id.nunique():,} players. Now commit {os.path.relpath(receipt)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    ap.add_argument("--to", required=True, help="a private folder outside this repository")
    a = ap.parse_args()
    if os.path.realpath(a.to).startswith(os.path.realpath(os.path.join(os.path.dirname(__file__), "..")) + os.sep):
        sys.exit("Pick a private folder outside the repository. These forecasts must not be published.")
    with open(candidate.PATH) as f:
        locked = json.load(f)
    if V.METHOD_VERSION != locked["method_version"]:
        sys.exit(f"The 2027 test needs prices from method {locked['method_version']}, not {V.METHOD_VERSION}. Run this from a commit that has it.")
    save(a.cache, a.to, date.today().isoformat(), locked)
