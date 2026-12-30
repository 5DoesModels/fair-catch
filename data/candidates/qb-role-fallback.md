# Backup quarterback fallback: rules written before testing (Dec 29, 2026)

**What is wrong.** A backup quarterback's yearly pay follows his role. The comp search also splits deals by kind
(rookie extension or not) and contract length, and those penalties multiply. A backup who signs a long extension off
his rookie deal is left with almost no comps, though backups sign every year.

**Known before testing.** Aidan O'Connell (Raiders, Dec 23, 2026, $20M over three years) is the only quarterback deal
since 2017 this blocks: 2 comps, 5 needed. On the 124 deals signed 2019 to 2026 by quarterbacks who started less than
75% of the games they played the season before, the current method's typical miss is 49%, using earlier league years only.
No fallback price had been computed for him or anyone else when this was written.

**Candidate.** Used only when the normal search finds no price for a quarterback in the backup role.
Comps: quarterbacks who also came in as backups (same 75% rule), last six league years. No penalty for the kind of
deal. Age, production, recency, first-deal, last-contract and smoothing rules stay the same. No comp is dropped for what
it paid, so backups signed to start (Malik Willis 2026) stay in.

**Settings tried (12):** length penalty per year 0.2, 0.5 or 0.8; age closeness 2.5 or 5; production closeness 13 or 19.5.
Pick the lowest typical miss on 2019 to 2022 deals. Score once on 2023 to 2026 deals, earlier league years only.

**It passes only if, on the 2023 to 2026 deals,**
1. its typical miss and its average miss are both no worse than the current method's;
2. its typical miss beats the median backup deal of the previous four league years;
3. O'Connell gets at least 5 comps and at least 4 effective comps;
4. no existing grade, price, forecast or frozen call changes.

Fail any and he stays "Not graded". Report results for multiyear deals and rookie extensions by backups separately,
with their counts, even if too few to judge. His range must reflect the fallback's own past misses.

---

# Result: failed, not used

**Answer: not yet.** The fallback I tested failed the rules set before testing. He should stay "Not graded".

## The deal
Raiders, signed Dec 23, 2026: 3 years, $20M, $6.67M a year (2.21% of the 2026 cap), $12M guaranteed as reported.
How much of that is guaranteed at signing isn't known. Age 28.0, production 52.7 out of 100, resting on 21 games since 2023.
Drafted in round 4. Role last season: backup.

## Why he fails
A comp counts when its weight is above 0.01, and a deal needs 5. The weight multiplies closeness in age, production, kind of deal,
draft background, date, length and role (starter or backup).

| Search | QB deals looked at | Kept | Effective comps |
|---|---|---|---|
| Normal (4 league years) | 116 | 2 | 1.7 |
| Thin market (6 years, other kinds count more) | 170 | 3 | 2.8 |
| Loosened (age and production) | 116 | 2 | 1.4 |

The loosened search goes back to 4 years and the strict kind-of-deal penalty, so it finds fewer than the step before it.

**Kept:** Tyson Bagent 2025 (0.027 in the normal search, 0.027, 0.076), Malik Willis 2026 (0.010, 0.027, 0.014), Tyler Huntley 2026 (0.015 in the thin-market search only).

**Closest rejected deals, normal search**

| Deal | A year | Age | Prod. | Kind | Draft | Date | Length | Role | Weight |
|---|---|---|---|---|---|---|---|---|---|
| Tyler Huntley, Ravens 2026 | $2.5M | 0.97 | 0.98 | 0.15 | 1.0 | 1.00 | 0.04 | 1.0 | 0.006 |
| Tommy DeVito, Patriots 2026 | $2.2M | 1.00 | 0.48 | 0.15 | 1.0 | 1.00 | 0.04 | 1.0 | 0.003 |
| Joshua Dobbs, Patriots 2025 | $4.0M | 0.58 | 0.97 | 0.15 | 1.0 | 0.70 | 0.04 | 1.0 | 0.002 |
| Mike White, Dolphins 2023 | $4.0M | 0.99 | 0.97 | 0.15 | 1.0 | 0.34 | 0.04 | 1.0 | 0.002 |
| Jarrett Stidham, Broncos 2025 | $6.0M | 0.91 | 0.96 | 0.15 | 0.5 | 0.70 | 0.04 | 1.0 | 0.002 |
| Nick Mullens, Jaguars 2025 | $2.25M | 0.61 | 0.67 | 0.15 | 1.0 | 0.70 | 0.04 | 1.0 | 0.002 |
| Mitchell Trubisky, Steelers 2023 | $5.6M | 0.92 | 0.85 | 0.15 | 0.5 | 0.34 | 0.20 | 0.3 | 0.001 |
| Jameis Winston, Giants 2026 | $6.5M | 0.17 | 0.42 | 0.15 | 0.5 | 1.00 | 0.20 | 1.0 | 0.001 |

Two penalties do most of it: 0.15 for not being a rookie extension, and 0.04 for being two contract years shorter.
He is the only quarterback deal since 2017 blocked this way. 28 deals at other positions are blocked too (21 are fullbacks and long snappers).

## The fallback tested
Only when the normal search fails for a backup quarterback: compare him with other backups over six league years, with no penalty for kind of deal.
Twelve settings were tried on 2019 to 2022 deals. The best was scored once on 2023 to 2026, using earlier league years only.

| 2023 to 2026, 68 backup QB deals | Typical miss | Average miss (log) |
|---|---|---|
| Current method | 52.7% | 0.441 |
| Fallback | 51.4% | 0.454 |
| Median backup deal | 54.7% | 0.511 |

- The rule needed both numbers to be no worse than the current method's. The average miss is worse, so it **fails**. The gap is small: 95% range -0.03 to +0.05.
- On the 25 deals of two or more years, the kind that matters here, it is clearly worse: 49% against 33%.
- Rookie extensions by backups: only 4 since 2019 (Brissett, Rudolph, Love, Bagent). Too few to judge.
- Quarterback results always rest on few deals.

## What it would have given O'Connell
| | |
|---|---|
| Player grade | B- |
| Team grade | B |
| Verdict | Fair |
| Fair middle | $6.9M a year |
| Fair range | $3.6M to $24.3M |
| Range from its own past misses (8 in 10) | $3.6M to $13.2M |
| Comps | 9, worth 5.8 effective |

| Comp | A year | In 2026 cap money | Share of the weight |
|---|---|---|---|
| Malik Willis, Dolphins 2026 | $22.5M | $22.5M | 31% |
| Tyler Huntley, Ravens 2026 | $2.5M | $2.5M | 18% |
| Tyson Bagent, Bears 2025 | $5.0M | $5.4M | 13% |
| Tommy DeVito, Patriots 2026 | $2.2M | $2.2M | 9% |
| Joshua Dobbs, Patriots 2025 | $4.0M | $4.3M | 7% |
| Mike White, Dolphins 2023 | $4.0M | $5.4M | 6% |
| Jarrett Stidham, Broncos 2025 | $6.0M | $6.5M | 6% |
| Nick Mullens, Jaguars 2025 | $2.25M | $2.4M | 5% |
| Dak Prescott, Cowboys 2021 | $40.0M | $66.0M | 5% |

**Why not to trust it**
- Willis signed to start, and Prescott had missed most of a season hurt. Together they carry 37% of the weight. The model only sees that neither started enough the season before.
- The four settings with the strictest length rule give B-/B and Fair. The other eight give the player A- or B+, the team D+ or C-, and Player-friendly.
- If the fair middle is off by as much as past ones were, the verdict is Fair 28% of the time, Player-friendly 26%, Team-friendly 19%, Overpaid 13%, Bargain 13%.

## Deals closest to his in role (for context, not a grade)
Hand-read from the contract data, so this is not a test. "Guaranteed" is the full guarantee at signing except O'Connell's.

| Deal | Years | A year in 2026 cap money | Age | Guaranteed share |
|---|---|---|---|---|
| **O'Connell, Raiders 2026** | 3 | **$6.7M** | 28 | 60% as reported |
| Chase Daniel, Lions 2020 | 3 | $6.6M | 34 | 38% |
| Jameis Winston, Giants 2026 | 2 | $6.5M | 33 | 94% |
| Jarrett Stidham, Broncos 2025 | 2 | $6.5M | 29 | 58% |
| Brian Hoyer, Colts 2019 | 3 | $6.4M | 34 | 58% |
| Tyson Bagent, Bears 2025 | 2 | $5.4M | 25 | 25% |
| Mike White, Dolphins 2023 | 2 | $5.4M | 28 | 56% |
| Mitchell Trubisky, Titans 2026 | 2 | $5.2M | 32 | 65% |
| *Bridge:* Nick Foles, Bears 2020 | 3 | $12.2M | 32 | 88% |
| *Bridge:* Marcus Mariota, Falcons 2022 | 2 | $13.6M | 29 | 36% |
| *Bridge:* Mitchell Trubisky, Steelers 2022 | 2 | $10.7M | 28 | 37% |

Davis Mills's 2024 Texans deal was in an earlier version of this table. The contract data lists it as two years, but news reports say it was a one-year, $5M extension, so it was removed.

His price sits at the top of the pure-backup group and well below the bridge group.

## Impact on everything else
None. With the fallback switched on, O'Connell's is the only one of the graded or gradable deals that changes. No price, grade, verdict, saved forecast or frozen call moves.
The fallback code is not on the site. The exact code tested is in `qb-role-fallback.patch`, and the scripts are in `qb-role-fallback-study.py` and `qb-role-fallback-oconnell.py`.
