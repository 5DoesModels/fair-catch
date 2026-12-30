# Fair Catch

Independent grades for NFL contracts: one for the player, one for the team, plus our own verdict on
free agents before they sign. Live at https://fair-catch.5models.workers.dev.

The point of the site is its own judgment: is this deal good, fair or risky, and who does it help.
Market projections are shown small and labeled as the market's guess. They never set our verdict.

JC owns the site, is a law student and future agent, and isn't a developer. Explain steps plainly,
give complete files or exact clicks, and lead with what changed for a visitor.

## How it works

Python reads nflverse files, grades every contract and writes a static site. There is no server code,
no database, no accounts and no user data. Keep it that way unless JC approves a feature that needs more.

- `pipeline/fetch.py` downloads data; `production.py` scores play; `valuation.py` grades deals
- `own_value.py`, `likely.py`: our verdict and the likely price for unsigned players
- `render.py`, `pages_extra.py`, `players.py`, `site_pages.py`: pages. `arena.py`: Negotiation Game
- `site/static/`: one stylesheet and plain JavaScript, no framework
- `data/`: hand-kept inputs and fitted numbers. `site/public/` and `cache/` are build output, never committed

## Commands

    pip install -r pipeline/requirements-dev.txt                            # exact versions, keep them pinned
    (cd tests && npm ci)                                                    # once; also `npm run browser` off the cloud
    python -m pytest tests                                                  # seconds
    python pipeline/build.py --fetch --cache cache --out site/public        # about 8 minutes
    python tests/check_share_photo.py site/public                           # after a build
    node tests/check_site.js site/public screenshots-folder                 # after a build, about 30 seconds

`pipeline/holdout.py` takes about an hour. Run it only when a grading setting changes.
Reuse `cache/` within a thread instead of downloading again.

## Rules that never bend

- No "NFL" in the name or logo, no team logos, no player photos.
- Grades are labeled opinion and analysis, and the method stays public.
- Never scrape NFL.com or Pro Football Reference. Over The Cap and Spotrac are for cross-checks and links only.
- Free and non-commercial until Over The Cap gives permission to show its data.
- Time on the bench is not an injury.
- Test on past deals using only what was known at signing. Say when a number was tuned on the deals it was tested on.
- Never edit one player's grade by hand. Fix the method or the data.

## Look

A contract on a negotiating table, not a stats site. Paper background, ink text, Libre Caslon headings,
IBM Plex Sans body, IBM Plex Mono for dollar figures. Grade stamps are red. Verdicts: player side blue,
fair gray, team side copper, always with a word or shape as well as the color. It must not look like
Vetted CFB or PALEO. Use the variables at the top of `style.css`; don't add new colors.

Class names are shared across the whole site. Search `pipeline/` and `site/static/` for a name before
styling it. On Dec 17, 2026 a home page rule for `.deal-head` broke the header of every contract page.

## Shipping

- Merging to `main` deploys the live site in 10 to 14 minutes. Merge only when JC says so.
- Two gates. GitHub runs every check on each pull request (`.github/workflows/checks.yml`). Cloudflare reruns the
  unit tests, deal photo check and file checks before it publishes, and a failure leaves the old site up.
  The phone and desktop layout check runs only on GitHub. Never skip or loosen a check to get a release out.
- Before opening a pull request, use the `check-pages` skill. To merge, use `ship-fair-catch`.
- Cloudflare also builds a preview of every branch at its own public address. It uses the `previews` block in
  `wrangler.jsonc`; without that block every branch build fails.
- Cloudflare runs `pipeline/cloudflare_build.sh`. Keep `.python-version` and `requirements.txt` in `pipeline/`, never
  in the main folder: there, Cloudflare compiles Python from source and every build takes over three minutes longer.
- Cloudflare's free plan allows 20,000 files. The site was at 15,464 on Dec 22, 2026. The page check warns from 18,000
  without stopping a release, and fails past 20,000. Before adding a section, estimate its files. If it would pass
  18,000, take the bundling proposal (`ideas.md`) back to JC first. Never move to a paid plan without JC's approval.
- `pipeline/forecast.py` saves prices for the 2027 test before deals are listed. This repository is public, so the
  forecasts go in the project's private shared folder (`fair-catch/forecasts`) and only the receipt is committed.
  It only runs from a commit on method 2026.12.6 (the last is `b4e0543`), so its prices stay as locked.
- If a change moves prices or grades, use `change-the-method`.
- Add visitor-facing changes to `pipeline/updates.py`.

## Working style

- Work inline. Don't start subagents or multi-agent reviews unless JC asks.
- Ideas for later go in `ideas.md` in the project's shared folder. Check it before proposing features.
