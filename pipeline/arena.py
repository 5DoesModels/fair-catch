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

from render import POS_NAME, esc, layout, slug


def _r(v, d=2):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)


def _comp(c, cap):
    return {"player": c.player, "team": str(c.team).split("/")[-1], "year": int(c.year_signed),
            "age": _r(c.age, 1), "prod": _r(c.prod_pct, 0), "apy": _r(c.apy),
            "years": int(c.years) if c.years == c.years else None,
            "gtd": _r(c.gtd_share, 0), "today": _r(c.apy_pct * cap / 100)}


def cases(fa, meta, deals, tinfo):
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
        })
    out.sort(key=lambda c: -c["stay"][1])
    return out


def data(fa, meta, deals, tinfo):
    cap = meta["cap_guess"]
    spaces = {t: _r(cap - v["next_committed"], 1) for t, v in tinfo.items()}
    return json.dumps({"cap": cap, "year": meta["next_year"], "season": meta["last_season"], "spaces": spaces,
                       "cases": cases(fa, meta, deals, tinfo)}, separators=(",", ":"))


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
