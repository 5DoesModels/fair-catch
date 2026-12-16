"""Turn the graded contracts into the static Fair Catch website.

Every page is plain HTML written into the output folder. The only scripts
are table sorting on the position boards and the deal builder, which runs
the same comp math as valuation.py in the reader's browser.
"""
import html
import json
import math
import os
import re
import shutil
from datetime import date

import numpy as np
import pandas as pd

import backtest
import charts
import production
import valuation as V
import visuals as VZ

SITE_NAME = "Fair Catch"
ROOT = os.path.join(os.path.dirname(__file__), "..", "site")

POSITIONS = [
    ("QB", "Quarterback"), ("RB", "Running back"), ("FB", "Fullback"),
    ("WR", "Wide receiver"), ("TE", "Tight end"), ("LT", "Left tackle"),
    ("LG", "Left guard"), ("C", "Center"), ("RG", "Right guard"), ("RT", "Right tackle"),
    ("IDL", "Interior defensive line"), ("ED", "Edge rusher"), ("LB", "Linebacker"),
    ("CB", "Cornerback"), ("S", "Safety"), ("K", "Kicker"), ("P", "Punter"),
    ("LS", "Long snapper"),
]
POS_NAME = dict(POSITIONS)
GOOD = {"BARGAIN"}

VERDICT_LINE = {
    "OVERPAID": "The team paid well past the market here.",
    "PLAYER-FRIENDLY": "His side won the money in this one.",
    "FAIR": "Market money. Neither side gave much away.",
    "TEAM-FRIENDLY": "The team got him below the going rate.",
    "BARGAIN": "A steal for the team.",
}

def esc(s):
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    return html.escape(str(s))


# ------------------------------------------------------------------ format
def money(m):
    """$ millions -> '$60.0M' or '$850K'."""
    if m is None or (isinstance(m, float) and math.isnan(m)):
        return "&ndash;"
    if abs(m) >= 1:
        return f"${m:,.1f}M"
    return f"${m * 1000:,.0f}K"


def pct(x, d=1):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "&ndash;"
    return f"{x:.{d}f}%"


def slug(s):
    s = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return s or "x"


VCLASS = {"OVERPAID": "v-over", "PLAYER-FRIENDLY": "v-pf", "FAIR": "v-fair", "TEAM-FRIENDLY": "v-tf", "BARGAIN": "v-bar"}
VMARK = {"OVERPAID": "&#9650;", "PLAYER-FRIENDLY": "&#9650;", "FAIR": "&#9679;", "TEAM-FRIENDLY": "&#9660;", "BARGAIN": "&#9660;"}


def chip(verdict):
    return f'<span class="chip {VCLASS.get(verdict, "")}"><i aria-hidden="true">{VMARK.get(verdict, "")}</i>{esc(verdict)}</span>'


# ------------------------------------------------------------------ layout
def layout(title, body, active="", description=""):
    nav = [("/", "Home"), ("/positions/", "Contracts"), ("/free-agents/", "Free agents"), ("/teams/", "Teams"), ("/builder/", "Deal builder"),
           ("/track-record/", "Track record"), ("/methods/", "Methods")]
    links = "".join(
        f'<a href="{h}"{" aria-current=page" if active == h else ""}>{t}</a>' for h, t in nav)
    desc = esc(description or "Two grades for every veteran football contract: one for the player, one for the team.")
    full = f"{esc(title)} | {SITE_NAME}" if title != SITE_NAME else SITE_NAME
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full}</title>
<meta name="description" content="{desc}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;700&family=IBM+Plex+Sans:wght@400;600;700&family=Libre+Caslon+Text:ital@0;1&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/style.css">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="sheet">
<header class="top">
  <a class="wordmark" href="/">Fair Catch<span class="dot">.</span></a>
  <nav class="main">{links}</nav>
  <div class="search" role="search"><input type="search" id="q" placeholder="Search players or teams" aria-label="Search players or teams" autocomplete="off"><ul id="q-results" hidden></ul></div>
</header>
<main id="main">
{body}
</main>
<footer class="bottom">
  <p><strong>Grades are opinion and analysis.</strong> The full method is public on the <a href="/methods/">methods page</a>.</p>
  <p>Contract data: <a href="https://overthecap.com">Over The Cap</a>, via <a href="https://github.com/nflverse/nflverse-data">nflverse</a>. Stats: nflverse. All-Pro teams: Associated Press. Cross-check any deal at Over The Cap or <a href="https://www.spotrac.com">Spotrac</a>.</p>
  <p>Fair Catch is a free, non-commercial project. It is not affiliated with any league, team, union or player.</p>
</footer>
</div>
<div id="tip" class="tip" role="tooltip" hidden></div>
<script src="/static/charts.js" defer></script>
<script src="/static/search.js" defer></script>
</body>
</html>
"""


def write(out, path, text):
    full = os.path.join(out, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)


# ------------------------------------------------------------------ pieces
def stamps(r, size=""):
    good = " " + VCLASS.get(r.verdict, "")
    return f"""<div class="stamps">
  <div class="stamp player {size}"><span class="side">Player</span><span class="grade">{esc(r.player_grade)}</span></div>
  <div class="stamp team {size}"><span class="side">Team</span><span class="grade">{esc(r.team_grade)}</span></div>
  <div class="stamp verdict{good}">{esc(r.verdict)}</div>
</div>"""


def range_strip(actual, lo, mid, hi, dots, fmt=lambda v: pct(v)):
    vals = [actual, lo, hi] + list(dots)
    a, b = min(vals), max(vals)
    pad = (b - a) * 0.08 or 1
    a, b = max(0, a - pad), b + pad
    x = lambda v: 100 * (v - a) / (b - a)
    parts = [f'<div class="axis"></div>',
             f'<div class="band" style="left:{x(lo):.2f}%;width:{x(hi) - x(lo):.2f}%"></div>',
             f'<div class="mid" style="left:{x(mid):.2f}%"></div>']
    parts += [f'<div class="dot" style="left:{x(d):.2f}%"></div>' for d in dots]
    parts.append(f'<div class="actual" style="left:{x(actual):.2f}%"><span>{fmt(actual)}</span></div>')
    for t in (lo, hi):
        parts.append(f'<div class="tick" style="left:{x(t):.2f}%">{fmt(t)}</div>')
    return f'<div class="range" role="img" aria-label="Fair range {fmt(lo)} to {fmt(hi)}; actual {fmt(actual)}">{"".join(parts)}</div>'


def clause(title, body, note, good=False):
    cls = " good" if good else ""
    return f"""<section class="clause">
  <div class="body"><h3>{title}</h3>{body}</div>
  <aside class="note{cls}">{note}</aside>
</section>"""


# ------------------------------------------------------------------ deal page
def deal_page(r, rec, deals, prod_lookup, url_of, table=None, last_season=None, all_pro=None):
    cap = r.cap
    fair = rec["fair"]
    lo, mid, hi = fair["apy_pct_lo"], fair["apy_pct_mid"], fair["apy_pct_hi"]
    to_m = lambda p: p * cap / 100
    diff = (r.apy_pct / mid - 1) * 100
    yrs = int(r.years) if pd.notna(r.years) else 1
    type_label = V.TYPE_LABEL.get(r.deal_type, r.deal_type)

    # ---- header
    head = f"""<p class="kicker">{esc(POS_NAME.get(r.position, r.position))} &middot; {esc(type_label)} &middot; signed {r.year_signed}</p>
<div class="deal-head">
  <div><h1>{esc(r.player)}</h1><p class="lede">{esc(r.team)}. {esc(VERDICT_LINE[r.verdict])}</p></div>
  {stamps(r)}
</div>
<p class="opinion">Grades are opinion and analysis, judged at signing.</p>
<dl class="terms">
  <div><dt>Years</dt><dd>{yrs}</dd></div>
  <div><dt>Total value</dt><dd>{money(r.value)}</dd></div>
  <div><dt>APY</dt><dd>{money(r.apy)}</dd></div>
  <div><dt>% of {r.year_signed} cap</dt><dd>{pct(r.apy_pct)}</dd></div>
  <div><dt>Full guarantee at signing</dt><dd>{money(r.guaranteed)}</dd></div>
  <div><dt>Age at signing</dt><dd>{r.age:.1f}</dd></div>
</dl>"""

    # ---- the money
    dir_word = "above" if diff >= 0 else "below"
    money_body = f"""<p><span class="money">{money(r.apy)}</span> a year is <span class="money">{pct(r.apy_pct)}</span> of the {r.year_signed} salary cap (<span class="money">${cap:.1f}M</span>). Comparable deals put a fair price at <span class="money">{money(to_m(lo))}</span> to <span class="money">{money(to_m(hi))}</span>, with the middle at <span class="money">{money(to_m(mid))}</span>.</p>
{range_strip(r.apy_pct, lo, mid, hi, rec.get("dots", []))}
<p class="legend">Gold band: fair range. Dashed line: the middle. Grey dots: comparable deals, adjusted to his production and age and to the {r.year_signed} market. Red line: what he signed for.</p>"""
    if abs(diff) < 4:
        money_note = f"Right on the market. He signed within {abs(diff):.0f}% of the middle of the fair range."
    else:
        money_note = f"He signed for {abs(diff):.0f}% {dir_word} the middle of the fair range. " + VERDICT_LINE[r.verdict]
    if r.money_ratio >= 2 or r.money_ratio <= 0.5:
        money_note += (" A gap this big usually means the team saw something the stats can't: tape, medicals, scheme fit, or a young player's upside."
                       " Read this grade as what the numbers say, not what the team knew.")
    parts = [VZ.grade_breakdown(r), clause("The money", money_body, money_note, good=diff < -10),
             VZ.comps_scatter(r, rec, deals, url_of)]

    # ---- guarantee
    g25, g50, g75 = fair["gtd_share"]
    gr = rec["gtd_pct_rank"]
    gtd_body = f"""<p><span class="money">{money(r.guaranteed)}</span> was fully guaranteed at signing, <span class="money">{pct(r.gtd_share, 0)}</span> of the <span class="money">{money(r.value)}</span> total. Comparable deals guaranteed <span class="money">{g25:.0f}%</span> to <span class="money">{g75:.0f}%</span> (middle <span class="money">{g50:.0f}%</span>).</p>"""
    if gr >= 70:
        gn = "More security than most comparable deals. That's a win for the player's side."
    elif gr <= 30:
        gn = "Less guaranteed money than comparable deals. The team kept its options open."
    else:
        gn = "A normal guarantee for this kind of deal."
    parts.append(clause("Guaranteed money", gtd_body, gn, good=False))

    # ---- cash flow
    if pd.notna(r.cash3):
        n3 = min(3, yrs)
        c25, c50, c75 = fair["cash3_share"]
        cash_body = f"""<p><span class="money">{money(r.cash3)}</span> is paid in the first {n3} season{'s' if n3 > 1 else ''}, which is <span class="money">{pct(r.cash3_share, 0)}</span> of {n3} year{'s' if n3 > 1 else ''} at his APY. Comparable deals paid <span class="money">{c25:.0f}%</span> to <span class="money">{c75:.0f}%</span>.</p>
<p class="small">Cash by season comes from Over The Cap's current year-by-year table, so it reflects any later restructure.</p>"""
        if r.cash3_share >= 115:
            cn = "Front-loaded. The player gets his money early, which is worth more to him than the same dollars later."
        elif r.cash3_share <= 85:
            cn = "Back-loaded. A lot of the value sits in later years the team may never pay."
        else:
            cn = "Cash comes in about evenly. Nothing unusual."
        parts.append(clause("Cash in the early years", cash_body, cn))
        parts.append(VZ.cash_chart(r, last_season))

    # ---- exit
    if pd.notna(r.out_year):
        k = int(r.out_year)
        if k < yrs:
            out_body = f"""<p>The full guarantee is paid out by the end of season {k} ({r.year_signed + k - 1}). From {r.year_signed + k} on, the team can move on and owe only leftover signing-bonus money as dead cap.</p>"""
            out_note = ("An early exit for the team. The back years are more option than promise."
                        if k / yrs <= 0.5 else "A normal exit point for a deal this long.")
        else:
            out_body = "<p>The guarantee covers the whole deal. There is no cheap way out for the team.</p>"
            out_note = "The player is protected for the full term."
        out_body += '<p class="small">Estimated from cash by season against the full guarantee at signing.</p>'
        parts.append(clause("The team's way out", out_body, out_note))

    # ---- length
    y25, y50, y75 = fair["years"]
    len_body = f"<p>{yrs} year{'s' if yrs > 1 else ''}. Comparable deals ran <span class=\"money\">{y25:.0f}</span> to <span class=\"money\">{y75:.0f}</span> years.</p>"
    if yrs > y75 + 0.5:
        ln = "Longer than usual. Extra years often pad the total value without adding real money."
    elif yrs < y25 - 0.5:
        ln = "Shorter than usual. The player bets on himself and gets back to the market sooner."
    else:
        ln = "A normal length."
    parts.append(clause("Length", len_body, ln))

    # ---- production
    grp = production.GROUP.get(r.position)
    recipe = ", ".join(f"{production.LABELS[c]} ({int(w * 100)}%)" for c, w, _ in production.RECIPES.get(grp, []))
    played = r.year_signed <= last_season
    prod_html = f"""<section class="panel reveal">
<h2>Production, before{' and after' if played else ''} he signed</h2>
<p>Per-game production percentile at his position, 0 to 100 (regular starters rank 30 to 100). The model priced this deal on <span class="money">{r.prod_pct:.0f}</span>: the last season before signing counts 60% and the one before 40%, each weighted by the share of games he played.{' Seasons after the red line came later and did not affect the grade.' if played else ''}</p>
{VZ.production_timeline(r, table, last_season, all_pro)}
{VZ.since_signed(r, last_season, table)}
<p class="small">What counts for a {esc(POS_NAME.get(r.position, r.position).lower())}: {esc(recipe)}, plus a bonus for All-Pro selections.</p>
</section>""" + VZ.inputs_panel(r, rec)

    # ---- comps
    crow = []
    maxw = max(w for _, w, _ in rec["comps"]) if rec["comps"] else 1
    for did, w, adj in rec["comps"][:15]:
        c = deals.get(did)
        if c is None:
            continue
        name = f'<a href="{url_of[did]}">{esc(c.player)}</a>' if did in url_of else esc(c.player)
        crow.append(f"""<tr><td>{name}</td><td>{esc(c.team)}</td><td class="num">{c.year_signed}</td><td>{esc(V.TYPE_LABEL.get(c.deal_type, ''))}</td>
<td class="num">{c.age:.1f}</td><td class="num">{c.prod_pct:.0f}</td><td class="num">{money(c.apy)}</td><td class="num">{pct(c.apy_pct)}</td><td class="num">{pct(adj)}</td>
<td><span class="weight" style="width:{60 * w / maxw:.0f}px"></span></td></tr>""")
    comps_html = f"""<details class="panel"><summary><h2>The comps, deal by deal</h2></summary>
<p>The {len(crow)} closest of {rec['n_comps']} comparable deals. "Adjusted" moves each deal to {esc(r.player)}'s production and age and to the {r.year_signed} market.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Team</th><th class="num">Signed</th><th>Type</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">APY</th><th class="num">% cap</th><th class="num">Adjusted</th><th>Closeness</th></tr></thead>
<tbody>{''.join(crow)}</tbody></table></div></details>"""

    links = ""
    if isinstance(r.player_page, str) and r.player_page.startswith("http"):
        links = f'<p class="small">Check the full contract at <a href="{esc(r.player_page)}" rel="noopener">Over The Cap</a>.</p>'

    body = head + "".join(parts) + prod_html + comps_html + links
    desc = f"{r.player}'s {r.year_signed} deal with the {r.team}: {money(r.apy).replace('&ndash;', '')} a year. Player grade {r.player_grade}, team grade {r.team_grade}, {r.verdict}."
    return layout(f"{r.player} {r.year_signed}", body, description=html.unescape(desc))


# ------------------------------------------------------------------ boards
def board_rows(g, url_of):
    out = []
    for r in g.itertuples():
        out.append(f"""<tr data-year="{r.year_signed}" data-verdict="{esc(r.verdict)}">
<td data-v="{esc(r.player)}"><a href="{url_of[r.deal_id]}">{esc(r.player)}</a></td>
<td>{esc(r.team)}</td><td class="num">{r.year_signed}</td><td>{esc(V.TYPE_LABEL.get(r.deal_type, ''))}</td>
<td class="num">{r.age:.1f}</td><td class="num">{int(r.years) if pd.notna(r.years) else ''}</td>
<td class="num" data-v="{r.apy:.4f}">{money(r.apy)}</td><td class="num" data-v="{r.apy_pct:.4f}">{pct(r.apy_pct)}</td>
<td class="num" data-v="{r.fair_apy_pct_mid:.4f}">{pct(r.fair_apy_pct_mid)}</td>
<td class="num" data-v="{r.money_ratio:.4f}">{(r.money_ratio - 1) * 100:+.0f}%</td>
<td data-v="{r.player_score:.2f}"><span class="stamp sm"><span class="grade">{esc(r.player_grade)}</span></span></td>
<td data-v="{r.team_score:.2f}"><span class="stamp sm team"><span class="grade">{esc(r.team_grade)}</span></span></td>
<td data-v="{r.player_score - r.team_score:.2f}">{chip(r.verdict)}</td></tr>""")
    return "".join(out)


BOARD_HEAD = """<thead><tr>
<th data-sort="text">Player</th><th data-sort="text">Team</th><th class="num" data-sort="num">Signed</th><th data-sort="text">Type</th>
<th class="num" data-sort="num">Age</th><th class="num" data-sort="num">Yrs</th><th class="num" data-sort="num">APY</th>
<th class="num" data-sort="num">% cap</th><th class="num" data-sort="num">Fair</th><th class="num" data-sort="num">vs fair</th>
<th data-sort="num">Player</th><th data-sort="num">Team</th><th data-sort="num">Verdict</th></tr></thead>"""


def board_page(pos, g, url_of):
    years = sorted(g.year_signed.unique(), reverse=True)
    yopts = "".join(f'<option value="{y}">{y}</option>' for y in years)
    vopts = "".join(f'<option>{v}</option>' for _, v in V.VERDICTS)
    body = f"""<p class="kicker">Position board</p>
<h1>{esc(POS_NAME[pos])}</h1>
<p class="lede">{len(g)} graded veteran deals signed {min(years)} to {max(years)}. Click any column to sort. "Fair" is the middle of the fair range as a share of the cap; "vs fair" is how far above or below it he signed.</p>
{VZ.board_scatter(g, url_of, POS_NAME[pos].lower())}
<div class="filters">
  <label>Signed <select id="f-year" data-filter="year"><option value="">All years</option>{yopts}</select></label>
  <label>Verdict <select id="f-verdict" data-filter="verdict"><option value="">All verdicts</option>{vopts}</select></label>
  <span class="small" id="f-count"></span>
</div>
<div class="table-wrap"><table class="board" id="board">{BOARD_HEAD}<tbody>{board_rows(g.sort_values("apy", ascending=False), url_of)}</tbody></table></div>
<p class="opinion">Grades are opinion and analysis, judged at signing.</p>
<script src="/static/board.js" defer></script>"""
    return layout(f"{POS_NAME[pos]} contracts", body, active="/positions/",
                  description=f"Every graded {POS_NAME[pos].lower()} contract since {min(years)}, with player and team grades.")


def positions_index(graded):
    counts = graded.position.value_counts()
    links = "".join(f'<a href="/positions/{slug(p)}/">{esc(n)}<span>{counts.get(p, 0)}</span></a>'
                    for p, n in POSITIONS if counts.get(p, 0))
    body = f"""<p class="kicker">Position boards</p><h1>Every position, QB to long snapper</h1>
<p class="lede">Pick a position to see every graded veteran contract, sortable by money, grades and verdict.</p>
<div class="pos-grid">{links}</div>"""
    return layout("Position boards", body, active="/positions/")


# ------------------------------------------------------------------ home
def mini_table(rows, url_of):
    out = []
    for r in rows.itertuples():
        out.append(f"""<tr><td><a href="{url_of[r.deal_id]}">{esc(r.player)}</a><br><span class="small">{esc(r.position)} &middot; {esc(r.team)} &middot; {r.year_signed}</span></td>
<td class="num">{money(r.apy)}</td><td class="num">{(r.money_ratio - 1) * 100:+.0f}%</td>
<td><span class="stamp sm"><span class="grade">{esc(r.player_grade)}</span></span></td><td><span class="stamp sm team"><span class="grade">{esc(r.team_grade)}</span></span></td><td>{chip(r.verdict)}</td></tr>""")
    return f"""<div class="table-wrap"><table><thead><tr><th>Deal</th><th class="num">APY</th><th class="num">vs fair</th><th>Player</th><th>Team</th><th>Verdict</th></tr></thead><tbody>{''.join(out)}</tbody></table></div>"""


def home(graded, url_of, summary=None):
    latest = int(graded.year_signed.max())
    big = graded[graded.apy >= 5]
    cur = big[big.year_signed == latest]
    steals = cur.sort_values("money_z").head(8)
    over = cur.sort_values("money_z", ascending=False).head(8)
    biggest = graded[graded.year_signed == latest].sort_values("apy", ascending=False).head(10)
    counts = graded.position.value_counts()
    poslinks = "".join(f'<a href="/positions/{slug(p)}/">{esc(n)}<span>{counts.get(p, 0)}</span></a>'
                       for p, n in POSITIONS if counts.get(p, 0))
    body = f"""<p class="kicker">Football contracts, graded from both sides of the table</p>
<h1>Every contract has two sides.</h1>
<p class="lede">A deal that's great for the team is usually a bad one for the player. Fair Catch grades {len(graded):,} veteran contracts signed since {int(graded.year_signed.min())} twice, once for the player and once for the team, against the deals that comparable players actually signed.</p>
{home_kpis(graded, summary)}
{VZ.market_map(big[big.year_signed >= latest - 1], url_of, f"{latest - 1} and {latest}")}
<div class="grid-2">
  <div>
    <h2>How a grade is made</h2>
    <ol class="prose">
      <li>Scale the deal to the salary cap in the year it was signed.</li>
      <li>Find the comps: same position, similar age and production, same kind of deal, signed in the last four league years.</li>
      <li>Set a fair range for the money, the guarantee and the length.</li>
      <li>Grade the money and the structure, then stamp it for the player and for the team.</li>
    </ol>
    <p><a href="/methods/">Read the full method</a> or <a href="/builder/">build a fair deal yourself</a>.</p>
  </div>
  <div>
    <h2>The verdicts</h2>
    <p>{chip("OVERPAID")} well past the market &nbsp; {chip("PLAYER-FRIENDLY")} the player won</p>
    <p>{chip("FAIR")} market money &nbsp; {chip("TEAM-FRIENDLY")} the team won &nbsp; {chip("BARGAIN")} a steal</p>
    <p class="small">Each side also gets a letter grade, A+ to F, stamped PLAYER and TEAM.</p>
  </div>
</div>
<h2>The biggest deals of {latest}</h2>
{mini_table(biggest, url_of)}
<div class="grid-2">
  <div><h2>{latest}'s best buys</h2>{mini_table(steals, url_of)}</div>
  <div><h2>{latest}'s priciest</h2>{mini_table(over, url_of)}</div>
</div>
<h2>Boards by position</h2>
<div class="pos-grid">{poslinks}</div>
<p class="opinion">Grades are opinion and analysis, judged at signing. Deals of $5M a year and up are shown in the lists above.</p>"""
    return layout(SITE_NAME, body, active="/")


def home_kpis(graded, summary):
    items = [(len(graded), "int", f"{len(graded):,}", "veteran contracts graded"),
             (graded.position.nunique(), "int", str(graded.position.nunique()), "positions, QB to long snapper")]
    if summary:
        pr = summary["price"]
        items += [(round(pr["median_abs_err"] * 100), "pct", f"{pr['median_abs_err'] * 100:.0f}%",
                   f"typical miss pricing {pr['n']:,} deals before they signed"),
                  (round(pr["baseline_median_abs_err"] * 100), "pct", f"{pr['baseline_median_abs_err'] * 100:.0f}%",
                   "typical miss using the position average")]
    k = VZ.kpis(items)
    more = '<p class="small"><a href="/track-record/">See the track record</a>: every call tested against what happened next.</p>' if summary else ""
    return k + more


# ------------------------------------------------------------------ track record
def track_record_page(bt, summary, url_of):
    pr = summary["price"]
    kp = VZ.kpis([
        (pr["n"], "int", f"{pr['n']:,}", "deals priced as if before they signed, 2019 to now"),
        (round(pr["median_abs_err"] * 100), "pct", f"{pr['median_abs_err'] * 100:.0f}%", "typical miss, Fair Catch"),
        (round(pr["baseline_median_abs_err"] * 100), "pct", f"{pr['baseline_median_abs_err'] * 100:.0f}%", "typical miss, position average"),
        (round(pr["within20"] * 100), "pct", f"{pr['within20'] * 100:.0f}%", f"called within 20% (average: {pr['baseline_within20'] * 100:.0f}%)"),
    ])
    held = summary["held_up"]
    hrows = "".join(
        f"<tr><td>{chip(x['verdict'])}</td><td class='num'>{x['n']}</td><td class='num'>{x['prod_before']:.0f}</td>"
        f"<td class='num'>{x['prod_after']:.0f}</td><td class='num'>{x['cut_early'] * 100:.0f}%</td>"
        f"<td class='num'>{(x['earned'] or 0) * 100:.0f}%</td></tr>" for x in held)
    # the big deals of the past, and how they went
    h = bt[bt.year_signed.isin(list(backtest.HELD_UP_YEARS)) & (bt.apy >= 15)].sort_values("apy", ascending=False).head(80)
    status_word = {"Active": "Active", "Terminated": "Released", "June 1 Terminated": "Released",
                   "Expired": "Ran out", "Traded": "Traded"}
    prow = []
    for r in h.itertuples():
        name = f'<a href="{url_of[r.deal_id]}">{esc(r.player)}</a>' if r.deal_id in url_of else esc(r.player)
        earned = r.percent_earned * 100 if pd.notna(r.percent_earned) else float("nan")
        prow.append(f"""<tr data-verdict="{esc(r.verdict)}"><td data-v="{esc(r.player)}">{name}<br><span class="small">{esc(r.position)} &middot; {esc(r.team)}</span></td>
<td class="num">{r.year_signed}</td><td class="num" data-v="{r.apy:.3f}">{money(r.apy)}</td>
<td class="num" data-v="{r.fair_mid:.3f}">{pct(r.fair_mid)}<br><span class="small">signed {pct(r.apy_pct)}</span></td>
<td data-v="{r.money_z:.2f}">{chip(r.verdict)}</td>
<td class="num" data-v="{r.prod_pct:.1f}">{r.prod_pct:.0f}</td><td class="num" data-v="{r.prod_after:.1f}">{r.prod_after:.0f}</td>
<td>{esc(status_word.get(r.status, r.status or ''))}</td><td class="num" data-v="{0 if math.isnan(earned) else earned:.1f}">{'&ndash;' if math.isnan(earned) else f'{earned:.0f}%'}</td></tr>""")
    vopts = "".join(f'<option>{v}</option>' for _, v in V.VERDICTS)
    body = f"""<p class="kicker">Track record</p>
<h1>Does the formula work?</h1>
<p class="lede">The fairest test: price every deal using only the contracts signed in earlier league years, as if Fair Catch had been around the day he signed. Then compare that call with what he actually got, and with what happened next.</p>
{kp}
<section class="panel reveal">
<h2>The call against the deal</h2>
<p>Every deal of $5M a year or more since 2019. Across: the fair middle Fair Catch would have set before he signed. Up: what he actually signed for. Dots on the dashed line were called exactly. Dark dots landed inside the fair range ({pr['in_range'] * 100:.0f}% of all deals); grey dots landed outside it. The typical miss on these bigger deals was {pr['big_median_abs_err'] * 100:.0f}%, against {pr['big_baseline_median_abs_err'] * 100:.0f}% for the position average.</p>
{VZ.track_scatter(bt, url_of)}
</section>
<section class="panel reveal">
<h2>Accuracy by position</h2>
<p>The typical miss at each position: half of all deals landed closer than this. Shorter is better. The grey bar is the simple alternative: the median deal at the position over the four previous league years.</p>
{VZ.accuracy_by_position(summary, POSITIONS)}
<p class="small">Kickers, punters and long snappers are easiest to price because their market is narrow. Guards and centers are hardest: box scores say little about them, so their grades lean on All-Pro picks and playing time.</p>
</section>
<section class="panel reveal">
<h2>How the calls held up</h2>
<p>For {summary['held_up_n']:,} deals signed 2019 to 2024, here is what happened next, grouped by the verdict Fair Catch would have stamped at signing.</p>
{VZ.held_up_chart(summary)}
<div class="table-wrap"><table><thead><tr><th>Verdict at signing</th><th class="num">Deals</th><th class="num">Production before</th><th class="num">Production after</th><th class="num">Cut early</th><th class="num">Money earned</th></tr></thead><tbody>{hrows}</tbody></table></div>
<p><strong>What this shows, plainly.</strong> Deals stamped OVERPAID went to players whose box-score production was modest, and those players often played better after signing than before. Deals stamped BARGAIN went to players coming off strong numbers who often slipped after signing. Teams know things box scores don't, like the tape, the medical file and the scheme fit, and the market price carries that information. So read a grade as "what the numbers say this deal should cost," not as a prediction of how he'll play. Release rates were similar across every verdict, about one in four.</p>
</section>
<section class="panel reveal">
<h2>The big deals, then and now</h2>
<p>Every deal of $15M a year or more signed 2019 to 2024: the fair price Fair Catch would have set before he signed, the verdict, and what happened. Click a column to sort.</p>
<div class="filters"><label>Verdict <select data-filter="verdict"><option value="">All verdicts</option>{vopts}</select></label><span class="small" id="f-count"></span></div>
<div class="table-wrap"><table class="board" id="board" data-default="2" data-noun="deals"><thead><tr>
<th data-sort="text">Player</th><th class="num" data-sort="num">Signed</th><th class="num" data-sort="num">APY</th><th class="num" data-sort="num">Fair (% cap)</th><th data-sort="num">Verdict</th>
<th class="num" data-sort="num">Prod. before</th><th class="num" data-sort="num">Prod. after</th><th data-sort="text">Status</th><th class="num" data-sort="num">Earned</th></tr></thead>
<tbody>{''.join(prow)}</tbody></table></div>
<p class="small">Production after: per-game production in the first two seasons of the deal, weighted by games played (0 if he didn't play). Status and money earned from Over The Cap. Grades shown here use only earlier deals as comps, so they can differ slightly from the grade on the contract page, which uses comps from the same league year too.</p>
</section>
<p class="opinion">Grades and fair prices are opinion and analysis.</p>
<script src="/static/board.js" defer></script>"""
    return layout("Track record", body, active="/track-record/",
                  description="How Fair Catch's fair prices compare with real contracts, and how its calls held up.")


# ------------------------------------------------------------------ builder
def builder_page(meta):
    popts = "".join(f'<option value="{p}">{esc(n)}</option>' for p, n in POSITIONS)
    body = f"""<p class="kicker">Deal builder</p>
<h1>What should he get?</h1>
<p class="lede">Pick a player or describe one. The builder finds comparable deals and gives you a fair range for the money, the guarantee and the length, with every comp behind it.</p>
<div class="card">
<form class="builder-form" id="builder" autocomplete="off">
  <div class="suggest" style="grid-column: 1 / -1"><label for="b-player">Player (optional)</label>
    <input type="text" id="b-player" placeholder="Start typing a name"><ul id="b-suggest" hidden></ul></div>
  <div><label for="b-pos">Position</label><select id="b-pos">{popts}</select></div>
  <div><label for="b-age">Age at signing</label><input type="number" id="b-age" min="21" max="42" step="0.1" value="27"></div>
  <div><label for="b-prod">Production percentile</label><input type="number" id="b-prod" min="0" max="100" step="1" value="80"></div>
  <div><label for="b-type">Kind of deal</label><select id="b-type"><option value="rookie_ext">Rookie extension</option><option value="re_sign" selected>Re-sign / extension</option><option value="free_agent">Free agent</option></select></div>
  <div><label for="b-role">Role on the team</label><select id="b-role"><option value="any">Any</option><option value="starter" selected>Starter</option><option value="rotation">Rotation player</option><option value="backup">Backup</option></select></div>
  <div><label for="b-dir">Team direction</label><select id="b-dir"><option value="contend">Contending now</option><option value="middle" selected>In the middle</option><option value="rebuild">Rebuilding</option></select></div>
  <div><label for="b-year">Signing league year</label><input type="number" id="b-year" min="2023" max="{meta['next_year']}" value="{meta['next_year']}"></div>
  <div><label for="b-cap">Cap that year ($M)</label><input type="number" id="b-cap" step="0.1" value="{meta['cap_guess']:.1f}"></div>
  <div><button type="submit">Find the fair deal</button></div>
</form>
<p class="small" id="b-help">Role leans the comps toward players in the same kind of role (starters are compared mostly with starters). Team direction doesn't change what's fair; it changes the smart deal: a contender should keep it short, a rebuilding team should only go long for a young player. Production percentile: 30 is a fringe starter, 60 a solid starter, 80 a Pro Bowl-level season, 95+ one of the very best at the position. Picking a player fills it in from his last two seasons.</p>
</div>
<div id="b-result" aria-live="polite"></div>
<p class="small">The {meta['next_year']} cap isn't set yet. The default is the {meta['next_year'] - 1} cap of ${meta['last_cap']:.1f}M; change it if you have a projection. Player production uses seasons through {meta['last_season']}{', which is still in progress' if meta['in_progress'] else ''}.</p>
<p class="opinion">A fair range is opinion and analysis, not a prediction.</p>
<script src="/static/builder.js" defer></script>"""
    return layout("Deal builder", body, active="/builder/",
                  description="Build a fair contract from comparable deals: APY, guarantee and length.")


# ------------------------------------------------------------------ methods
def methods_page(meta, growth):
    rec_rows = []
    for grp, recipe in production.RECIPES.items():
        items = ", ".join(f"{production.LABELS[c]} {int(w * 100)}%" for c, w, _ in recipe)
        rec_rows.append(f"<tr><td>{grp}</td><td>{esc(items)}</td></tr>")
    grow_rows = "".join(f"<tr><td>{p}</td><td class='num'>{growth.get(p, 0) * 100:+.1f}%</td></tr>"
                        for p, _ in POSITIONS if p in growth)
    letters = ", ".join(f"{l} {c}+" for c, l in V.LETTERS[:-1]) + ", F below"
    body = f"""<p class="kicker">Methods</p>
<h1>How Fair Catch grades a contract</h1>
<div class="prose">
<p class="lede">Every number on this site comes from the steps below. Nothing is adjusted by hand after the fact. If a grade looks wrong, the fix goes into the method, and the method changes for every deal.</p>
<p><strong>Grades are opinion and analysis.</strong> They judge each deal at the moment it was signed, using only what was known then.</p>

<h2>1. Which deals are graded</h2>
<p>Veteran contracts signed from {V.GRADED_FROM} on: rookie extensions, free agent signings and re-signings. These aren't graded: rookie-scale contracts (set by the CBA), franchise and transition tags, restricted free agent tenders, and deals within 10% of the veteran minimum, because there's nothing negotiated to grade.</p>

<h2>2. Scale to the cap</h2>
<p>Every deal is measured as APY (average per year) divided by the league salary cap in the year it was signed. A $30M deal in 2022 (cap $208.2M) is a bigger share than a $30M deal in 2026 (cap $301.2M).</p>

<h2>3. Production</h2>
<p>Each season, each player gets a production percentile at his position. Each ingredient below is ranked within the position, the ranks are blended with these weights, and the blend is ranked again. Regular starters are ranked among themselves from 30 to 100, and part-timers fill 0 to 30, so the scale separates stars from ordinary starters.</p>
<div class="table-wrap"><table><thead><tr><th>Group</th><th>Ingredients</th></tr></thead><tbody>{''.join(rec_rows)}</tbody></table></div>
<p>Box scores say little about linemen and specialists, so Associated Press All-Pro selections add a bonus, worth the most for offensive linemen, long snappers, kickers and punters.</p>
<p>For a contract, production is measured <strong>per game he played</strong>: the last season before signing counts 60% and the one before 40%, each weighted by the share of games he played. One injury doesn't wreck the number. A real injury history does: if he missed 30% or more of a season in two of his last three, his production is cut by up to 30%, depending on how much he missed. Injuries can't be predicted, so a single bad-luck season never counts against him.</p>

<h2>4. Comparable deals</h2>
<p>Comps are deals at the same position (left and right tackles and guards count half for each other), signed in the same league year or the three before it. Each comp is weighted by how close it is:</p>
<ul>
<li><strong>Age:</strong> two and a half years apart counts about 60%.</li>
<li><strong>Production:</strong> {V.PROD_BW} percentile points apart counts about 60%.</li>
<li><strong>Kind of deal:</strong> the same kind counts fully. Free agent and re-sign deals count 40% for each other. Rookie extensions are their own market (15%).</li>
<li><strong>Recency:</strong> each league year back counts {int(V.RECENCY * 100)}%.</li>
<li><strong>Draft pedigree:</strong> for a player's first market deal (rookie extensions and players with no earlier veteran contract), comps drafted in the same band (round 1, rounds 2 to 3, later or undrafted) count fully, one band away 60%, and veterans' later deals 50%.</li>
</ul>
<p>A deal needs at least 5 comps to be graded. If fewer are close, the search widens once (age within 5 years, production within 15 points).</p>

<h2>5. The fair range</h2>
<p>Pay rises faster than production at the top of every position and falls with age. So across the weighted comps we fit a line between the log of APY as a share of the cap and both production and age, capped at +{V.MAX_SLOPE * 100:.1f}% pay per production point and &minus;10% per year of age. Each comp is moved along that line to this player's production and age (never more than 25% either way). Older comps are also moved forward by how fast the top of that position's market has grown each year (table below). The fair range is the weighted middle half (25th to 75th percentile) of those adjusted comps, and it can't run past the richest comparable deal at the position. Fair ranges for the guarantee, early cash and length come from the same weighted comps.</p>
<div class="table-wrap" style="max-width:320px"><table><thead><tr><th>Position</th><th class="num">Market growth per year</th></tr></thead><tbody>{grow_rows}</tbody></table></div>

<h2>6. Market checks</h2>
<p>Comps alone can miss things the market sees. Three checks, all from real contracts, then adjust the fair range:</p>
<ul>
<li><strong>His last contract.</strong> If he signed a veteran deal before, what the market paid him then (as a share of that year's cap) counts {int(V.PRIOR_WEIGHT * 100)}%, fading 20% a year once it's more than two league years old. Teams see tape and medicals that box scores don't, and his last price carries some of that. In testing this cut the typical miss by about three points.</li>
<li><strong>Released.</strong> If he was cut from a real veteran deal in the last two league years, the contract he signed afterward counts {int(V.ANCHOR_WEIGHT * 100)}% instead. A starter who was cut and then signed as a backup isn't priced like a starter. This is why Daniel Jones, extended, hurt, cut and now a backup, projects at a couple of million dollars and not $50M.</li>
<li><strong>Top of the market.</strong> The best players at a position get the richest deals, and comps can't always see that. For a proven star (elite per game in each of his last two seasons, playing at least half of each, age 30 or younger) with production of 90 or more, the middle of the fair range can't fall below 70% (at 90) to 90% (at 100) of the richest comparable deal.</li>
</ul>

<h2>7. The grades</h2>
<p><strong>Money</strong> is how far the APY sits from the middle of the fair range, measured in units of how spread out comparable deals are (at least {int(V.MIN_SPREAD * 100)}%). The money score runs from 0 to 100, and 50 means he signed exactly at the middle.</p>
<p><strong>Structure</strong> moves each grade by up to 15 points:</p>
<ul>
<li><strong>Player:</strong> the full guarantee at signing as a share of total value (60%) and cash paid in the first three seasons (40%), each ranked against the comps.</li>
<li><strong>Team:</strong> a smaller guarantee (50%) and an earlier cheap way out (50%), meaning the season after the full guarantee has been paid out.</li>
</ul>
<p>Player grade = money score + player structure. Team grade = (100 &minus; money score) + team structure. Letters: {letters}.</p>
<p>The verdict comes from the gap between the two grades: OVERPAID, PLAYER-FRIENDLY, FAIR, TEAM-FRIENDLY or BARGAIN. Without structure, the cut points sit at 0.5 and 1.3 spreads above or below the middle of the fair range.</p>

<h2>8. Testing it</h2>
<p>Every deal since 2019 is priced again using only contracts from earlier league years, as if Fair Catch had published the day he signed, and the call is compared with what he actually got and with what happened next. The results, good and bad, are on the <a href="/track-record/">track record page</a>.</p>

<h2>9. Free agent prices and team reads</h2>
<p><strong>Free agents</strong> are priced the same way as signed deals, as if he signed next league year: once as a re-signing with his own team (a rookie extension if he's coming off his rookie deal) and once on the open market. The five price zones (bargain, team-friendly, fair, player-friendly, overpaid) use the same cut points as the grades. The <strong>smart deal</strong> for the team sits a little under the fair middle (0.3 spreads); the <strong>strong ask</strong> for the player sits the same distance above it. <strong>Smart length</strong> comes from age curves: for each position, how per-game production changes from one age to the next for every player who played 8+ games in back-to-back seasons. The smart length is the years before he's expected to slip more than 12 points, kept inside what comparable deals ran.</p>
<p><strong>Teams</strong> are read from each player's cap hit by season. The blueprint compares the teams that reached the conference championship games since 2016 with everyone else. Where a team stands ("in the window" to "rebuilding") blends this season's record (65%) with last season's (35%). These are rough reads for discussion, not predictions.</p>

<h2>Known limits</h2>
<ul>
<li>Full guarantees at signing, cash by season and total value come from Over The Cap via nflverse. Cash by season reflects later restructures.</li>
<li>Production can't see everything. It misses scheme, the quality of a pass rusher's wins, and most of what an offensive lineman does. That's why line grades lean on All-Pro picks and availability.</li>
<li>Incentives and not-likely-to-be-earned bonuses aren't valued separately.</li>
<li>Every grade is judged at signing. A deal can age well or badly, and the grade doesn't change because of it.</li>
</ul>

<h2>Sources and credit</h2>
<ul>
<li>Contracts: <a href="https://overthecap.com">Over The Cap</a>, through the <a href="https://github.com/nflverse/nflverse-data">nflverse</a> contracts file. Fair Catch doesn't copy Over The Cap's pages. Every contract page links back to the deal there.</li>
<li>Stats and snap counts: <a href="https://github.com/nflverse">nflverse</a>.</li>
<li>All-Pro teams: Associated Press selections.</li>
<li>Cross-checks: Over The Cap and <a href="https://www.spotrac.com">Spotrac</a>.</li>
</ul>
<p class="small">Data updated {meta['updated']}. Fair Catch is free and non-commercial.</p>
</div>"""
    return layout("Methods", body, active="/methods/",
                  description="How Fair Catch grades contracts: cap scaling, comps, fair ranges and grades.")


# ------------------------------------------------------------------ free agents
def contract_end(row):
    """Last season with cash scheduled, from Over The Cap's year-by-year table."""
    hist = row.season_history
    if hist is None:
        return None
    yrs = []
    for s in hist:
        try:
            y = int(s["year"])
        except (ValueError, TypeError):
            continue
        if (s.get("cash_paid") or 0) > 0 and y >= row.year_signed:
            yrs.append(y)
    return max(yrs) if yrs else None


def _contract_type(row):
    for c in sorted(row.contract_history if row.contract_history is not None else [],
                    key=lambda c: c["year_signed"] or 0):
        if c["year_signed"] == row.year_signed and abs((c["apy"] or 0) - row.apy) < 0.01:
            return c["contract_type"]
    return None


def upcoming_free_agents(contracts, c, prod, players, growth, next_year):
    """Players whose current deal ends after the season before `next_year`,
    with a fair range two ways: re-signing with his team, or on the open market."""
    a = contracts[(contracts.is_active == True) & contracts.gsis_id.notna()].copy()  # noqa: E712
    a = a.sort_values("year_signed").groupby("gsis_id").tail(1)
    a["end"] = a.apply(contract_end, axis=1)
    a = a[a.end == next_year - 1]
    bd = {r[4]: r for r in builder_data(c, prod, players, growth, next_year, contracts)["players"]}
    rookie = set(c[c.otc_type.isin(["Drafted", "UDFA"])].deal_id) if "otc_type" in c else set()
    pool = V.comp_pool(c)
    rows = []
    for r in a.itertuples():
        b = bd.get(r.gsis_id)
        if b is None or r.position not in POS_NAME or b[2] > 36 or b[3] < 30:
            continue
        on_rookie = _contract_type(r) in ("Drafted", "UDFA")
        out = {"player": r.player, "position": r.position, "team": r.team, "age": b[2], "prod": b[3],
               "apy": r.apy, "rookie": on_rookie, "gsis": r.gsis_id, "years": r.years, "value": r.value,
               "guaranteed": r.guaranteed, "year_signed": r.year_signed, "player_page": r.player_page,
               "elite": b[5], "detail": {}}
        from types import SimpleNamespace
        released, anchor = V.release_signal(SimpleNamespace(
            contract_history=r.contract_history, year_signed=next_year, apy=-1))
        out["released"] = released
        prior_pct, prior_ago = V.prior_signal(SimpleNamespace(
            contract_history=r.contract_history, year_signed=next_year))
        for kind in (("rookie_ext" if on_rookie else "re_sign"), "free_agent"):
            t = pd.Series({"deal_id": "target", "position": r.position, "year_signed": next_year,
                           "draft_round": r.draft_round,
                           "deal_type": kind, "age": b[2], "prod_pct": b[3],
                           "released_recent": released, "anchor_pct": anchor, "proven_elite": b[5],
                           "prior_pct": prior_pct, "prior_ago": prior_ago})
            comps = V.comp_weights(t, pool)
            if len(comps) < 5:
                comps = V.comp_weights(t, pool, age_bw=5.0, prod_bw=V.PROD_BW * 1.5)
            if len(comps) < 5:
                break
            fr = V.market_checks(t, V.fair_range(t, comps, growth))
            key = "stay" if kind != "free_agent" else kind
            out[key] = (fr["apy_pct_lo"], fr["apy_pct_mid"], fr["apy_pct_hi"])
            out["detail"][key] = {"kind": kind, "fr": {k: v for k, v in fr.items() if k != "apy_pct_adj"},
                                  "comps": [(d, float(w)) for d, w in zip(comps.deal_id.values[:12], comps.weight.values[:12])],
                                  "n": len(comps)}
        if "free_agent" in out:
            rows.append(out)
    return sorted(rows, key=lambda x: -x["free_agent"][1])


def fa_page(rows, meta):
    cap = meta["cap_guess"]
    m = lambda p: money(p * cap / 100)
    body_rows = []
    for x in rows:
        rs, fa = x.get("stay"), x["free_agent"]
        now = money(x["apy"]) + ('<br><span class="small">rookie deal</span>' if x["rookie"] else "")
        if fa[1] * cap / 100 > 5 * max(x["apy"], 0.5):
            now += '<br><span class="small red">breakout: wide range</span>'
        if x.get("released"):
            now += '<br><span class="small">released recently</span>'
        body_rows.append(f"""<tr data-pos="{x['position']}">
<td data-v="{esc(x['player'])}"><a href="/free-agents/{x['slug']}/"><strong>{esc(x['player'])}</strong></a></td><td>{esc(x['position'])}</td><td>{esc(x['team'])}</td>
<td class="num">{x['age']:.1f}</td><td class="num">{x['prod']:.0f}</td>
<td class="num" data-v="{x['apy']:.3f}">{now}</td>
<td class="num" data-v="{rs[1] if rs else 0:.3f}">{m(rs[1]) if rs else '&ndash;'}<br><span class="small">{m(rs[0]) + ' &ndash; ' + m(rs[2]) if rs else ''}</span></td>
<td class="num" data-v="{fa[1]:.3f}"><strong>{m(fa[1])}</strong><br><span class="small">{m(fa[0])} &ndash; {m(fa[2])}</span></td></tr>""")
    popts = "".join(f'<option value="{p}">{esc(n)}</option>' for p, n in POSITIONS)
    body = f"""<p class="kicker">Before they sign</p>
<h1>The {meta['next_year']} free agent class, priced</h1>
<p class="note"><strong>Early preview.</strong> These projections are still being checked against past free agent classes and will be final before the new league year in March. Treat them as a first look.</p>
<p class="lede">{len(rows)} veterans whose contracts run out after the {meta['next_year'] - 1} season, with what a fair deal looks like before anyone signs. Two prices for each: re-signing with his own team, and going to the open market. A player coming off his rookie deal is priced against rookie extensions when he stays.</p>
<div class="filters">
  <label>Position <select id="f-pos" data-filter="pos"><option value="">All positions</option>{popts}</select></label>
  <span class="small" id="f-count"></span>
</div>
<div class="table-wrap"><table class="board" id="board" data-default="7" data-noun="players"><thead><tr>
<th data-sort="text">Player</th><th data-sort="text">Pos</th><th data-sort="text">Team</th><th class="num" data-sort="num">Age</th><th class="num" data-sort="num">Prod.</th>
<th class="num" data-sort="num">Current APY</th><th class="num" data-sort="num">Stay (re-sign)</th><th class="num" data-sort="num">Open market</th>
</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>
<p class="small">Dollar figures use the {meta['next_year'] - 1} cap (${cap:.1f}M) until the {meta['next_year']} cap is set. Production uses seasons through {meta['last_season']}{', still in progress' if meta['in_progress'] else ''}. Players who retire, get tagged or extend early drop off the list. "Breakout" marks a player whose projection is more than five times his current pay: he is priced mostly on one or two big seasons, so the range is wide.</p>
<p class="opinion">Projections are opinion and analysis. Published before they sign.</p>
<script src="/static/board.js" defer></script>"""
    return layout(f"{meta['next_year']} free agents", body, active="/free-agents/",
                  description=f"Fair contract ranges for the {meta['next_year']} free agent class, before they sign.")


# ------------------------------------------------------------------ builder data
def _num(v, d=3):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)


def builder_data(c, prod, players, growth, next_year, contracts=None):
    pool = V.comp_pool(c)
    pool = pool[pool.year_signed >= next_year - V.COMP_YEARS - 1]
    deals = [[r.player, r.position, int(r.year_signed), r.deal_type, round(r.age, 1),
              round(r.prod_pct, 1), round(r.apy_pct, 3), round(r.gtd_share, 1),
              int(r.years) if pd.notna(r.years) else 1, r.team, round(r.apy, 3),
              V.draft_band(r.draft_round), int(pd.isna(r.prior_pct))]
             for r in pool.itertuples()]
    latest = {}
    if contracts is not None:
        from types import SimpleNamespace
        cc = contracts[contracts.gsis_id.notna()].sort_values("year_signed").groupby("gsis_id").tail(1)
        for r in cc.itertuples():
            ns = SimpleNamespace(contract_history=r.contract_history, year_signed=next_year, apy=-1)
            rel, anchor = V.release_signal(ns)
            pp, ago = V.prior_signal(ns)
            latest[r.gsis_id] = (V.draft_band(r.draft_round), _num(pp), _num(ago, 0), _num(anchor) if rel else None)

    # players: what their production would be if they signed next league year
    table = V.season_table(prod)
    last = int(prod.season.max())
    recent = prod[prod.season >= last - 1]
    names = dict(players.dropna(subset=["gsis_id"])[["gsis_id", "display_name"]].values)
    dob = dict(players.dropna(subset=["gsis_id", "birth_date"])[["gsis_id", "birth_date"]].values)
    rows = []
    for g, grp in recent.groupby("gsis_id"):
        pos = grp.sort_values("season").position.iloc[-1]
        info = V.production_for(table, g, next_year)
        pr = info["prod_pct"] if info["quality"] is not None else None
        age = V.age_at(dob.get(g), next_year)
        if pr is None or age is None or g not in names:
            continue
        rows.append([names[g], pos, round(age, 1), round(pr, 1), g, info["proven_elite"]]
                    + list(latest.get(g, (2, None, None, None))))
    rows.sort(key=lambda r: r[0])
    return {"deals": deals, "players": rows,
            "players_public": [r[:4] + [int(r[5])] + r[6:] for r in rows], "growth": growth,
            "params": {"COMP_YEARS": V.COMP_YEARS, "RECENCY": V.RECENCY, "PROD_BW": V.PROD_BW,
                       "MAX_SLOPE": V.MAX_SLOPE, "MAX_AGE_SLOPE": V.MAX_AGE_SLOPE, "MAX_SHIFT": V.MAX_SHIFT,
                       "MIN_SPREAD": V.MIN_SPREAD, "MAX_SPREAD": V.MAX_SPREAD, "FIRST_DEAL_W": V.FIRST_DEAL_W,
                       "TOP_FLOOR_FROM": V.TOP_FLOOR_FROM, "TOP_FLOOR_MAX_AGE": V.TOP_FLOOR_MAX_AGE,
                       "ANCHOR_WEIGHT": V.ANCHOR_WEIGHT, "PRIOR_WEIGHT": V.PRIOR_WEIGHT, "PRIOR_FADE": V.PRIOR_FADE,
                       "SIBLINGS": V.SIBLINGS}}


# ------------------------------------------------------------------ main
def generate(c, res, prod, players, growth, out, contracts=None, bt=None):
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(out, "static"))

    graded = c[c.status == "GRADED"].copy()
    deals = {r.deal_id: r for r in c.itertuples()}

    # friendly URLs
    url_of, used = {}, set()
    for r in graded.sort_values(["year_signed", "player"]).itertuples():
        u = f"{slug(r.player)}-{r.year_signed}-{slug(r.team)}"
        if u in used:
            u = f"{u}-{r.otc_id}"
        used.add(u)
        url_of[r.deal_id] = f"/deals/{u}/"

    prod_lookup = {(g, s): (pp, ap) for g, s, pp, ap in
                   prod[["gsis_id", "season", "production_pct", "all_pro"]].itertuples(index=False)}

    table = V.season_table(prod)
    last_season = int(prod.season.max())
    all_pro = {(g, s): int(a) for g, s, a in prod[["gsis_id", "season", "all_pro"]].itertuples(index=False) if a}
    for r in graded.itertuples():
        write(out, url_of[r.deal_id].strip("/") + "/index.html",
              deal_page(r, res[r.deal_id], deals, prod_lookup, url_of, table, last_season, all_pro))
    summary = backtest.summarize(bt) if bt is not None and len(bt) else None
    if summary:
        write(out, "track-record/index.html", track_record_page(bt, summary, url_of))

    for pos, _ in POSITIONS:
        g = graded[graded.position == pos]
        if len(g):
            write(out, f"positions/{slug(pos)}/index.html", board_page(pos, g, url_of))
    write(out, "positions/index.html", positions_index(graded))
    write(out, "index.html", home(graded, url_of, summary))

    next_year = max(V.CAP) + 1
    meta = {"next_year": next_year, "last_cap": V.CAP[max(V.CAP)], "cap_guess": V.CAP[max(V.CAP)],
            "last_season": last_season, "in_progress": last_season >= next_year - 1 and date.today().month >= 8,
            "updated": date.today().strftime("%B %-d, %Y")}
    write(out, "builder/index.html", builder_page(meta))
    write(out, "methods/index.html", methods_page(meta, growth))
    write(out, "404.html", layout("Not found", '<h1>No such page</h1><p class="lede">That page isn\'t in the file. Try the <a href="/positions/">position boards</a>.</p>'))

    search = [[r.player, f"{r.position} · {r.team} · {r.year_signed} deal", url_of[r.deal_id]]
              for r in graded.sort_values("year_signed", ascending=False).itertuples()]
    if contracts is not None:
        import aging
        import pages_extra as PX
        import teams as TM
        fa = upcoming_free_agents(contracts, c, prod, players, growth, next_year)
        used = set()
        for x in fa:
            sl = PX.fa_slug(x)
            if sl in used:
                sl = f"{sl}-{slug(x['team'])}"
            used.add(sl)
            x["slug"] = sl
        write(out, "free-agents/index.html", fa_page(fa, meta))
        curves = aging.curves(prod, players)
        T = TM.build(contracts, os.environ.get("FC_CACHE", "cache"), fa, graded, prod)
        tinfo = {t["team"]: t for t in T["teams"]}
        fa_url = lambda x: f"/free-agents/{x['slug']}/"
        for x in fa:
            team = tinfo.get(x["team"].split("/")[-1])
            write(out, f"free-agents/{x['slug']}/index.html",
                  PX.fa_player_page(x, meta, curves, team, deals, url_of, table, all_pro))
            search.append([x["player"], f"{x['position']} · {meta['next_year']} free agent", fa_url(x)])
        write(out, "teams/index.html", PX.teams_index(T))
        for t in T["teams"]:
            write(out, f"teams/{slug(t['team'])}/index.html", PX.team_page(t, T, url_of, fa_url))
            for y in t["seasons"]:
                if y != T["season"]:
                    write(out, f"teams/{slug(t['team'])}/{y}/index.html", PX.team_page(t, T, url_of, fa_url, y))
            search.append([f"{t['city']} {t['team']}", "Team", f"/teams/{slug(t['team'])}/"])
    write(out, "data/search.json", json.dumps(search, separators=(",", ":")))
    bd = builder_data(c, prod, players, growth, next_year, contracts)
    bd["players"] = bd.pop("players_public")
    write(out, "data/builder.json", json.dumps(bd, separators=(",", ":")))
    return {"pages": len(graded) + len(POSITIONS) + 5, "url_of": url_of}
