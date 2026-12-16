"""Player pages and the header search index, one entry per player.

A player with more than one page on the site (Daniel Jones: a Giants deal,
a Colts deal and a free agent projection) gets one page at /players/<slug>/
that lists every contract, and search shows him once. A player with no
graded deal yet (Bo Nix, Jayden Daniels on rookie deals) also gets a page,
with his contracts and a link to price his next deal in the builder.
"""
from urllib.parse import quote

import pandas as pd

STATUS_NOTE = {
    "ROOKIE": "Rookie deal, set by the rookie wage scale, so not graded.",
    "MINIMUM": "At or near the league minimum, so not graded.",
    "TAG": "Franchise or transition tag, a set price, so not graded.",
    "TENDER": "Restricted free agent tender, a set price, so not graded.",
    "NO_DATA": "Not graded: he didn't play in the two seasons before signing.",
    "THIN": "Not graded: too few comparable deals.",
}


def _key(gsis, name, pos):
    return gsis if isinstance(gsis, str) and gsis else f"{name}|{pos}"


def build(out, search, c, url_of, fa, fa_url, builder_rows, builder_gsis):
    import render as R

    graded = c[c.status == "GRADED"]
    people = {}  # key -> {"name", "pos", "pages": [...], "order": n}

    def person(key, name, pos):
        if key not in people:
            people[key] = {"name": name, "pos": pos, "pages": [], "fa": None, "order": len(people)}
        return people[key]

    for r in graded.sort_values("year_signed", ascending=False).itertuples():
        person(_key(r.gsis_id, r.player, r.position), r.player, r.position)["pages"].append(r)
    for x in fa:
        person(_key(x.get("gsis"), x["player"], x["position"]), x["player"], x["position"])["fa"] = x
    for row, g in zip(builder_rows, builder_gsis):
        person(_key(g, row[0], row[1]), row[0], row[1])

    # every contract we have for each player, newest first, for his page
    c2 = c.assign(_k=[_key(g, n, p) for g, n, p in zip(c.gsis_id, c.player, c.position)])
    by_key = {k: g.sort_values(["year_signed", "apy"], ascending=False) for k, g in c2[c2._k.isin(people)].groupby("_k")}

    used, rows = set(), []
    for key, p in sorted(people.items(), key=lambda kv: kv[1]["order"]):
        n_pages = len(p["pages"]) + (1 if p["fa"] else 0)
        latest = by_key.get(key)
        team = latest.iloc[0].team if latest is not None and len(latest) else (p["fa"]["team"] if p["fa"] else "")
        if n_pages == 1:
            if p["pages"]:
                r = p["pages"][0]
                rows.append([r.player, f"{r.position} · {r.team} · {r.year_signed} deal", url_of[r.deal_id]])
            else:
                x = p["fa"]
                rows.append([x["player"], f"{x['position']} · {x['team']} · upcoming free agent", fa_url(x)])
            continue
        if n_pages == 0 and latest is None:
            continue  # nothing to show beyond the builder
        sl = R.slug(f"{p['name']} {p['pos']}")
        if sl in used:
            sl = R.slug(f"{p['name']} {p['pos']} {key}")
        used.add(sl)
        url = f"/players/{sl}/"
        R.write(out, f"players/{sl}/index.html", page(p, latest, url_of, fa_url))
        if n_pages:
            label = f"{p['pos']} · {team} · {len(p['pages'])} graded deal{'s' if len(p['pages']) != 1 else ''}"
            if p["fa"]:
                label += " + free agent price"
        else:
            label = f"{p['pos']} · {team} · rookie deal or minimum, not graded yet"
        rows.append([p["name"], label, url])

    others = [s for s in search if not (s[2].startswith("/deals/") or s[2].startswith("/free-agents/"))
              or s[2] in ("/free-agents/", "/free-agents/future/")]
    return rows + others


def page(p, contracts, url_of, fa_url):
    import render as R

    name, pos = p["name"], p["pos"]
    graded_ids = {r.deal_id for r in p["pages"]}
    parts = []
    if p["fa"]:
        x = p["fa"]
        parts.append(f"""<section class="panel"><h2>His next deal</h2>
<p>He's a free agent after this season. <a class="button" href="{fa_url(x)}">See his projected fair price</a></p></section>""")
    cards = []
    if contracts is not None:
        for r in contracts.itertuples():
            yrs = int(r.years) if pd.notna(r.years) else 1
            terms = f"{yrs} yr{'s' if yrs != 1 else ''}, <span class='money'>{R.money(r.apy)}</span> a year, <span class='money'>{R.money(r.value)}</span> total"
            if r.deal_id in graded_ids and r.deal_id in url_of:
                cards.append(f"""<div class="deal-tile"><p class="kicker">{r.year_signed} &middot; {R.esc(r.team)}</p>
<p>{terms}</p>{R.stamps(r, "sm")}<p><a href="{url_of[r.deal_id]}">Read the contract and both grades</a></p></div>""")
            else:
                note = STATUS_NOTE.get(r.status) or ("Signed before 2022, when grading starts." if r.year_signed < 2022 else "Not graded.")
                cards.append(f"""<div class="deal-tile ungraded"><p class="kicker">{r.year_signed} &middot; {R.esc(r.team)}</p>
<p>{terms}</p><p class="small">{R.esc(note)}</p></div>""")
    parts.append(f"""<section class="panel"><h2>Every contract</h2>
<p class="small">Newest first. Graded deals link to their full page. Each team he signed with is its own deal, graded on its own.</p>
<div class="team-grid">{''.join(cards) or '<p>No contracts on file.</p>'}</div></section>""")
    parts.append(f"""<section class="panel"><h2>Price him now</h2>
<p>The deal builder fills in his age and production and finds the comparable deals behind a fair price.</p>
<p><a class="button" href="/builder/?player={quote(name)}">Open the deal builder for {R.esc(name)}</a></p></section>""")
    body = f"""<p class="kicker">{R.esc(R.POS_NAME.get(pos, pos))} &middot; player</p>
<h1>{R.esc(name)}</h1>
<p class="lede">Every contract Fair Catch has on file for him since 2022, in one place.</p>
{''.join(parts)}
<p class="opinion">Grades are opinion and analysis, judged at signing.</p>"""
    return R.layout(name, body, description=f"Every contract for {name}, with both grades where graded.")
