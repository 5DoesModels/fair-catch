"""Player pages and the header search index: one entry and one page per player.

Every player in the contracts file who signed a deal since 2017 or is on a
roster now gets /players/<slug>/ with a tab for each contract (newest first),
plus a "Next deal" tab when he's an upcoming free agent. Graded contracts show
both grades and link to their full page; the rest say why they aren't graded
(rookie scale, minimum, tag). Search lists each player once and goes there.
"""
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
FIRST_YEAR = 2017  # matches valuation.GRADED_FROM
URL_BY_GSIS = {}  # filled by build(): gsis_id -> /players/<slug>/, for links from other pages


def build(out, search, c, url_of, fa, fa_url, contracts):
    import render as R

    if contracts is None:
        return search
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

    rows_by_id = {r.deal_id: r for r in c.itertuples()}
    # traded players carry a two-team code ("NE/PHI"): show the team that signed the deal
    import teams as TM
    # where the deal lives now: build.analyse puts the current team last in a two-team code
    k["now"] = [TM.ABBR.get(str(t).split("/")[-1], str(t).split("/")[-1]) if "/" in str(t) else t for t in k.team]
    graded_team = dict(zip(c.deal_id, c.team))
    k["team"] = [graded_team.get(d) or (V.signing_team(r) if "/" in str(r.team) else None) or r.team
                 for d, r in zip(k.deal_id, k.itertuples())]
    gsis_to_otc = dict(zip(k.gsis_id, k.otc_id))
    fa_by_otc = {}
    for x in fa:
        o = gsis_to_otc.get(x.get("gsis"))
        if o:
            fa_by_otc[o] = x

    # search order: biggest current names first, so "josh" finds Josh Allen before a long snapper.
    # Rank by the player's best cap share on any deal from the last few years, then by newest contract.
    recent = k[k.year_signed >= FIRST_YEAR]
    best = recent.groupby("otc_id").apy_cap_pct.max().fillna(0)
    newest = k.groupby("otc_id").year_signed.max()
    rank = pd.DataFrame({"best": best, "newest": newest}).fillna({"best": 0})
    order = {o: i for i, o in enumerate(rank.sort_values(["best", "newest"], ascending=False).index)}

    used, rows = set(), []
    for o, g in sorted(k.groupby("otc_id"), key=lambda kv: order.get(kv[0], 1e9)):
        top = g.iloc[0]
        name, pos = top.player, top.position
        sl = R.slug(f"{name} {pos}")
        if sl in used:
            sl = R.slug(f"{name} {pos} {o}")
        used.add(sl)
        n_graded = int(g.is_graded.sum())
        x = fa_by_otc.get(o)
        R.write(out, f"players/{sl}/index.html", page(name, pos, g, rows_by_id, url_of, x, fa_url, now=top.now if top.is_active == True else None))
        label = f"{pos} · {top.now}"
        label += f" · {n_graded} graded deal{'s' if n_graded != 1 else ''}" if n_graded else " · not graded yet"
        if x:
            label += " · free agent next"
        rows.append([name, label, f"/players/{sl}/"])
        for gid in g.gsis_id.dropna().unique():
            URL_BY_GSIS[str(gid)] = f"/players/{sl}/"

    others = [s for s in search if not (s[2].startswith("/deals/") or s[2].startswith("/free-agents/"))
              or s[2] in ("/free-agents/", "/free-agents/future/")]
    return rows + others


def _tab(r, rows_by_id, url_of):
    import render as R

    yrs = int(r.years) if pd.notna(r.years) else 1
    gtd = (f", <span class='money'>{R.money(r.guaranteed)}</span> fully guaranteed"
           if pd.notna(r.guaranteed) and r.guaranteed > 0 else "")
    terms = (f"<p>{yrs} year{'s' if yrs != 1 else ''}, <span class='money'>{R.money(r.apy)}</span> a year, "
             f"<span class='money'>{R.money(r.value)}</span> total{gtd}.</p>")
    g = rows_by_id.get(r.deal_id)
    if r.is_graded and g is not None:
        return (terms + R.stamps(g, "sm") +
                f"<p><a class='button' href='{url_of[r.deal_id]}'>Read the contract and both grades</a></p>")
    status = getattr(g, "status", None) if g is not None else None
    note = STATUS_NOTE.get(status) or (f"Signed before {FIRST_YEAR}, when grading starts." if r.year_signed < FIRST_YEAR
                                       else "Not graded: a rookie, minimum or practice squad deal.")
    return terms + f"<p class='small'>{R.esc(note)}</p>"


def page(name, pos, g, rows_by_id, url_of, fa_x, fa_url, now=None):
    import render as R

    items = []
    if fa_x:
        items.append(("next-deal", "Next deal", f"""<p>His contract runs out after this season. Fair Catch prices his next deal
three ways: re-signing with his team, the open market, and the franchise tag.</p>
<p><a class="button" href="{fa_url(fa_x)}">See his projected fair price</a></p>"""))
    for r in g.itertuples():
        items.append((f"c{r.year_signed}-{R.slug(r.team)}", f"{r.year_signed} {r.team}", _tab(r, rows_by_id, url_of)))
    nav = "".join(f'<a href="#{i}" data-tab="{i}" role="tab">{R.esc(l)}</a>' for i, l, _ in items)
    panels = "".join(f'<section class="tabpanel" id="{i}" role="tabpanel" data-label="{R.esc(l)}">{h}</section>'
                     for i, l, h in items)
    tabs = (f'<nav class="tabs" role="tablist" aria-label="His contracts">{nav}</nav>'
            f'<div class="tabpanels player-tabs" data-default="{items[0][0]}">{panels}</div><script src="/static/tabs.js" defer></script>')
    teams = list(dict.fromkeys(g.sort_values("year_signed", kind="stable").team))
    n = len(g)
    body = f"""<p class="kicker">{R.esc(R.POS_NAME.get(pos, pos))} &middot; player</p>
<h1>{R.esc(name)}</h1>
<p class="lede">{f"Now with the {R.esc(now)}. " if isinstance(now, str) else ""}{n} contract{'s' if n != 1 else ''} on file ({R.esc(', '.join(teams))}). Each one is graded on its own, as of the day it was signed.</p>
{tabs}
<section class="panel"><h2>Price him now</h2>
<p>The deal builder fills in his age and production and finds the comparable deals behind a fair price.</p>
<p><a class="button" href="/builder/?player={quote(name)}">Open the deal builder for {R.esc(name)}</a></p></section>"""
    return R.layout(name, body, description=f"Every contract for {name}, with both grades where graded.")
