"""Download the nflverse files Fair Catch needs into a local cache folder.

Sources (all from the nflverse-data GitHub releases):
  - contracts/historical_contracts.parquet   (Over The Cap data, via nflverse)
  - stats_player/stats_player_reg_YYYY.parquet (regular-season player stats)
  - snap_counts/snap_counts_YYYY.parquet
  - players/players.parquet                   (IDs, birth dates, positions)
  - weekly_rosters/roster_weekly_YYYY.parquet (reserve lists: injured reserve, PUP)
  - injuries/injuries_YYYY.parquet            (weekly injury reports)

We do not use any nflverse file that is sourced from Pro Football Reference's
advanced stats pages, and we never scrape NFL.com or Pro Football Reference.
"""
import os
import shutil
import sys
import time
import urllib.error
import urllib.request

BASE = "https://github.com/nflverse/nflverse-data/releases/download"
FIRST_SEASON = 2012
LAST_SEASON = 2026


def files():
    yield "contracts/historical_contracts.parquet", "contracts.parquet"
    yield "players/players.parquet", "players.parquet"
    for y in range(FIRST_SEASON, LAST_SEASON + 1):
        yield f"stats_player/stats_player_reg_{y}.parquet", f"stats_{y}.parquet"
        yield f"snap_counts/snap_counts_{y}.parquet", f"snaps_{y}.parquet"
        yield f"weekly_rosters/roster_weekly_{y}.parquet", f"roster_{y}.parquet"
        yield f"injuries/injuries_{y}.parquet", f"injuries_{y}.parquet"


TIMEOUT = 60  # seconds without data before a download is given up and retried
TRIES = 4


def download(url, dest):
    """Fetch one file. A stalled connection times out and is retried, so it
    can't hang the whole site build. Written to a temporary name first, so a
    cut-off download never looks finished."""
    part = dest + ".part"
    for attempt in range(1, TRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=TIMEOUT) as r, open(part, "wb") as f:
                shutil.copyfileobj(r, f)
                want = r.headers.get("Content-Length")
            if want and os.path.getsize(part) != int(want):
                raise OSError(f"cut off at {os.path.getsize(part)} of {want} bytes")
            os.replace(part, dest)
            return
        except OSError as e:  # URLError, timeouts and resets are all OSErrors
            missing = isinstance(e, urllib.error.HTTPError) and e.code == 404
            if missing or attempt == TRIES:
                raise
            print(f"  retrying ({e})", flush=True)
            time.sleep(2 ** attempt)


def main(cache_dir, refresh=False):
    os.makedirs(cache_dir, exist_ok=True)
    for remote, local in files():
        dest = os.path.join(cache_dir, local)
        if os.path.exists(dest) and not refresh:
            continue
        url = f"{BASE}/{remote}"
        print("downloading", url, flush=True)
        try:
            download(url, dest)
        except Exception as e:  # a season's injury file can lag; missing ones count as no injuries
            if "roster_" in local or "injuries_" in local:
                print("  skipped:", e)
            else:
                raise


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cache", refresh="--refresh" in sys.argv)
