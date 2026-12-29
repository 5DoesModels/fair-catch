"""Round 7 pages: CBA glossary, extension watch, published calls, negotiation
briefs and the compare-two-deals view."""
import datetime as dt
import json
import math
import os

import numpy as np
import pandas as pd

import cba as CBA
import offseason as O
import valuation as V
from render import POS_NAME, SIGNING_DATES, cap_note, chip, esc, likely_note, layout, money, pct, slug

CALLS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "calls")


# ---------------------------------------------------------------- CBA glossary
def cba_page():
    groups = []
    for title, keys in CBA.GROUPS:
        items = []
        for k in keys:
            term, what, why, cite = CBA.TERMS[k]
            items.append(f"""<div class="cba-term" id="{k}"><h3>{esc(term)}</h3>
<p>{esc(what)}</p><p class="why"><strong>At the table:</strong> {esc(why)}</p><p class="cite">{esc(cite)}</p></div>""")
        groups.append(f'<section class="panel reveal"><h2>{esc(title)}</h2>{"".join(items)}</section>')
    toc = "".join(f'<li><a href="#{k}">{esc(CBA.TERMS[k][0])}</a></li>' for _, keys in CBA.GROUPS for k in keys)
    body = f"""<p class="kicker">How it works</p>
<h1>Contract terms, from the CBA</h1>
<p class="lede">The rules every NFL contract is written under, in plain English: who can negotiate with whom, how money counts against the cap, and what's really guaranteed. Each term cites the article and section of the agreement.</p>
<p class="opinion">Plain-English summaries written by Fair Catch, not legal advice. The agreement itself controls: read the <a href="{CBA.SOURCE_URL}" rel="noopener">{esc(CBA.SOURCE)}</a>. Some numbers (minimum salaries, benefit caps) change every league year.</p>
<details class="panel"><summary>All terms</summary><ul class="cols">{toc}</ul></details>
{''.join(groups)}"""
    return layout("Contract terms from the CBA", body, active="/methods/",
                  description="Plain-English guide to NFL contract terms under the 2020 CBA: tags, options, bonuses, guarantees, June 1 cuts.")


# ------------------------------------------------------------ extension watch
def _draft_years(contracts):
    d = contracts.dropna(subset=["gsis_id"]).drop_duplicates("gsis_id")
    return dict(zip(d.gsis_id, d.draft_year)), dict(zip(d.gsis_id, d.draft_round))


def ext_call(rnd, prod, value, option, cls_open):
    """Our call for a player on his rookie deal.
    cls_open: his team still has the option decision ahead of it."""
    if rnd == 1 and option and cls_open:
        if prod >= 70:
            if option < 0.9 * value:
                return "Pick up the option, then extend", "The option is cheaper than his extension price: lock in year five, then negotiate from strength."
            return "Extend now", "His option already costs about what a long deal would. Spend the money on years, not one."
        if prod >= 45:
            if option <= 1.15 * value:
                return "Pick up the option", "A fair price for one more year to see if he takes the next step."
            return "Decline the option", "One year at the option price costs more than his play is worth."
        return "Decline the option", "Production too low to justify a guaranteed fifth year."
    if prod >= 75:
        return "Extend now", "Another good season only raises his price."
    if prod >= 55:
        return "Wait a year" if cls_open else "Extend or tag", ("Let him prove it on the cheap year he has left."
                                                                  if cls_open else "Worth keeping, but at the fair price, not a premium.")
    return "Let him play it out", "Hasn't earned a raise yet."


def extension_watch(fa, future, contracts, prod, cap, meta):
    """Two classes: the one whose rookie deals just ended (extend, option year,
    or free agency) and the next one, with its option call still ahead."""
    ny = meta["next_year"]
    dy, dr = _draft_years(contracts)
    shares = {}
    for g, s, o_, d_ in prod[["gsis_id", "season", "off_share", "def_share"]].itertuples(index=False):
        shares[(g, int(s))] = max(o_ or 0, d_ or 0)
    capm = meta["cap_guess"]
    opts = O.option_prices(cap, ny - 1) if cap is not None else {}
    older, newer = ny - 4, ny - 3   # 2023 and 2024 classes for 2027
    rows_old = []
    for x in fa:
        if not x.get("rookie") or dy.get(x["gsis"]) != older or not x.get("stay"):
            continue
        rnd = dr.get(x["gsis"])
        value = x["stay"][1] * capm / 100
        opt = None
        if rnd == 1:
            g = O.TAG_GROUP.get(x["position"])
            pt = O.playing_time([shares.get((x["gsis"], s)) for s in (older, older + 1, older + 2)])
            if g in opts:
                opt = opts[g][1 if pt else 0] * capm / 100
        call, why = ext_call(rnd, x["prod"], value, opt, False)
        rows_old.append(dict(player=x["player"], position=x["position"], team=x["team"].split("/")[-1], rnd=rnd,
                             prod=x["prod"], value=value, option=opt, call=call, why=why, likely=x.get("likely"), url=f"/free-agents/{x['slug']}/"))
    rows_new = []
    for x in future.get(ny + 1, []):
        if not x.get("rookie") or dy.get(x["gsis"]) != newer:
            continue
        call, why = ext_call(x.get("draft_round"), x["prod"], x["value"], x.get("option"), True)
        rows_new.append(dict(player=x["player"], position=x["position"], team=x["team"], rnd=x.get("draft_round"),
                             prod=x["prod"], value=x["value"], option=x.get("option"), call=call, why=why, likely=x.get("likely"), url=None))
    key = lambda r: (-(r["rnd"] == 1), -r["value"])
    return {"older": older, "newer": newer, "rows_old": sorted(rows_old, key=key), "rows_new": sorted(rows_new, key=key)}


def extension_page(w, meta):
    ny = meta["next_year"]
    def table(rows, link):
        if not rows:
            return "<p class='small'>No players on this list yet.</p>"
        tr = []
        for r in rows:
            name = f'<a href="{r["url"]}">{esc(r["player"])}</a>' if link and r["url"] else esc(r["player"])
            rd = f"Round {int(r['rnd'])}" if r["rnd"] and r["rnd"] == r["rnd"] else "Undrafted"
            tr.append(f"<tr><td><strong>{name}</strong><br><span class='small'>{esc(POS_NAME.get(r['position'], r['position']))}, {rd}</span></td>"
                      f"<td>{esc(r['team'])}</td><td class='num'>{r['prod']:.0f}</td><td class='num'>{money(r['value'])}{likely_note(r)}</td>"
                      f"<td class='num'>{money(r['option']) if r['option'] else '&ndash;'}</td>"
                      f"<td><strong>{esc(r['call'])}</strong><br><span class='small'>{esc(r['why'])}</span></td></tr>")
        return ("<div class='table-wrap'><table class='sortable'><thead><tr><th>Player</th><th>Team</th><th class='num'>Prod.</th>"
                "<th class='num'>Going rate</th><th class='num'>Option (est.)</th><th>Our call</th></tr></thead><tbody>"
                + "".join(tr) + "</tbody></table></div>")
    body = f"""<p class="kicker"><a href="/free-agents/">Free agents</a></p>
<h1>Extension watch</h1>
<p class="lede">Every drafted player's rookie deal runs four years, and a team can't renegotiate it until after his third season. That makes years three and four the extension window. First-round picks also carry a fifth-year option the team must pick up or decline by early May.</p>
<p class="opinion">Calls are opinion and analysis. "Going rate" is the yearly price of a long-term deal today, priced against other rookie extensions by players from the same draft range. Option prices are estimates from current cap numbers at each position.</p>
<aside class="margin-note"><span class="mn-label">CBA</span> Fifth-year option salaries depend on playing time and Pro Bowls (two Pro Bowls: the franchise tag; one: the transition tag), and are fully guaranteed once exercised. <a href="/cba/#option_tiers">More</a></aside>
<section class="panel reveal"><h2>The {w['newer']} class: option calls due May {ny}</h2>
<p>Three seasons in. Eligible to extend now; first-rounders' option decisions come next.</p>
{table(w['rows_new'], False)}</section>
<section class="panel reveal"><h2>The {w['older']} class: rookie deals just ended</h2>
<p>Four seasons in. First-rounders whose option was picked up in May {ny - 1} play {ny} on it; everyone else reaches free agency in March unless extended or tagged.</p>
{table(w['rows_old'], True)}</section>"""
    return layout("Extension watch", body, active="/free-agents/",
                  description=f"Rookie extension and fifth-year option calls for the {w['newer']} and {w['older']} draft classes.")


# ------------------------------------------------------------- published calls
def calls_snapshot(fa, meta):
    capm = meta["cap_guess"]
    rows = []
    for x in fa:
        fa_ = x["free_agent"]
        rows.append({"gsis": x["gsis"], "player": x["player"], "position": x["position"], "team": x["team"],
                     "age": round(x["age"], 1), "prod": round(x["prod"], 1),
                     "fa_lo": round(fa_[0] * capm / 100, 2), "fa_mid": round(fa_[1] * capm / 100, 2), "fa_hi": round(fa_[2] * capm / 100, 2),
                     "stay_mid": round(x["stay"][1] * capm / 100, 2) if x.get("stay") else None,
                     "by_len": {str(n): round(fa_[1] * r * capm / 100, 2) for n, r in (x.get("by_len") or {}).items()},
                     "cap_pct_mid": round(fa_[1], 3)})
    return {"class": meta["next_year"], "cap_used": capm, "made": dt.date.today().isoformat(), "calls": rows}


def load_calls(year):
    p = os.path.join(CALLS_DIR, f"{year}.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return None


def calls_page(snap, contracts, meta, fa_urls):
    ny = meta["next_year"]
    frozen = snap is not None
    if not frozen:
        return None
    # He can also re-sign before the new league year, any time after the calls were made.
    dates = pd.read_csv(SIGNING_DATES)
    early = {(d.player, d.team, d.year) for d in dates.itertuples() if d.date > snap["made"]}
    is_early = np.array([k in early for k in zip(contracts.player, contracts.team, contracts.year_signed)])
    signed = contracts[((contracts.year_signed == ny) | is_early) & contracts.gsis_id.notna()]
    by = {g: grp.sort_values("apy", kind="stable").iloc[-1] for g, grp in signed.groupby("gsis_id")}
    rows, hits, miss = [], 0, []
    for c in sorted(snap["calls"], key=lambda r: -r["fa_mid"]):
        s = by.get(c["gsis"])
        url = fa_urls.get(c["gsis"])
        name = f'<a href="{url}">{esc(c["player"])}</a>' if url else esc(c["player"])
        if s is None:
            res = "<span class='small'>Not signed yet</span>"
            got = "&ndash;"
        else:
            # compare as a share of the cap, so a cap that rises doesn't count as a miss
            got_pct = s.apy / V.CAP.get(int(s.year_signed), snap["cap_used"]) * 100
            length = int(min(s.years, 4)) if s.years == s.years else None
            ref = c["by_len"].get(str(length)) if length else None
            ref_pct = (ref or c["fa_mid"]) / snap["cap_used"] * 100
            err = got_pct / ref_pct - 1
            miss.append(abs(math.log(got_pct / ref_pct)))
            inside = c["fa_lo"] / snap["cap_used"] * 100 <= got_pct <= c["fa_hi"] / snap["cap_used"] * 100
            hits += inside
            got = f"{money(s.apy)}/yr, {int(s.years) if s.years == s.years else '?'} yr, {esc(str(s.team))}"
            res = f"{'Inside the range' if inside else 'Outside the range'}, {err * 100:+.0f}% vs our {length or ''}{'-year ' if length else ''}price"
        rows.append(f"<tr><td>{name}<br><span class='small'>{esc(c['position'])}, {esc(c['team'])}</span></td>"
                    f"<td class='num'>{money(c['fa_lo'])}&ndash;{money(c['fa_hi'])}</td><td class='num'><strong>{money(c['fa_mid'])}</strong></td>"
                    f"<td>{got}</td><td>{res}</td></tr>")
    n = len(miss)
    score = (f"<p><strong>{n} signed so far.</strong> {hits} of {n} landed inside our range; the typical miss is "
             f"{math.expm1(float(np.median(miss))) * 100:.0f}%.</p>" if n else
             f"<p><strong>No one from this class has signed yet.</strong> Free agency opens in March {ny}; this page fills in as deals are signed.</p>")
    body = f"""<p class="kicker"><a href="/free-agents/">Free agents</a></p>
<h1>Our {ny} calls, on the record</h1>
<p class="lede">These open-market prices were frozen on <strong>{esc(snap['made'])}</strong>, before any of these players signed, and they don't change when the model does. As deals come in, each one is scored against the call. When we know the length he signed for, we score against our price for that length.</p>
<p class="opinion">Calls are opinion and analysis. Dollars at the time of the call used the {ny - 1} cap (${snap['cap_used']:.1f}M); scoring compares shares of the cap. Our method has improved since, so today's prices on the <a href="/free-agents/">free agent pages</a> can differ.</p>
{score}
<div class="table-wrap"><table class="sortable"><thead><tr><th>Player</th><th class="num">Our range</th><th class="num">Our middle</th><th>What he signed</th><th>How we did</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>"""
    return layout(f"Our {ny} free agent calls", body, active="/free-agents/",
                  description=f"Fair Catch's {ny} free agent price calls, frozen before free agency and scored against real signings.")


# ------------------------------------------------------------- negotiation brief
def brief_page(x, meta, deals):
    cap = meta["cap_guess"]
    fa = x["detail"].get("free_agent", {})
    st = x["detail"].get("stay", {})
    def side(d, label):
        if not d:
            return ""
        fr = d["fr"]
        mid = fr["apy_pct_mid"] * cap / 100
        lo, hi = fr["apy_pct_lo"] * cap / 100, fr["apy_pct_hi"] * cap / 100
        g = fr.get("gtd_share", (0, 0, 0))
        y = fr.get("years", (0, 0, 0))
        return (f"<tr><th>{label}</th><td class='num'>{money(lo)}&ndash;{money(hi)}</td><td class='num'><strong>{money(mid)}</strong></td>"
                f"<td class='num'>{g[0]:.0f}&ndash;{g[2]:.0f}%</td><td class='num'>{y[0]:.0f}&ndash;{y[2]:.0f}</td></tr>")
    bl = x.get("by_len") or {}
    lens = "".join(f"<td class='num'>{money(x['free_agent'][1] * r * cap / 100)}</td>" for n, r in sorted(bl.items()))
    lhead = "".join(f"<th class='num'>{n} yr{'s' if n > 1 else ''}{'+' if n == max(bl) else ''}</th>" for n in sorted(bl))
    def deal_row(did):
        c = deals[did]
        return (f"<tr><td>{esc(c.player)}</td><td>{esc(str(c.team).split('/')[-1])}</td><td class='num'>{c.year_signed}</td>"
                f"<td class='num'>{c.age:.0f}</td><td class='num'>{c.prod_pct:.0f}</td><td class='num'>{money(c.apy)}</td>"
                f"<td class='num'>{int(c.years) if c.years == c.years else '-'}</td><td class='num'>{money(c.apy_pct * cap / 100)}</td></tr>")
    deal_table = lambda ids: (
        '<table class="brief-table"><thead><tr><th>Player</th><th>Team</th><th class="num">Signed</th><th class="num">Age</th><th class="num">Prod.</th>'
        f'<th class="num">APY</th><th class="num">Yrs</th><th class="num">In {meta["next_year"]} $</th></tr></thead><tbody>'
        + "".join(deal_row(d) for d in ids if d in deals) + "</tbody></table>")
    mid = x["free_agent"][1] * cap / 100
    spread = fa.get("fr", {}).get("spread", 0.3)
    ask, smart = mid * math.exp(0.30 * spread), mid * math.exp(-0.30 * spread)
    notes = [CBA.NOTES["bonus"], CBA.NOTES["ltbe"]]
    if x.get("tag"):
        notes.insert(0, CBA.NOTES["tag"])
    if x.get("rookie"):
        notes.insert(0, CBA.NOTES["rookie_ext"])
    tag_line = (f"<p><strong>Franchise tag:</strong> {money(x['tag'])} for one year ({esc(x.get('tag_label') or '')}).</p>" if x.get("tag") else "")
    body = f"""<div class="brief">
<p class="kicker no-print"><a href="/free-agents/{x['slug']}/">Back to {esc(x['player'])}</a> &middot; <button class="button" onclick="window.print()">Print this brief</button></p>
<h1>Negotiation brief: {esc(x['player'])}</h1>
<p class="lede">{esc(POS_NAME.get(x['position'], x['position']))}, {esc(x['team'])}. Age {x['age']:.1f} next season. Production {x['prod']:.0f} (per-game percentile at his position, last two seasons). Prepared {dt.date.today():%B %-d, %Y} from Fair Catch's public method.</p>
<h2>The numbers</h2>
<table class="brief-table"><thead><tr><th></th><th class="num">Fair range</th><th class="num">Middle</th><th class="num">Guarantee</th><th class="num">Years</th></tr></thead>
<tbody>{side(st, 'Re-sign' + (' (rookie extension)' if x.get('rookie') else ''))}{side(fa, 'Open market')}</tbody></table>
{('<h3>Open market by contract length</h3><table class="brief-table"><thead><tr>' + lhead + '</tr></thead><tbody><tr>' + lens + '</tr></tbody></table>') if bl else ''}
<div class="grid-2"><div><h3>Player's side</h3><p>Open at <strong>{money(ask)}</strong>; anything above {money(x['free_agent'][2] * cap / 100)} is a win.</p></div>
<div><h3>Team's side</h3><p>Open at <strong>{money(smart)}</strong>; anything under {money(x['free_agent'][0] * cap / 100)} is a win.</p></div></div>
{tag_line}
<h2>Players most like him</h2>
{deal_table(x.get("closest", [])[:5])}
<h2>The deals behind the open-market price</h2>
{deal_table([d for d, _ in (fa.get("comps") or [])[:5]])}
<h2>Terms to know</h2><ul>{''.join(f'<li>{esc(n)}</li>' for n in notes)}</ul>
<p class="small">Opinion and analysis, not advice. Dollars use {cap_note(meta)}. Method: fair-catch on the web, /methods/. Contract data: Over The Cap via nflverse.</p>
</div>"""
    return layout(f"Negotiation brief: {x['player']}", body, active="/free-agents/",
                  description=f"One-page negotiation brief for {x['player']}: fair range, comps, and terms.")


# ------------------------------------------------------------- compare two deals
def deals_json(graded, url_of):
    out = []
    for r in graded.itertuples():
        if r.deal_id not in url_of:
            continue
        out.append([r.player, r.position, str(r.team), int(r.year_signed), round(float(r.apy), 3), round(float(r.apy_pct), 2),
                    int(r.years) if r.years == r.years else None, round(float(r.gtd_share), 0) if r.gtd_share == r.gtd_share else None,
                    r.verdict, r.player_grade, r.team_grade, round(float(r.fair_apy_pct_mid), 2), round(float(r.fair_apy_pct_lo), 2),
                    round(float(r.fair_apy_pct_hi), 2), round(float(r.prod_pct), 0), round(float(r.age), 1), url_of[r.deal_id],
                    V.TYPE_LABEL.get(r.deal_type, "")])
    return json.dumps(out, separators=(",", ":"))


def compare_example(graded, url_of):
    """The pair the page opens with: the biggest recent deal, and the next biggest at his position by someone else."""
    g = graded[(graded.year_signed >= graded.year_signed.max() - 2) & graded.deal_id.isin(url_of)]
    g = g.sort_values("apy", ascending=False, kind="stable")
    if not len(g):
        return ""
    a = g.iloc[0]
    rest = g[(g.position == a.position) & (g.player != a.player)]
    return f"{url_of[a.deal_id]}|{url_of[rest.iloc[0].deal_id]}" if len(rest) else ""


def compare_page(graded, url_of):
    box = lambda i: f"""<div class="suggest"><label for="cmp-{i}">Deal {i}</label><input type="text" id="cmp-{i}" placeholder="Player name" autocomplete="off"><ul id="cmp-{i}-list" hidden></ul></div>"""
    body = f"""<p class="kicker">Contracts</p>
<h1>Compare two deals</h1>
<p class="lede">Put any two graded contracts side by side: the money, its share of the cap, the guarantee, and where each landed against its own fair range.</p>
<div class="card builder-form">{box(1)}{box(2)}</div>
<div id="cmp-out" data-example="{compare_example(graded, url_of)}"></div>
<p class="opinion">Comparing shares of the cap puts deals from different years on the same footing.</p>
<script src="/static/compare.js" defer></script>"""
    return layout("Compare two deals", body, active="/compare/", description="Compare any two graded NFL contracts side by side.")


# ------------------------------------------------------------------ agents
def market_watch(graded, url_of, latest):
    """Top of the market at each position: the richest active deal, the
    fifth-richest (where a top player's ask starts), and the newest big one."""
    g = graded[graded.year_signed >= latest - 4]
    if "is_active" in g:
        g = g[g.is_active.fillna(True).astype(bool)]
    rows = []
    for p, name in POS_NAME.items():
        s = g[g.position == p].sort_values("apy", ascending=False, kind="stable")
        if len(s) < 5:
            continue
        top, fifth = s.iloc[0], s.iloc[4]
        newest = s.head(10).sort_values(["year_signed", "apy"], ascending=False).iloc[0]
        link = lambda r: f'<a href="{url_of[r.deal_id]}">{esc(r.player)}</a>' if r.deal_id in url_of else esc(r.player)
        rows.append(f"<tr><td>{esc(name)}</td><td>{link(top)}<br><span class='small'>{esc(str(top.team))}, {top.year_signed}</span></td>"
                    f"<td class='num'>{money(top.apy)}<br><span class='small'>{pct(top.apy_pct)} of cap</span></td>"
                    f"<td class='num'>{money(fifth.apy)}<br><span class='small'>{pct(fifth.apy_pct)} of cap</span></td>"
                    f"<td>{link(newest)}<br><span class='small'>{money(newest.apy)}, {newest.year_signed}</span></td></tr>")
    return ("<div class='table-wrap'><table><thead><tr><th>Position</th><th>Richest deal</th><th class='num'>APY</th>"
            "<th class='num'>5th richest</th><th>Newest top-10 deal</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")


def agents_page(graded, url_of, meta):
    latest = int(graded.year_signed.max())
    ny = meta["next_year"]
    tool = lambda href, t, d: f'<a class="path" href="{href}"><h3>{t}</h3><p>{d}</p></a>'
    body = f"""<p class="kicker as-is">For agents and anyone at the table</p>
<h1>Agent tools</h1>
<p class="lede">Everything on Fair Catch an agent would reach for before a negotiation, in one place: the market at each position, a printable brief for every free agent, extension timing, and the contract terms that come up at the table.</p>
<div class="paths">
{tool("/arena/", "Negotiation Game", "Negotiate a real free agent's contract as his agent or the team, against three levels of opponent. Shared facts, private facts, scored at the end.")}
{tool("/free-agents/", "Negotiation briefs", f"Every {ny} free agent has a one-page brief: fair range from both sides, price by length, the closest comps and the tag math. Open a player, then Print brief.")}
{tool("/free-agents/extensions/", "Extension timing", "Players on rookie deals: when they can extend, the 5th-year option price, and a fair extension today.")}
{tool("/compare/", "Compare two deals", "Any two graded contracts side by side, on shares of the cap so different years line up.")}
{tool("/builder/", "Price any deal", "Position, age, production, length and signing year in; a fair, smart and strong-ask number out.")}
{tool("/free-agents/#franchise-tag", "Tag prices", f"Every position's {ny} tag estimate and when tagging beats a long deal.")}
{tool("/tools/", "Calculators", "Rookie scale by pick, the tag against a long-term offer, a restructure, and whether an incentive counts on this year's cap.")}
{tool("/cba/", "Contract terms", "Plain-English summaries of the CBA terms that come up in a negotiation, with article citations.")}
</div>
<section class="panel reveal"><h2>Market watch</h2>
<p>The top of each position's market among active deals signed {latest - 4} to {latest}. The fifth-richest deal is where a top player's ask usually starts; the newest top-10 deal is the one the other side will quote.</p>
{market_watch(graded, url_of, latest)}</section>
<p class="opinion">Fair ranges and grades are opinion and analysis, not advice. Contract data: Over The Cap via nflverse.</p>"""
    return layout("Agent tools", body, active="/guide/", description="Negotiation briefs, market watch, extension timing and contract terms for agents.")


# ------------------------------------------------------------------ calculators
def rookie_scale(contracts):
    """Each pick's rookie contract from the newest draft class (4 years; the
    pool sets these). Missing picks are filled from their neighbours."""
    d = contracts[(contracts.draft_year == contracts.year_signed) & contracts.draft_overall.notna()]
    yr = int(d.draft_year.max())
    d = d[d.draft_year == yr].sort_values("value", ascending=False, kind="stable").drop_duplicates("draft_overall")
    s = d.set_index(d.draft_overall.astype(int)).value.sort_index()
    g = d.set_index(d.draft_overall.astype(int)).guaranteed.sort_index()
    last = int(s.index.max())
    idx = range(1, last + 1)
    s = s.reindex(idx).interpolate().bfill().ffill()
    g = g.reindex(idx).interpolate().bfill().ffill()
    # a pick past the last few rounds sometimes shows only a partial deal: keep it monotone
    s = s.cummin()
    return {"year": yr, "value": [round(float(v), 3) for v in s], "gtd": [round(float(v), 3) for v in g]}


def calculators_page(contracts, meta):
    ny, cap = meta["next_year"], meta["cap_guess"]
    rs = rookie_scale(contracts)
    tags = {O.TAG_LABEL[g]: round(p * cap / 100, 3) for g, p in (meta.get("tags") or {}).items()}
    data = json.dumps({"rookie": rs, "tags": tags, "cap": cap, "minSalary": V.VET_MIN_7.get(ny - 1, 1.2)}, separators=(",", ":"))
    tag_opts = "".join(f'<option value="{esc(k)}">{esc(k)}</option>' for k in tags)
    body = f"""<p class="kicker">Tools</p>
<h1>Contract calculators</h1>
<p class="lede">Four quick calculators for the rules that shape every deal: the rookie scale, the franchise tag against a long-term offer, a restructure, and whether an incentive counts against this year's cap. Each one cites the part of the CBA it follows.</p>
<nav class="years"><a href="#rookie">Rookie scale</a><a href="#tag">Tag or long-term</a><a href="#restructure">Restructure</a><a href="#incentive">Incentive check</a></nav>

<section class="panel" id="rookie"><h2>Rookie scale</h2>
<p>Every drafted player signs a four-year deal, with pay set by a league-wide rookie pool. Pick a slot to see what the {rs['year']} class got there. First-round picks also carry a fifth-year option.</p>
<div class="card builder-form calc"><div><label for="rk-pick">Overall pick</label><input type="number" id="rk-pick" min="1" max="{len(rs['value'])}" value="1"></div></div>
<div id="rk-out" class="facts" aria-live="polite"></div>
<p class="small">From {rs['year']} draft contracts as reported by Over The Cap via nflverse; a slot without a signed deal is filled in from the picks around it. (CBA Art. 7, Sec. 3 and 4; option: Art. 7, Sec. 7)</p></section>

<section class="panel" id="tag"><h2>Tag or long-term?</h2>
<p>The franchise tag is one fully guaranteed year. Tag the same player again and it costs 120% of the first tag; a third costs 144% of the second (or the quarterback tag, if that's more). Compare that with a long-term offer over the same years.</p>
<div class="card builder-form calc">
<div><label for="tg-pos">Position</label><select id="tg-pos">{tag_opts}</select></div>
<div><label for="tg-prev">His cap number last year ($M)</label><input type="number" id="tg-prev" step="0.1" value="0"></div>
<div><label for="tg-apy">Long-term offer, per year ($M)</label><input type="number" id="tg-apy" step="0.1" value="30"></div>
<div><label for="tg-gtd">Long-term guarantee ($M)</label><input type="number" id="tg-gtd" step="0.1" value="60"></div>
</div>
<div id="tg-out" aria-live="polite"></div>
<p class="small">Tag prices are Fair Catch's {ny} estimates using {cap_note(meta)}. The tag is the position number or 120% of his own cap number last year, whichever is more. (CBA Art. 10, Sec. 2)</p></section>

<section class="panel" id="restructure"><h2>Restructure simulator</h2>
<p>A restructure turns base salary into a signing bonus. He gets the same money, sooner; the team spreads that money's cap cost over the years left (five at most). It saves cap now and adds it later.</p>
<div class="card builder-form calc">
<div><label for="rx-base">Base salary this year ($M)</label><input type="number" id="rx-base" step="0.1" value="30"></div>
<div><label for="rx-amt">Amount to convert ($M)</label><input type="number" id="rx-amt" step="0.1" value="25"></div>
<div><label for="rx-yrs">Contract years left, this one included</label><select id="rx-yrs"><option>1</option><option>2</option><option selected>3</option><option>4</option><option>5</option></select></div>
</div>
<div id="rx-out" aria-live="polite"></div>
<p class="small">His base salary can't drop below the league minimum for his experience; this tool keeps at least the {ny - 1} minimum for a seven-year veteran (${V.VET_MIN_7.get(ny - 1, 1.2):.2f}M). If he's cut later, the bonus that hasn't counted yet becomes dead money at once. (CBA Art. 13, Sec. 6(b))</p></section>

<section class="panel" id="incentive"><h2>Incentive check</h2>
<p>An incentive counts against this year's cap only if he reached the mark last season. If not, it counts only once he earns it, on next year's cap.</p>
<div class="card builder-form calc">
<div><label for="in-last">His number last season</label><input type="number" id="in-last" value="9"></div>
<div><label for="in-mark">The incentive's mark</label><input type="number" id="in-mark" value="10"></div>
<div><label for="in-amt">Incentive amount ($M)</label><input type="number" id="in-amt" step="0.1" value="2"></div>
<div><label for="in-dir">More is better?</label><select id="in-dir"><option value="1">Yes (sacks, yards)</option><option value="-1">No (passer rating against, sacks allowed)</option></select></div>
</div>
<div id="in-out" aria-live="polite"></div>
<p class="small">Team-performance incentives are judged on the team's numbers last season instead of his. (CBA Art. 13, Sec. 6(c))</p></section>
<p class="opinion">Plain-English tools, not legal or financial advice. The CBA itself controls: see <a href="/cba/">contract terms</a>.</p>
<script id="calc-data" type="application/json">{data}</script>
<script src="/static/calc.js" defer></script>"""
    return layout("Contract calculators", body, active="/builder/", description="Rookie scale, franchise tag vs long-term, restructure and incentive calculators.")


# ------------------------------------------------------------------ franchise tags
def tag_page(fa, meta):
    """Who's on the tag now, what tagging him again costs, and who should
    (and shouldn't) be tagged before free agency."""
    ny, cap = meta["next_year"], meta["cap_guess"]
    url = lambda x: f"/free-agents/{x['slug']}/"
    mid = lambda x: x["free_agent"][1] * cap / 100
    one_yr = lambda x: mid(x) * (x.get("by_len") or {}).get(1, (x.get("by_len") or {}).get("1", 1.0))
    # On the tag now
    now_rows = []
    for x in sorted([x for x in fa if x.get("times_tagged")], key=lambda x: -(x.get("tag") or 0)):
        again, open_mid, yr1 = x.get("tag") or 0, mid(x), one_yr(x)
        if again <= yr1 * 1.05:
            call = "Tagging again is fair: it costs about what one year on the open market would."
        elif again <= open_mid * 1.10:
            call = "A second tag costs more than a one-year deal would, but about his long-term market price. Buys time; a long deal is the better use of the money."
        else:
            call = "A second tag pays well over his market. Sign him long-term or let him test free agency."
        now_rows.append(f"<tr><td><a href='{url(x)}'><strong>{esc(x['player'])}</strong></a><br><span class='small'>{esc(x['position'])} &middot; {esc(x['team'])}</span></td>"
                        f"<td class='num'>{money(x['apy'])}</td><td class='num'>{money(yr1)}</td><td class='num'>{money(open_mid)}</td>"
                        f"<td class='num'>{money(again)}</td><td class='small call'>{esc(call)}</td></tr>")
    now_html = ("<div class='table-wrap'><table><thead><tr><th>Player</th><th class='num'>Tag now</th><th class='num'>Fair, one year</th>"
                "<th class='num'>Fair, long-term</th><th class='num'>Tag again</th><th>The call</th></tr></thead><tbody>" + "".join(now_rows) + "</tbody></table></div>"
                if now_rows else f"<p>No {ny} free agent is playing on a franchise tag right now.</p>")
    # Should / shouldn't
    pool = [x for x in fa if x.get("tag") and not x.get("times_tagged") and x["prod"] >= 60]
    should = sorted([x for x in pool if x.get("tag_label") == "Tag works"], key=lambda x: -mid(x))[:12]
    shouldnt = sorted([x for x in pool if x.get("tag_label") == "Tag is too pricey" and mid(x) >= 10], key=lambda x: -mid(x))[:12]
    row = lambda x: (f"<tr><td><a href='{url(x)}'>{esc(x['player'])}</a></td><td>{esc(x['position'])}</td><td>{esc(x['team'])}</td>"
                     f"<td class='num'>{money(x['tag'])}</td><td class='num'>{money(mid(x))}</td></tr>")
    head = "<thead><tr><th>Player</th><th>Pos</th><th>Team</th><th class='num'>Tag</th><th class='num'>Open market</th></tr></thead>"
    tbl = lambda xs: f"<div class='table-wrap'><table>{head}<tbody>{''.join(row(x) for x in xs)}</tbody></table></div>" if xs else "<p>None this year.</p>"
    from render import tag_explainer
    body = f"""<p class="kicker"><a href="/free-agents/">Free agents</a> &middot; franchise tag</p>
<h1>The franchise tag, {ny}</h1>
<p class="lede">What the tag costs at each position, who is playing on one now and what tagging him again would cost, and which {ny} free agents are worth tagging.</p>
<section class="panel reveal"><h2>On the tag now</h2>
<p>These players are on a one-year franchise tag this season, so they're free agents again in {ny}. A tag isn't a negotiated deal, so Fair Catch doesn't grade it. Instead it compares the tag with what he'd get on the open market for one year and long-term. A second straight tag costs 120% of the first.</p>
{now_html}</section>
<section class="panel reveal"><h2>Who should get tagged</h2>
<p>Starters whose tag costs no more than his open-market price: the team keeps him for a year at a fair price with no long-term risk.</p>
{tbl(should)}
<h2>Who shouldn't</h2>
<p>Good players whose tag pays well over their market, usually because one number covers a whole position group (every lineman gets a tackle's price).</p>
{tbl(shouldnt)}</section>
{tag_explainer(meta)}
<p class="opinion">Projections are opinion and analysis. Tag rules: CBA Art. 10.</p>"""
    return layout(f"Franchise tag {ny}", body, active="/free-agents/", description=f"{ny} franchise tag prices by position, who's on the tag now, and who should be tagged.")
