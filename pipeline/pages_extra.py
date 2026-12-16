"""Free agent player pages, team pages, and the search index."""
import math

import numpy as np
import pandas as pd

import aging
import charts as C
import teams as TM
import valuation as V
import visuals as VZ
from render import (POS_NAME, POSITIONS, chip, esc, layout, money, pct, slug, write)

Z_FAIR = 0.497   # money score 34-66: FAIR
Z_FRIENDLY = 1.30  # money score 15-85: TEAM-/PLAYER-FRIENDLY


def zones(fr):
    """The four price points (as % of cap) between the five verdicts, from the
    fair middle and the spread of comparable deals. Same cut points the
    grades use, before structure."""
    mid, s = fr["apy_pct_mid"], fr["spread"]
    return [mid * math.exp(-Z_FRIENDLY * s), mid * math.exp(-Z_FAIR * s),
            mid * math.exp(Z_FAIR * s), mid * math.exp(Z_FRIENDLY * s)]


def fa_slug(x):
    return f"{slug(x['player'])}-{slug(x['position'])}"


def _scenario(x, key, cap, curve, team_info, deals, url_of):
    d = x["detail"].get(key)
    if not d:
        return ""
    fr = d["fr"]
    m = lambda p: p * cap / 100
    cuts = [m(v) for v in zones(fr)]
    mid = m(fr["apy_pct_mid"])
    smart = m(fr["apy_pct_mid"] * math.exp(-0.30 * fr["spread"]))
    ask = m(fr["apy_pct_mid"] * math.exp(0.30 * fr["spread"]))
    rate = x["prod"]
    yrs, proj = aging.smart_years(curve, x["age"], rate, fr["years"]) if curve else (round(fr["years"][1]), [])
    ask_years = max(yrs, int(round(fr["years"][2])))
    g25, g50, g75 = fr["gtd_share"]
    markers = [(mid, "fair", "mid"), (smart, "smart", "smart"), (ask, "ask", "ask")]
    if x["apy"] > 0:
        markers.append((x["apy"], "now", "now"))
    title = {"stay": f"Re-signing with the {esc(x['team'].split('/')[-1])}" + (" (rookie extension)" if x["rookie"] else ""),
             "free_agent": "On the open market"}[key]
    team_line = ""
    if key == "stay" and team_info:
        team_line = (f'<p><strong>The team right now:</strong> <a href="/teams/{slug(team_info["team"])}/">{esc(team_info["team"])}</a> are '
                     f'<strong>{esc(team_info["window"].lower())}</strong>. {esc(team_info["window_note"])} ')
        if team_info["window"] in ("In the window", "On the edge"):
            team_line += "A contender can justify paying toward the fair middle on a shorter deal to keep a starter.</p>"
        elif x["age"] <= 27:
            team_line += "He's young enough to fit a rebuild, so a longer deal at the smart price makes sense.</p>"
        else:
            team_line += "A rebuilding team should stick to the smart price or let the market set it.</p>"
    comps = []
    for did, w in d["comps"][:8]:
        c = deals.get(did)
        if c is None:
            continue
        name = f'<a href="{url_of[did]}">{esc(c.player)}</a>' if did in url_of else esc(c.player)
        comps.append(f"<tr><td>{name}</td><td>{esc(c.team)}</td><td class='num'>{c.year_signed}</td><td class='num'>{c.age:.1f}</td>"
                     f"<td class='num'>{c.prod_pct:.0f}</td><td class='num'>{money(c.apy)}</td><td class='num'>{pct(c.apy_pct)}</td></tr>")
    checks = []
    if fr.get("anchor"):
        checks.append("Recently released: the deal he signed after counts toward the price.")
    elif fr.get("prior"):
        checks.append(f"His last veteran deal ({fr['prior']:.1f}% of the cap) counts {fr['prior_w'] * 100:.0f}% toward the price.")
    if fr.get("floor"):
        checks.append("Proven star: the top-of-market rule sets a floor under the fair middle.")
    checks_html = "".join(f"<li>{esc(c)}</li>" for c in checks)
    return f"""<section class="panel reveal">
<h2>{title}</h2>
{C.zone_bar(cuts, markers, aria="Price zones from bargain to overpaid")}
<div class="sides">
  <div class="side-card"><h3>For {esc(x['player'].split()[-1])}'s side</h3>
    <p><strong>Good deal:</strong> more than <span class="money">{money(cuts[2])}</span> a year.</p>
    <p><strong>Fair:</strong> <span class="money">{money(cuts[1])}</span> to <span class="money">{money(cuts[2])}</span>.</p>
    <p><strong>Bad deal:</strong> less than <span class="money">{money(cuts[1])}</span>; under <span class="money">{money(cuts[0])}</span> is a steal for the team.</p>
    <p class="small">Strong ask: <span class="money">{money(ask)}</span> a year for {ask_years} years, with <span class="money">{g75:.0f}%</span> guaranteed.</p></div>
  <div class="side-card"><h3>For the team's side</h3>
    <p><strong>Good deal:</strong> less than <span class="money">{money(cuts[1])}</span> a year.</p>
    <p><strong>Fair:</strong> <span class="money">{money(cuts[1])}</span> to <span class="money">{money(cuts[2])}</span>.</p>
    <p><strong>Bad deal:</strong> more than <span class="money">{money(cuts[2])}</span>; over <span class="money">{money(cuts[3])}</span> is an overpay.</p>
    <p class="small">Smart deal: <span class="money">{money(smart)}</span> a year for {yrs} year{'s' if yrs > 1 else ''}, with about <span class="money">{g25:.0f}%</span> guaranteed.</p></div>
</div>
{team_line}
<div class="facts">
  <div><span>Fair middle</span><b class="money">{money(mid)}</b><em>{pct(fr['apy_pct_mid'])} of the cap</em></div>
  <div><span>Guarantee</span><b class="money">{g25:.0f}&ndash;{g75:.0f}%</b><em>of total value, comps' middle half</em></div>
  <div><span>Length, comps</span><b class="money">{fr['years'][0]:.0f}&ndash;{fr['years'][2]:.0f} yrs</b><em>smart length {yrs}</em></div>
  <div><span>Comparable deals</span><b class="money">{d['n']}</b><em>{'checks: ' + str(len(checks)) if checks else 'no special checks'}</em></div>
</div>
{'<ul class="checks">' + checks_html + '</ul>' if checks_html else ''}
<details><summary>The closest comps</summary><div class="table-wrap"><table><thead><tr><th>Player</th><th>Team</th><th class="num">Signed</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">APY</th><th class="num">% cap</th></tr></thead><tbody>{''.join(comps)}</tbody></table></div></details>
</section>"""


def fa_player_page(x, meta, curves, team_info, deals, url_of, table, all_pro):
    cap = meta["cap_guess"]
    pos = x["position"]
    curve = curves.get(pos)
    head = f"""<p class="kicker"><a href="/free-agents/">{meta['next_year']} free agents</a> &middot; {esc(POS_NAME.get(pos, pos))}</p>
<div class="deal-head"><div><h1>{esc(x['player'])}</h1>
<p class="lede">{esc(x['team'])}. Age {x['age']:.1f} next season. Production {x['prod']:.0f} at his position, from his last two seasons.</p></div></div>
<p class="opinion">Projections are opinion and analysis, published before he signs. Dollar figures use the {meta['next_year'] - 1} cap (${cap:.1f}M).</p>
<dl class="terms">
  <div><dt>Current deal</dt><dd>{money(x['apy'])}/yr</dd></div>
  <div><dt>Signed</dt><dd>{int(x['year_signed'])}</dd></div>
  <div><dt>Years</dt><dd>{int(x['years']) if pd.notna(x['years']) else '&ndash;'}</dd></div>
  <div><dt>Open-market middle</dt><dd>{money(x['free_agent'][1] * cap / 100)}</dd></div>
</dl>"""
    from types import SimpleNamespace
    r = SimpleNamespace(gsis_id=x["gsis"], year_signed=meta["next_year"])
    timeline = VZ.production_timeline(r, table, meta["last_season"], all_pro, show_split=False)
    prod_html = f"""<section class="panel reveal"><h2>Production, season by season</h2>
<p>Per-game production percentile at his position (0 to 100). The projection uses the last two seasons: 60% the latest, 40% the one before, each weighted by games played.</p>
{timeline}</section>"""
    scen = _scenario(x, "stay", cap, curve, team_info, deals, url_of) + _scenario(x, "free_agent", cap, curve, None, deals, url_of)
    age_html = ""
    if curve:
        d = x["detail"]["free_agent"]["fr"]
        yrs, proj = aging.smart_years(curve, x["age"], x["prod"], d["years"])
        peak = curve["peak"]
        where = ("before his position's peak" if x["age"] < peak - 0.5 else
                 "right at his position's peak" if x["age"] < peak + 1.5 else "past his position's peak")
        proj_txt = ", ".join(f"{v:.0f} at {a}" for a, v in proj[:4])
        age_html = f"""<section class="panel reveal"><h2>How long to sign him for</h2>
<p>How production changes with age for a {esc(POS_NAME.get(pos, pos).lower())}, from every player who played two seasons in a row (0 = the peak, at {peak}). He's {x['age']:.0f}, {where}. If he follows the usual curve his production goes {proj_txt}. The smart length is the years before he's expected to slip more than 12 points, kept within what comparable deals ran.</p>
{C.age_curve(curve['level'], x['age'], yrs, pos_label=POS_NAME.get(pos, pos), aria='Age curve for the position')}
<p class="small">Players who get cut after a bad year drop out of the data, so curves like this flatter older players a little. That's why the smart length stays on the short side.</p></section>"""
    links = f'<p><a class="button" href="/builder/?player={esc(x["player"])}">Open him in the deal builder</a></p>'
    if isinstance(x.get("player_page"), str) and x["player_page"].startswith("http"):
        links += f'<p class="small">Check his contract history at <a href="{esc(x["player_page"])}" rel="noopener">Over The Cap</a>.</p>'
    body = head + scen + age_html + prod_html + links
    return layout(f"{x['player']}: {meta['next_year']} free agent", body, active="/free-agents/",
                  description=f"What a fair deal looks like for {x['player']} in {meta['next_year']}, for the player and for the team.")


# ------------------------------------------------------------------ teams
def _stamp(side, grade):
    return f'<div class="stamp {"team" if side != "Build" else "player"}"><span class="side">{esc(side)}</span><span class="grade">{grade}</span></div>'


def teams_index(T):
    bp = T["blueprint"]
    tiers = TM.TIERS
    head = "".join(f"<th class='num'>{esc(lab)}</th>" for _, lab, _ in tiers)
    rows = []
    for k, info in bp.items():
        f = (lambda v: f"{v:.0f}%") if k == "qb_rookie" else (lambda v: f"{v:.1f}%")
        cells = "".join(f"<td class='num'>{f(info['tiers'][key])}</td>" for key, _, _ in tiers)
        rows.append(f"<tr><td>{esc(info['label'])}</td>{cells}</tr>")
    ns = bp["qb_pct"]["tier_n"]
    nrow = "".join(f"<td class='num small'>{ns[key]}</td>" for key, _, _ in tiers)
    cards = []
    order = {"In the window": 0, "On the edge": 1, "Retooling": 2, "Rebuilding": 3}
    for t in sorted(T["teams"], key=lambda t: (order[t["window"]], -(t["record"] or {}).get("pct", 0))):
        rec = t["record"]
        rtxt = f"{int(rec['w'])}-{int(rec['l'])}{'-' + str(int(rec['t'])) if rec['t'] else ''}" if rec else "&ndash;"
        cards.append(f"""<a class="team-card" href="/teams/{slug(t['team'])}/" data-window="{esc(t['window'])}">
<span class="tw {slug(t['window'])}">{esc(t['window'])}</span><strong>{esc(t['city'])} {esc(t['team'])}</strong>
<span class="small mono">{rtxt} this season</span>
<span class="letters"><span class="stamp sm"><span class="grade">{t['build_grade'][0]}</span></span> build <span class="stamp sm team"><span class="grade">{t['fo_grade']}</span></span> deals</span></a>""")
    champs = ", ".join(f"{int(r.season)} {r.team}" for r in T["champs"].itertuples())
    body = f"""<p class="kicker">Teams</p>
<h1>How every roster is built</h1>
<p class="lede">Where each team's money goes, how that compares with the teams that won, and where each team stands right now. Every team gets two letter grades: <strong>build</strong> (how closely its spending matches the teams that reached the final four) and <strong>deals</strong> (the team-side grades on the veteran contracts it signed since {V.GRADED_FROM}).</p>
<section class="panel reveal">
<h2>The blueprint, measured</h2>
<p>Every season from {TM.FIRST} to {T['done']}, grouped by how far each team went. Medians, except the rookie-deal row, which is the share of teams. Cap hits are for players on the roster that season, from Over The Cap's year-by-year tables; results from nflverse. Champions in this span: {esc(champs)}.</p>
<div class="table-wrap"><table><thead><tr><th>Measure</th>{head}</tr></thead><tbody>{''.join(rows)}<tr><td class="small">Team seasons</td>{nrow}</tr></tbody></table></div>
<p><strong>What stands out:</strong> the further a team went, the more it spent on the quarterback ({bp['qb_pct']['tiers']['champ']:.1f}% of the cap for champions, {bp['qb_pct']['tiers']['won1']:.1f}% for teams that won a playoff game, {bp['qb_pct']['tiers']['missed']:.1f}% for teams that missed). Teams that missed spent more on their top running back ({bp['rb_pct']['tiers']['missed']:.1f}% against {bp['rb_pct']['tiers']['final4']:.1f}% for the final four). On most other measures the winners look a lot like everyone else, so <em>how well</em> the money is spent matters more than where it goes. That's what the contract grades measure.</p>
<p class="small">Build checks on each team page ask whether the team sits inside the middle half of the final-four teams. It's a pattern from past winners, not a rule.</p>
</section>
<h2>All 32 teams, {T['season']}</h2>
<div class="team-grid">{''.join(cards)}</div>
<p class="opinion">Team reads and grades are opinion and analysis.</p>"""
    return layout("Teams", body, active="/teams/", description="How every team's cap is built, compared with the teams that win.")


def _year_nav(t, year, now):
    links = []
    for y in sorted(t["seasons"], reverse=True):
        href = f"/teams/{slug(t['team'])}/" + ("" if y == now else f"{y}/")
        cur = ' aria-current="page"' if y == year else ""
        links.append(f'<a href="{href}"{cur}>{y}</a>')
    return f'<nav class="years" aria-label="Season">{"".join(links)}</nav>'


def team_page(t, T, url_of, fa_url, year=None):
    now = T["season"]
    year = year or now
    S = t["seasons"][year]
    m = S["metrics"]
    rec = S["record"]
    capy = V.CAP.get(year)
    is_now = year == now
    rtxt = f"{int(rec['w'])}-{int(rec['l'])}{'-' + str(int(rec['t'])) if rec['t'] else ''}" if rec else "no games yet"
    bg, bscore = S["grade"]
    chk = blueprint_chart([(label, v, lo, hi, med, ok) for k, label, v, lo, hi, med, ok in S["checks"]])
    ro = S["roster"]
    grp = ro.groupby("position").cap.sum().sort_values(ascending=False)
    bars = [{"label": p, "value": float(v), "part": float(ro[(ro.position == p) & ro.own].cap.sum()),
             "tip": f"{POS_NAME.get(p, p)}|{money(v)} ({100 * v / capy:.1f}% of cap)|Drafted here: {money(float(ro[(ro.position == p) & ro.own].cap.sum()))}"}
            for p, v in grp.items() if p in POS_NAME]
    spend_svg = C.columns(bars, ylabel="Cap hits, $M", aria="Cap spending by position")
    top_rows = "".join(f"<tr><td>{esc(r.player)}</td><td>{esc(r.position)}</td><td class='num'>{money(r.cap)}</td>"
                       f"<td class='num'>{100 * r.cap / capy:.1f}%</td><td>{'Drafted here' if r.own else ''}{' &middot; rookie deal' if r.rookie else ''}</td></tr>"
                       for r in ro.head(12).itertuples())
    head = f"""<p class="kicker"><a href="/teams/">Teams</a> &middot; {year}</p>
<div class="deal-head"><div><h1>{esc(t['city'])} {esc(t['team'])}</h1>
<p class="lede">{year}: {rtxt}. {esc(S['result'])}.{(' <strong>' + esc(t['window']) + '.</strong> ' + esc(t['window_note'])) if is_now else ''}</p></div>
<div class="stamps">{_stamp('Build', bg)}{_stamp('Deals', t['fo_grade']) if is_now else ''}</div></div>
{_year_nav(t, year, now)}
<dl class="terms">
  <div><dt>{year} cap on the roster</dt><dd>{money(m['spent'])}</dd></div>
  <div><dt>Highest-paid QB</dt><dd>{esc(m['qb_name'])}</dd></div>
  <div><dt>QB cap hit</dt><dd>{m['qb_pct']:.1f}%</dd></div>
  <div><dt>On players they drafted</dt><dd>{m['own_share']:.0f}%</dd></div>
  <div><dt>Build grade</dt><dd>{bg} ({sum(1 for c in S['checks'] if c[-1])}/{len(S['checks'])})</dd></div>
  {f"<div><dt>Committed for {now + 1}</dt><dd>{money(t['next_committed'])}</dd></div>" if is_now else ''}
</dl>"""
    parts = [head]
    if is_now:
        fas = sorted(t["fas"], key=lambda x: -x["stay"][1] if x.get("stay") else 0)
        capn = V.CAP[max(V.CAP)]
        fa_rows = "".join(
            f"<tr><td><a href='{fa_url(x)}'>{esc(x['player'])}</a></td><td>{esc(x['position'])}</td><td class='num'>{x['age']:.1f}</td><td class='num'>{x['prod']:.0f}</td>"
            f"<td class='num'>{money(x['stay'][1] * capn / 100) if x.get('stay') else '&ndash;'}</td></tr>" for x in fas[:15])
        parts.append(f"""<section class="panel reveal"><h2>This offseason</h2>{offseason_advice(t, T['blueprint'])}
{'<h3>Their own free agents</h3><div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">Fair to re-sign</th></tr></thead><tbody>' + fa_rows + '</tbody></table></div>' if fa_rows else ''}
</section>""")
        parts.append(cut_section(t, now))
        parts.append(gone_section(t, now))
    parts.append(f"""<section class="panel reveal"><h2>Built like a winner?</h2>
<p>Each row compares the {year} roster with the middle half of the final-four teams since {TM.FIRST} (gold band, with the median marked). The dot is this team: inside the band is a check. Build grade: {bg}.</p>
{chk}</section>
<section class="panel reveal"><h2>Where the money went in {year}</h2>
<p>Cap hits by position for players on the roster. The red part went to players the team drafted. Dead money for players who'd left isn't in the free data, so totals run below the cap.</p>
{spend_svg}
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Cap hit</th><th class="num">% of cap</th><th></th></tr></thead><tbody>{top_rows}</tbody></table></div></section>""")
    if is_now:
        hist = t["history"]
        series = [(str(int(r.season)), float(r.pct * 100), f"{int(r.season)}|{int(r.w)}-{int(r.l)}|Point diff {int(r.diff):+d}|"
                   + ("Won the title" if r.champion else TM.RESULT.get(int(r.reached), "")))
                  for r in hist.itertuples()]
        parts.append(f'<section class="panel reveal"><h2>Results since {TM.FIRST}</h2>{C.line(series, ylabel="Win %", aria="Win percentage by season")}'
                     f'<p class="small">Click a year above to see how that season\'s roster was built.</p></section>')
        g = t["deals"].sort_values("team_score", ascending=False)
        def deal_rows(df):
            return "".join(f"<tr><td><a href='{url_of[r.deal_id]}'>{esc(r.player)}</a><br><span class='small'>{esc(r.position)} &middot; {r.year_signed}</span></td>"
                           f"<td class='num'>{money(r.apy)}</td><td><span class='stamp sm team'><span class='grade'>{esc(r.team_grade)}</span></span></td><td>{chip(r.verdict)}</td></tr>"
                           for r in df.itertuples() if r.deal_id in url_of)
        best, worst = deal_rows(g[g.apy >= 3].head(6)), deal_rows(g[g.apy >= 3].tail(6).iloc[::-1])
        parts.append(f"""<div class="grid-2"><div><h2>Best deals they signed</h2><div class="table-wrap"><table><tbody>{best}</tbody></table></div></div>
<div><h2>Worst deals they signed</h2><div class="table-wrap"><table><tbody>{worst}</tbody></table></div></div></div>""")
    parts.append('<p class="opinion">Team reads and grades are opinion and analysis. Cap figures from Over The Cap via nflverse.</p>')
    title = f"{t['city']} {t['team']}" + ("" if is_now else f" {year}")
    return layout(title, "".join(parts), active="/teams/",
                  description=f"How the {t['team']} roster was built in {year}.")


def _sv(v):
    if abs(v) < 0.05:
        return "$0"
    return ("+" if v > 0 else "&minus;") + money(abs(v))


def cut_section(t, now):
    rows = []
    for x in t["cuts"][:15]:
        if x["cap"] < 2:
            continue
        if x["save"] >= max(2.0, 0.5 * x["cap"]):
            call, cls = "Cheap to cut", "v-tf"
        elif x["save"] > 0:
            call, cls = "Saves a little", "v-fair"
        elif x["save_post"] > 0:
            call, cls = "Only after June 1", "v-fair"
        else:
            call, cls = "Costs more to cut", "v-pf"
        rows.append(f"<tr><td>{esc(x['player'])}</td><td>{esc(x['position'])}</td><td class='num'>{money(x['cap'])}</td>"
                    f"<td class='num'>{money(x['dead'])}</td><td class='num'>{_sv(x['save'])}</td>"
                    f"<td class='num'>{_sv(x['save_post'])}</td><td><span class='chip {cls}'>{call}</span></td></tr>")
    if not rows:
        return ""
    return f"""<section class="panel reveal"><h2>Cut or keep: {now + 1}</h2>
<p>For the biggest {now + 1} cap hits: the dead money if he's released before June 1, and what that saves against keeping him. A June 1 release spreads the dead money over two years, so it saves more in {now + 1}. When cutting costs more than keeping, the contract is doing its job of protecting the player.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">{now + 1} cap hit</th><th class="num">Dead if cut</th><th class="num">Saves</th><th class="num">Saves after June 1</th><th>Call</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p class="small">From Over The Cap's year-by-year table: remaining signing-bonus proration plus salary that's guaranteed. Estimates; injury guarantees and offsets can change the real number.</p></section>"""


def gone_section(t, now):
    g = t["gone"]
    if g is None or len(g) == 0:
        return ""
    rows = "".join(
        f"<tr><td>{esc(r.player)}</td><td>{esc(r.position)}</td><td class='num'>{r.signed}</td><td class='num'>{money(r.apy)}</td>"
        f"<td class='num'>{r.left}</td><td class='num'>{money(r.dead_est)}</td><td>{'Retired' if r.status in ('Reserve', 'Retired') else 'Released'}</td></tr>"
        for r in g.head(12).itertuples())
    total = g.dead_est.sum()
    return f"""<section class="panel reveal"><h2>Gone, but still on the books</h2>
<p>Veteran deals the team ended early that would still be running in {now}. The money already paid in bonuses, plus any guarantee still owed, lands on the cap as dead money: about <span class="money">{money(total)}</span> in all, spread over this year and next. That's cap space the team can't spend on players who are here.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Signed</th><th class="num">APY</th><th class="num">Years left</th><th class="num">Dead money (est.)</th><th></th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="small">Rough estimate: cash he earned under the deal plus unpaid guarantees, minus the cap hits the team already took. The free data has no dead-money table; check Over The Cap for the exact figure.</p></section>"""


def blueprint_chart(rows, w=720):
    l, r, t = 260, 40, 10
    rh = 34
    h = t + rh * len(rows) + 10
    parts = []
    for i, (label, v, lo, hi, med, ok) in enumerate(rows):
        y = t + i * rh + rh / 2
        top = max(v, hi) * 1.25 or 1
        xs = lambda x: l + x / top * (w - l - r)
        mark = "&#10003;" if ok else "&#10007;"
        parts.append(f'<g class="pt" style="--i:{i}" data-tip="{esc(label)}|This team {v:.1f}|Final four middle half {lo:.1f} to {hi:.1f} (median {med:.1f})" tabindex="0">'
                     f'<text x="0" y="{y + 4:.1f}" class="row-label">{mark} {esc(label)}</text>'
                     f'<line x1="{l}" x2="{w - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{C.GRID}"/>'
                     f'<rect class="grow-x" x="{xs(lo):.1f}" y="{y - 8:.1f}" width="{max(xs(hi) - xs(lo), 2):.1f}" height="16" rx="4" fill="{C.V_FAIR}" fill-opacity="0.3"/>'
                     f'<line x1="{xs(med):.1f}" x2="{xs(med):.1f}" y1="{y - 8:.1f}" y2="{y + 8:.1f}" stroke="#8f6d00" stroke-width="2"/>'
                     f'<circle cx="{xs(v):.1f}" cy="{y:.1f}" r="7" fill="{C.INK if ok else C.RED}" stroke="{C.SURFACE}" stroke-width="2"/>'
                     f'<text x="{w - r + 6}" y="{y + 4:.1f}" class="val">{v:.0f}</text>'
                     f'<rect x="0" y="{y - rh / 2:.1f}" width="{w}" height="{rh}" fill="transparent"/></g>')
    return f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="Blueprint checks">{"".join(parts)}</svg></figure>'


def offseason_advice(t, bp):
    m = t["metrics"]
    tips = []
    for k, label, v, lo, hi, med, ok in t["checks"]:
        if ok:
            continue
        if k == "rb_pct" and v > hi:
            tips.append(f"Running back money is high ({v:.1f}% of the cap vs a final-four median of {med:.1f}%). Don't add to it.")
        elif k == "own_share" and v < lo:
            tips.append(f"Only {v:.0f}% of spending goes to players they drafted (final four: {lo:.0f}&ndash;{hi:.0f}%). Re-sign their own good players before buying outside.")
        elif k == "top5_share" and v > hi:
            tips.append(f"Top-heavy: five players take {v:.0f}% of the money. Depth signings should be cheap and short.")
        elif k == "top5_share" and v < lo:
            tips.append(f"No true stars on big deals (top five take {v:.0f}%). There's room to pay one difference-maker.")
        elif k == "qb_pct" and v > hi:
            tips.append(f"The quarterback takes {v:.1f}% of the cap, more than most final-four teams. The rest of the roster has to be built on value deals.")
        elif k == "qb_pct" and v < lo:
            tips.append(f"Quarterback spending is light ({v:.1f}% of the cap). Fine if he's on a rookie deal and playing well; a hole if not.")
        elif k in ("ol_pct", "front_pct", "sec_pct") and v < lo:
            tips.append(f"{label} spending is below the final-four range ({v:.1f}% vs {lo:.1f}&ndash;{hi:.1f}%). A place to add.")
        elif k in ("ol_pct", "front_pct", "sec_pct") and v > hi:
            tips.append(f"{label} spending is above the final-four range ({v:.1f}% vs {lo:.1f}&ndash;{hi:.1f}%). Look for value here, not more money.")
        elif k == "dead_pct":
            tips.append(f"Dead money from players who are gone takes {v:.1f}% of the cap (final-four median {med:.1f}%). Avoid long guarantees for veterans who might not last.")
        elif k == "off_share":
            side = "offense" if v > hi else "defense"
            tips.append(f"Spending leans to the {side} ({v:.0f}% on offense vs a final-four range of {lo:.0f}&ndash;{hi:.0f}%).")
    if m["qb_rookie"] and t["window"] in ("In the window", "On the edge"):
        tips.insert(0, "Quarterback on a rookie deal and winning: this is the time to spend on veterans who help now.")
    if not tips:
        tips.append("The roster's money sits inside the final-four ranges on every measure. Keep re-signing their own players at fair prices.")
    return "<ul class='checks'>" + "".join(f"<li>{x}</li>" for x in tips[:5]) + "</ul>"
