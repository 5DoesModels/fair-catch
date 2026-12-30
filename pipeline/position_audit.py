"""Find contracts that Over The Cap lists at the wrong position.

    python pipeline/position_audit.py --cache cache      # rewrites data/position_fixes.csv

Over The Cap sometimes keeps a player's college or draft position (Elijah Higgins, a
receiver at Stanford, has only ever played tight end for the Cardinals), or puts the
position he plays today on an older deal. Three sources are checked, all from nflverse:
the team's weekly depth charts, its rosters and the snap counts, for the season before
he signed and the season he signed for.

A position is only corrected when every source that has him disagrees with it in both
seasons, a depth chart is one of them, and the season he signed for has begun. So a
player who signs to switch positions, or who splits his time, keeps the listed one.
Left and right tackle (or guard) are never swapped: only depth charts tell them apart.
An id shared by two players of the same name is skipped; the position isn't the error.

A deal is graded at the position he held when he signed. When Over The Cap's position is
one he moved to later (Blake Brandel, a guard in 2024 and a center by 2026), the fix covers the
deal and the seasons up to the switch, and pages about his next deal keep today's position.

The result is a file, not a step in the build, so a grade never moves because a depth
chart changed that week. Look at the new lines before committing them. today()
and at_signing() use them, and each one steps aside once Over The Cap changes the position itself.
"""
import argparse
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
import fetch  # noqa: E402
import production  # noqa: E402
import valuation  # noqa: E402

FIXES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "position_fixes.csv")
# Checked by hand and left alone: what he was paid for isn't what the rosters call him.
KEEP = {("00-0033357", 2021): "Taysom Hill. Listed at quarterback, but the $40M was for his do-it-all role; quarterback pay was a separate "
                              "$55M escalator. https://www.espn.com/nfl/story/_/id/32692297/"}
MIN_SHARE = 0.10  # listed at a spot in at least this share of his depth chart lines

# Depth chart spot -> contract positions it can mean. Return and holder jobs are left out.
SPOTS = {**{p: (p,) for p in ("LT", "RT", "LG", "RG", "C", "QB", "RB", "FB", "WR", "TE", "K", "P", "LS")},
         "LOT": ("LT",), "ROT": ("RT",), "HB": ("RB",), "F": ("FB",), "TE/HB": ("TE",), "PK": ("K",),
         **{p: ("CB",) for p in ("CB", "LCB", "RCB", "NCB", "NB", "NKL", "N", "NICKE")},
         **{p: ("S",) for p in ("S", "FS", "SS")},
         **{p: ("IDL",) for p in ("DT", "NT", "LDT", "RDT", "UT")},
         **{p: ("ED", "IDL") for p in ("DL", "DE", "LDE", "RDE", "LE", "RE", "END")},
         **{p: ("ED",) for p in ("EDGE", "LEO", "RUSH")},
         **{p: ("LB",) for p in ("ILB", "MLB", "LILB", "RILB", "MIKE", "WILL", "LB")},
         **{p: ("LB", "ED") for p in ("OLB", "LOLB", "ROLB", "SLB", "WLB", "SAM", "RLB", "LLB", "BLB", "JLB")}}
# Roster and snap count labels, which are looser.
LABELS = {"QB": ("QB",), "RB": ("RB", "FB"), "HB": ("RB", "FB"), "FB": ("FB", "RB"), "WR": ("WR",), "TE": ("TE",),
          "T": ("LT", "RT"), "OT": ("LT", "RT"), "G": ("LG", "RG"), "OG": ("LG", "RG"), "C": ("C",), "OL": ("LT", "RT", "LG", "RG", "C"),
          "DE": ("ED", "IDL"), "DT": ("IDL", "ED"), "NT": ("IDL",), "DL": ("ED", "IDL"), "OLB": ("ED", "LB"), "EDGE": ("ED",),
          "ILB": ("LB",), "MLB": ("LB",), "LB": ("LB", "ED"), "CB": ("CB",), "DB": ("CB", "S"), "FS": ("S",), "SS": ("S",),
          "S": ("S",), "SAF": ("S",), "K": ("K",), "P": ("P",), "LS": ("LS",)}


def depth_spots(path, season):
    """{player: {spot: weeks (or days) listed there}} for one regular season."""
    d = pd.read_parquet(path)
    if "depth_position" in d:
        d = d[d.game_type == "REG"].assign(spot=lambda x: x.depth_position, when=lambda x: x.week)
    else:  # 2025 on: one snapshot a day instead of one a week
        day = d.dt.str[:10]
        d = d[(day >= f"{season}-09-01") & (day <= f"{season + 1}-01-12")].assign(spot=lambda x: x.pos_abb, when=lambda x: x.dt.str[:10])
    d = d.assign(means=d.spot.map(SPOTS))
    d = d[d.means.notna() & d.gsis_id.notna()].drop_duplicates(["gsis_id", "when", "means"])
    out = {}
    for (g, m), n in d.groupby(["gsis_id", "means"]).size().items():
        out.setdefault(g, {})[m] = int(n)
    return out


def snap_spots(path, by_pfr):
    s = pd.read_parquet(path, columns=["pfr_player_id", "position", "offense_snaps", "defense_snaps", "st_snaps"])
    s = s.assign(g=s.pfr_player_id.map(by_pfr), n=s[["offense_snaps", "defense_snaps", "st_snaps"]].fillna(0).sum(axis=1))
    n = s[s.g.notna()].groupby(["g", "position"]).n.sum().reset_index()
    n = n.sort_values(["n", "position"], ascending=[False, True]).drop_duplicates("g")
    return dict(zip(n.g, n.position))


def listed_at(pos, chart):
    return bool(chart) and any(pos in m and n >= MIN_SHARE * sum(chart.values()) for m, n in chart.items())


def right_position(pos, before, after):
    """The position he should be listed at, or None when the listed one holds up.
    before and after: (depth chart spots or None, roster label, snap label) for the
    season before he signed and the season he signed for."""
    if not (after[0] or after[1] in LABELS or after[2] in LABELS):
        return None  # that season hasn't been played: he may be switching
    charts = [s[0] for s in (before, after) if s[0]]
    if not charts:
        return None
    if any(listed_at(pos, c) for c in charts):
        return None
    labels = [x for s in (after, before) for x in (s[2], s[1]) if x in LABELS]
    if not labels or any(pos in LABELS[x] for x in labels):
        return None
    best = max((after[0] or before[0]).items(), key=lambda x: (x[1], x[0]))[0]
    if len(best) > 1:  # an end or outside linebacker: let the labels, then the other season's chart, settle it
        hints = [LABELS[x] for x in labels] + [m for c in charts for m in c]
        best = next((both for h in hints if len(both := [p for p in best if p in h]) == 1), best)
    to = best[0]
    # A label has to back the new spot, and the other side of the line isn't a correction.
    if len(best) > 1 or to == valuation.SIBLINGS.get(pos) or not any(to in LABELS[x] for x in labels):
        return None
    return to


def audit(contracts, charts, labels, snaps):
    c = contracts[contracts.gsis_id.notna()]
    c = c[(c.groupby("gsis_id").otc_id.transform("nunique") == 1) & (c.year_signed >= fetch.FIRST_SEASON)]  # one id, two men (tight end and quarterback Ryan Griffin)
    rows = []
    for t in c.itertuples():
        y = int(t.year_signed)
        seen = [(charts.get(k, {}).get(t.gsis_id), labels.get(k, {}).get(t.gsis_id), snaps.get(k, {}).get(t.gsis_id)) for k in (y - 1, y)]
        to = right_position(t.position, *seen)
        if to and (t.gsis_id, y) not in KEEP:
            later = [k for k in sorted(charts) if k > y and listed_at(t.position, charts[k].get(t.gsis_id))]
            show = lambda s: "; ".join(x for x in (
                "depth chart " + ", ".join(f"{'/'.join(m)} {n}" for m, n in sorted(s[0].items(), key=lambda i: -i[1])) if s[0] else "",
                f"roster {s[1]}" if s[1] else "", f"snaps {s[2]}" if s[2] else "") if x)
            rows.append({"gsis_id": t.gsis_id, "player": t.player, "year": y, "listed": t.position, "position": to,
                         "moved_to_listed": later[0] if later else None,
                         "season_before": show(seen[0]), "season_signed": show(seen[1])})
    return pd.DataFrame(rows).drop_duplicates(["gsis_id", "year", "listed"]).sort_values(["player", "gsis_id", "year"])


def _fix(contracts, f):
    to = {(r.gsis_id, int(r.year), r.listed): r.position for r in f.itertuples()}
    return contracts.assign(position=[to.get((g, y, p), p) for g, y, p in zip(contracts.gsis_id, contracts.year_signed, contracts.position)])


def today(contracts, fixes=None):
    """Contracts at the position each player holds now."""
    f = pd.read_csv(FIXES) if fixes is None else fixes
    return _fix(contracts, f[f.moved_to_listed.isna()])


def at_signing(contracts, fixes=None):
    """(contracts at the position held when each was signed, the same with a line for each later
    switch, so a season after it is ranked at the new position)."""
    f = pd.read_csv(FIXES) if fixes is None else fixes
    c = _fix(contracts, f)
    m = f[f.moved_to_listed.notna()].drop_duplicates(["gsis_id", "moved_to_listed", "listed"])
    switches = pd.DataFrame({"gsis_id": m.gsis_id, "year_signed": m.moved_to_listed.astype(int), "position": m.listed, "value": 0.0, "apy": 0.0})
    return c, pd.concat([c, switches], ignore_index=True)


def main(cache):
    import build
    contracts, players = build.read(cache)
    by_pfr = {p: g for p, g in zip(players.pfr_id, players.gsis_id) if isinstance(p, str) and isinstance(g, str)}
    charts, labels, snaps = {}, {}, {}
    for y in range(fetch.FIRST_SEASON, fetch.LAST_SEASON + 1):
        path = os.path.join(cache, f"depth_{y}.parquet")
        if not os.path.exists(path) or y == fetch.LAST_SEASON:
            fetch.download(f"{fetch.BASE}/depth_charts/depth_charts_{y}.parquet", path)
        charts[y] = depth_spots(path, y)
        labels[y] = production.roster_spots(cache, y)
        snaps[y] = snap_spots(os.path.join(cache, f"snaps_{y}.parquet"), by_pfr)
    out = audit(contracts, charts, labels, snaps).astype({"moved_to_listed": "Int64"})
    out.to_csv(FIXES, index=False)
    print(f"{len(out)} contracts, {out.gsis_id.nunique()} players, written to {os.path.relpath(FIXES)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default="cache")
    main(ap.parse_args().cache)
