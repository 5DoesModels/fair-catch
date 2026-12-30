---
name: refresh-data
description: Refresh the hand-kept Fair Catch data (market projections, cap, All-Pro, signing dates) and freeze yearly predictions.
---

# Refresh data

nflverse data refreshes on every build. These need a person:

| File | What | When |
|---|---|---|
| `data/projections/<year>.json` | Published price projections, with a source link each | Monthly from January, weekly in March; remove a player once he signs |
| `CAP_ESTIMATE` in `pipeline/valuation.py` | Next year's salary cap | When the league announces it |
| `data/all_pro.csv` | AP All-Pro teams | January, once announced |
| `data/signing_dates.csv` | Real signing dates for the newest deals | When a deal shows the wrong date |
| `data/reported_deals.csv` | A deal in the news that the contract data lacks. Unspecified guarantees stay out of the grade, it prices no one else, and it steps aside once the data has him | When JC asks for a new deal; add its date to `signing_dates.csv` too |
| `data/position_fixes.csv` | Contracts listed at the wrong position, found by `python pipeline/position_audit.py --cache cache`. Read the new lines first: grades move | Each September and after the season |
| `LAST_SEASON` in `pipeline/fetch.py` | Season range | Each September |

1. Take each number from a page you opened. Save its link. Skip anything you can't source.
2. Projections: keep asking prices and "up to" figures under `also`, never in the average.
3. Before free agency opens, freeze the class once: price, our verdict, the chance it pays off and the market's guess
   for every player, with the date and method version. Add a new file; never overwrite an earlier freeze.
4. After signings, score the frozen calls. Publish misses as plainly as hits.
5. Build, then spot-check five changed players against their sources.
6. Finish with `check-pages`.
