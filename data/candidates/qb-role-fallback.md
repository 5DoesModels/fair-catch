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
