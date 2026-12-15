# Fair Catch

Two grades for every contract: one for the player, one for the team.

Fair Catch scales each veteran contract to the salary cap in the year it was
signed, finds comparable deals (same position, similar age and production,
same kind of deal, signed in the last four league years), sets a fair range
from them, and grades the money and the structure from both sides of the table.

Grades are opinion and analysis. The method is public on the site's methods page.

## Data

- Contracts: [nflverse](https://github.com/nflverse/nflverse-data) contracts file, sourced from [Over The Cap](https://overthecap.com).
- Stats: nflverse player stats and snap counts.
- All-Pro teams: Associated Press selections, entered by hand in `data/all_pro.csv`.

## Run the pipeline

```
pip install -r requirements.txt
python pipeline/build.py --fetch --cache cache --out site/public/data
```
