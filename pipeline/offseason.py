"""Offseason tools: franchise tag prices, the scarcity premium for the best
free agents in a class, and the cut-or-keep decision.

All three answer the same question a front office asks every March: what
does this player cost, what is he worth, and what else could the money buy?
"""
import math

import numpy as np
import pandas as pd

import valuation as V
import war as W

# ------------------------------------------------------------------ franchise tag
# The tag groups positions more broadly than Fair Catch does: every lineman
# shares one number, and kickers and punters share one.
TAG_GROUP = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE",
             "LT": "OL", "LG": "OL", "C": "OL", "RG": "OL", "RT": "OL",
             "ED": "DE", "IDL": "DT", "LB": "LB", "CB": "CB", "S": "S", "K": "K/P", "P": "K/P"}
TAG_LABEL = {"QB": "Quarterback", "RB": "Running back", "WR": "Wide receiver", "TE": "Tight end",
             "OL": "Offensive line", "DE": "Defensive end", "DT": "Defensive tackle", "LB": "Linebacker",
             "CB": "Cornerback", "S": "Safety", "K/P": "Kicker / punter"}
# The league's announced 2026 non-exclusive franchise tags ($M), reported by
# NBC Sports / Pro Football Talk. Next year's tag rolls these forward.
TAG_2026 = {"QB": 43.895, "RB": 14.293, "WR": 27.298, "TE": 15.045, "OL": 25.773, "DE": 24.434,
            "DT": 27.127, "LB": 26.865, "CB": 21.161, "S": 20.149, "K/P": 6.649}
TAG_SOURCE = "https://www.nbcsports.com/nfl/profootballtalk/rumor-mill/news/nfl-announces-franchise-tag-transition-tag-values-for-2026"
TAG_BASE_YEAR = 2026


def _tag_share(cap, group, year):
    """The tag formula's share of the cap: the five biggest cap numbers in the
    group for each of the five prior league years, each as a share of that
    year's cap, averaged. Edge rushers are listed as DE or LB depending on
    the team's scheme, so those two move together."""
    pos = [p for p, g in TAG_GROUP.items() if g == group]
    if group in ("DE", "LB"):
        pos = [p for p, g in TAG_GROUP.items() if g in ("DE", "LB")]
    n = 10 if group in ("DE", "LB") else 5
    vals = []
    for y in range(year - 5, year):
        x = cap[(cap.season == y) & cap.position.isin(pos)].cap.nlargest(n)
        if len(x) and y in V.CAP:
            vals.append(x.mean() / V.CAP[y])
    return float(np.mean(vals)) if vals else None


def tag_prices(cap, year):
    """Estimated non-exclusive franchise tag for `year`, as % of the cap.
    The league's 2026 numbers carried forward by how much the five-year top
    of each group moved. The tag also can't be less than 120% of his own
    cap number the year before (see player_tag)."""
    cap = cap.drop_duplicates(["season", "otc_id"])
    out = {}
    for g, base in TAG_2026.items():
        now, then = _tag_share(cap, g, year), _tag_share(cap, g, TAG_BASE_YEAR)
        base_pct = base / V.CAP[TAG_BASE_YEAR] * 100
        out[g] = base_pct * (now / then if now and then else 1.0)
    return out


def tagged_before(contract_history, year):
    """How many straight years he's been tagged by now (0, 1, 2)."""
    tags = sorted({int(h["year_signed"]) for h in (contract_history if contract_history is not None else [])
                   if h.get("contract_type") == "Franchise" and h.get("year_signed")})
    n, y = 0, year - 1
    while y in tags:
        n, y = n + 1, y - 1
    return n


def player_tag(x, tags, prev_cap_m, times, cap_m):
    """His tag price in $M: the position number, or 120% of last year's cap
    number if that's more. A second straight tag is 120% of the first, a
    third 144% (or the quarterback tag, if more)."""
    g = TAG_GROUP.get(x["position"])
    if g is None:
        return None
    base = tags[g] * cap_m / 100
    if times >= 2:
        return max(1.44 * (prev_cap_m or 0), tags["QB"] * cap_m / 100)
    return max(base, 1.2 * (prev_cap_m or 0))


def tag_read(price_m, fa_mid_m, fa_hi_m, stay_mid_m):
    """When does tagging make sense? The tag is one guaranteed year with no
    long-term risk. It's a good tool when one year at the tag price costs no
    more than his yearly value on the open market."""
    if price_m is None or not fa_mid_m:
        return None, ""
    r = price_m / fa_mid_m
    if r <= 1.0:
        return "Tag works", "The tag costs no more than his open-market price for one year, with no long-term risk. A strong tag candidate."
    if r <= 1.2:
        return "Tag to buy time", "A little over his market price, but it holds his rights while the two sides work on a long deal."
    return "Tag is too pricey", "The tag pays well above his market price. A long-term deal, or letting him test the market, costs less."


# ------------------------------------------------------------------ scarcity
SCARCE_TOP = 3        # the best few free agents at a position
SCARCE_MAX = 1.15


def scarcity(bt):
    """How much more the best free agents at a position sign for than the
    model's fair price, compared with everyone else. Measured on the backtest:
    rank each open-market deal by production within its position and year,
    then compare the median gap to the fair price for the top 3 with the rest."""
    if bt is None or not len(bt):
        return {"factor": 1.0, "top": float("nan"), "rest": float("nan"), "n": 0}
    b = bt[(bt.deal_type == "free_agent") & bt.fair_mid.notna() & (bt.fair_mid > 0)].copy()
    b["rk"] = b.groupby(["position", "year_signed"]).prod_pct.rank(ascending=False, method="first")
    # projections don't know the length, so compare with the length-blind price
    ref = b.fair_mid_open.where(b.fair_mid_open > 0, b.fair_mid) if "fair_mid_open" in b else b.fair_mid
    b["gap"] = np.log(b.apy_pct / ref)
    top = float(b[b.rk <= SCARCE_TOP].gap.median())
    rest = float(b[b.rk > SCARCE_TOP].gap.median())
    f = float(np.clip(math.exp(top - rest), 1.0, SCARCE_MAX))
    return {"factor": f, "top": top, "rest": rest, "n": int((b.rk <= SCARCE_TOP).sum()), "n_rest": int((b.rk > SCARCE_TOP).sum())}


def apply_scarcity(rows, factor):
    """Marks the top 3 by production at each position in the class and lifts
    their open-market range."""
    by = {}
    for x in rows:
        by.setdefault(x["position"], []).append(x)
    for pos, xs in by.items():
        xs.sort(key=lambda x: -x["prod"])
        for i, x in enumerate(xs):
            x["class_rank"] = i + 1
            x["class_n"] = len(xs)
            x["scarce"] = factor if i < SCARCE_TOP and factor > 1 else 1.0
            if x["scarce"] > 1:
                x["free_agent_base"] = x["free_agent"]
                x["free_agent"] = tuple(v * x["scarce"] for v in x["free_agent"])
                d = x["detail"].get("free_agent")
                if d:
                    for k in ("apy_pct_lo", "apy_pct_mid", "apy_pct_hi"):
                        d["fr"][k] = d["fr"][k] * x["scarce"]
    return rows


# ------------------------------------------------------------------ cut or keep
FILLIN_PROD = 50      # a starting-level veteran a team can sign to replace him
FILLIN_AGE = 28


def open_market(pos, age, prod, year, pool, growth, elite=False, draft_round=None, kind="free_agent",
                prior_pct=None, prior_ago=None):
    """His fair APY (% of cap) at this age and production: on the open market,
    or as a rookie extension (kind="rookie_ext", priced by draft round).
    prior_pct / prior_ago: his last veteran contract (% of cap, league years
    before this signing), weighed the same way as on the free agent pages."""
    t = pd.Series({"deal_id": "target", "position": pos, "year_signed": year, "draft_round": draft_round,
                   "deal_type": kind, "age": age, "prod_pct": prod, "released_recent": False,
                   "anchor_pct": None, "proven_elite": elite,
                   "prior_pct": prior_pct if prior_pct is not None else np.nan,
                   "prior_ago": prior_ago if prior_ago is not None else np.nan})
    got = V.fair_for(t, pool, growth)
    return got[1]["apy_pct_mid"] if got else None


def cut_decisions(team, bd, pool, growth, next_year, cap_m):
    """Adds his value, the fill-in cost and a call to each of a team's big
    cap hits for next season."""
    fill_cache = {}
    price = W.win_price_m(next_year - 1, cap_m)
    for x in team["cuts"]:
        b = bd.get(x.get("gsis"))
        x["call"], x["why"] = None, ""
        pos = x["position"]
        if pos not in fill_cache:
            fp = open_market(pos, FILLIN_AGE, FILLIN_PROD, next_year, pool, growth)
            fill_cache[pos] = (fp * cap_m / 100 if fp else None, W.wins_for_prod(pos, FILLIN_PROD))
        x["fill_cost"], x["fill_war"] = fill_cache[pos]
        if b is None or b[3] is None or b[3] < 1:
            x["value"], x["war"] = None, None
            x["call"], x["cls"] = "Can't value yet", "call-none"
            x["why"] = "Too few recent snaps to measure."
            continue
        age, prod = b[2], b[3]   # builder ages are already next season's
        v = open_market(pos, age, prod, next_year, pool, growth, elite=bool(b[5]))
        x["age"], x["prod"] = age, prod
        x["value"] = v * cap_m / 100 if v else None
        x["war"] = W.wins_for_prod(pos, prod)
        if x["value"] is None or x["fill_cost"] is None or price is None:
            x["call"], x["cls"] = "Can't value yet", "call-none"
            continue
        x["surplus"] = x["value"] - x["cap"]
        dw = (x["fill_war"] or 0) - (x["war"] or 0)          # wins gained (+) or lost (-) by swapping him out
        x["net"] = x["save"] - x["fill_cost"] + dw * price
        x["net_post"] = x["save_post"] - x["fill_cost"] + dw * price
        lost = -dw
        if x["net"] > 1.0:
            x["call"], x["cls"] = "Cut", "call-cut"
            x["why"] = (f"Cutting saves {_m(x['save'])}. A starting-level fill-in costs about {_m(x['fill_cost'])}"
                        + (f" and gives back {lost:.1f} wins" if lost > 0.05 else "")
                        + f". The team comes out about {_m(x['net'])} ahead.")
        elif x["net_post"] > 1.0:
            x["call"], x["cls"] = "Cut after June 1", "call-june"
            x["why"] = f"Only works as a June 1 release, which spreads the dead money and saves {_m(x['save_post'])} next year."
        elif x["surplus"] >= -0.10 * x["cap"]:
            x["call"], x["cls"] = "Keep", "call-keep"
            x["why"] = f"He's worth about {_m(x['value'])} on the open market, close to or above his {_m(x['cap'])} cap hit."
        elif x["save"] <= 0 and x["save_post"] <= 0:
            x["call"], x["cls"] = "Stuck: keep", "call-stuck"
            x["why"] = f"Paid more than he's worth ({_m(x['value'])}), but the guarantees mean cutting him costs more than keeping him."
        elif x["save"] <= 0:
            x["call"], x["cls"] = "Stuck: keep", "call-stuck"
            x["why"] = (f"Paid more than he's worth ({_m(x['value'])}). Only a June 1 release saves anything ({_m(x['save_post'])}), "
                        "and that isn't enough to replace what he gives.")
        else:
            x["call"], x["cls"] = "Trade or rework", "call-stuck"
            x["why"] = (f"Paid more than he's worth ({_m(x['value'])} vs a {_m(x['cap'])} cap hit), but after dead money and a fill-in, "
                        "cutting him doesn't come out ahead. A trade or a pay cut is the better move.")
    return team


def _m(v):
    if v is None:
        return "-"
    s = "-" if v < 0 else ""
    v = abs(v)
    return f"{s}${v:,.1f}M" if v >= 1 else f"{s}${v * 1000:,.0f}K"


# ------------------------------------------------------------------ similar deals
CLOSE_AGE = 2.5      # ages this far apart count about 60%
CLOSE_PROD = 6       # production this far apart counts about 60%
CLOSE_RECENCY = 0.85  # a deal one league year older counts 85%
CLOSE_MIN = 0.02     # past this (about 17 production points) nobody would call them similar
CLOSE_KEEP = 3       # ...but always show this many


def closest_players(pos, age, prod, pool, year, n=8, exclude=()):
    """The players most like him who signed in `year` or the three league years
    before it: same position, closest in age and production, each player once
    (his closest deal). For showing only; prices come from V.comp_weights.

    Pay plays no part, because picking players for their pay and then showing
    them beside a price would prove nothing. The kind of deal doesn't either:
    most stars sign extensions, so sorting by it hid the closest players."""
    p = pool[(pool.position == pos) & (pool.year_signed <= year) & (pool.year_signed > year - V.COMP_YEARS)
             & ~pool.gsis_id.isin(list(exclude))]
    if not len(p):
        return p
    w = (np.exp(-0.5 * ((p.age - age) / CLOSE_AGE) ** 2 - 0.5 * ((p.prod_pct - prod) / CLOSE_PROD) ** 2)
         * CLOSE_RECENCY ** (year - p.year_signed))
    # Rounded, so a tie falls in the same order on every computer.
    p = p.assign(sim=w.round(12)).sort_values("sim", ascending=False, kind="stable").drop_duplicates("gsis_id").head(n)
    return p[(p.sim >= CLOSE_MIN) | (np.arange(len(p)) < CLOSE_KEEP)]


def similar_deals(pos, age, prod, pool, before_year, n=8, exclude=()):
    """The closest past deals at his position by age and production, signed
    before `before_year` (older than the comps the price uses)."""
    p = pool[(pool.position == pos) & (pool.year_signed < before_year) & ~pool.gsis_id.isin(list(exclude))]
    if not len(p):
        return p
    w = np.exp(-0.5 * ((p.age - age) / 2.5) ** 2 - 0.5 * ((p.prod_pct - prod) / 10.0) ** 2)
    p = p.assign(sim=w).sort_values("sim", ascending=False, kind="stable")
    p = p.drop_duplicates("gsis_id")
    return p.head(n)


def outcome(row):
    """What happened to a deal, from Over The Cap's contract history."""
    for h in (row.contract_history if row.contract_history is not None else []):
        if h.get("year_signed") == row.year_signed and abs((h.get("apy") or 0) - row.apy) < 0.01:
            st, pe = h.get("status"), h.get("percent_earned")
            earned = f" ({pe * 100:.0f}% of the money earned)" if pe is not None and pe == pe else ""
            if st in ("Terminated", "June 1 Terminated"):
                return "Released early" + earned
            if st == "Traded":
                return "Traded" + earned
            if st == "Expired":
                return "Played it out"
            if st == "Active":
                return "Still active" + earned
            if st in ("Reserve", "Retired"):
                return "Retired" + earned
            return (st or "-") + earned
    return "-"


# ------------------------------------------------------------------ 5th-year option
def option_prices(cap, year):
    """Estimated 5th-year option for first-round picks, % of the cap, by tag
    group: the average of the 3rd to 25th highest cap numbers at the position
    (basic), or the 3rd to 20th if he met the playing-time bar. One Pro Bowl
    lifts it to the transition tag, two to the franchise tag."""
    cap = cap.drop_duplicates(["season", "otc_id"])
    cy = max(s for s in cap.season.unique() if s <= year)
    out = {}
    for g in TAG_2026:
        pos = [p for p, gg in TAG_GROUP.items() if gg == g]
        x = cap[(cap.season == cy) & cap.position.isin(pos)].cap.sort_values(ascending=False, kind="stable").values
        if len(x) >= 25 and cy in V.CAP:
            out[g] = (float(x[2:25].mean()) / V.CAP[cy] * 100, float(x[2:20].mean()) / V.CAP[cy] * 100)
    return out


def playing_time(shares):
    """The option's playing-time bar: 75% of snaps in two of his first three
    seasons, or 75% on average, or 50% in each."""
    s = [v for v in shares if v is not None]
    if not s:
        return False
    return sum(v >= 0.75 for v in s) >= 2 or (len(s) == 3 and (np.mean(s) >= 0.75 or all(v >= 0.5 for v in s)))


def future_classes(contracts, bd, pool, growth, next_year, cap_m, end_fn, pos_names, prod=None, cap=None, ahead=(1, 2)):
    """Players whose deals end after later seasons. Veterans: what they'd be
    worth on the open market at today's production and their age then.
    Players on rookie deals: what an extension is worth now (priced against
    other rookie extensions from the same draft range), plus the 5th-year
    option for first-round picks who haven't had it picked up yet."""
    a = contracts[contracts.gsis_id.notna()].copy()
    a = a.sort_values("year_signed", kind="stable").groupby("gsis_id").tail(1)
    a["end"] = a.apply(end_fn, axis=1)
    opts = option_prices(cap, next_year - 1) if cap is not None else {}
    shares = {}
    if prod is not None:
        for g, s, o_, d_ in prod[["gsis_id", "season", "off_share", "def_share"]].itertuples(index=False):
            shares[(g, int(s))] = max(o_ or 0, d_ or 0)
    out = {}
    for k in ahead:
        fy = next_year + k
        rows = []
        for r in a[a.end == fy - 1].itertuples():
            b = bd.get(r.gsis_id)
            hist = r.contract_history if r.contract_history is not None else []
            cur = [h for h in hist if h.get("year_signed") == r.year_signed]
            if b is None or r.position not in pos_names or (cur and cur[-1].get("status") != "Active"):
                continue
            age = b[2] + k
            if b[3] < 40 or age > 34:
                continue
            ctype = cur[-1].get("contract_type") if cur else None
            rookie = ctype in ("Drafted", "UDFA")
            dr = r.draft_round if pd.notna(r.draft_round) else None
            row = {"player": r.player, "position": r.position, "team": str(r.team).split("/")[-1], "age": age,
                   "prod": b[3], "apy": r.apy, "rookie": rookie, "war": W.get(r.gsis_id, next_year - 1), "gsis": r.gsis_id,
                   "draft_round": dr, "option": None, "note": ""}
            if rookie:
                v = open_market(r.position, b[2], b[3], next_year, pool, growth, elite=bool(b[5]), draft_round=dr, kind="rookie_ext")
                row["kind"] = "Extension now"
                row["age_now"] = b[2]
                row["open_pct"] = open_market(r.position, b[2], b[3], next_year, pool, growth, elite=bool(b[5]))
                dy = int(r.draft_year) if pd.notna(r.draft_year) else None
                if dr == 1 and dy and fy - 1 == dy + 3:
                    g = TAG_GROUP.get(r.position)
                    pt = playing_time([shares.get((r.gsis_id, s)) for s in (dy, dy + 1, dy + 2)])
                    if g in opts:
                        row["option"] = opts[g][1 if pt else 0] * cap_m / 100
                        row["option_basis"] = "playing-time level" if pt else "basic level"
                    row["note"] = (f"First-round pick: the team can pick up a 5th-year option for {fy} (decision by May {fy - 1}), "
                                   f"pushing free agency to {fy + 1}.")
                elif dy and next_year >= dy + 3:
                    row["note"] = "Eligible to extend now (after his third season)."
                elif dy:
                    row["note"] = f"Eligible to extend after the {dy + 2} season."
            else:
                # his current veteran deal is the "last contract" the market weighs,
                # k league years further back than it is today
                prior = b[7] if len(b) > 8 and b[7] is not None else None
                ago = (b[8] or 0) + k if prior is not None else None
                v = open_market(r.position, age, b[3], next_year, pool, growth, elite=bool(b[5]),
                                prior_pct=prior, prior_ago=ago)
                row["kind"] = "Open market"
                row["prior"] = prior
            if v is None:
                continue
            row["value"] = v * cap_m / 100
            rows.append(row)
        out[fy] = sorted(rows, key=lambda x: -x["value"])
    return out
