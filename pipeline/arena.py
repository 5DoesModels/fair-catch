"""The practice arena: negotiate a real free agent's next contract against a
scripted opponent.

Modeled on how negotiation competitions run: both sides get the same shared
fact pattern, each side gets a private fact pattern the other can't see, and
the deal is scored afterwards. The shared facts come straight from Fair
Catch's numbers for the coming free agent class (fair ranges, comps, the tag,
cap space). The private facts are written in the reader's browser by
static/arena.js from those numbers, so every run of the same player is a
little different.

Writes data/arena.json and arena/index.html.
"""
import json
import math
import os

import pandas as pd

from render import POS_NAME, esc, layout, slug

# The stat sheet in the arena: what each position is judged on, as
# (label, how to compute it from a season's totals, decimals).
_SUM = lambda col: (lambda r: r.get(col, 0))
_RATE = lambda a, b, k=1, n=1: (lambda r: k * r.get(a, 0) / r[b] if r.get(b, 0) >= n else None)
STATS = {
    "QB": [("Pass yds", _SUM("passing_yards"), 0), ("Pass TD", _SUM("passing_tds"), 0), ("INT", _SUM("passing_interceptions"), 0),
           ("Comp %", _RATE("completions", "attempts", 100, 100), 1), ("Sacks taken", _SUM("sacks_suffered"), 0), ("Rush yds", _SUM("rushing_yards"), 0)],
    "RB": [("Carries", _SUM("carries"), 0), ("Rush yds", _SUM("rushing_yards"), 0), ("Yds/carry", _RATE("rushing_yards", "carries", 1, 40), 1),
           ("Rush TD", _SUM("rushing_tds"), 0), ("Catches", _SUM("receptions"), 0), ("Rec yds", _SUM("receiving_yards"), 0)],
    "WR": [("Targets", _SUM("targets"), 0), ("Catches", _SUM("receptions"), 0), ("Rec yds", _SUM("receiving_yards"), 0),
           ("Rec TD", _SUM("receiving_tds"), 0), ("Yds/catch", _RATE("receiving_yards", "receptions", 1, 15), 1), ("Catch %", _RATE("receptions", "targets", 100, 25), 0)],
    "OL": [("Penalties", _SUM("penalties"), 0)],
    "DL": [("Sacks", _SUM("def_sacks"), 1), ("QB hits", _SUM("def_qb_hits"), 0), ("Tackles for loss", _SUM("def_tackles_for_loss"), 0),
           ("Tackles", lambda r: r.get("def_tackles_solo", 0) + r.get("def_tackle_assists", 0), 0), ("Forced fumbles", _SUM("def_fumbles_forced"), 0)],
    "LB": [("Tackles", lambda r: r.get("def_tackles_solo", 0) + r.get("def_tackle_assists", 0), 0), ("Tackles for loss", _SUM("def_tackles_for_loss"), 0),
           ("Sacks", _SUM("def_sacks"), 1), ("Passes defended", _SUM("def_pass_defended"), 0), ("INT", _SUM("def_interceptions"), 0)],
    "CB": [("Passes defended", _SUM("def_pass_defended"), 0), ("INT", _SUM("def_interceptions"), 0),
           ("Tackles", lambda r: r.get("def_tackles_solo", 0) + r.get("def_tackle_assists", 0), 0), ("Forced fumbles", _SUM("def_fumbles_forced"), 0)],
    "K": [("FG made", _SUM("fg_made"), 0), ("FG att", _SUM("fg_att"), 0), ("FG %", _RATE("fg_made", "fg_att", 100, 8), 1), ("Long", _SUM("fg_long"), 0)],
    "P": [("Punts", _SUM("pt_att"), 0), ("Inside the 20", _SUM("pt_inside_20"), 0)],
}
STATS["TE"] = STATS["WR"]
STATS["S"] = STATS["CB"]
STATS["FB"] = STATS["RB"]
LOWER_BETTER = {"INT", "Sacks taken", "Penalties"}


def _r(v, d=2):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)


def _comp(c, cap):
    return {"player": c.player, "team": str(c.team).split("/")[-1], "year": int(c.year_signed),
            "age": _r(c.age, 1), "prod": _r(c.prod_pct, 0), "apy": _r(c.apy),
            "years": int(c.years) if c.years == c.years else None,
            "gtd": _r(c.gtd_share, 0), "today": _r(c.apy_pct * cap / 100)}


def stat_sheets(fa, prod, last_season):
    """Each free agent's last three seasons: games, starts, snap share,
    production, and the box-score numbers his position is judged on, each
    ranked among regulars at his position group that season."""
    cache = os.environ.get("FC_CACHE", "cache")
    want = {x["gsis"] for x in fa if x.get("gsis")}
    seasons = [last_season - 2, last_season - 1, last_season]
    pr = prod[prod.season.isin(seasons)].set_index(["gsis_id", "season"])
    out = {}
    for season in seasons:
        path = os.path.join(cache, f"stats_{season}.parquet")
        if not os.path.exists(path):
            continue
        st = pd.read_parquet(path)
        st = st[st.season_type == "REG"]
        tot = st.groupby("player_id").sum(numeric_only=True)
        if "fg_long" in st:
            tot["fg_long"] = st.groupby("player_id").fg_long.max()
        p = prod[prod.season == season].set_index("gsis_id")
        sg = int(p.season_games.max()) if len(p) else 17
        # league ranks among regulars (half the season or more) in each group
        ranks = {}
        for grp, items in STATS.items():
            ids = [g for g in p.index[(p.group == grp) & (p.games >= max(4, sg // 2))] if g in tot.index]
            for label, f, _ in items:
                vals = []
                for g in ids:
                    v = f(tot.loc[g].to_dict())
                    if v is not None and not (isinstance(v, float) and math.isnan(v)):
                        vals.append((v, g))
                vals.sort(key=lambda t: t[0], reverse=label not in LOWER_BETTER)
                for i, (_, g) in enumerate(vals):
                    ranks[(g, label)] = (i + 1, len(vals))
        for g in want:
            if (g, season) not in pr.index:
                continue
            r = pr.loc[(g, season)]
            grp = r.group
            raw = tot.loc[g].to_dict() if g in tot.index else {}
            share = r.off_share if grp in ("QB", "RB", "FB", "WR", "TE", "OL") else r.def_share if grp in ("DL", "LB", "CB", "S") else None
            row = {"season": int(season), "sg": sg, "g": int(r.games), "gs": int(r.starts), "inj": int(r.inj_games),
                   "snap": _r(100 * share, 0) if share is not None else None,
                   "prod": _r(r.production_pct, 0), "rate": _r(r.rate_pct, 0), "ap": int(r.all_pro or 0), "team": None, "s": []}
            for label, f, d in STATS.get(grp, []):
                v = f(raw) if raw else None
                if v is None or (isinstance(v, float) and math.isnan(v)):
                    continue
                rk = ranks.get((g, label))
                row["s"].append([label, round(float(v), d) if d else int(round(float(v))), rk[0] if rk else None, rk[1] if rk else None])
            tm = st[st.player_id == g].recent_team
            row["team"] = str(tm.iloc[-1]) if len(tm) else None
            out.setdefault(g, []).append(row)
    return out


def cases(fa, meta, deals, tinfo, sheets=None):
    """One case per free agent worth a real negotiation: a starter-level
    player whose fair price is at least about 1.5% of the cap."""
    cap = meta["cap_guess"]
    by_pos = {}
    for x in fa:
        by_pos.setdefault(x["position"], []).append(x)
    out = []
    for x in fa:
        st = x["detail"].get("stay") or x["detail"].get("free_agent")
        op = x["detail"].get("free_agent")
        if not st or not op or not x.get("stay") or x["prod"] < 45 or x["stay"][1] < 1.5:
            continue
        team = tinfo.get(x["team"].split("/")[-1])
        comps = [_comp(deals[d], cap) for d, _ in st["comps"][:8] if d in deals]
        if len(comps) < 4:
            continue
        m = lambda p: _r(p * cap / 100)
        # the team's fallback: cheaper free agents at the same position
        alts = sorted([y for y in by_pos[x["position"]] if y is not x and y["free_agent"][1] < x["stay"][1] and y["prod"] >= 40],
                      key=lambda y: -y["free_agent"][1])[:2]
        fr = st["fr"]
        rec = (team or {}).get("record") or {}
        out.append({
            "id": x["slug"], "player": x["player"], "pos": x["position"], "posName": POS_NAME.get(x["position"], x["position"]),
            "team": x["team"].split("/")[-1], "city": (team or {}).get("city", ""),
            "age": _r(x["age"], 1), "prod": _r(x["prod"], 0), "war": [_r(x.get("war_prev")), _r(x.get("war_last"))],
            "rookie": bool(x["rookie"]), "elite": bool(x.get("elite")),
            "cur": {"apy": _r(x["apy"]), "years": int(x["years"]) if x["years"] == x["years"] else None,
                    "value": _r(x["value"]), "gtd": _r(x["guaranteed"]), "signed": int(x["year_signed"])},
            "stay": [m(v) for v in x["stay"]], "open": [m(v) for v in x["free_agent"]],
            "gtdShare": [_r(v, 0) for v in fr.get("gtd_share", (30, 45, 60))],
            "yearsRange": [_r(v, 0) for v in fr.get("years", (2, 3, 4))],
            "byLen": {str(k): _r(x["free_agent"][1] * v * cap / 100) for k, v in (x.get("by_len") or {}).items()},
            "tag": _r(x.get("tag")), "tagRead": x.get("tag_label") or "",
            "timesTagged": int(x.get("times_tagged") or 0), "released": bool(x.get("released")),
            "comps": comps,
            "alts": [{"player": y["player"], "team": y["team"].split("/")[-1], "age": _r(y["age"], 1), "prod": _r(y["prod"], 0),
                      "open": m(y["free_agent"][1])} for y in alts],
            "space": _r(cap - team["next_committed"], 1) if team else None,
            "record": [int(rec.get("w", 0)), int(rec.get("l", 0))] if rec else None,
            "url": f"/free-agents/{x['slug']}/",
            "stats": (sheets or {}).get(x.get("gsis"), []),
        })
    out.sort(key=lambda c: -c["stay"][1])
    return out


def data(fa, meta, deals, tinfo, prod=None):
    cap = meta["cap_guess"]
    sheets = stat_sheets(fa, prod, int(meta["last_season"])) if prod is not None else None
    spaces = {t: _r(cap - v["next_committed"], 1) for t, v in tinfo.items()}
    return json.dumps({"cap": cap, "year": meta["next_year"], "season": meta["last_season"], "spaces": spaces,
                       "cases": cases(fa, meta, deals, tinfo, sheets)}, separators=(",", ":"))


def page(meta, n):
    ny = meta["next_year"]
    body = f"""<p class="kicker"><a href="/agents/">Agent tools</a> &middot; practice</p>
<h1>Negotiation practice arena</h1>
<p class="lede">Sit at the table for a real {ny} free agent. You get the shared fact pattern and your side's private facts, the other side has its own, and you have eight rounds to make a deal. Then everything is revealed and you're scored.</p>
<div id="arena" class="arena" data-n="{n}">
<noscript><p class="note">The practice arena runs in your browser and needs JavaScript.</p></noscript>
<p class="small arena-loading">Loading {n} cases&hellip;</p>
</div>
<p class="opinion">Practice only. Your opponent is scripted, not a person. The private facts are made up for each run; the shared facts are Fair Catch's real numbers.</p>
<script src="/static/arena.js" defer></script>"""
    return layout("Practice arena", body, active="/arena/",
                  description=f"Practice negotiating a real {ny} free agent's contract against three levels of opponent, as the player's agent or the team.")
