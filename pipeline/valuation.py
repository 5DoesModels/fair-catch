"""Comps, fair ranges and grades for veteran contracts.

Steps (the same steps the methods page describes):
 1. Scale every contract to the salary cap in the year it was signed.
 2. Classify the deal: rookie extension, free agent, or re-sign.
 3. Find comps: same position, signed in the 4 league years up to this one,
    weighted by how close they are in age, production and contract type,
    with newer deals counting more.
 4. Fair range for APY (% of cap) from a weighted local regression on
    production, plus the weighted spread of the comps around it. Fair
    ranges for guarantee share and length come from the weighted comps.
 5. Money score + structure score -> PLAYER and TEAM grades.
"""
import math
from datetime import date

import numpy as np
import pandas as pd

# Official league salary cap per club, in $ millions
CAP = {2012: 120.6, 2013: 123.0, 2014: 133.0, 2015: 143.28, 2016: 155.27, 2017: 167.0, 2018: 177.2, 2019: 188.2, 2020: 198.2, 2021: 182.5,
       2022: 208.2, 2023: 224.8, 2024: 255.4, 2025: 279.2, 2026: 301.2}

# Next year's cap before the league sets it, $ millions: the middle of the $315M
# to $325M range teams are budgeting for (Tom Pelissero, NFL Network, December 2026).
# Prices for deals not yet signed use it. Once CAP has the real number, that wins.
CAP_ESTIMATE = {2027: 320.0}
CAP_ESTIMATE_SOURCE = "https://sports.yahoo.com/nfl/articles/nfl-expected-record-breaking-salary-152437839.html"


def cap_growth():
    """The cap's average yearly growth since the first year on file."""
    y0, y1 = min(CAP), max(CAP)
    return (CAP[y1] / CAP[y0]) ** (1 / (y1 - y0)) - 1


def cap_for(year):
    """The cap for a league year: official, else the estimate teams are using,
    else the latest known one grown at the average yearly rate."""
    known = {**CAP_ESTIMATE, **CAP}
    if year in known:
        return known[year]
    last = max(known)
    return known[last] * (1 + cap_growth()) ** (year - last)


# Veteran minimum salary for players with 7+ accrued seasons, $ millions (CBA)
VET_MIN_7 = {2012: 0.925, 2013: 0.94, 2014: 0.955, 2015: 0.97, 2016: 0.985, 2017: 1.0, 2018: 1.015, 2019: 1.03, 2020: 1.05, 2021: 1.075, 2022: 1.12,
             2023: 1.165, 2024: 1.21, 2025: 1.255, 2026: 1.30}

# Restricted free agent tender amounts, $ millions (right of first refusal,
# original round, second round, first round). A one-year RFA row at one of
# these amounts is the tender itself, even when a waiver claim or trade moved
# it to another team. (A tender can also be 110% of last year's salary; those
# stay with the tendering team, which the same-team rule below catches.)
RFA_TENDERS = {2013: (1.323, 2.023, 2.879), 2014: (1.431, 2.187, 3.113), 2015: (1.542, 2.356, 3.354),
               2016: (1.671, 2.553, 3.635), 2017: (1.797, 2.746, 3.910), 2018: (1.907, 2.914, 4.149), 2019: (2.025, 3.095, 4.407),
               2020: (2.133, 3.259, 4.641), 2021: (2.133, 2.183, 3.384, 4.766),
               2022: (2.433, 2.540, 3.986, 5.562), 2023: (2.627, 2.743, 4.304, 6.005),
               2024: (2.985, 3.116, 4.758, 6.665), 2025: (3.263, 3.406, 5.346, 7.458),
               2026: (3.520, 3.676, 5.767, 8.046)}


def is_tender_amount(year, apy):
    return any(abs((apy or 0) - a) < 0.006 for a in RFA_TENDERS.get(int(year), ()))


METHOD_VERSION = "2026.12.6"  # bump when a change moves prices or grades; log it in render.CHANGES
GRADED_FROM = 2017  # stats start in 2012 and snap counts in 2013, so comps (2014 on) have at least one season with both
BACKTEST_FROM = 2019  # backtest grades deals from here, using only earlier deals as comps
COMP_YEARS = 4  # this league year and the 3 before it
RECENCY = 0.70  # a comp from one league year earlier counts 70%
PROD_BW = 13       # production closeness: comps 13 points apart count ~60%
MAX_SLOPE = 0.025  # at most +2.5% pay per production point
MAX_SHIFT = math.log(1.25)
MIN_SPREAD = 0.30   # no tighter than ±15%: the method itself typically misses by more than that
MAX_SPREAD = 0.60
SIBLINGS = {"LT": "RT", "RT": "LT", "LG": "RG", "RG": "LG"}
TYPE_LABEL = {"rookie_ext": "Rookie extension", "free_agent": "Free agent",
              "re_sign": "Re-sign / extension"}


# ---------------------------------------------------------------- helpers
def wquantile(values, weights, qs):
    v = np.asarray(values, float)
    w = np.asarray(weights, float)
    # Rounded, because two equal values can differ in the last digit on another
    # processor, which would swap them and move the answer.
    o = np.argsort(np.round(v, 9), kind="stable")
    v, w = v[o], w[o]
    cw = np.cumsum(w) - 0.5 * w
    cw /= w.sum()
    return [float(np.interp(q, cw, v)) for q in qs]


def wpercentile_of(x, values, weights):
    """Where x sits among weighted values, 0-100."""
    v = np.asarray(values, float)
    w = np.asarray(weights, float)
    below = w[v < x].sum() + 0.5 * w[v == x].sum()
    return 100 * below / w.sum()


def age_at(dob, year):
    try:
        y, m, d = (int(p) for p in str(dob)[:10].split("-"))
    except (ValueError, TypeError):
        return None
    return round((date(year, 9, 1) - date(y, m, d)).days / 365.25, 1)


# ---------------------------------------------------------------- production
SEASON_W = (0.6, 0.4)      # last season, the one before
REACH_BACK_W = 0.25        # the season before those, when one of them was cut short by injury
STARTER_MIN_STARTS = 0     # starts needed last season to count as the starter
PRIOR_SKIP_POS = ("QB",)   # positions where a one-year prove-it deal doesn't count as his last price
QB_SEASON_W = (0.75, 0.25)  # quarterbacks: the market pays for last season, so it counts 75%
ELITE_RATE = 88            # per-game percentile that counts as elite for the top-of-market rule
CHRONIC_SHARE = 0.70       # a season under 70% of games played counts as a missed-time season
CHRONIC_SEASONS = 2        # ...and 2 of the last 3 makes an injury history
STAR_NO_TRIM = True        # no availability trim for a star (elite in 2 of the last 3 seasons)
STAR_MIN_GAMES = 6


def season_table(prod):
    t = prod.sort_values("production_pct", kind="stable").drop_duplicates(["gsis_id", "season"], keep="last")
    if "inj_games" not in t:
        t = t.assign(inj_games=0)
    return {(g, s): (rp, pp, gm, sg, ij) for g, s, rp, pp, gm, sg, ij in
            t[["gsis_id", "season", "rate_pct", "production_pct", "games", "season_games", "inj_games"]].itertuples(index=False)}


def production_for(table, g, y, long=False):
    """Production a player carries into a deal signed in league year y.

    quality       how good he was per game, last season 60% and the one before
                  40%, each scaled by the share of games he played (so a
                  5-game season counts less, but doesn't drag the number down)
    availability  share of games he wasn't out hurt, over the last 3 seasons of his career
    chronic       missed 30%+ of a season hurt in 2 of the last 3: an injury history.
                  One bad-luck injury doesn't count against him; a pattern does.
    prod_pct      quality, discounted for a chronic injury history only
    """
    seasons = []
    for s in (y - 1, y - 2, y - 3):
        r = table.get((g, s))
        if r is None:
            seasons.append({"season": s, "rate": None, "season_pct": None, "games": 0, "of": 17 if s >= 2021 else 16, "hurt": 0})
        else:
            rp, pp, gm, sg, ij = r
            seasons.append({"season": s, "rate": None if pd.isna(rp) else float(rp),
                            "season_pct": float(pp) if not pd.isna(pp) else None,
                            "games": int(gm), "of": int(sg), "hurt": int(ij or 0)})
    num = den = 0.0
    use = list(zip(seasons, QB_SEASON_W)) if long and QB_SEASON_W else list(zip(seasons[:2], SEASON_W))
    # An injury-shortened season (under half the games) says little about how
    # good he is. Reach back one more season so one injury doesn't define him.
    if any(sd["games"] < 0.5 * sd["of"] for sd in seasons[:2]):
        use.append((seasons[2], REACH_BACK_W))
    for sd, w in use:
        if sd["rate"] is not None:
            share = min(1.0, sd["games"] / sd["of"])
            num += w * share * sd["rate"]
            den += w * share
    if den == 0:
        return {"prod_pct": 0.0, "quality": None, "availability": 0.0, "chronic": False, "seasons": seasons}
    quality = num / den
    # career seasons only: drop seasons before he first appears
    first = min((sd["season"] for sd in seasons if sd["games"] > 0), default=y - 1)
    career = [sd for sd in seasons if sd["season"] >= first]
    # Availability counts only games he missed hurt (reserve lists, ruled out or
    # doubtful). A healthy backup who didn't get on the field didn't miss time.
    avail = 1 - sum(sd["hurt"] for sd in career) / sum(sd["of"] for sd in career)
    missed = sum(1 for sd in career if sd["hurt"] > (1 - CHRONIC_SHARE) * sd["of"])
    chronic = len(career) >= 2 and missed >= CHRONIC_SEASONS
    # elite in both seasons, playing at least half of each: a proven top player
    proven = all(sd["rate"] is not None and sd["rate"] >= ELITE_RATE and sd["games"] >= 0.5 * sd["of"]
                 for sd in seasons[:2])
    # A star with an injury history: elite per game in at least two of his last
    # three seasons (6+ games each). Teams have paid these players near the top
    # of the market anyway and protected themselves in the deal's structure
    # (roster bonuses, guarantees that vest a year at a time), so the yearly
    # price isn't trimmed for availability. See the 2026 Puka Nacua review.
    star = sum(1 for sd in seasons if sd["rate"] is not None and sd["rate"] >= ELITE_RATE
               and sd["games"] >= STAR_MIN_GAMES) >= 2
    prod = quality * (0.70 + 0.30 * avail) if chronic and not (STAR_NO_TRIM and star) else quality
    proven = proven or (STAR_NO_TRIM and chronic and star)
    return {"prod_pct": round(prod, 1), "quality": round(quality, 1), "availability": round(avail, 3),
            "chronic": chronic, "star_exempt": bool(chronic and STAR_NO_TRIM and star), "proven_elite": proven, "seasons": seasons}


# ---------------------------------------------------------- classification
TEAM_RENAMES = {"Redskins": "Commanders", "Football Team": "Commanders", "Washington": "Commanders"}


def _team_name(t):
    return TEAM_RENAMES.get(t, t) if isinstance(t, str) else t


MOVED = ("Traded", "Claimed")  # the contract goes with him to the new team


def _hist(row):
    hist = row.contract_history
    if hist is None or len(hist) == 0:
        return []
    return sorted([c for c in hist if c["year_signed"]], key=lambda c: c["year_signed"])


def _same(h, row):
    return [i for i, c in enumerate(h) if c["year_signed"] == row.year_signed and abs((c["apy"] or 0) - row.apy) < 0.01]


def signing_team(row):
    """The team that signed this deal. A traded player's deal is listed once
    per team; the first listing is the team that signed it (Over The Cap's
    statuses on those listings aren't reliable enough to go by)."""
    h = _hist(row)
    same = _same(h, row)
    return _team_name(h[same[0]]["team"]) if same else None


def signing_year(row):
    """The year the deal was signed. A trade can list the same contract again
    under the year of the trade (Amani Hooker's 2025 Titans deal shows up as a
    2026 Bills deal): follow that back to the original."""
    h = _hist(row)
    same = _same(h, row)
    if not same:
        return None
    i = same[0]
    while (i > 0 and h[i - 1].get("status") in MOVED and h[i - 1]["year_signed"] < h[i]["year_signed"]
           and abs((h[i - 1]["apy"] or 0) - (h[i]["apy"] or 0)) < 0.01 and h[i - 1]["team"] != h[i]["team"]):
        i -= 1
    return int(h[i]["year_signed"])


def team_now(row):
    """Where a traded or claimed player's deal lives now: its last listing,
    including one carried into a later year. None if it never moved."""
    h = _hist(row)
    same = _same(h, row)
    if not same:
        return None
    i = same[-1]
    while (i + 1 < len(h) and h[i].get("status") in MOVED and h[i + 1]["year_signed"] > h[i]["year_signed"]
           and abs((h[i + 1]["apy"] or 0) - (h[i]["apy"] or 0)) < 0.01 and h[i + 1]["team"] != h[i]["team"]):
        i += 1
    return _team_name(h[i]["team"]) if i != same[0] else None


NAME_TO_CODE = None


def current_last(row):
    """Over The Cap's two-team code ("KC/IND") has no fixed order. Put the
    team the deal lives with now last, so code.split("/")[-1] is his current
    team everywhere. The contract history lists a traded deal once per team,
    oldest first; the last listing is where it is now."""
    global NAME_TO_CODE
    t = row.team
    if not isinstance(t, str) or "/" not in t:
        return t
    now = team_now(row)
    if now is None:
        return t
    if NAME_TO_CODE is None:
        import teams as TM
        NAME_TO_CODE = {}
        for code, name in TM.ABBR.items():
            NAME_TO_CODE.setdefault(name, set()).add(code)
    parts = t.split("/")
    cur = [p for p in parts if p in NAME_TO_CODE.get(now, ())]
    if len(cur) != 1:
        return t
    return "/".join([p for p in parts if p != cur[0]] + cur)


def deal_key(otc_id, year, team, row=None):
    """A deal's id: player, league year and the team that signed it. Over The
    Cap relabels a traded player's deal with a two-team code ("TEN/CHI", and
    sometimes flips the order later), so the code must not be part of the id,
    or a trade makes an old deal look brand new."""
    st = signing_team(row) if row is not None else None
    if st is None:
        t = str(team)
        st = "-".join(sorted(t.split("/"))) if "/" in t else _team_name(t)
    return f"{otc_id}-{int(year)}-{str(st).lower()}"


def classify(row):
    """Return (otc_contract_type, our_type, previous_team)."""
    hist = row.contract_history
    if hist is None or len(hist) == 0:
        return None, None, None
    hist = sorted(hist, key=lambda c: (c["year_signed"] or 0))
    idx = None
    for i, c in enumerate(hist):
        # A traded player's deal is listed once per team; the first listing is
        # the team that signed it.
        if c["year_signed"] == row.year_signed and abs((c["apy"] or 0) - row.apy) < 0.01:
            idx = i
            break
    if idx is None and not row.is_active and (row.years or 1) <= 1:
        # A one-year row Over The Cap keeps outside his contract history, with
        # no current deal behind it: a tender or tag amount that another
        # contract replaced (the Bills' tender on Van Demark after the Vikings
        # signed him to an offer sheet), never a signed deal of its own.
        if (is_tender_amount(row.year_signed, row.apy)
                or any(h["year_signed"] == row.year_signed for h in hist)):
            return "SUPERSEDED", "superseded", None
    if idx is None:
        # A brand-new deal Over The Cap hasn't added to his history yet: read
        # it from the last deal he was on.
        last = hist[-1]
        if last["year_signed"] and row.year_signed >= last["year_signed"]:
            same = _team_name(last["team"]) == _team_name(row.team)
            still_under = (last["year_signed"] + (last.get("yrs") or 1) - 1) >= row.year_signed
            otc = "Extension" if same and still_under else "NEW"
            if same and last["contract_type"] in ("Drafted", "UDFA"):
                return otc, "rookie_ext", last["team"]
            return otc, ("re_sign" if same else "free_agent"), last["team"]
        return "NOMATCH", None, None
    otc = hist[idx]["contract_type"]
    prev = hist[idx - 1] if idx > 0 else None
    prev_team = prev["team"] if prev else None
    signing_team = _team_name(hist[idx]["team"])
    # SFA is a veteran signed off the street (often after a release): a real
    # negotiated deal unless it is at or near the minimum.
    if otc in ("Drafted", "UDFA", "Practice", "ERFA") or (
            otc == "SFA" and (row.apy or 0) < 1.10 * VET_MIN_7.get(int(row.year_signed), 1.0)):
        return otc, "rookie_or_min", prev_team
    # A one-year Franchise/Transition row is the tag itself; a longer deal
    # Over The Cap still types as "Franchise" is the long-term deal signed off it.
    if otc in ("Franchise", "Transition") and (row.years or 1) <= 1:
        return otc, "tag", prev_team
    if otc in ("Franchise", "Transition"):
        return otc, "re_sign", prev_team
    # Fifth-year option: one year, four league years after his draft deal
    if (otc == "Other" and prev and prev["contract_type"] == "Drafted" and (row.years or 1) <= 1
            and prev["year_signed"] and int(row.year_signed) == int(prev["year_signed"]) + 4):
        return otc, "option", prev_team
    if otc == "RFA" and row.years <= 1:
        # A one-year RFA deal with the team that held his rights is the tender.
        # With a new team it's an offer sheet the old team declined to match,
        # or a signing after he wasn't tendered: a real negotiated contract
        # (Ryan Van Demark's 2026 Vikings deal). A tender amount that moved
        # with a waiver claim or trade is still the tender.
        if (prev_team is None or _team_name(prev_team) == signing_team
                or is_tender_amount(row.year_signed, row.apy)):
            return otc, "tender", prev_team
        return otc, "free_agent", prev_team
    if otc == "Extension":
        if prev and prev["contract_type"] in ("Drafted", "UDFA"):
            return otc, "rookie_ext", prev_team
        return otc, "re_sign", prev_team
    # UFA, RFA (multi-year), Other
    same = prev_team is not None and _team_name(prev_team) == signing_team
    return otc, ("re_sign" if same else "free_agent"), prev_team


def release_signal(row):
    """Was he cut from a real veteran deal in the last two league years?

    If so, the league has just put a price on him, and the contract he signed
    after the cut (often a minimum deal) is a market check on what he's worth.
    Returns (released_recently, that contract's APY as % of its year's cap).
    """
    hist = row.contract_history
    if hist is None or len(hist) == 0:
        return False, np.nan
    hist = sorted(hist, key=lambda c: (c["year_signed"] or 0))
    before = [h for h in hist if (h["year_signed"] or 0) <= row.year_signed
              and not (h["year_signed"] == row.year_signed and abs((h["apy"] or 0) - row.apy) < 0.01)]
    for i, h in enumerate(before):
        if h["status"] in ("Terminated", "June 1 Terminated") and (h["apy"] or 0) >= 3 * VET_MIN_7.get(int(h["year_signed"]), 1.0):
            nxt = before[i + 1]["year_signed"] if i + 1 < len(before) else row.year_signed
            if nxt >= row.year_signed - 1:
                # a practice squad deal isn't a market price for a veteran
                after = [x for x in before[i + 1:] if x["contract_type"] != "Practice"]
                last = after[-1] if after else h
                cap = CAP.get(int(last["year_signed"]))
                if cap and last is not h:
                    return True, (last["apy"] or 0) / cap * 100
                return True, np.nan
    return False, np.nan


def structure(row):
    """Cash in the first 3 seasons and the year the full guarantee runs out."""
    hist = row.season_history
    yrs = int(row.years) if row.years and not math.isnan(row.years) else 1
    if hist is None:
        return None, None
    cash = {}
    for s in hist:
        try:
            yr = int(s["year"])
        except (ValueError, TypeError):
            continue
        if yr >= row.year_signed:
            cash[yr] = cash.get(yr, 0) + (s["cash_paid"] or 0)
    if not cash:
        return None, None
    n3 = min(3, yrs)
    cash3 = sum(cash.get(row.year_signed + k, 0) for k in range(n3))
    cum, out_year = 0, None
    for k in range(yrs + 1):
        cum += cash.get(row.year_signed + k, 0)
        if cum >= (row.guaranteed or 0) - 0.01:
            out_year = k + 1  # guarantee is used up after this season
            break
    return cash3, out_year


ROOKIE_TYPES = ("Drafted", "UDFA", "Practice", "ERFA")


def prior_signal(row):
    """His last real veteran contract before this one: what the market said
    he was worth last time. Returns (APY as % of that year's cap, league years ago).
    Rookie-scale and minimum deals don't count."""
    hist = row.contract_history
    if hist is None or len(hist) == 0:
        return np.nan, np.nan
    before = [h for h in sorted(hist, key=lambda c: (c["year_signed"] or 0))
              if h["year_signed"] and h["year_signed"] < row.year_signed and h["contract_type"] not in ROOKIE_TYPES]
    if not before:
        return np.nan, np.nan
    h = before[-1]
    y = int(h["year_signed"])
    cap = CAP.get(y)
    if not cap or (h["apy"] or 0) < 1.10 * VET_MIN_7.get(y, 1.0):
        return np.nan, np.nan
    # A one-year prove-it deal is priced low by design; it says little about
    # what he's worth once he has proved it.
    if (PRIOR_SKIP_ONE_YEAR or getattr(row, "position", None) in PRIOR_SKIP_POS) and (h.get("yrs") or 1) <= 1 and h["contract_type"] not in ("Franchise", "Transition"):
        return np.nan, np.nan
    return (h["apy"] or 0) / cap * 100, row.year_signed - y


def drop_superseded(contracts):
    """Remove rows that were never signed contracts: tender and tag amounts
    another deal replaced. They'd otherwise show as deals for the wrong team."""
    sup = contracts.apply(lambda r: classify(r)[1] == "superseded", axis=1)
    # The same contract listed again under the year it was traded (Amani
    # Hooker's 2025 Titans deal as a "2026 Bills deal"): not a new deal.
    def carried(r):
        y = signing_year(r)
        return y is not None and y != r.year_signed
    sup |= contracts.apply(carried, axis=1)
    return contracts[~sup].copy()


def add_reported(contracts, reported):
    """Add deals entered by hand from news reports (data/reported_deals.csv).
    Each one steps aside once the contract data lists a deal he signed that
    year or later. gtd_reported marks these rows: the reports give a guarantee
    but not how much of it is full at signing, and no yearly cash."""
    new = []
    for d in reported.itertuples():
        his = contracts[contracts.gsis_id == d.gsis_id].sort_values("year_signed", kind="stable")
        if not len(his):
            raise ValueError(f"reported_deals.csv: no player with id {d.gsis_id} ({d.player})")
        if his.year_signed.max() >= d.year:
            continue
        apy = d.value / d.years
        new.append({**his.iloc[-1].to_dict(), "team": d.team, "is_active": True, "year_signed": d.year, "years": float(d.years),
                    "value": d.value, "apy": apy, "apy_cap_pct": round(apy / CAP[d.year], 3), "guaranteed": np.nan,
                    "inflated_value": np.nan, "inflated_apy": np.nan, "inflated_guaranteed": np.nan,
                    "gtd_reported": d.guaranteed_reported})
    out = contracts.assign(gtd_reported=np.nan)
    if new:
        out = pd.concat([out, pd.DataFrame(new)], ignore_index=True).astype({"year_signed": contracts.year_signed.dtype})
    return out


def prepare(contracts, players, prod):
    c = contracts.copy()
    c = c[c.year_signed >= min(BACKTEST_FROM, GRADED_FROM) - COMP_YEARS].copy()
    cls = c.apply(classify, axis=1, result_type="expand")
    c["otc_type"], c["deal_type"], c["prev_team"] = cls[0], cls[1], cls[2]
    c = c[c.deal_type != "superseded"].copy()
    # Over The Cap sometimes lists a deal's years inconsistently with its total
    # and yearly average (a one-year deal with two years' money). When total /
    # average is a whole number of years, trust that.
    implied = c.value / c.apy
    fix = (c.apy > 0) & ((implied - implied.round()).abs() < 0.05) & implied.round().between(1, 7) & (implied.round() != c.years)
    c.loc[fix, "years"] = implied[fix].round()
    c["years_fixed"] = fix
    # Newest deals: not in his Over The Cap history yet, so guarantee details
    # may not be reported. Grade the money only until they are.
    c["is_new"] = c.apply(lambda r: r.contract_history is not None and len(r.contract_history) > 0 and signing_team(r) is None, axis=1) & (c.year_signed == c.year_signed.max())
    by_hand = c.gtd_reported.notna() if "gtd_reported" in c else pd.Series(False, index=c.index)
    c["details_pending"] = by_hand | (c.is_new & (c.guaranteed.fillna(0) <= 0))

    dob = dict(players.dropna(subset=["gsis_id", "birth_date"])[["gsis_id", "birth_date"]].values)
    c["dob"] = [dob.get(g) or d for g, d in zip(c.gsis_id, c.date_of_birth)]
    c["age"] = [age_at(d, y) for d, y in zip(c.dob, c.year_signed)]

    c["cap"] = c.year_signed.map(CAP)
    c["apy_pct"] = c.apy / c.cap * 100           # APY as % of that year's cap
    c["gtd_pct_cap"] = c.guaranteed / c.cap * 100
    c["gtd_share"] = (c.guaranteed / c.value).clip(0, 1) * 100
    st = c.apply(structure, axis=1, result_type="expand")
    c["cash3"], c["out_year"] = st[0].mask(by_hand), st[1].mask(by_hand)  # his cash by year is still the old deal's
    n3 = c.years.clip(upper=3).fillna(1)
    c["cash3_share"] = c.cash3 / (n3 * c.apy) * 100  # >100 means front-loaded
    c["is_minimum"] = c.apy < 1.10 * c.year_signed.map(VET_MIN_7)
    # Length for comp matching. An extension adds years to a deal he's already
    # under, so the team is committed one year longer than the new years alone.
    c["term"] = (c.years.fillna(1) + (c.otc_type == "Extension").astype(int)).clip(upper=5)

    table = season_table(prod)
    info = [production_for(table, g, y, long=(p == "QB")) if isinstance(g, str) else None
            for g, y, p in zip(c.gsis_id, c.year_signed, c.position)]
    c["prod_pct"] = [i["prod_pct"] if i else np.nan for i in info]
    # share of the games he played that he started (6+ games played), so a
    # starter who got hurt late still counts as the starter
    st = {(g, int(s)): ((n or 0) / gm if (gm or 0) >= 6 and (n or 0) >= STARTER_MIN_STARTS else 0.0)
          for g, s, n, gm in prod[["gsis_id", "season", "starts", "games"]].itertuples(index=False)}
    c["starter_last"] = [st.get((g, int(y) - 1), np.nan) if isinstance(g, str) else np.nan for g, y in zip(c.gsis_id, c.year_signed)]
    c["prod_quality"] = [i["quality"] if i else np.nan for i in info]
    c["games_last2"] = [sum(sd["games"] for sd in i["seasons"][:2]) if i else 0 for i in info]
    c["availability"] = [i["availability"] if i else np.nan for i in info]
    c["injury_flag"] = [bool(i and i["chronic"]) for i in info]
    c["prod_last"] = [i["seasons"][0]["rate"] if i else np.nan for i in info]
    c["prod_prev"] = [i["seasons"][1]["rate"] if i else np.nan for i in info]
    c["proven_elite"] = [bool(i and i.get("proven_elite")) for i in info]
    rel = c.apply(release_signal, axis=1, result_type="expand")
    c["released_recent"], c["anchor_pct"] = rel[0].astype(bool), rel[1]
    pri = c.apply(prior_signal, axis=1, result_type="expand")
    c["prior_pct"], c["prior_ago"] = pri[0], pri[1]
    c["deal_id"] = [deal_key(o, y, t, r) for o, y, t, r in zip(c.otc_id, c.year_signed, c.team, c.itertuples())]
    # A tag row and the long-term deal signed off it in the same year share an
    # id; keep the long-term deal. A traded player's deal can also be listed
    # twice, once under each team (Dexter Lawrence's 2023 Giants deal shows
    # again under the Bengals): both rows map to the signing team and collapse.
    c = c.sort_values("years", ascending=False, kind="stable").drop_duplicates("deal_id").sort_index()
    # Show the team that signed the deal, not the one he plays for now. Keep
    # his current team to say where he is now.
    c["team_code"] = c.team
    st = c.apply(signing_team, axis=1)
    c["team_now"] = c.apply(team_now, axis=1)
    c["team"] = np.where(st.notna(), st, c.team)
    c = c.drop_duplicates(["player", "year_signed", "apy", "years"])
    return c


# ---------------------------------------------------------------- comps
def market_growth(c):
    """Yearly growth of each position's top of market, in % of cap.

    Uses the average of the 5 biggest deals signed each of the last eight
    league years and fits a trend line. Older comps are moved forward by this rate
    so a 2022 deal is compared in 2025 terms. Capped at -3% to +3% a year.
    """
    v = comp_pool(c)
    out = {}
    for pos, g in v.groupby("position"):
        t = g[g.year_signed >= v.year_signed.max() - 7].groupby("year_signed").apply(
            lambda x: math.log(x.apy_pct.nlargest(5).mean()))
        if len(t) >= 4:
            b = np.polyfit(t.index.values.astype(float), t.values, 1)[0]
            out[pos] = float(np.clip(math.exp(b) - 1, -0.03, 0.03))
        else:
            out[pos] = 0.0
    return out


def draft_band(r):
    if r is None or pd.isna(r):
        return 2
    return 0 if r <= 1 else (1 if r <= 3 else 2)


def comp_pool(c):
    if "gtd_reported" in c:  # a deal known only from news reports doesn't set anyone else's price
        c = c[c.gtd_reported.isna()]
    return c[c.deal_type.isin(["rookie_ext", "free_agent", "re_sign"])
             & ~c.is_minimum & c.age.notna() & c.prod_pct.notna() & (c.prod_pct > 0)]


SMOOTH = ((-8, 1.0), (-4, 2.0), (0, 3.0), (4, 2.0), (8, 1.0))  # production offsets and weights


THIN_N = 4.0   # fewer effective comps than this is a thin market


def _n_eff(comps):
    w = comps.weight.values
    return float(w.sum() ** 2 / (w ** 2).sum()) if len(w) else 0.0


def _fair_at(t, pool, growth, prior_only, min_comps):
    comps = comp_weights(t, pool, prior_only=prior_only)
    widened = False
    if len(comps) and _n_eff(comps) < THIN_N:
        # Thin market (a handful of deals decide it, like young quarterback
        # extensions): look back two more league years and let other kinds of
        # deals at his level count more, so two contracts can't set the price.
        comps = comp_weights(t, pool, prior_only=prior_only, years=COMP_YEARS + 2, mix=0.4)
        widened = True
    if len(comps) < min_comps:
        # rare ages or roles: loosen age and production closeness once
        comps = comp_weights(t, pool, age_bw=5.0, prod_bw=PROD_BW * 1.5, prior_only=prior_only)
        widened = True
    if len(comps) < min_comps:
        return None
    return comps, market_checks(t, fair_range(t, comps, growth)), widened


# ------------------------------------------------------- second opinion
# A plain formula fit on every deal of the six league years before the signing
# year: log pay as a share of the cap on position, production (and its square,
# by position), age, kind of deal, length, his last contract, draft range,
# proven-star status and availability. Comps see the closest deals; the formula
# sees the whole market's shape. Their blend (comps 60%, formula 40%) missed
# less in the backtest at every position except quarterback, whose market jumps
# from backup to starter pay and is left to the comps. Only used when the
# contract length is known: without it the formula made projections worse.
MODEL2_W = 0.40
MODEL2_YEARS = 6
MODEL2_DECAY = 0.8
MODEL2_RIDGE = 3.0
MODEL2_SKIP = ("QB",)
M2_POS = ("C", "CB", "ED", "FB", "IDL", "K", "LB", "LG", "LS", "LT", "P", "QB", "RB", "RG", "RT", "S", "TE", "WR")
M2_TYPES = ("free_agent", "re_sign", "rookie_ext")
_M2 = {}


def m2_features(d):
    """Feature matrix for the second-opinion formula (mirrored in builder.js)."""
    cols = []
    pr = d.prod_pct.astype(float).values / 100
    pos = d.position.values
    for p in M2_POS:
        is_p = (pos == p).astype(float)
        cols += [is_p, is_p * pr, is_p * pr ** 2]
    a = (d.age.astype(float).values - 28) / 4
    cols += [a, a ** 2]
    cols += [(d.deal_type.values == t).astype(float) for t in M2_TYPES]
    term = d.term.astype(float).values
    cols += [(term == n).astype(float) for n in range(1, 6)]
    prior = d.prior_pct.astype(float).values if "prior_pct" in d else np.full(len(d), np.nan)
    cols += [np.where(np.isnan(prior), 0.0, np.log(np.clip(np.nan_to_num(prior, nan=1.0), 0.2, None))), np.isnan(prior).astype(float)]
    dr = d.draft_round.values if "draft_round" in d else np.full(len(d), np.nan)
    cols.append(np.array([draft_band(r) for r in dr], dtype=float))
    pe = d.proven_elite.values if "proven_elite" in d else np.zeros(len(d))
    cols.append(np.array([1.0 if x is True or x == 1 else 0.0 for x in pe]))
    av = d.availability.astype(float).values if "availability" in d else np.ones(len(d))
    cols.append(np.where(np.isnan(av), 1.0, av))
    return np.column_stack(cols)


def m2_fit(pool, year):
    """Ridge fit on the deals of the MODEL2_YEARS league years before `year`."""
    key = (year, len(pool))
    if key not in _M2:
        tr = pool[(pool.year_signed < year) & (pool.year_signed >= year - MODEL2_YEARS) & (pool.apy_pct > 0)]
        if len(tr) < 200:
            _M2[key] = None
        else:
            A = m2_features(tr)
            yv = np.log(tr.apy_pct.values.astype(float))
            w = np.sqrt(MODEL2_DECAY ** (year - 1 - tr.year_signed.values.astype(float)))
            Aw = A * w[:, None]
            _M2[key] = np.linalg.solve(Aw.T @ Aw + MODEL2_RIDGE * np.eye(A.shape[1]), Aw.T @ (yv * w))
    return _M2[key]


def m2_predict(t, pool):
    beta = m2_fit(pool, int(t.year_signed))
    if beta is None:
        return None
    return float(math.exp(m2_features(pd.DataFrame([t]))[0] @ beta))


def m2_blend(t, pool, fr):
    """Blend the comps' fair range with the formula, when the length is known."""
    term = getattr(t, "term", np.nan)
    if MODEL2_W <= 0 or t.position in MODEL2_SKIP or term != term or not term or not fr.get("apy_pct_mid"):
        return fr
    m = m2_predict(t, pool)
    if not m or m <= 0:
        return fr
    k = (m / fr["apy_pct_mid"]) ** MODEL2_W
    for key in ("apy_pct_lo", "apy_pct_mid", "apy_pct_hi"):
        fr[key] = fr[key] * k
    if "apy_pct_adj" in fr:
        fr["apy_pct_adj"] = np.asarray(fr["apy_pct_adj"]) * k
    fr["m2"] = m
    fr["m2_k"] = k
    fr.setdefault("steps", []).append(["m2", float(fr["apy_pct_mid"])])
    return fr


def fair_for(t, pool, growth, prior_only=False, min_comps=5, smooth=True):
    """Comps and fair range for one target. Returns (comps, fair, widened) or None.

    Smoothing: some markets have gaps (quarterbacks are paid as starters or
    as backups, with few deals in between), so a few production points can
    swing the comps and double the price. The fair middle is the weighted
    average (on a log scale) of the prices at his production and at 4 and 8
    points either side, so the price moves gradually with production."""
    got = _fair_at(t, pool, growth, prior_only, min_comps)
    if got is None:
        return got
    if not smooth:
        return got[0], m2_blend(t, pool, got[1]), got[2]
    comps, fr, widened = got
    logs, ws = [], []
    for d, w in SMOOTH:
        if d == 0:
            mid = fr["apy_pct_mid"]
        else:
            t2 = t.copy()
            t2["prod_pct"] = float(min(100.0, max(1.0, t.prod_pct + d)))
            g2 = _fair_at(t2, pool, growth, prior_only, min_comps)
            if g2 is None:
                continue
            mid = g2[1]["apy_pct_mid"]
        if mid and mid > 0:
            logs.append(math.log(mid)); ws.append(w)
    if logs and fr["apy_pct_mid"] > 0:
        k = math.exp(sum(l * w for l, w in zip(logs, ws)) / sum(ws)) / fr["apy_pct_mid"]
        for key in ("apy_pct_lo", "apy_pct_mid", "apy_pct_hi"):
            fr[key] = fr[key] * k
        if "apy_pct_adj" in fr:
            fr["apy_pct_adj"] = np.asarray(fr["apy_pct_adj"]) * k
        fr["smooth_k"] = k
        fr.setdefault("steps", []).append(["smooth", float(fr["apy_pct_mid"])])
    return comps, m2_blend(t, pool, fr), widened


COMP_COLS = ["deal_id", "position", "year_signed", "age", "prod_pct", "deal_type", "draft_round", "prior_pct", "term",
             "starter_last", "apy_pct", "gtd_share", "years", "cash3_share", "out_year"]
_MARKETS = {}


def _market(pool, position):
    """The pool's deals at one position and its sibling, with only the columns pricing reads: a table,
    and the same columns as plain arrays. Cut once per position, because every price needs it."""
    key = (id(pool), position)
    if key not in _MARKETS:
        near = pool.position.isin([position, SIBLINGS.get(position, position)])
        sub = pool.loc[near, [c for c in COMP_COLS if c in pool]]
        a = {c: sub[c].to_numpy() for c in ("year_signed", "age", "prod_pct")}
        a.update({c: sub[c].to_numpy(dtype=object) for c in ("deal_id", "position", "deal_type")})
        a["band"] = np.array([draft_band(r) for r in sub.draft_round]) if "draft_round" in sub else None
        a["first"] = sub.prior_pct.isna().to_numpy() if "prior_pct" in sub else None
        a["term"] = sub.term.to_numpy() if "term" in sub else None
        a["starter"] = sub.starter_last.fillna(0).to_numpy() if "starter_last" in sub else None
        _MARKETS[key] = (pool, sub, a)  # holding the pool keeps its id from being reused
    return _MARKETS[key][1:]


def comp_weights(target, pool, age_bw=2.5, prod_bw=None, prior_only=False, years=None, mix=0.15):
    """prior_only: use only deals from earlier league years (the backtest's
    "as if we'd published it before he signed" mode)."""
    y = target.year_signed
    yrs = years or COMP_YEARS
    market, a = _market(pool, target.position)
    year = a["year_signed"]
    if prior_only:
        at = np.flatnonzero((year < y) & (year >= y - yrs))
    else:
        at = np.flatnonzero((year <= y) & (year > y - yrs) & (a["deal_id"] != target.deal_id))
    if not len(at):
        return market.iloc[at].copy()
    kind, year = a["deal_type"][at], year[at]
    pos_w = np.where(a["position"][at] == target.position, 1.0, 0.5)
    age_w = np.exp(-0.5 * ((a["age"][at] - target.age) / age_bw) ** 2)
    prod_w = np.exp(-0.5 * ((a["prod_pct"][at] - target.prod_pct) / (prod_bw or PROD_BW)) ** 2)
    # Rookie extensions are their own market; free agent and re-sign deals overlap
    rookie = kind == "rookie_ext"
    rookie_mix = rookie != (target.deal_type == "rookie_ext")
    type_w = np.where(kind == target.deal_type, 1.0, np.where(rookie_mix, mix, 0.4))
    rec_w = RECENCY ** (y - year)
    # Rookie extensions: draft pedigree matters (a 1st-rounder's extension is
    # a different market from a 6th-rounder's). Bands: round 1, rounds 2-3, 4+/undrafted.
    if target.deal_type == "rookie_ext":
        gap = np.abs(a["band"][at] - draft_band(getattr(target, "draft_round", np.nan)))
        type_w = type_w * np.where(rookie, np.where(gap == 0, 1.0, np.where(gap == 1, 0.5, 0.25)), 1.0)
    # First market deal (no earlier veteran contract): these players are paid
    # on draft pedigree and tape as much as on stats, so lean on other first
    # deals by players drafted in the same band.
    if FIRST_DEAL_W < 1 and pd.isna(getattr(target, "prior_pct", np.nan)) and a["first"] is not None:
        gap = np.abs(a["band"][at] - draft_band(getattr(target, "draft_round", np.nan)))
        band_w = np.where(gap == 0, 1.0, np.where(gap == 1, 0.6, 0.35))
        type_w = type_w * np.where(a["first"][at], band_w, FIRST_DEAL_W)
    # Contract length: a one-year prove-it deal and a five-year commitment are
    # different markets, so lean on comps of a similar length when we know it.
    len_w = 1.0
    ty = getattr(target, "term", np.nan)
    if LEN_DECAY < 1 and ty == ty and ty and a["term"] is not None:
        len_w = np.power(LEN_DECAY, np.abs(a["term"][at] - min(ty, 5)))
    # Quarterbacks are paid as starters or as backups. A QB who started most
    # of last season is compared mostly with QBs who had (and the reverse).
    role_w = 1.0
    if STARTER_W < 1 and target.position == "QB" and a["starter"] is not None:
        ts = getattr(target, "starter_last", np.nan)
        if ts == ts:
            role_w = np.where((a["starter"][at] >= STARTER_CUT) == (ts >= STARTER_CUT), 1.0, STARTER_W)
    weight = pos_w * age_w * prod_w * type_w * rec_w * len_w * role_w
    real = weight > 0.01
    comps = market.iloc[at[real]].copy()
    comps["weight"] = weight[real]
    return comps.sort_values("weight", ascending=False, kind="stable", key=lambda w: w.round(12))


STARTER_CUT = 0.75  # started this share of the games he played last season (6+ games)
STARTER_W = 0.3  # QB comps in the other role (starter vs backup) count this much
LEN_DECAY = 0.20  # a comp one contract year longer or shorter counts 20%, two years 4%
MAX_AGE_SLOPE = 0.10  # at most 10% less pay per year older


def fit_slopes(x, ages, ly, w, n_eff):
    """Weighted least squares of log pay on production and age across the comps.
    Production can only raise pay (0 to MAX_SLOPE per point); age can only
    lower it (0 to MAX_AGE_SLOPE per year)."""
    if n_eff < 6:
        return 0.0, 0.0
    use_p, use_a = np.ptp(x) > 8, np.ptp(ages) > 2
    cols = [np.ones_like(x)]
    if use_p:
        cols.append(x - np.average(x, weights=w))
    if use_a:
        cols.append(ages - np.average(ages, weights=w))
    if len(cols) == 1:
        return 0.0, 0.0
    X = np.column_stack(cols)
    sw = np.sqrt(w)
    beta = np.linalg.lstsq(X * sw[:, None], ly * sw, rcond=None)[0]
    i = 1
    sp = sa = 0.0
    if use_p:
        sp = float(np.clip(beta[i], 0.0, MAX_SLOPE)); i += 1
    if use_a:
        sa = float(np.clip(beta[i], -MAX_AGE_SLOPE, 0.0))
    return sp, sa


def fair_range(target, comps, growth=None):
    """Fair APY (% of cap) range, guarantee share range and length range.

    Pay rises faster than linearly at the top of each position, so we fit
    log(APY % of cap) against production across the weighted comps. Each comp
    is then moved along that line to this player's production, and the fair
    range is the weighted 25th-75th percentile of those adjusted comps.
    """
    w = comps.weight.values
    n_eff = w.sum() ** 2 / (w ** 2).sum()
    x = comps.prod_pct.values
    g = (growth or {}).get(target.position, 0.0)
    years_back = (target.year_signed - comps.year_signed).values
    ly = np.log(comps.apy_pct.clip(lower=0.05).values) + years_back * math.log(1 + g)
    ages = comps.age.values
    slope, age_slope = fit_slopes(x, ages, ly, w, n_eff)
    # move each comp to this player's production and age, never more than 25% either way
    shift = np.clip(slope * (target.prod_pct - x) + age_slope * (target.age - ages), -MAX_SHIFT, MAX_SHIFT)
    adj = np.exp(ly + shift)
    lo, mid, hi = wquantile(adj, w, [0.25, 0.5, 0.75])
    # Market ceiling: fair can't run past the richest comparable deal at the
    # position (moved to today's market). Production adjustments alone
    # shouldn't invent a record contract.
    same_pos = (comps.position == target.position).values
    ceiling = CEIL_LIFT * (float(np.exp(ly[same_pos]).max()) if same_pos.any() else float(np.exp(ly).max()))
    raw = comps.apy_pct.values
    ceiling_raw = float(raw[same_pos].max()) if same_pos.any() else float(raw.max())
    mid = min(mid, ceiling)
    hi = min(hi, ceiling * 1.05)
    lo = min(lo, mid)
    # How spread out comparable deals are (log scale, like a standard deviation)
    spread = float(np.clip(math.log(hi / lo) / 1.35 if lo > 0 else MAX_SPREAD, MIN_SPREAD, MAX_SPREAD))
    lo, hi = min(lo, mid * math.exp(-0.5 * spread)), max(hi, mid * math.exp(0.5 * spread))
    hi = min(hi, max(ceiling * 1.05, mid * 1.05))
    return {
        "spread": spread, "steps": [["comps", float(mid)]],
        "apy_pct_lo": lo, "apy_pct_mid": mid, "apy_pct_hi": hi,
        "apy_pct_adj": adj, "ceiling": ceiling, "ceiling_raw": ceiling_raw, "n_eff": n_eff, "slope": slope, "age_slope": age_slope, "growth": g,
        "gtd_share": wquantile(comps.gtd_share.values, w, [0.25, 0.5, 0.75]),
        "years": wquantile(comps.years.values, w, [0.25, 0.5, 0.75]),
        "cash3_share": wquantile(comps.cash3_share.fillna(100).values, w, [0.25, 0.5, 0.75]),
    }


TOP_FLOOR_FROM = 90     # production where the top-of-market floor is at full strength
TOP_FLOOR_RAMP = 5.0    # ...phasing in from 85
FLOOR_SPREAD = MIN_SPREAD  # spread when the floor sets the price
TOP_FLOOR_MAX_AGE = 30.5  # the floor is for players in their prime
TOP_FLOOR_FADE_FROM = 30.0  # when TOP_FLOOR_FADE_TO is set, the floor fades between these ages
TOP_FLOOR_FADE_TO = 33.0
CEIL_LIFT = 1.05          # how far past the richest comparable deal the fair middle may go
ANCHOR_WEIGHT = 0.45    # how much a post-release contract counts
FIRST_DEAL_W = 0.5      # weight of veterans' later deals as comps for a first market deal
PRIOR_SKIP_ONE_YEAR = False  # ignore a last contract that was a one-year deal
PRIOR_WEIGHT = 0.50     # how much his last veteran contract counts
PRIOR_FADE = 1.00       # ...fading each league year past two since it was signed (1 = no fade)


def market_checks(t, fr):
    """Two checks on the comp-based range, both from the market itself.

    Top of market: comps can't see that the best players at a position get
    the richest deals. For a proven star (elite in each of his last two
    seasons, 30 or younger) with production 90 or more (phasing in from 85), the middle of the range is at
    least 70% (at 90) to 90% (at 100) of the richest comparable deal's share
    of the cap, as signed.

    Released: if he was cut from a real veteran deal in the last two league
    years, the contract he signed afterward counts ANCHOR_WEIGHT (geometric blend).

    Last contract: otherwise, if he has signed a veteran deal before, what
    the market paid him then (as a share of that year's cap) counts
    PRIOR_WEIGHT, fading by PRIOR_FADE a year once it is more than two league years old. Teams see
    tape and medicals that box scores don't; his last price carries some of that.
    """
    lo, mid, hi = fr["apy_pct_lo"], fr["apy_pct_mid"], fr["apy_pct_hi"]
    fr["floor"] = None
    if TOP_FLOOR_FADE_TO:
        # fades out with age instead of switching off: full strength through
        # TOP_FLOOR_FADE_FROM, gone at TOP_FLOOR_FADE_TO
        age_k = float(np.clip((TOP_FLOOR_FADE_TO - t.age) / (TOP_FLOOR_FADE_TO - TOP_FLOOR_FADE_FROM), 0, 1))
    else:
        age_k = 1.0 if t.age <= TOP_FLOOR_MAX_AGE else 0.0
    # phases in over the 5 production points below TOP_FLOOR_FROM, so a
    # fraction of a point can't swing the price by millions
    ramp = float(np.clip((t.prod_pct - (TOP_FLOOR_FROM - TOP_FLOOR_RAMP)) / TOP_FLOOR_RAMP, 0, 1)) if TOP_FLOOR_RAMP else float(t.prod_pct >= TOP_FLOOR_FROM)
    if ramp > 0 and getattr(t, "proven_elite", False) and age_k > 0:
        f = age_k * ramp * (0.70 + 0.20 * max(0.0, t.prod_pct - TOP_FLOOR_FROM) / (100 - TOP_FLOOR_FROM))
        floor = f * fr["ceiling_raw"]
        if floor > mid:
            k = floor / mid
            lo, mid, hi = lo * k, floor, max(hi * k, floor)
            fr["floor"] = floor
            fr.setdefault("steps", []).append(["floor", float(mid)])
            if FLOOR_SPREAD:
                # priced off the top of the market, where deals sit close
                # together, not off the wider spread of the comps below him
                fr["spread"] = min(fr["spread"], FLOOR_SPREAD)
                lo, hi = max(lo, mid * math.exp(-0.5 * fr["spread"] * 1.35)), min(hi, mid * math.exp(0.5 * fr["spread"] * 1.35))
    fr["anchor"] = None
    if getattr(t, "released_recent", False) and pd.notna(getattr(t, "anchor_pct", np.nan)) and t.anchor_pct > 0:
        k = (t.anchor_pct / mid) ** ANCHOR_WEIGHT
        lo, mid, hi = lo * k, mid * k, hi * k
        fr["anchor"] = t.anchor_pct
        fr.setdefault("steps", []).append(["anchor", float(mid)])
    fr["prior"], fr["prior_w"] = None, None
    pp = getattr(t, "prior_pct", np.nan)
    if fr["anchor"] is None and pd.notna(pp) and pp > 0:
        w = PRIOR_WEIGHT * PRIOR_FADE ** max(0, getattr(t, "prior_ago", 0) - 2)
        k = (pp / mid) ** w
        lo, mid, hi = lo * k, mid * k, hi * k
        fr["prior"], fr["prior_w"] = pp, w
        fr.setdefault("steps", []).append(["prior", float(mid)])
    fr["apy_pct_adj"] = fr["apy_pct_adj"] * (mid / fr["apy_pct_mid"])
    fr["apy_pct_lo"], fr["apy_pct_mid"], fr["apy_pct_hi"] = lo, mid, hi
    return fr


# ---------------------------------------------------------------- grades
LETTERS = [(90, "A+"), (82, "A"), (75, "A-"), (66, "B+"), (48, "B"), (42, "B-"),
           (36, "C+"), (30, "C"), (24, "C-"), (18, "D+"), (12, "D"), (0, "F")]


def letter(score):
    for cut, l in LETTERS:
        if score >= cut:
            return l
    return "F"


VERDICTS = [(85, "OVERPAID"), (66, "PLAYER-FRIENDLY"), (34, "FAIR"), (15, "TEAM-FRIENDLY"), (-999, "BARGAIN")]


def verdict(net):
    """One plain verdict for the deal. `net` is the money score (50 = paid
    exactly fair) nudged by structure. Without structure, the cut points sit
    at 0.5 and 1.3 "spreads" above or below the fair midpoint."""
    for cut, v in VERDICTS:
        if net >= cut:
            return v
    return "BARGAIN"


GRADE_MAX_SPREAD = 0.45
CLOSE_CALL = 0.05  # a verdict that a price this much higher or lower would change is a close call


def close_call(r):
    """(the verdict next door, the price that would earn it as a multiple of
    what he signed for) when a price within CLOSE_CALL would change the
    verdict, else None. The deal's guarantee, early cash and exit stay as they are."""
    spread = min(r.fair_spread, GRADE_MAX_SPREAD)
    best = None
    for i, (cut, above) in enumerate(VERDICTS[:-1]):
        money = cut - 0.5 * (r.p_struct - r.t_struct)
        if not 0 < money < 100:
            continue  # no price gets there with these terms
        k = math.exp(1.5 * math.atanh((money - 50) / 50) * spread) / r.money_ratio
        other = VERDICTS[i + 1][1] if r.verdict == above else above if r.verdict == VERDICTS[i + 1][1] else None
        if other and abs(math.log(k)) <= math.log(1 + CLOSE_CALL) and (best is None or abs(math.log(k)) < abs(math.log(best[1]))):
            best = (other, k)
    return best


def grade(target, comps, fr):
    """Money decides most of each grade. Structure nudges it by up to
    15 points either way: guarantees and early cash help the player; a low
    guarantee and an early cheap exit help the team."""
    w = comps.weight.values
    ratio = target.apy_pct / fr["apy_pct_mid"]
    # z: how many "spreads" above (+) or below (-) the fair midpoint he was paid
    # A very wide comp range shouldn't let a deal 60% over the middle pass as
    # fair, so the spread used for grading is capped.
    z = math.log(ratio) / min(fr["spread"], GRADE_MAX_SPREAD)
    money = 50 + 50 * math.tanh(z / 1.5)
    gtd = wpercentile_of(target.gtd_share, comps.gtd_share.values, w)
    cash = wpercentile_of(target.cash3_share if pd.notna(target.cash3_share) else 100,
                          comps.cash3_share.fillna(100).values, w)
    rel_out = lambda o, yrs: (o if pd.notna(o) else yrs) / max(yrs, 1)
    t_out = rel_out(target.out_year, target.years)
    c_out = np.array([rel_out(o, y) for o, y in zip(comps.out_year, comps.years)])
    flex = 100 - wpercentile_of(t_out, c_out, w)  # higher = earlier exit for team

    p_struct = (0.6 * gtd + 0.4 * cash - 50) * 0.3
    t_struct = (0.5 * (100 - gtd) + 0.5 * flex - 50) * 0.3
    if bool(target.get("details_pending", False)):
        p_struct = t_struct = 0.0
    player = float(np.clip(money + p_struct, 0, 100))
    team = float(np.clip(100 - money + t_struct, 0, 100))
    net = money + 0.5 * (p_struct - t_struct)
    return {
        "money_ratio": round(ratio, 3), "money_z": round(z, 2), "money_score": round(money, 1),
        # + 0.0 turns a rounded "-0.0" into "0.0"
        "gtd_pct_rank": round(gtd, 1) + 0.0, "cash_pct_rank": round(cash, 1) + 0.0,
        "flex_pct_rank": round(flex, 1) + 0.0,
        "player_score": round(player, 1), "team_score": round(team, 1),
        "player_grade": letter(player), "team_grade": letter(team),
        "p_struct": round(p_struct, 1), "t_struct": round(t_struct, 1), "net": round(net, 1),
        "verdict": verdict(net),
    }


MAX_PROCS = 4  # a build container can report its host's CPUs; more workers than it really has only costs memory


def pmap(fn, n_items):
    """Run fn(i) for i in range(n_items) on every CPU (fork shares memory, so
    workers read the module globals set before the call). Falls back to a
    plain loop where fork isn't available."""
    import multiprocessing as mp
    import os
    procs = min(os.cpu_count() or 1, MAX_PROCS)
    if procs < 2 or "fork" not in mp.get_all_start_methods():
        return [fn(i) for i in range(n_items)]
    with mp.get_context("fork").Pool(procs) as p:
        return p.map(fn, range(n_items), chunksize=max(1, n_items // (procs * 8)))


_RUN = {}


def _grade_row(i):
    graded, pool, growth, min_comps = _RUN["ctx"]
    t = graded.iloc[i]
    rec = {"status": None}
    if t.deal_type == "tag":
        rec["status"] = "TAG"
    elif t.deal_type == "tender":
        rec["status"] = "TENDER"
    elif t.deal_type == "option":
        rec["status"] = "OPTION"
    elif t.deal_type in (None, "rookie_or_min"):
        rec["status"] = "ROOKIE" if t.otc_type == "Drafted" else "MINIMUM"
    elif t.is_minimum:
        rec["status"] = "MINIMUM"
    elif pd.isna(t.age) or pd.isna(t.prod_pct) or t.prod_pct == 0 or t.get("games_last2", 1) == 0:
        # no age, or he didn't play in either of the two seasons before
        # signing (a return from retirement, a long injury): nothing to grade on
        rec["status"] = "NO_DATA"
    else:
        got = fair_for(t, pool, growth, min_comps=min_comps)
        if got is None:
            rec["status"] = "THIN"
        else:
            comps, fr, widened = got
            rec["widened"] = widened
            g = grade(t, comps, fr)
            rec.update(g)
            rec["status"] = "GRADED"
            rec["fair"] = {k: v for k, v in fr.items() if k != "apy_pct_adj"}
            adj = fr["apy_pct_adj"]
            order = np.argsort(-np.round(comps.weight.values, 12), kind="stable")
            rec["comps"] = [[comps.deal_id.values[i], float(comps.weight.values[i]), float(adj[i])]
                            for i in order[:40]]
            rec["dots"] = [round(float(adj[i]), 3) for i in order[:60]]
            rec["n_comps"] = int(len(comps))
    return t.deal_id, rec


def run(c, min_comps=5, growth=None):
    pool = comp_pool(c)
    growth = growth if growth is not None else market_growth(c)
    graded = c[(c.year_signed >= GRADED_FROM)].copy()
    _RUN["ctx"] = (graded, pool, growth, min_comps)
    return dict(pmap(_grade_row, len(graded)))
