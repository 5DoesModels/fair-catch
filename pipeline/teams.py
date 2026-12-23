"""Team pages: how each roster's money is spent, and how that compares with
the teams that went deep in the playoffs.

Everything here comes from two public files:
  - contracts (Over The Cap via nflverse): each player's cap number by season
  - games (nflverse nfldata): results, so we know who won

The "blueprint" is measured, not assumed: for every season since 2016 we
take the four teams that reached the conference championship games and
compare how their cap was spent with the other 28.
"""
import math
import os

import numpy as np
import pandas as pd

import valuation as V

GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"

ABBR = {
    "ARI": "Cardinals", "ATL": "Falcons", "BAL": "Ravens", "BUF": "Bills", "CAR": "Panthers", "CHI": "Bears",
    "CIN": "Bengals", "CLE": "Browns", "DAL": "Cowboys", "DEN": "Broncos", "DET": "Lions", "GB": "Packers",
    "HOU": "Texans", "IND": "Colts", "JAX": "Jaguars", "KC": "Chiefs", "LA": "Rams", "LAR": "Rams", "LAC": "Chargers",
    "LV": "Raiders", "MIA": "Dolphins", "MIN": "Vikings", "NE": "Patriots", "NO": "Saints", "NYG": "Giants",
    "NYJ": "Jets", "PHI": "Eagles", "PIT": "Steelers", "SEA": "Seahawks", "SF": "49ers", "TB": "Buccaneers",
    "TEN": "Titans", "WAS": "Commanders", "OAK": "Raiders", "SD": "Chargers", "STL": "Rams",
}
CITY = {
    "Cardinals": "Arizona", "Falcons": "Atlanta", "Ravens": "Baltimore", "Bills": "Buffalo", "Panthers": "Carolina",
    "Bears": "Chicago", "Bengals": "Cincinnati", "Browns": "Cleveland", "Cowboys": "Dallas", "Broncos": "Denver",
    "Lions": "Detroit", "Packers": "Green Bay", "Texans": "Houston", "Colts": "Indianapolis", "Jaguars": "Jacksonville",
    "Chiefs": "Kansas City", "Rams": "Los Angeles", "Chargers": "Los Angeles", "Raiders": "Las Vegas",
    "Dolphins": "Miami", "Vikings": "Minnesota", "Patriots": "New England", "Saints": "New Orleans",
    "Giants": "New York", "Jets": "New York", "Eagles": "Philadelphia", "Steelers": "Pittsburgh",
    "Seahawks": "Seattle", "49ers": "San Francisco", "Buccaneers": "Tampa Bay", "Titans": "Tennessee",
    "Commanders": "Washington",
}
OFFENSE = {"QB", "RB", "FB", "WR", "TE", "LT", "LG", "C", "RG", "RT"}
OL = {"LT", "LG", "C", "RG", "RT"}
DEF_FRONT = {"IDL", "ED"}
SECONDARY = {"CB", "S"}
ROOKIE = ("Drafted", "UDFA")
FIRST = 2016

# The measures a blueprint is built from, with plain labels.
METRICS = [
    ("qb_pct", "Highest-paid QB's cap hit", "% of cap"),
    ("qb_rookie", "QB on his rookie deal", "share of teams"),
    ("rb_pct", "Top running back's cap hit", "% of cap"),
    ("off_share", "Share of player spending on offense", "%"),
    ("ol_pct", "Offensive line", "% of cap"),
    ("front_pct", "Pass rush and interior line", "% of cap"),
    ("sec_pct", "Secondary", "% of cap"),
    ("own_share", "Spent on players they drafted", "% of spending"),
    ("top5_share", "Top 5 players' share of spending", "%"),
]


def load_games(cache):
    path = os.path.join(cache, "games.csv")
    if not os.path.exists(path):
        import urllib.request
        urllib.request.urlretrieve(GAMES_URL, path)
    g = pd.read_csv(path)
    return g[g.season >= FIRST]


def records(games):
    """Per team-season: wins, losses, ties, point differential, playoff wins, how far they got."""
    rows = []
    for _, g in games.iterrows():
        if pd.isna(g.result):
            continue
        for side, opp, pts, opts in (("home", "away", g.home_score, g.away_score), ("away", "home", g.away_score, g.home_score)):
            rows.append({"season": int(g.season), "team": ABBR.get(g[f"{side}_team"], g[f"{side}_team"]),
                         "type": g.game_type, "win": pts > opts, "tie": pts == opts, "pf": pts, "pa": opts})
    d = pd.DataFrame(rows)
    reg = d[d.type == "REG"].groupby(["season", "team"]).agg(
        w=("win", "sum"), t=("tie", "sum"), g=("win", "size"), pf=("pf", "sum"), pa=("pa", "sum")).reset_index()
    reg["l"] = reg.g - reg.w - reg.t
    reg["pct"] = (reg.w + 0.5 * reg.t) / reg.g
    reg["diff"] = reg.pf - reg.pa
    post = d[d.type != "REG"]
    stage = {"WC": 1, "DIV": 2, "CON": 3, "SB": 4}
    reached = post.assign(stage=post.type.map(stage)).groupby(["season", "team"]).stage.max()
    champ = post[(post.type == "SB") & post.win].set_index(["season", "team"]).win
    reg["reached"] = [int(reached.get((s, t), 0)) for s, t in zip(reg.season, reg.team)]
    reg["champion"] = [bool(champ.get((s, t), False)) for s, t in zip(reg.season, reg.team)]
    return reg


GONE = ("Terminated", "June 1 Terminated", "Reserve", "Retired", "Deceased", "Claimed", "Inactive")


def cap_rows(contracts, games_played=None):
    """One row per player per season: team, position, cap number, drafted by
    that team, on a rookie deal, and whether he was still on the roster.

    A cap hit for a player who's gone is dead money: he signed with another
    team, or his deal was ended (released, retired) and he didn't play for
    the team that season. Each player's season table repeats on every
    contract row, so we keep one row per player."""
    games_played = games_played or {}
    c = contracts.sort_values("year_signed", kind="stable").groupby("otc_id").tail(1)
    out = []
    for r in c.itertuples():
        if r.season_history is None:
            continue
        hist = sorted([h for h in (r.contract_history if r.contract_history is not None else []) if h["year_signed"]],
                      key=lambda h: h["year_signed"])
        for s in r.season_history:
            try:
                y = int(s["year"])
            except (TypeError, ValueError):
                continue
            if y < FIRST or not s.get("team") or not s.get("cap_number"):
                continue
            team = s["team"]
            deal = [h for h in hist if h["year_signed"] <= y]
            cur = deal[-1] if deal else None
            ctype = cur["contract_type"] if cur else None
            moved = any(h["year_signed"] <= y and str(h["team"]).split("/")[-1] != team
                        and h["year_signed"] > max([d["year_signed"] for d in deal if str(d["team"]).split("/")[-1] == team] or [0])
                        for h in hist)
            ended = cur is not None and cur["status"] in GONE and games_played.get((r.gsis_id, y), 0) == 0
            out.append((y, team, r.player, r.position, float(s["cap_number"]), r.gsis_id,
                        r.draft_team == team, ctype in ROOKIE, r.otc_id, r.date_of_birth, not (moved or ended)))
    # Over The Cap's year-by-year table can lag for the current season (a
    # player who just signed has no row yet). Fill those with the new deal's
    # APY, on the team that signed him, if the deal is still active.
    now = max(V.CAP)
    have = {(row[8], row[0]) for row in out}
    act = contracts.reset_index(drop=True)
    act = act.loc[act.groupby("otc_id").year_signed.transform("max") == act.year_signed].groupby("otc_id").head(1)
    for r in act.itertuples():
        yrs = int(r.years) if pd.notna(r.years) else 1
        if (r.otc_id, now) in have or not (r.year_signed <= now <= r.year_signed + yrs - 1) or not r.apy:
            continue
        hist = r.contract_history if r.contract_history is not None else []
        cur = [h for h in hist if h["year_signed"] == r.year_signed]
        if not cur or cur[-1]["status"] != "Active" or cur[-1]["contract_type"] == "Practice":
            continue
        team = str(r.team).split("/")[-1]
        out.append((now, team, r.player, r.position, float(r.apy), r.gsis_id, r.draft_team == team,
                    cur[-1]["contract_type"] in ROOKIE, r.otc_id, r.date_of_birth, True))
    d = pd.DataFrame(out, columns=["season", "team", "player", "position", "cap", "gsis_id", "own", "rookie",
                                   "otc_id", "dob", "on_roster"])
    return d[d.team.isin(set(ABBR.values()))]


def cut_math(contracts, season):
    """For each player under contract next season: his cap hit, the dead money
    if he's cut before June 1, and what cutting him saves. From Over The Cap's
    year-by-year table: remaining signing-bonus proration plus any salary
    that's guaranteed."""
    c = contracts.sort_values("year_signed", kind="stable").groupby("otc_id").tail(1)
    nxt = season + 1
    out = {}
    for r in c.itertuples():
        if r.season_history is None:
            continue
        fut = {}
        for s in r.season_history:
            try:
                y = int(s["year"])
            except (TypeError, ValueError):
                continue
            if y >= nxt:
                fut[y] = s
        if nxt not in fut or not fut[nxt].get("cap_number"):
            continue
        cap = float(fut[nxt]["cap_number"])
        pro = sum(float(s.get("prorated_bonus") or 0) for s in fut.values())
        gtd = sum(float(s.get("guaranteed_salary") or 0) for s in fut.values())
        dead = pro + gtd
        dead_post = float(fut[nxt].get("prorated_bonus") or 0) + float(fut[nxt].get("guaranteed_salary") or 0)
        out[(r.otc_id, fut[nxt]["team"])] = {"player": r.player, "position": r.position, "gsis": r.gsis_id, "cap": cap, "dead": dead,
                                             "save": cap - dead, "save_post": cap - dead_post,
                                             "years_left": len(fut)}
    return out


def gone_players(contracts, cap, season):
    """Veteran deals a team ended early (release, retirement) that would still
    be running this season. The free data has no dead-money table, so the
    estimate is the guarantee he hadn't earned yet when the deal ended."""
    c = contracts.sort_values("year_signed", kind="stable").groupby("otc_id").tail(1)
    on = set(zip(cap[cap.season == season].otc_id, cap[cap.season == season].team))
    out = []
    for r in c.itertuples():
        for h in (r.contract_history if r.contract_history is not None else []):
            if not h["year_signed"] or h["status"] not in GONE:
                continue
            team = str(h["team"]).split("/")[-1]
            end = int(h["year_signed"]) + int(h.get("yrs") or 1) - 1
            if end < season or (h["apy"] or 0) < 3 or (r.otc_id, team) in on or team not in CITY:
                continue
            gtd, earned, total = h.get("guarantees") or 0, h.get("amount_earned") or 0, h.get("total") or 0
            # Over a deal's life, cap charges add up to the cash paid. So the
            # dead money left behind is roughly the cash he earned (plus any
            # guarantee still owed) minus the cap hits the team already took.
            charged = 0.0
            for sh in (r.season_history if r.season_history is not None else []):
                try:
                    yy = int(sh["year"])
                except (TypeError, ValueError):
                    continue
                if sh.get("team") == team and int(h["year_signed"]) <= yy < season:
                    charged += float(sh.get("cap_number") or 0)
            dead_est = max(0.0, earned + max(0.0, gtd - earned) - charged)
            out.append({"team": team, "player": r.player, "position": r.position, "signed": int(h["year_signed"]),
                        "apy": h["apy"], "years": int(h.get("yrs") or 1), "total": total, "gtd": gtd,
                        "earned": earned, "unpaid_gtd": max(0.0, gtd - earned), "dead_est": dead_est, "status": h["status"],
                        "left": end - season + 1})
    return pd.DataFrame(out)


def team_metrics(cap):
    rows = []
    for (y, t), g in cap.groupby(["season", "team"]):
        capy = V.CAP.get(y)
        if not capy:
            continue
        dead = g[~g.on_roster].cap.sum()
        g = g[g.on_roster]
        tot = g.cap.sum()
        if tot <= 0:
            continue
        qb = g[g.position == "QB"].sort_values("cap", ascending=False, kind="stable")
        rb = g[g.position == "RB"].cap.max() if (g.position == "RB").any() else 0.0
        top = g.cap.nlargest(5).sum()
        rows.append({
            "season": y, "team": t, "spent": tot, "spent_pct": 100 * tot / capy, "dead": dead,
            "dead_pct": 100 * dead / capy,
            "qb_pct": 100 * qb.cap.iloc[0] / capy if len(qb) else 0.0,
            "qb_name": qb.player.iloc[0] if len(qb) else "",
            "qb_rookie": 100.0 * bool(qb.rookie.iloc[0]) if len(qb) else 0.0,
            "rb_pct": 100 * rb / capy,
            "off_share": 100 * g[g.position.isin(OFFENSE)].cap.sum() / tot,
            "ol_pct": 100 * g[g.position.isin(OL)].cap.sum() / capy,
            "front_pct": 100 * g[g.position.isin(DEF_FRONT)].cap.sum() / capy,
            "sec_pct": 100 * g[g.position.isin(SECONDARY)].cap.sum() / capy,
            "own_share": 100 * g[g.own].cap.sum() / tot,
            "top5_share": 100 * top / tot,
        })
    return pd.DataFrame(rows)


TIERS = [("champ", "Champions", lambda d: d.champion), ("final4", "Final four", lambda d: d.reached >= 3),
         ("won1", "Won a playoff game", lambda d: d.reached >= 2), ("playoffs", "Made the playoffs", lambda d: d.reached >= 1),
         ("missed", "Missed the playoffs", lambda d: d.reached == 0)]


def blueprint(tm, rec, upto):
    """Medians (and middle half) for final-four teams vs everyone else."""
    d = tm.merge(rec[["season", "team", "reached", "champion", "pct"]], on=["season", "team"])
    d = d[d.season <= upto]
    final4 = d[d.reached >= 3]
    rest = d[d.reached < 3]
    out = {}
    for k, label, unit in METRICS:
        if k == "qb_rookie":
            out[k] = {"label": label, "unit": unit, "win": final4[k].mean(), "rest": rest[k].mean(),
                      "lo": None, "hi": None}
            continue
        out[k] = {"label": label, "unit": unit, "win": final4[k].median(), "rest": rest[k].median(),
                  "lo": final4[k].quantile(0.25), "hi": final4[k].quantile(0.75)}
    for k in out:
        out[k]["tiers"] = {key: (d[f(d)][k].mean() if k == "qb_rookie" else d[f(d)][k].median()) for key, _, f in TIERS}
        out[k]["tier_n"] = {key: int(f(d).sum()) for key, _, f in TIERS}
    champs = d[d.champion].sort_values("season", kind="stable")
    return out, final4, champs, d


def window(rec_now, rec_prev, m):
    """A plain read on where a team stands. Uses the current record, last
    season's record and the quarterback situation."""
    pct_now = rec_now["pct"] if rec_now is not None else 0.5
    pct_prev = rec_prev["pct"] if rec_prev is not None else 0.5
    blend = 0.65 * pct_now + 0.35 * pct_prev
    rookie_qb = m["qb_rookie"] > 0
    if blend >= 0.62:
        label, note = "In the window", "Winning now. Every dollar should go toward this season and next."
    elif blend >= 0.50:
        label, note = "On the edge", "Good enough to make a run with the right moves, not good enough to stand pat."
    elif blend >= 0.38:
        label, note = "Retooling", "Short of contending. Spend on players who'll still be good in two years."
    else:
        label, note = "Rebuilding", "Building for later. Avoid big money for veterans past their peak."
    if rookie_qb and blend >= 0.5:
        note += " A quarterback on a rookie deal is the cheapest window there is: push chips in now."
    return label, note


def checks_for(m, bp):
    out = []
    for k, info in bp.items():
        if k == "qb_rookie" or info["lo"] is None:
            continue
        v = m[k]
        ok = v <= info["hi"] if k == "dead_pct" else info["lo"] <= v <= info["hi"]
        out.append((k, info["label"], v, info["lo"], info["hi"], info["win"], ok))
    return out


def build_grade(checks):
    """Letter for how closely the money matches the final-four pattern."""
    if not checks:
        return "&ndash;", float("nan")
    score = 100 * sum(1 for c in checks if c[-1]) / len(checks)
    return V.letter(score), score


RESULT = {0: "Missed the playoffs", 1: "Lost in the wild card round", 2: "Lost in the divisional round",
          3: "Lost in the conference title game", 4: "Lost the title game"}


def build(contracts, cache, fa_rows, graded, prod=None, cap=None):
    games = load_games(cache)
    rec = records(games)
    played = {}
    if prod is not None:
        played = {(g, int(s)): int(n) for g, s, n in prod[["gsis_id", "season", "games"]].itertuples(index=False)}
    if cap is None:
        cap = cap_rows(contracts, played)
    tm = team_metrics(cap)
    season_now = int(rec.season.max())
    done = season_now - 1  # last finished season
    bp, final4, champs, all_years = blueprint(tm, rec, done)
    cuts = cut_math(contracts, season_now)
    gone = gone_players(contracts, cap, season_now)
    teams = sorted(set(ABBR.values()))
    out = []
    for t in teams:
        seasons = {}
        for y in sorted(tm[tm.team == t].season.unique()):
            if y > season_now:
                continue
            m = tm[(tm.team == t) & (tm.season == y)].iloc[0].to_dict()
            r = rec[(rec.team == t) & (rec.season == y)]
            r = r.iloc[0].to_dict() if len(r) else None
            ck = checks_for(m, bp)
            rows = cap[(cap.team == t) & (cap.season == y)].sort_values("cap", ascending=False, kind="stable")
            if r is None:
                result = "Season not played yet"
            elif r.get("champion"):
                result = "Won the title"
            elif y == season_now and r["reached"] == 0:
                result = "Season in progress"
            else:
                result = RESULT.get(int(r["reached"]), "")
            seasons[int(y)] = {"metrics": m, "record": r, "checks": ck, "grade": build_grade(ck),
                               "roster": rows[rows.on_roster], "dead": rows[~rows.on_roster], "result": result}
        if season_now not in seasons:
            continue
        cur = seasons[season_now]
        r_prev = seasons.get(done, {}).get("record")
        label, note = window(cur["record"], r_prev, cur["metrics"])
        g = graded[graded.team == t]
        # dollar-weighted: a $40M deal says more about a front office than a $2M one
        fo = float(np.average(g.team_score, weights=g.apy.clip(lower=1))) if len(g) else float("nan")
        hist = rec[rec.team == t].sort_values("season", kind="stable")
        nxt = cap[(cap.team == t) & (cap.season == season_now + 1) & cap.on_roster].cap.sum()
        team_cuts = sorted([v for (o, tm_), v in cuts.items() if tm_ == t], key=lambda v: -v["cap"])
        fas = [x for x in fa_rows if x["team"].split("/")[-1] == t or x["team"] == t]
        out.append({"team": t, "city": CITY.get(t, ""), "metrics": cur["metrics"], "record": cur["record"],
                    "prev": r_prev, "window": label, "window_note": note, "checks": cur["checks"],
                    "build_grade": cur["grade"], "fo_score": fo,
                    "fo_grade": V.letter(fo) if fo == fo else "&ndash;", "deals": g, "history": hist,
                    "roster": cur["roster"], "dead": cur["dead"], "next_committed": nxt, "fas": fas,
                    "cuts": team_cuts, "seasons": seasons,
                    "gone": gone[gone.team == t].sort_values("unpaid_gtd", ascending=False, kind="stable") if len(gone) else gone})
    # Averages of hundreds of deals all land near the middle (a B), so the
    # Deals grade is graded on a curve: each team against the other 31.
    sc = pd.Series({x["team"]: x["fo_score"] for x in out}).dropna()
    rk = sc.rank(pct=True, method="average")
    for x in out:
        if x["team"] in rk:
            x["fo_pct"] = float((rk[x["team"]] - 1 / (2 * len(sc))) * 100)
            x["fo_rank"] = int(sc.rank(ascending=False, method="min")[x["team"]])
            x["fo_grade"] = V.letter(x["fo_pct"])
            x["fo_avg_grade"] = V.letter(x["fo_score"])
    return {"teams": out, "cap": cap, "blueprint": bp, "final4": final4, "champs": champs, "season": season_now, "done": done,
            "all": all_years, "rec": rec}
