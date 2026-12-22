---
name: change-the-method
description: Change how Fair Catch prices, grades or gives verdicts without breaking deals that were already right.
---

# Change the method

1. Write one sentence on what is wrong and why, using a football reason and not one player's grade.
   If JC names a player, find the cause and check who else shares it.
2. Save the current `deals.parquet` as the "before" file. Make the change. Build again.
3. Compare before and after:
   - how many deals changed verdict, by position
   - the 20 biggest price moves, with names
   - these well-known deals: Mahomes, Allen, Prescott, Love, Darnold, Watson, Jefferson, Chase, Barkley 2024,
     Parsons, Watt, Lamar Jackson 2023, plus one player over 32, one lineman and one kicker
   Explain any well-known deal that moved.
4. Check it on past deals using only what was known at signing. Report the hit rate or typical miss before and
   after, how many deals it rests on, and whether the same deals were used to tune it. If it isn't better, say so
   and don't ship it.
5. Quarterback results rest on few deals. Say so every time.
6. If grades or prices move, bump `METHOD_VERSION` in `valuation.py`, add a plain entry to `CHANGES` in `render.py`,
   and update the methods page. Refit `own_value.json` or `holdout.json` only if their inputs changed.
7. Never change files in `data/calls/`. Those are the frozen predictions we will be judged on.
8. Add a test for the mistake you fixed.
9. Show JC the before and after table and get a yes before merging.
