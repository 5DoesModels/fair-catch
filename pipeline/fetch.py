"""Download the nflverse files Fair Catch needs into a local cache folder.

Sources (all from the nflverse-data GitHub releases):
  - contracts/historical_contracts.parquet   (Over The Cap data, via nflverse)
  - stats_player/stats_player_reg_YYYY.parquet (regular-season player stats)
  - snap_counts/snap_counts_YYYY.parquet
  - players/players.parquet                   (IDs, birth dates, positions)

We do not use any nflverse file that is sourced from Pro Football Reference's
advanced stats pages, and we never scrape NFL.com or Pro Football Reference.
"""
import os
import sys
import urllib.request

BASE = "https://github.com/nflverse/nflverse-data/releases/download"
FIRST_SEASON = 2016
LAST_SEASON = 2026


def files():
    yield "contracts/historical_contracts.parquet", "contracts.parquet"
    yield "players/players.parquet", "players.parquet"
    for y in range(FIRST_SEASON, LAST_SEASON + 1):
        yield f"stats_player/stats_player_reg_{y}.parquet", f"stats_{y}.parquet"
        yield f"snap_counts/snap_counts_{y}.parquet", f"snaps_{y}.parquet"


def main(cache_dir, refresh=False):
    os.makedirs(cache_dir, exist_ok=True)
    for remote, local in files():
        dest = os.path.join(cache_dir, local)
        if os.path.exists(dest) and not refresh:
            continue
        url = f"{BASE}/{remote}"
        print("downloading", url)
        urllib.request.urlretrieve(url, dest)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cache", refresh="--refresh" in sys.argv)
