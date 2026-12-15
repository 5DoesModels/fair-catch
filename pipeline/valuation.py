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
CAP = {2016: 155.27, 2017: 167.0, 2018: 177.2, 2019: 188.2, 2020: 198.2, 2021: 182.5,
       2022: 208.2, 2023: 224.8, 2024: 255.4, 2025: 279.2, 2026: 301.2}

# Veteran minimum salary for players with 7+ accrued seasons, $ millions (CBA)
VET_MIN_7 = {2018: 1.015, 2019: 1.03, 2020: 1.05, 2021: 1.075, 2022: 1.12,
             2023: 1.165, 2024: 1.21, 2025: 1.255, 2026: 1.30}

GRADED_FROM = 2022
COMP_YEARS = 4  # this league year and the 3 before it
PEAK_CREDIT = 0.92  # best recent season counts at 92%
RECENCY = 0.70  # a comp from one league year earlier counts 70%
PROD_BW = 10       # production closeness: comps 10 points apart count ~60%
MAX_SLOPE = 0.025  # at most +2.5% pay per production point
MAX_SHIFT = math.log(1.25)
MIN_SPREAD = 0.20
MAX_SPREAD = 0.60
SIBLINGS = {"LT": "RT", "RT": "LT", "LG": "RG", "RG": "LG"}
TYPE_LABEL = {"rookie_ext": "Rookie extension", "free_agent": "Free agent",
              "re_sign": "Re-sign / extension"}


# ---------------------------------------------------------------- helpers
def wquantile(values, weights, qs):
    v = np.asarray(values, float)
    w = np.asarray(weights, float)
    o = np.argsort(v)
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


# ---------------------------------------------------------- classification
def classify(row):
    """Return (otc_contract_type, our_type, previous_team)."""
    hist = row.contract_history
    if hist is None or len(hist) == 0:
        return None, None, None
    hist = sorted(hist, key=lambda c: (c["year_signed"] or 0))
    idx = None
    for i, c in enumerate(hist):
        if c["year_signed"] == row.year_signed and abs((c["apy"] or 0) - row.apy) < 0.01:
            idx = i
    if idx is None:
        return "NOMATCH", None, None
    otc = hist[idx]["contract_type"]
    prev = hist[idx - 1] if idx > 0 else None
    prev_team = prev["team"] if prev else None
    if otc in ("Drafted", "UDFA", "SFA", "Practice", "ERFA"):
        return otc, "rookie_or_min", prev_team
    if otc in ("Franchise", "Transition"):
        return otc, "tag", prev_team
    if otc == "RFA" and row.years <= 1:
        return otc, "tender", prev_team
    if otc == "Extension":
        if prev and prev["contract_type"] in ("Drafted", "UDFA", "SFA"):
            return otc, "rookie_ext", prev_team
        return otc, "re_sign", prev_team
    # UFA, RFA (multi-year), Other
    same = prev_team is not None and (prev_team == row.team or prev_team.split("/")[0] in row.team)
    return otc, ("re_sign" if same else "free_agent"), prev_team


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


def prepare(contracts, players, prod):
    c = contracts.copy()
    c = c[c.year_signed >= GRADED_FROM - COMP_YEARS].copy()
    cls = c.apply(classify, axis=1, result_type="expand")
    c["otc_type"], c["deal_type"], c["prev_team"] = cls[0], cls[1], cls[2]

    dob = dict(players.dropna(subset=["gsis_id", "birth_date"])[["gsis_id", "birth_date"]].values)
    c["dob"] = [dob.get(g) or d for g, d in zip(c.gsis_id, c.date_of_birth)]
    c["age"] = [age_at(d, y) for d, y in zip(c.dob, c.year_signed)]

    c["cap"] = c.year_signed.map(CAP)
    c["apy_pct"] = c.apy / c.cap * 100           # APY as % of that year's cap
    c["gtd_pct_cap"] = c.guaranteed / c.cap * 100
    c["gtd_share"] = (c.guaranteed / c.value).clip(0, 1) * 100
    st = c.apply(structure, axis=1, result_type="expand")
    c["cash3"], c["out_year"] = st[0], st[1]
    n3 = c.years.clip(upper=3).fillna(1)
    c["cash3_share"] = c.cash3 / (n3 * c.apy) * 100  # >100 means front-loaded
    c["is_minimum"] = c.apy < 1.10 * c.year_signed.map(VET_MIN_7)

    # production: 60% last season, 40% the season before. A season he
    # didn't play at all (injury, suspension, out of the league) counts as
    # zero, but then the season he did play carries 85% of the weight.
    p = prod.set_index(["gsis_id", "season"]).production_pct
    def prod_for(g, y):
        a = p.get((g, y - 1)) if (g, y - 1) in p.index else None
        b = p.get((g, y - 2)) if (g, y - 2) in p.index else None
        if a is None and b is None:
            return 0.0
        if a is not None and b is not None:
            blend = .6 * a + .4 * b
        else:
            blend = .85 * (a if a is not None else b)
        # Teams pay for a proven peak: a great season followed by an injury
        # year shouldn't erase the great season.
        best = max(x for x in (a, b) if x is not None)
        return round(max(blend, PEAK_CREDIT * best), 1)
    c["prod_pct"] = [prod_for(g, y) if isinstance(g, str) else np.nan
                     for g, y in zip(c.gsis_id, c.year_signed)]
    c["prod_last"] = [p.get((g, y - 1), np.nan) if (g, y - 1) in p.index else 0.0
                      for g, y in zip(c.gsis_id, c.year_signed)]
    c["prod_prev"] = [p.get((g, y - 2), np.nan) if (g, y - 2) in p.index else 0.0
                      for g, y in zip(c.gsis_id, c.year_signed)]
    c["deal_id"] = (c.otc_id.astype(str) + "-" + c.year_signed.astype(str) + "-"
                    + c.team.str.replace("/", "-", regex=False).str.lower())
    c = c.drop_duplicates("deal_id")
    c = c.drop_duplicates(["player", "year_signed", "apy", "years"])
    return c


# ---------------------------------------------------------------- comps
def market_growth(c):
    """Yearly growth of each position's top of market, in % of cap.

    Uses the average of the 5 biggest deals signed each league year since
    2019 and fits a trend line. Older comps are moved forward by this rate
    so a 2022 deal is compared in 2025 terms. Capped at -3% to +6% a year.
    """
    v = comp_pool(c)
    out = {}
    for pos, g in v.groupby("position"):
        t = g[g.year_signed >= 2019].groupby("year_signed").apply(
            lambda x: math.log(x.apy_pct.nlargest(5).mean()))
        if len(t) >= 4:
            b = np.polyfit(t.index.values.astype(float), t.values, 1)[0]
            out[pos] = float(np.clip(math.exp(b) - 1, -0.03, 0.06))
        else:
            out[pos] = 0.0
    return out


def comp_pool(c):
    return c[c.deal_type.isin(["rookie_ext", "free_agent", "re_sign"])
             & ~c.is_minimum & c.age.notna() & c.prod_pct.notna()]


def comp_weights(target, pool):
    y = target.year_signed
    m = (pool.year_signed <= y) & (pool.year_signed > y - COMP_YEARS) & (pool.deal_id != target.deal_id)
    m &= pool.position.isin([target.position, SIBLINGS.get(target.position, target.position)])
    cand = pool[m].copy()
    if cand.empty:
        return cand
    pos_w = np.where(cand.position == target.position, 1.0, 0.5)
    age_w = np.exp(-0.5 * ((cand.age - target.age) / 2.5) ** 2)
    prod_w = np.exp(-0.5 * ((cand.prod_pct - target.prod_pct) / PROD_BW) ** 2)
    # Rookie extensions are their own market; free agent and re-sign deals overlap
    same = cand.deal_type == target.deal_type
    rookie_mix = (cand.deal_type == "rookie_ext") != (target.deal_type == "rookie_ext")
    type_w = np.where(same, 1.0, np.where(rookie_mix, 0.15, 0.4))
    rec_w = RECENCY ** (y - cand.year_signed)
    cand["weight"] = pos_w * age_w * prod_w * type_w * rec_w
    return cand[cand.weight > 0.01].sort_values("weight", ascending=False)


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
    slope = 0.0
    if n_eff >= 6 and np.ptp(x) > 8:
        xm = np.average(x, weights=w)
        ym = np.average(ly, weights=w)
        slope = np.sum(w * (x - xm) * (ly - ym)) / np.sum(w * (x - xm) ** 2)
        slope = float(np.clip(slope, 0.0, MAX_SLOPE))  # never pay less for more production
    # move each comp to this player's production, but never more than 25% either way
    shift = np.clip(slope * (target.prod_pct - x), -MAX_SHIFT, MAX_SHIFT)
    adj = np.exp(ly + shift)
    lo, mid, hi = wquantile(adj, w, [0.25, 0.5, 0.75])
    # Market ceiling: fair can't run past the richest comparable deal at the
    # position (moved to today's market). Production adjustments alone
    # shouldn't invent a record contract.
    same_pos = (comps.position == target.position).values
    ceiling = float(np.exp(ly[same_pos]).max()) if same_pos.any() else float(np.exp(ly).max())
    mid = min(mid, ceiling)
    hi = min(hi, ceiling * 1.05)
    lo = min(lo, mid)
    # How spread out comparable deals are (log scale, like a standard deviation)
    spread = float(np.clip(math.log(hi / lo) / 1.35 if lo > 0 else MAX_SPREAD, MIN_SPREAD, MAX_SPREAD))
    lo, hi = min(lo, mid * math.exp(-0.5 * spread)), max(hi, mid * math.exp(0.5 * spread))
    hi = min(hi, max(ceiling * 1.05, mid * 1.05))
    return {
        "spread": spread,
        "apy_pct_lo": lo, "apy_pct_mid": mid, "apy_pct_hi": hi,
        "apy_pct_adj": adj, "ceiling": ceiling, "n_eff": n_eff, "slope": slope, "growth": g,
        "gtd_share": wquantile(comps.gtd_share.values, w, [0.25, 0.5, 0.75]),
        "years": wquantile(comps.years.values, w, [0.25, 0.5, 0.75]),
        "cash3_share": wquantile(comps.cash3_share.fillna(100).values, w, [0.25, 0.5, 0.75]),
    }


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


def grade(target, comps, fr):
    """Money decides most of each grade. Structure nudges it by up to
    15 points either way: guarantees and early cash help the player; a low
    guarantee and an early cheap exit help the team."""
    w = comps.weight.values
    ratio = target.apy_pct / fr["apy_pct_mid"]
    # z: how many "spreads" above (+) or below (-) the fair midpoint he was paid
    z = math.log(ratio) / fr["spread"]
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
    player = float(np.clip(money + p_struct, 0, 100))
    team = float(np.clip(100 - money + t_struct, 0, 100))
    net = money + 0.5 * (p_struct - t_struct)
    return {
        "money_ratio": round(ratio, 3), "money_z": round(z, 2), "money_score": round(money, 1),
        "gtd_pct_rank": round(gtd, 1), "cash_pct_rank": round(cash, 1),
        "flex_pct_rank": round(flex, 1),
        "player_score": round(player, 1), "team_score": round(team, 1),
        "player_grade": letter(player), "team_grade": letter(team),
        "verdict": verdict(net),
    }


def run(c, min_comps=5, growth=None):
    pool = comp_pool(c)
    growth = growth if growth is not None else market_growth(c)
    graded = c[(c.year_signed >= GRADED_FROM)].copy()
    results = {}
    for _, t in graded.iterrows():
        rec = {"status": None}
        if t.deal_type == "tag":
            rec["status"] = "TAG"
        elif t.deal_type == "tender":
            rec["status"] = "TENDER"
        elif t.deal_type in (None, "rookie_or_min"):
            rec["status"] = "ROOKIE" if t.otc_type == "Drafted" else "MINIMUM"
        elif t.is_minimum:
            rec["status"] = "MINIMUM"
        elif pd.isna(t.age) or pd.isna(t.prod_pct) or t.prod_pct == 0:
            # no age, or he didn't play in either of the two seasons before
            # signing (a return from retirement, a long injury): nothing to grade on
            rec["status"] = "NO_DATA"
        else:
            comps = comp_weights(t, pool)
            if len(comps) < min_comps:
                rec["status"] = "THIN"
            else:
                fr = fair_range(t, comps, growth)
                g = grade(t, comps, fr)
                rec.update(g)
                rec["status"] = "GRADED"
                rec["fair"] = {k: v for k, v in fr.items() if k != "apy_pct_adj"}
                adj = fr["apy_pct_adj"]
                order = np.argsort(-comps.weight.values)
                rec["comps"] = [[comps.deal_id.values[i], float(comps.weight.values[i]), float(adj[i])]
                                for i in order[:12]]
                rec["dots"] = [round(float(adj[i]), 3) for i in order[:60]]
                rec["n_comps"] = int(len(comps))
        results[t.deal_id] = rec
    return results
