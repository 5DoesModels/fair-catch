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
    "HOU": "Texans", "IND": "Colts", "JAX": "Jaguars", "KC": "Chiefs", "LA": "Rams", "LAC": "Chargers",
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


def cap_rows(contracts):
    """One row per player per season: team, position, cap number, drafted by
    that team, on a rookie deal. Each player's season table repeats on every
    contract row, so we keep one row per player."""
    c = contracts.sort_values("year_signed").groupby("otc_id").tail(1)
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
            deal = [h for h in hist if h["year_signed"] <= y]
            ctype = deal[-1]["contract_type"] if deal else None
            out.append((y, s["team"], r.player, r.position, float(s["cap_number"]), r.gsis_id,
                        r.draft_team == s["team"], ctype in ROOKIE, r.otc_id, r.date_of_birth))
    # Over The Cap's year-by-year table can lag for the current season (a
    # player who just signed has no row yet). Fill those with the new deal's
    # APY, on the team that signed him.
    now = max(V.CAP)
    have = {(o, y) for y, _, _, _, _, _, _, _, o, _ in out}
    # each player's newest deal (the file lists newest first within a year)
    act = contracts.reset_index(drop=True)
    act = act.loc[act.groupby("otc_id").year_signed.transform("max") == act.year_signed].groupby("otc_id").head(1)
    for r in act.itertuples():
        yrs = int(r.years) if pd.notna(r.years) else 1
        if (r.otc_id, now) in have or not (r.year_signed <= now <= r.year_signed + yrs - 1) or not r.apy:
            continue
        hist = r.contract_history if r.contract_history is not None else []
        cur = [h for h in hist if h["year_signed"] == r.year_signed]
        ctype = cur[-1]["contract_type"] if cur else None
        if ctype == "Practice":
            continue
        team = str(r.team).split("/")[-1]
        out.append((now, team, r.player, r.position, float(r.apy), r.gsis_id, r.draft_team == team,
                    ctype in ROOKIE, r.otc_id, r.date_of_birth))
    d = pd.DataFrame(out, columns=["season", "team", "player", "position", "cap", "gsis_id", "own", "rookie",
                                   "otc_id", "dob"])
    return d[d.team.isin(set(ABBR.values()))]


def team_metrics(cap):
    rows = []
    for (y, t), g in cap.groupby(["season", "team"]):
        capy = V.CAP.get(y)
        if not capy:
            continue
        tot = g.cap.sum()
        qb = g[g.position == "QB"].sort_values("cap", ascending=False)
        rb = g[g.position == "RB"].cap.max() if (g.position == "RB").any() else 0.0
        top = g.cap.nlargest(5).sum()
        rows.append({
            "season": y, "team": t, "spent": tot, "spent_pct": 100 * tot / capy,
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
    champs = d[d.champion].sort_values("season")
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


def build(contracts, cache, fa_rows, graded):
    games = load_games(cache)
    rec = records(games)
    cap = cap_rows(contracts)
    tm = team_metrics(cap)
    season_now = int(rec.season.max())
    done = season_now - 1  # last finished season
    bp, final4, champs, all_years = blueprint(tm, rec, done)
    teams = sorted(set(ABBR.values()))
    out = []
    for t in teams:
        m = tm[(tm.team == t) & (tm.season == season_now)]
        if m.empty:
            continue
        m = m.iloc[0].to_dict()
        r_now = rec[(rec.team == t) & (rec.season == season_now)]
        r_prev = rec[(rec.team == t) & (rec.season == done)]
        r_now = r_now.iloc[0].to_dict() if len(r_now) else None
        r_prev = r_prev.iloc[0].to_dict() if len(r_prev) else None
        label, note = window(r_now, r_prev, m)
        checks = []
        for k, info in bp.items():
            v = m[k]
            if k == "qb_rookie":
                continue
            ok = info["lo"] <= v <= info["hi"]
            checks.append((k, info["label"], v, info["lo"], info["hi"], info["win"], ok))
        # front office: average team score on deals signed since 2022
        g = graded[graded.team == t]
        fo = g.team_score.mean() if len(g) else float("nan")
        hist = rec[rec.team == t].sort_values("season")
        roster = cap[(cap.team == t) & (cap.season == season_now)].sort_values("cap", ascending=False)
        nxt = cap[(cap.team == t) & (cap.season == season_now + 1)].cap.sum()
        fas = [x for x in fa_rows if x["team"].split("/")[-1] == t or x["team"] == t]
        out.append({"team": t, "city": CITY.get(t, ""), "metrics": m, "record": r_now, "prev": r_prev,
                    "window": label, "window_note": note, "checks": checks, "fo_score": fo, "deals": g,
                    "history": hist, "roster": roster, "next_committed": nxt, "fas": fas})
    return {"teams": out, "blueprint": bp, "final4": final4, "champs": champs, "season": season_now, "done": done,
            "all": all_years, "rec": rec}
