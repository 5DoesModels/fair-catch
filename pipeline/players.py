"""Player pages and the header search index: one entry and one page per player.

Every player in the contracts file who signed a deal since 2017 or is on a
roster now gets /players/<slug>/ with one list of his contracts (newest first),
opening with his next deal when he's an upcoming free agent. Graded contracts
show both grades and the verdict and link to their full page; the rest say why
they aren't graded (rookie scale, minimum, tag). Search lists each player once
and goes there. plan() settles the addresses first, so contract pages can link.
"""
import json
import os
from urllib.parse import quote

import pandas as pd

STATUS_NOTE = {
    "ROOKIE": "Rookie deal, set by the rookie wage scale, so not graded.",
    "MINIMUM": "At or near the league minimum, so not graded.",
    "TAG": "Franchise or transition tag, a set one-year price, so not graded.",
    "TENDER": "Restricted free agent tender, a set price, so not graded.",
    "NO_DATA": "Not graded: he didn't play in the two seasons before signing.",
    "THIN": "Not graded: too few comparable deals.",
}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "market_context.json")) as f:
    CONTEXT = json.load(f)
FIRST_YEAR = 2017  # matches valuation.GRADED_FROM
PAGE_OF = {}  # filled by plan(): deal_id -> (/players/<slug>/, how many contracts are listed there)
URL_BY_GSIS = {}  # filled by plan(): gsis_id -> /players/<slug>/, for links from other pages


def plan(c, url_of, contracts):
    """Who gets a page, best known first: [(otc_id, slug, his contracts)]."""
    import render as R

    PAGE_OF.clear()
    URL_BY_GSIS.clear()
    if contracts is None:
        return None
    k = contracts.copy()
    k = k[k.otc_id.notna() & k.year_signed.notna()]
    k["year_signed"] = k.year_signed.astype(int)
    k["otc_id"] = k.otc_id.astype(int).astype(str)
    keep = set(k[(k.year_signed >= FIRST_YEAR) | (k.is_active == True)].otc_id)  # noqa: E712
    k = k[k.otc_id.isin(keep)]
    import valuation as V
    k["deal_id"] = [V.deal_key(o, y, t, r) for o, y, t, r in zip(k.otc_id, k.year_signed, k.team, k.itertuples())]
    # one tab per team and year: practice squad repeats and a tag later replaced
    # by a long deal collapse to the graded one, else the biggest contract
    k["is_graded"] = k.deal_id.isin(url_of)
    k = (k.sort_values(["year_signed", "is_graded", "value"], ascending=[False, False, False])
          .drop_duplicates("deal_id"))

    # traded players carry a two-team code ("NE/PHI"): show the team that signed the deal
    import teams as TM
    # where the deal lives now: build.analyse puts the current team last in a two-team code
    k["now"] = [TM.ABBR.get(str(t).split("/")[-1], str(t).split("/")[-1]) if "/" in str(t) else t for t in k.team]
    graded_team = dict(zip(c.deal_id, c.team))
    k["team"] = [graded_team.get(d) or (V.signing_team(r) if "/" in str(r.team) else None) or r.team
                 for d, r in zip(k.deal_id, k.itertuples())]
    # search order: biggest current names first, so "josh" finds Josh Allen before a long snapper.
    # Rank by the player's best cap share on any deal from the last few years, then by newest contract.
    recent = k[k.year_signed >= FIRST_YEAR]
    best = recent.groupby("otc_id").apy_cap_pct.max().fillna(0)
    newest = k.groupby("otc_id").year_signed.max()
    rank = pd.DataFrame({"best": best, "newest": newest}).fillna({"best": 0})
    order = {o: i for i, o in enumerate(rank.sort_values(["best", "newest"], ascending=False).index)}

    used, roster = set(), []
    for o, g in sorted(k.groupby("otc_id"), key=lambda kv: order.get(kv[0], 1e9)):
        top = g.iloc[0]
        sl = R.slug(f"{top.player} {top.position}")
        if sl in used:
            sl = R.slug(f"{top.player} {top.position} {o}")
        used.add(sl)
        roster.append((o, sl, g))
        for d in g.deal_id:
            PAGE_OF[d] = (f"/players/{sl}/", len(g))
        for gid in g.gsis_id.dropna().unique():
            URL_BY_GSIS[str(gid)] = f"/players/{sl}/"
    return roster


def build(out, search, c, url_of, fa, fa_url, roster):
    """Write every page in plan()'s list and return the search entries."""
    import render as R

    if roster is None:
        return search
    rows_by_id = {r.deal_id: r for r in c.itertuples()}
    gsis_to_otc = {}
    for o, _, g in roster:
        for gid in g.gsis_id.dropna():
            gsis_to_otc.setdefault(gid, o)
    fa_by_otc = {}
    for x in fa:
        o = gsis_to_otc.get(x.get("gsis"))
        if o:
            fa_by_otc[o] = x
    rows = []
    for o, sl, g in roster:
        top = g.iloc[0]
        name, pos = top.player, top.position
        n_graded = int(g.is_graded.sum())
        x = fa_by_otc.get(o)
        R.write(out, f"players/{sl}/index.html", page(name, pos, g, rows_by_id, url_of, x, fa_url, now=top.now if top.is_active == True else None))
        label = f"{pos} · {top.now}"
        label += f" · {n_graded} graded deal{'s' if n_graded != 1 else ''}" if n_graded else " · not graded yet"
        if x:
            label += " · free agent next"
        rows.append([name, label, f"/players/{sl}/"])

    others = [s for s in search if not (s[2].startswith("/deals/") or s[2].startswith("/free-agents/"))
              or s[2] in ("/free-agents/", "/free-agents/future/", "/free-agents/franchise-tag/")]
    return rows + others


def _grade(side, letter):
    import render as R
    return (f'<span><span class="stamp sm{" team" if side == "Team" else ""}" title="{side} grade" aria-label="{side} grade {R.esc(letter)}">'
            f'<span class="grade">{R.esc(letter)}</span></span></span>')


def _row(r, rows_by_id, url_of):
    """One contract in the list: terms, and the grades and verdict or why there are none."""
    import render as R

    yrs = int(r.years) if pd.notna(r.years) else 1
    gtd = f", {R.money(r.guaranteed)} fully guaranteed" if pd.notna(r.guaranteed) and r.guaranteed > 0 else ""
    if pd.notna(getattr(r, "gtd_reported", None)):
        gtd = f", {R.money(r.gtd_reported)} guaranteed as reported"
    terms = f"{yrs} year{'s' if yrs != 1 else ''}, {R.money(r.value)} total{gtd}"
    money = f'<span class="dr-money"><b>{R.money(r.apy)}</b><span class="small">a year</span></span>'
    anchor = f"c{r.year_signed}-{R.slug(r.team)}"
    title = f"<b>{r.year_signed} {R.esc(r.team)}</b>"
    g = rows_by_id.get(r.deal_id)
    if r.is_graded and g is not None:
        return (f'<a class="deal-row" id="{anchor}" href="{url_of[r.deal_id]}"><span class="dr-main">{title}<span class="small">{terms}</span></span>{money}'
                f'<span class="dr-grades">{_grade("Player", g.player_grade)}{_grade("Team", g.team_grade)}</span>'
                f'<span class="dr-chip">{R.chip(g.verdict)}</span></a>')
    status = getattr(g, "status", None) if g is not None else None
    note = STATUS_NOTE.get(status) or (f"Signed before {FIRST_YEAR}, when grading starts." if r.year_signed < FIRST_YEAR
                                       else "Not graded: a rookie, minimum or practice squad deal.")
    return (f'<div class="deal-row plain" id="{anchor}"><span class="dr-main">{title}<span class="small">{terms}</span>'
            f'<span class="small">{R.esc(note)}</span></span>{money}</div>')


def _next_row(x, url):
    """His next deal, for an upcoming free agent: what we'd pay and our verdict on the likely price."""
    import render as R

    own = x.get("own")
    if own:
        text = f"We'd pay {R.money(own['value'])} a year. The market's guess is {R.money(own['market'])}."
        money = f'<span class="dr-money"><b>{R.money(own["value"])}</b><span class="small">we\'d pay</span></span>'
        call = f'<span class="dr-chip">{R.verdict_chip(own)}</span>'
    else:
        text, money, call = "See what a fair price looks like three ways: staying, the open market and the franchise tag.", "", ""
    return (f'<a class="deal-row" id="next-deal" href="{url}"><span class="dr-main"><b>His next deal</b><span class="small">{text}</span></span>{money}{call}</a>')


def market_context(deal_id, rows_by_id, url_of):
    """Why a deal has no grade, and what similar deals paid (data/market_context.json).
    Context only: nothing here feeds a price or a grade, and it goes away once the deal is graded."""
    import render as R
    import valuation as V

    ctx, him = CONTEXT.get(deal_id), rows_by_id.get(deal_id)
    if not ctx or him is None or deal_id in url_of:
        return ""
    year = int(him.year_signed)
    rows = [(him.apy, him, None)]
    for d in ctx["deals"]:
        r = rows_by_id[d["deal_id"]]
        if abs(r.value - d["value"]) > 0.01:
            raise ValueError(f"market_context.json: {r.player}'s total is {r.value} in the contract data, {d['value']} in the report")
        rows.append((r.apy / V.CAP[int(r.year_signed)] * V.CAP[year], r, d))
    rows.sort(key=lambda x: -x[0])
    place = [r.deal_id for _, r, _ in rows].index(deal_id) + 1
    middle = float(pd.Series([a for a, _, d in rows if d]).median())
    body = ""
    for adj, r, d in rows:
        name = R.esc(r.player) if d is None or r.deal_id not in url_of else f'<a href="{url_of[r.deal_id]}">{R.esc(r.player)}</a>'
        src = f' &middot; <a href="{R.esc(d["source"])}">{R.esc(d["source_name"])}</a>' if d else " &middot; this deal"
        body += (f"<tr><td>{f'<strong>{name}</strong>' if d is None else name}<br><span class='small'>{R.esc(r.team)}, {int(r.year_signed)}, {int(r.years)} years{src}</span></td>"
                 f"<td class='num'>{R.money(r.apy)}</td><td class='num'><strong>{R.money(adj)}</strong></td></tr>")
    return f"""<section class="panel" id="why-no-grade"><h2>Why there's no grade</h2>
{"".join(f"<p>{R.esc(w)}</p>" for w in ctx["why"])}
<h3>{R.esc(ctx["heading"])}</h3>
<p><strong>Market context, not a grade.</strong> At {R.money(him.apy)} a year, his deal ranks No. {place} of {len(rows)} here. The middle of the other {len(rows) - 1} is {R.money(middle)}.</p>
<div class="table-wrap"><table><thead><tr><th>Quarterback</th><th class="num">A year</th><th class="num">In {year}<br>cap money</th></tr></thead><tbody>{body}</tbody></table></div>
<p class="small">{R.esc(ctx["rule"])} "{year} cap money" is the same share of the salary cap in {year}. {R.esc(ctx["limits"])}</p></section>"""


def page(name, pos, g, rows_by_id, url_of, fa_x, fa_url, now=None):
    import render as R

    n, graded = len(g), int(g.is_graded.sum())
    teams = list(dict.fromkeys(g.sort_values("year_signed", kind="stable").team))
    head = ('<div class="newest-cols" aria-hidden="true"><span class="dr-main">Newest first</span><span class="dr-money">Per year</span>'
            '<span class="dr-grades"><span class="dh-player">Player</span><span class="dh-team">Team</span></span></div>') if graded else ""
    rows = (_next_row(fa_x, fa_url(fa_x)) if fa_x else "") + "".join(_row(r, rows_by_id, url_of) for r in g.itertuples())
    how = ("Each deal has a grade for the player and one for the team, judged as of the day he signed." if graded
           else "None is graded yet; each line says why.")
    body = f"""<p class="kicker"><a href="/positions/{R.slug(pos)}/">{R.esc(R.POS_NAME.get(pos, pos))}</a> &middot; player</p>
<h1>{R.esc(name)}</h1>
<p class="lede">{f"Now with the {R.team_link(now)}. " if isinstance(now, str) else ""}{n} contract{'s' if n != 1 else ''} on file{f" ({', '.join(R.team_link(t) for t in teams)})" if teams != [now] else ""}. {how}</p>
<section class="his-deals"><h2>{'Every contract' if n > 1 else 'His contract'}</h2>
{head}<div class="deal-list">{rows}</div></section>{"".join(market_context(d, rows_by_id, url_of) for d in g.deal_id)}
<section class="panel"><h2>Price him now</h2>
<p>The deal builder fills in his age and production and finds the comparable deals behind a fair price.</p>
<p><a class="button" href="/builder/?player={quote(name)}">Open the deal builder for {R.esc(name)}</a></p></section>"""
    return R.layout(name, body, description=f"Every contract for {name}, with both grades where graded.")
