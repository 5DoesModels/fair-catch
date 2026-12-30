"""Turn the graded contracts into the static Fair Catch website.

Every page is plain HTML written into the output folder. Scripts add the
site chrome (static/nav.js: menus, search, Calm motion, Fan / Analyst view),
hover definitions (static/glossary.js), contract-page chapters and "Drag
the price" (static/deal.js), table sorting, and the deal builder, which
runs the same comp math as valuation.py in the reader's browser. Every
page still reads in full without them.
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
import position_audit
import production
import valuation as V
import visuals as VZ
import war as W
import offseason as O
import smart as SM
import likely as LK
import own_value as OV

SMART = {}

SITE_NAME = "Fair Catch"
BUILD_DATE = date.today()
SITE_VERSION = f"method {V.METHOD_VERSION}, data as of {BUILD_DATE:%b %-d, %Y}"
REPORT_URL = "https://github.com/5DoesModels/fair-catch/issues/new?template=data-error.yml"

# Method changes and data corrections, newest first. Add a line whenever a
# change moves published prices or grades.
CHANGES = [
    ("2026-12-30", V.METHOD_VERSION, "Correction",
     "Wins above replacement counted missed games twice: once by lowering a player's score for the season, then again by the share of games he played. Now they count once. "
     "Lamar Jackson's 2025 goes from 0.3 wins to 0.8. We also now read each player's price off his per-game score, the one the price curve is built on, so some players who never missed a game move too: Caleb Williams's 2025 goes from 0.1 to 0.9. "
     "Wins still add up to the same total each season, so others give some back: Drake Maye's goes from 2.3 to 1.9. This makes the number mean what we say it means. It doesn't match real team records any better (0.68, was 0.70, on a scale where 1 is perfect). "
     "No letter grades, prices or verdicts changed. The \"Smart move at the time?\" call uses wins, so it moved on 255 of 4,379 contracts, nearly all by one step: 188 look better for the team and 67 look worse."),
    ("2026-12-30", "2026.12.8", "Correction",
     "We retrained our free agent verdicts on the 355 contracts whose positions we corrected today. Eight verdicts drop one step, because each sat right on a line. In next year's class, Karl Brooks and Yaya Diaby go from Worth it to Risky. In later classes, Xavier Worthy, Austin Booker and Nohl Williams go from Good deal to Worth it, "
     "Ruke Orhorhoro and Andru Phillips from Worth it to Risky, and Derrick Harmon from Risky to Bad deal. "
     "What we'd pay moves by about $0.1M for some others. Accuracy on past deals is the same, no letter grades changed, and our 2027 free agent calls stay as we froze them."),
    ("2026-12-30", "2026.12.7", "Correction",
     "Elijah Higgins was graded as a wide receiver. He's a tight end, and has been since the Cardinals signed him. The contract data had his college position. "
     "So we checked every contract since 2012 against team depth charts, rosters and snap counts, and corrected 355 of them (273 players) where all three disagreed with the listed position. "
     "Most are minimum or rookie deals we don't grade. 31 have a grade. Higgins's Cardinals deal goes from C- to B for the player and B+ to B- for the team, and from Team-friendly to Fair. "
     "Because players are ranked against others at their position, 360 graded contracts changed a grade or a verdict in all, most by one step. 82 verdicts changed, "
     "and so did two on unsigned players: Patrick Queen (Bad deal to Risky) and Andrei Iosivas (Bad deal to no verdict). John Michael Schmitz now has one (Bad deal). "
     "Accuracy on past deals is the same as before, so this fixes the facts, not the misses. Our 2027 free agent calls stay as we froze them."),
    ("2026-12-23", "2026.12.6", "Correction",
     f"We used to quote one hit rate for our free agent verdicts, {OV.hit_rate()[0] * 100:.0f}%. It was measured with the price and length each player really signed for, which nobody knows before he signs. "
     f"Judged without them, the verdicts were right {OV.unsigned()[0] * 100:.0f}% of the time, so that's the number free agent pages use now. Each number sits beside the score for always saying \"won't pay off\", and we explain what it can't settle. "
     "Verdicts that a small price change would flip are now marked as close calls. No prices, grades or verdicts changed."),
    ("2026-12-22", "2026.12.6", "Correction",
     "Some grades depended on which computer built the site. When a player signed two contracts in one year at different positions, nothing said which position his season should be ranked at, "
     "so the computer's processor settled it. Now it's the position his team's roster listed him at that season, or the bigger deal's when the roster can't settle it. "
     "Deals that tie in the math now have a fixed order too, so the same data always gives the same grades. "
     "146 of 4,375 graded contracts changed a grade or a verdict, most by one step, because players are ranked against each other. 27 verdicts changed. Two verdicts on unsigned players changed too: Patrick Queen (Risky to Bad deal) and Ronnie Hickman (Worth it to Risky). Accuracy on past deals is the same as before."),
    ("2026-12-21", "2026.12.5", "Correction",
     "Drag the price now judges a different price on price alone, and never calls a price fair outside the fair range shown. It used to carry over the real deal's guarantee and early cash, "
     "which could push FAIR past that range: Riley Moss's slider called $31M a year fair when his range tops out at $28.5M. Published grades don't change."),
    ("2026-12-21", "2026.12.5", "Method",
     "Free agent pages now open with our own verdict: Good deal, Worth it, Risky or Bad deal. It compares what he's expected to cost with what we'd pay, "
     "a new number built from how much of their price past players like him gave back, and each verdict shows its hit rate on past deals. The market's guess moves to a smaller line. "
     "Grades on signed contracts don't change."),
    ("2026-12-21", "2026.12.5", "Method",
     "Prices for deals not yet signed now use the salary cap teams expect in 2027 ($320M, the middle of a $315M to $325M range) instead of 2026's $301.2M, so they run about 6% higher. "
     "For the big names, a likely price now sits beside the fair price: halfway between our fair price and the average published projection, with sources linked. "
     "Grades on signed contracts don't change."),
    ("2026-12-17", "2026.12.4", "Correction",
     "Current teams after trades are right everywhere. Over The Cap's two-team code for a traded player (\"KC/IND\") has no fixed order, and about half the time the site read the old team as his current one: "
     "Josh Downs showed as a Colt after his trade to the Chiefs. Team rosters, free agent pages and player pages now follow the contract to its latest team. "
     "Two traded deals that Over The Cap lists again under the year of the trade are no longer graded as new deals (Amani Hooker's 2025 Titans extension had shown as a 2026 Bills deal; Michael Brockers's 2020 Rams deal as a 2021 Lions deal). "
     "Newest deals are now ordered by signing dates checked against news reports."),
    ("2026-12-17", "2026.12.3", "Method",
     "Grading now goes back to deals signed in 2017, up from 2022: about 1,900 more veteran contracts. "
     "2017 is as far back as the data allows: comparable deals reach back three more league years, and each of those needs earlier seasons to judge the player by. Our stats start in 2012 and our snap counts in 2013."),
    ("2026-12-17", "2026.12.3", "Correction",
     "Traded players' deals are shown under the team that signed them. Over The Cap lists a traded player's deal again under his new team, "
     "and that second listing had been read as its own deal (D.K. Metcalf's 2022 Seahawks deal showed as a Steelers deal, Dexter Lawrence's 2023 Giants deal as a Bengals deal, "
     "and 10 others). Counting each deal once moved about 45 verdicts by one step. "
     "The same relabeling had put old deals (Jeffery Simmons, Sauce Gardner, Jalen Ramsey, DeForest Buckner, Kenny Clark) at the top of Newest deals after a trade; a deal now keeps its date when he's traded."),
    ("2026-12-17", "2026.12.2", "Correction",
     "Future free agent classes (2028 and later) now weigh each veteran's current contract, the same way the free agent pages weigh a player's last deal. "
     "Before, veterans in those classes were priced as if they'd never signed a veteran contract, which pushed some prices too high: "
     "Chase Young's 2028 open-market value was $36.4M. Contract grades and the 2027 free agent prices don't change."),
    ("2026-12-17", "2026.12.2", "Correction",
     "Restricted free agent offer sheets with a new team are now graded as real contracts (Ryan Van Demark's 2026 Vikings deal). "
     "Tender and tag amounts that another contract replaced are no longer treated as deals: this removed a $3.5M Bills deal for Van Demark, "
     "Cam Robinson's 2022 franchise tag, Ryan Neal's and D'Ernest Johnson's tenders and a phantom 2022 Melvin Ingram row. "
     "Taking them out of the comps moved 28 other verdicts by one step."),
    ("2026-12-17", "2026.12.2", "Disclosure",
     "Track record numbers are now defined on the page. A held-out test re-picked nine settings using only 2019 to 2022 deals; frozen, they missed less on 2023 to 2026 deals "
     "(26.2% typical miss against 27.8%), so the site now uses them: production closeness 13 points (was 10), length matching 20% a year apart (was 40%), "
     "last contract 50% with no fade (was 35%, fading 20% a year), post-release deal 45% (was 30%), second opinion 40% (was 25%). "
     "Every contract page shows its full calculation, and the Methods page has the exact formulas."),
    ("2026-12", "2026.12", "Method",
     "Contract length added to comp matching; a second-opinion formula blended into the fair range; fair pricing for injured stars; franchise tag page."),
]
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
# One player at the position, for sentences: "for an edge rusher", "for an interior defensive lineman".
POS_PERSON = {"IDL": "interior defensive lineman"}


def pos_plural(pos):
    """'Quarterbacks', 'Safeties', 'Interior defensive linemen'."""
    noun = POS_PERSON.get(pos, POS_NAME.get(pos, pos)).capitalize()
    return noun[:-3] + "men" if noun.endswith("man") else noun[:-1] + "ies" if noun.endswith("ty") else noun + "s"


def a_pos(pos):
    """'a quarterback', 'an edge rusher', 'an interior defensive lineman'."""
    noun = POS_PERSON.get(pos, POS_NAME.get(pos, pos).lower())
    return ("an " if noun[:1] in "aeiou" else "a ") + noun


def a_grade(g):
    """Article for a letter grade: 'an A', 'an F', 'a B+'."""
    return ("an " if str(g)[:1] in "AEF" else "a ") + str(g)


SUFFIXES = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}


def surname(name):
    """Last name without Jr., Sr., II and the like: 'Darrell Baker Jr.' -> 'Baker'."""
    parts = str(name).split()
    while len(parts) > 1 and parts[-1].lower().rstrip(",") in SUFFIXES:
        parts = parts[:-1]
    return parts[-1].rstrip(",") if parts else str(name)
GOOD = {"BARGAIN"}

VERDICT_LINE = {
    "OVERPAID": "The team paid well past the market here.",
    "PLAYER-FRIENDLY": "His side won the money in this one.",
    "FAIR": "Market money. Neither side gave much away.",
    "TEAM-FRIENDLY": "The team got him below the going rate.",
    "BARGAIN": "A steal for the team.",
}

def verdict_line(r):
    """One sentence for a deal's verdict that names what decided it: the price,
    or the terms (guarantees, early cash, the team's way out). Wording only:
    the verdict itself comes from valuation.grade()."""
    diff = (r.money_ratio - 1) * 100
    by_price = V.verdict(r.money_score)
    nudge = 0 if pd.isna(r.p_struct) else 0.5 * (r.p_struct - r.t_struct)
    if by_price == r.verdict or abs(nudge) < 0.5:
        if r.verdict == "FAIR" and abs(diff) >= 10:
            return f"Priced {'above' if diff > 0 else 'below'} the middle, but close enough to call fair."
        return VERDICT_LINE[r.verdict]
    # one signing team is safe to name; after a trade the label holds both
    team = "the team" if "/" in str(r.team) else f"the {r.team}"
    side = "his side" if nudge > 0 else team
    if r.verdict == "FAIR":
        return f"The price favors {team if nudge > 0 else 'his side'}, but the terms even it out."
    if by_price == "FAIR":
        if diff * nudge > 0 and abs(diff) >= 10:
            return f"The price leans toward {side}, and the terms push it further."
        return f"Close to market price, but the terms favor {side}."
    if r.verdict in ("OVERPAID", "BARGAIN"):
        return f"{'A high' if nudge > 0 else 'A low'} price, and the terms favor {side} too."
    return f"{'A very low' if nudge > 0 else 'A very high'} price, though the terms give some back to {side}."


def esc(s):
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ""
    return html.escape(str(s))


# ------------------------------------------------------------------ format
def money(m):
    """$ millions -> '$60.0M' or '$850K'."""
    if m is None or (isinstance(m, float) and math.isnan(m)):
        return "&ndash;"
    sign = "-" if m < 0 and round(abs(m), 1 if abs(m) >= 1 else 3) > 0 else ""  # "-$60.9M", never "$-60.9M"
    m = abs(m)
    if m >= 1:
        return f"{sign}${m:,.1f}M"
    return f"{sign}${m * 1000:,.0f}K"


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
# The menus: (button label, [(href, title, one-line description)]).
NAV = [
    ("Explore", [("/teams/", "Teams", "Every roster's money, and who to keep, cut or tag"),
                 ("/positions/", "Contracts", "Every graded deal, by position"),
                 ("/free-agents/", "Free agents", "Next year's class, priced before they sign"),
                 ("/free-agents/future/", "Future classes", "Who's up after that, and the 5th-year options")]),
    ("Tools", [("/builder/", "Build a deal", "Price any player from his comparable deals"),
               ("/compare/", "Compare two deals", "Put two contracts side by side"),
               ("/tools/", "Calculators", "Cut savings, tags and option prices"),
               ("/agents/", "Agent tools", "Negotiation briefs, timing and CBA terms"),
               ("/arena/", "Negotiation Game", "Negotiate a real contract against three levels of opponent")]),
    ("Learn", [("/guide/", "Start here", "How to read a grade in three minutes"),
               ("/glossary/", "Glossary", "Every term, in plain words"),
               ("/methods/", "How it works", "The full method and every formula"),
               ("/track-record/", "Track record", "Every call checked against what happened"),
               ("/faq/", "FAQ", "Short answers to common questions")]),
]
SITE_LINKS = [("/about/", "About"), ("/contact/", "Contact"), ("/changes/", "What's changed"), ("/terms/", "Terms of use"),
              ("/privacy/", "Privacy"), ("/accessibility/", "Accessibility")]
ICON = {
    "home": '<path d="M3 11l9-7 9 7v9h-6v-6H9v6H3z"/>',
    "teams": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l5 5"/>',
    "fa": '<path d="M4 20V9l8-5 8 5v11"/><path d="M9 20v-6h6v6"/>',
    "more": '<path d="M4 7h16M4 12h16M4 17h16"/>',
}


def _svg(name):
    return f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICON[name]}</svg>'


SITE_URL = "https://fair-catch.5models.workers.dev"
PAGE_URL = "%%PAGE_URL%%"  # write() swaps in the page's own address


def layout(title, body, active="", description="", share=""):
    """share: the title a shared link shows, when it should say more than the page title."""
    def is_on(h):
        return active == h
    groups, sheet = [], []
    for i, (label, items) in enumerate(NAV):
        on = any(is_on(h) for h, _, _ in items)
        links = "".join(f'<a href="{h}"{" aria-current=page" if is_on(h) else ""}><b>{t}</b><span>{d}</span></a>' for h, t, d in items)
        groups.append(f'<div class="dd"><button type="button" class="dd-btn{" on" if on else ""}" aria-expanded="false" aria-controls="dd-{i}">{label}</button>'
                      f'<div class="dd-panel" id="dd-{i}">{links}</div></div>')
        sheet.append(f'<div><h4>{label}</h4>' + "".join(f'<a href="{h}">{t}</a>' for h, t, _ in items) + "</div>")
    foot_cols = "".join(f'<div><h4>{label}</h4>' + "".join(f'<a href="{h}">{t}</a>' for h, t, _ in items) + "</div>" for label, items in NAV)
    site_col = '<div><h4>Site</h4>' + "".join(f'<a href="{h}">{t}</a>' for h, t in SITE_LINKS) + "</div>"
    sheet.append(site_col)
    tab = lambda h, icon, t: f'<a href="{h}"{" class=on aria-current=page" if (active == h or (h == "/" and title == SITE_NAME)) else ""}>{_svg(icon)}{t}</a>'
    desc = esc(description or "Two grades for veteran NFL contracts: one for the player, one for the team.")
    full = f"{esc(title)} | {SITE_NAME}" if title != SITE_NAME else SITE_NAME
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{full}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{PAGE_URL}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(share or title)}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{PAGE_URL}">
<meta property="og:image" content="{SITE_URL}/static/share.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Fair Catch: every contract has two sides, with a grade for the player and a grade for the team">
<meta name="twitter:card" content="summary_large_image">
<meta name="view-transition" content="same-origin">
<script>try{{var d=document.documentElement,s=localStorage;if(s.getItem("fc-calm")==="1")d.classList.add("calm");if(s.getItem("fc-mode")!=="deep")d.classList.add("fan")}}catch(e){{document.documentElement.classList.add("fan")}}</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;700&family=IBM+Plex+Sans:wght@400;600;700&family=Libre+Caslon+Text:ital@0;1&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/style.css">
<script src="/static/find.js" defer></script>
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top" id="top">
  <div class="top-in">
    <a class="wordmark" href="/">Fair Catch<span class="dot">.</span></a>
    <nav class="main" aria-label="Main">{''.join(groups)}</nav>
    <button type="button" class="find" id="find" aria-haspopup="dialog" aria-label="Search players, teams and terms (press /)">{_svg("search")}<span>Search players, teams, terms</span><kbd>/</kbd></button>
  </div>
  <div class="field" aria-hidden="true"><i></i><b class="ball"></b></div>
</header>
<div class="sheet">
<main id="main">
{body}
</main>
<footer class="bottom">
  <div class="foot-map">
    <div class="foot-about"><a class="wordmark" href="/">Fair Catch<span class="dot">.</span></a>
      <p><strong>Grades are opinion and analysis.</strong> The full method is public on <a href="/methods/">How it works</a>.</p>
      <button type="button" class="calm-btn" id="calm-btn" aria-pressed="false">Calm motion: off</button></div>
    {foot_cols}{site_col}
  </div>
  <p>Contract data: <a href="https://overthecap.com">Over The Cap</a>, via <a href="https://github.com/nflverse/nflverse-data">nflverse</a>. Stats: nflverse. All-Pro teams: Associated Press. Cross-check any deal at Over The Cap or <a href="https://www.spotrac.com">Spotrac</a>.</p>
  <p>Fair Catch is a free, non-commercial project. It is not affiliated with any league, team, union or player.</p>
  <p class="small">{SITE_VERSION} &middot; <a href="/changes/">What's changed</a> &middot; <a href="{REPORT_URL}">Report a data error</a></p>
</footer>
</div>
<nav class="tabbar" aria-label="Quick links">
  {tab("/", "home", "Home")}{tab("/teams/", "teams", "Teams")}
  <button type="button" data-find>{_svg("search")}Search</button>
  {tab("/free-agents/", "fa", "Free agents")}
  <button type="button" id="more-btn" aria-expanded="false" aria-controls="more">{_svg("more")}More</button>
</nav>
<div class="more" id="more" hidden><div class="more-in">{''.join(sheet)}</div></div>
<div class="pal" id="pal" hidden><div class="pal-box" role="dialog" aria-modal="true" aria-label="Search">
  <input id="pal-q" type="search" placeholder="Search players, teams, pages, terms" autocomplete="off" aria-label="Search" aria-controls="pal-r">
  <ul id="pal-r" role="listbox"></ul>
  <p class="pal-foot">&uarr; &darr; to move &middot; Enter to open &middot; Esc to close</p>
</div></div>
<div id="tip" class="tip" role="tooltip" hidden></div>
<div id="gpop" class="gpop" role="tooltip" hidden></div>
<script src="/static/charts.js" defer></script>
<script src="/static/nav.js" defer></script>
<script src="/static/glossary.js" defer></script>
</body>
</html>
"""


def page_url(path):
    """The public address of a page file: "guide/index.html" is /guide/."""
    return f"{SITE_URL}/{path.removesuffix('index.html')}"


def old_addresses(out, fixes, roster):
    """Cloudflare redirects for pages that moved when a player's position was corrected."""
    names = {g: (sl, rows.player.iloc[0]) for _, sl, rows in roster for g in rows.gsis_id.dropna().unique()}
    lines = set()
    for f in fixes[fixes.moved_to_listed.isna() & fixes.gsis_id.isin(list(names))].itertuples():
        sl, name = names[f.gsis_id]
        old, new = slug(f"{name} {f.listed}"), slug(f"{name} {f.position}")
        for a, b in ((f"/players/{old}/", f"/players/{sl}/"), (f"/free-agents/{old}/", f"/free-agents/{new}/")):
            if not os.path.exists(out + a) and os.path.exists(out + b):
                lines.add(f"{a} {b} 301")
    return "\n".join(sorted(lines)) + "\n"


def write(out, path, text):
    if path.endswith(".html"):
        text = text.replace(PAGE_URL, page_url(path))
    full = os.path.join(out, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)


def sitemap(out):
    """Every page a search engine should list, and the robots.txt that points to it."""
    pages = []
    for folder, _, files in os.walk(out):
        for f in files:
            path = os.path.relpath(os.path.join(folder, f), out).replace(os.sep, "/")
            # a brief is a printout of its free agent page
            if f == "index.html" and not path.endswith("/brief/index.html"):
                pages.append(page_url(path))
    rows = "".join(f"<url><loc>{esc(u)}</loc></url>\n" for u in sorted(pages))
    write(out, "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{rows}</urlset>\n')
    write(out, "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")


# ------------------------------------------------------------------ pieces
def close_line(r):
    """Under the headline of a close call: the price that would change the verdict."""
    return close_text(V.close_call(r), "we'd have said")


def close_text(got, said):
    """got: (the other verdict, its price as a multiple of this one) or None."""
    if not got:
        return ""
    other, k = got
    gap = abs(k - 1) * 100
    size = "Less than 1%" if gap < 1 else f"About {gap:.0f}%"
    return f'<p class="close-line"><strong>Close call.</strong> {size} {"less" if k < 1 else "more"} a year and {said} {esc(other.lower())}.</p>'


def close_tag(r):
    """The label beside a verdict in a list."""
    return ' <span class="close-tag">Close call</span>' if V.close_call(r) else ""


def stamps(r, size=""):
    good = " " + VCLASS.get(r.verdict, "")
    return f"""<div class="stamps">
  <div class="stamp player {size}"><span class="side">Player</span><span class="grade">{esc(r.player_grade)}</span></div>
  <div class="stamp team {size}"><span class="side">Team</span><span class="grade">{esc(r.team_grade)}</span></div>
  <div class="stamp verdict{good}">{esc(r.verdict)}</div>
</div>"""


def vs_fair(r):
    """'+12%' or '-3%' against the fair middle, and '+0%' rather than '-0%' for a hair under."""
    return f"{round((r.money_ratio - 1) * 100) + 0.0:+.0f}%"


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
    parts.append(f'<div class="actual{' at-end' if x(actual) > 82 else ''}" style="left:{x(actual):.2f}%"><span>{fmt(actual)}</span></div>')
    for t in (lo, hi):
        parts.append(f'<div class="tick" style="left:{x(t):.2f}%">{fmt(t)}</div>')
    return f'<div class="range" role="img" aria-label="Fair range {fmt(lo)} to {fmt(hi)}; actual {fmt(actual)}">{"".join(parts)}</div>'


def clause(title, body, note, good=False):
    cls = " good" if good else ""
    return f"""<section class="clause">
  <div class="body"><h3>{title}</h3>{body}</div>
  <aside class="note{cls}">{note}</aside>
</section>"""


def chapter(cid, title, take, body, deep=False):
    """A section that opens in place. `take` is the plain sentence shown while
    it's closed. static/deal.js opens them all in Analyst view."""
    return f"""<details class="chapter{' deep-only' if deep else ''}" id="ch-{cid}"><summary><span class="ch-title"><h2>{title}</h2><span class="ch-take">{esc(take)}</span></span><span class="ch-chev" aria-hidden="true"></span></summary>
<div class="ch-body">{body}</div></details>"""


MODE_SWITCH = ('<div class="mode-switch" role="group" aria-label="How much detail"><button type="button" data-mode="fan" aria-pressed="true">Fan view</button>'
               '<button type="button" data-mode="deep" aria-pressed="false">Analyst view</button></div>')


# ------------------------------------------------------------------ deal page
def grades_take(r):
    """One plain sentence for the grades chapter's closed state."""
    def mv(x, who):
        x = round(float(x))
        return f"left {who} grade where it was" if x == 0 else f"moved {who} grade {abs(x)} point{'s' if abs(x) != 1 else ''} {'up' if x > 0 else 'down'}"
    return (f"The price alone scored {r.money_score:.0f} of 100 for him (50 is even). The structure then {mv(r.p_struct, 'his')} "
            f"and {mv(r.t_struct, 'the team’s')}.")


def drag_price(r, rec, cap):
    """'Drag the price': what if he'd signed for a different APY? Runs the
    money formula from valuation.grade() in the browser on price alone. The
    signed price keeps the published grades, which include structure."""
    fair = rec["fair"]
    mid, spread = fair["apy_pct_mid"], fair["spread"]
    if not (mid and spread) or pd.isna(r.p_struct):
        return ""
    lo_m, hi_m = fair["apy_pct_lo"] * cap / 100, fair["apy_pct_hi"] * cap / 100
    mid_m = mid * cap / 100
    smax = max(r.apy * 1.2, mid_m * 1.8)
    step = 0.05 if smax < 4 else 0.1 if smax < 40 else 0.25
    smin = max(step, math.floor(min(r.apy * 0.8, mid_m * 0.4) / step) * step)
    smax = math.ceil(smax / step) * step
    cfg = {"mid": mid, "spread": min(spread, V.GRADE_MAX_SPREAD), "cap": cap,
           "apy": float(r.apy), "pg": r.player_grade, "tg": r.team_grade, "v": r.verdict,
           "letters": V.LETTERS, "verdicts": [[c, v] for c, v in V.VERDICTS], "vclass": VCLASS, "mark": VMARK,
           "min": smin, "max": smax, "lo": lo_m, "hi": hi_m, "midm": mid_m}
    pos = lambda v: 100 * (v - smin) / (smax - smin)
    return f"""<div class="drag" data-cfg='{esc(json.dumps(cfg, separators=(",", ":")))}'>
<div class="drag-head"><div><h3>Drag the price</h3><p class="small">What if he'd signed for a different amount? Slide it and the grades re-stamp. A different price is judged on price alone. The price he signed for shows the published grades, which also count guarantees, early cash and the team's way out.</p></div>
<div class="stamps drag-stamps" aria-live="polite">{stamps(r).split('<div class="stamps">', 1)[1].rsplit('</div>', 1)[0]}</div></div>
<div class="drag-out"><output class="drag-apy money" for="drag-{r.deal_id}">{money(r.apy)}</output><span class="drag-vs small"></span></div>
<input class="drag-range" id="drag-{r.deal_id}" type="range" min="{smin:.2f}" max="{smax:.2f}" step="{step}" value="{r.apy:.2f}" aria-label="Price per year, in millions of dollars">
<div class="drag-scale" aria-hidden="true"><span class="drag-band" style="left:{pos(lo_m):.2f}%;width:{pos(hi_m) - pos(lo_m):.2f}%"></span><span class="drag-mid" style="left:{pos(mid_m):.2f}%"></span><span class="drag-signed" style="left:{pos(r.apy):.2f}%"></span>
<span class="drag-t" style="left:{pos(lo_m):.2f}%">{money(lo_m)}</span><span class="drag-t" style="left:{pos(hi_m):.2f}%">{money(hi_m)}</span></div>
<p class="drag-key small"><span class="k-band"></span> fair range <span class="k-signed"></span> what he signed for <button type="button" class="drag-reset" hidden>Back to what he signed</button></p>
</div>"""


def share_card(r, rec, deals, diff, yrs, type_label, closest):
    """'Save deal photo': the numbers for a one-image summary of this deal,
    drawn in the browser by static/share.js. Every figure here is the same
    one the page prints, so the photo can never disagree with the page."""
    cap = r.cap
    fair = rec["fair"]
    to_m = lambda p: p * cap / 100
    pending = bool(getattr(r, "details_pending", False))
    comps = []
    for did in closest[:3]:
        c = deals[did]
        comps.append({"p": c.player, "t": c.team, "y": int(c.year_signed), "apy": html.unescape(money(c.apy)),
                      "pc": html.unescape(pct(c.apy_pct))})
    cfg = {"player": r.player, "team": r.team,
           "kicker": f"{POS_NAME.get(r.position, r.position)} \u00b7 {type_label} \u00b7 signed {r.year_signed}",
           "pg": r.player_grade, "tg": r.team_grade, "v": r.verdict, "line": verdict_line(r),
           "apy": html.unescape(money(r.apy)), "yrs": yrs,
           "diff": ("+" if diff > -0.5 else "\u2212") + f"{abs(diff):.0f}%",
           "value": html.unescape(money(r.value)),
           "gtd": "not reported yet" if pending else html.unescape(money(r.guaranteed)),
           "capPct": html.unescape(pct(r.apy_pct)), "capYear": int(r.year_signed),
           "age": f"{r.age:.1f}",
           "lo": html.unescape(money(to_m(fair["apy_pct_lo"]))), "mid": html.unescape(money(to_m(fair["apy_pct_mid"]))),
           "hi": html.unescape(money(to_m(fair["apy_pct_hi"]))),
           "r": [float(fair["apy_pct_lo"]), float(fair["apy_pct_mid"]), float(fair["apy_pct_hi"]), float(r.apy_pct)],
           "nComps": int(rec["n_comps"]), "comps": comps,
           "file": f"{slug(r.player)}-{r.year_signed}-fair-catch.png"}
    return (f'<button type="button" class="share-btn" data-share=\'{esc(json.dumps(cfg, separators=(",", ":")))}\'>'
            '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="15" rx="2"/><circle cx="12" cy="12.5" r="3.5"/><path d="M8 5l1.5-2h5L16 5"/></svg>'
            'Save deal photo</button>')


def team_link(name):
    """The team's name, linked to its page when it has one."""
    import teams as TM
    return f'<a href="/teams/{slug(name)}/">{esc(name)}</a>' if name in TM.CITY else esc(name)


def closest_table(r, ids, deals, url_of):
    """The players most like him when he signed, whatever kind of deal they got."""
    rows = []
    for did in ids:
        c = deals[did]
        name = f'<a href="{url_of[did]}">{esc(c.player)}</a>' if did in url_of else esc(c.player)
        grade = chip(c.verdict) if isinstance(c.verdict, str) and c.verdict else '<span class="small">before grades</span>'
        rows.append(f"""<tr><td>{name}</td><td class="num">{c.age:.1f}</td><td class="num">{c.prod_pct:.0f}</td><td class="num">{money(c.apy)}</td><td class="num">{money(c.apy_pct * r.cap / 100)}</td>
<td class="num">{pct(c.apy_pct)}</td><td>{esc(c.team)}</td><td class="num">{c.year_signed}</td><td>{esc(V.TYPE_LABEL.get(c.deal_type, ''))}</td><td>{grade}</td></tr>""")
    return f"""<section class="panel reveal">
<p>Same position, closest in age ({r.age:.1f}) and production ({r.prod_pct:.0f}) when they signed, from that league year and the three before it. Pay plays no part in who makes this list. "In {r.year_signed} $" puts each deal's share of the cap in {r.year_signed} money.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">APY</th><th class="num">In {r.year_signed} $</th><th class="num">% cap</th><th>Team</th><th class="num">Signed</th><th>Type</th><th>Grade</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p class="small">This list is for comparison. The fair price also weighs the kind of deal and its length, so it leans on a different set: <a href="#ch-comps">the deals behind the price</a>.</p>
</section>"""


def pending_note(r):
    """Why a new deal is graded on price alone: what's reported, and what isn't yet."""
    if not getattr(r, "details_pending", False):
        return ""
    if pd.notna(getattr(r, "gtd_reported", np.nan)):
        return (f'<p class="note"><strong>Details still coming.</strong> News reports say {money(r.gtd_reported)} is guaranteed, but not how much of that '
                'is fully guaranteed at signing or how the pay is spread by year. Until that\'s known, the grades judge the price only.</p>')
    return '<p class="note"><strong>Details still coming.</strong> This deal is new, and its guarantees aren\'t reported yet. Until they are, the grade judges the money only.</p>'


def deal_page(r, rec, deals, prod_lookup, url_of, table=None, last_season=None, all_pro=None, closest=()):
    import players as PL
    his_page, his_deals = PL.PAGE_OF.get(r.deal_id, ("", 0))
    his_link = (f'<a class="as-is" href="{his_page}">{f"All {his_deals} of his contracts" if his_deals > 1 else "His player page"}</a>' if his_page else "")
    cap = r.cap
    fair = rec["fair"]
    lo, mid, hi = fair["apy_pct_lo"], fair["apy_pct_mid"], fair["apy_pct_hi"]
    to_m = lambda p: p * cap / 100
    diff = (r.apy_pct / mid - 1) * 100
    yrs = int(r.years) if pd.notna(r.years) else 1
    type_label = V.TYPE_LABEL.get(r.deal_type, r.deal_type)

    # ---- the 10-second version: grades, who won, three numbers, chapters
    net = float(r.net) if pd.notna(r.net) else 50.0
    knot = min(97, max(3, 100 - net))
    side = ("the player's side" if net >= 66 else "the team's side" if net <= 34 else "neither side by much")
    head = f"""<p class="kicker"><a href="/positions/{slug(r.position)}/">{esc(POS_NAME.get(r.position, r.position))}</a> &middot; {esc(type_label)} &middot; signed {r.year_signed}{f' &middot; {his_link}' if his_link else ''}</p>
<section class="tsv reveal">
<div class="deal-head">
  <div><h1>{esc(r.player)}</h1><p class="lede">{team_link(r.team)}. {esc(verdict_line(r))}</p>{close_line(r)}</div>
  {stamps(r)}
</div>
<div class="tug" role="img" aria-label="Who won the deal: {side}. Verdict {esc(r.verdict.lower())}.">
  <div class="tug-bar"><span class="tug-mid"></span><span class="tug-knot" style="--k:{knot:.1f}%"></span></div>
  <div class="tug-ends" aria-hidden="true"><span>Player's side won</span><span>Even</span><span>Team's side won</span></div>
</div>
<div class="tsv-nums">
  <div><b data-count="{r.apy:.1f}" data-fmt="money" data-final="{money(r.apy)}">{money(r.apy)}</b><span>a year</span></div>
  <div><b data-count="{yrs}">{yrs}</b><span>year{'s' if yrs != 1 else ''}</span></div>
  <div><b>{'+' if diff > -0.5 else '&minus;'}{abs(diff):.0f}%</b><span>vs the fair price</span></div>
</div>
<div class="tsv-foot">
  <nav class="chap-nav" aria-label="Chapters">CHAPTER_LINKS</nav>
  <div class="tsv-acts">SHARE_BTN{MODE_SWITCH}</div>
</div>
</section>
<p class="opinion">Grades are opinion and analysis, judged at signing. The verdict compares the price with Fair Catch's estimate from comparable deals; it isn't a judgment of how good the player is.</p>
{'<p class="note"><strong>Read line grades with care.</strong> No public stat separates a good offensive lineman from a great one, so his production number mostly measures how much he played. A record-setting lineman deal will usually grade as pricey here.</p>' if r.position in ("LT", "LG", "C", "RG", "RT") else ''}
{('<p class="note"><strong>A big gap.</strong> He signed for ' + ('more than double' if r.money_ratio > 1 else 'less than half') + ' the fair middle. Gaps this large usually mean teams saw something the numbers can\'t yet: a breakout season the market believed in, a scheme fit, or a medical worry. The grade says the price was far from comparable deals, not that the team was wrong.</p>') if (r.money_ratio >= 2 or r.money_ratio <= 0.5) else ''}
{pending_note(r)}"""
    terms_dl = f"""<dl class="terms">
  <div><dt>Years</dt><dd>{yrs}</dd></div>
  <div><dt>Total value</dt><dd>{money(r.value)}</dd></div>
  <div><dt>APY</dt><dd>{money(r.apy)}</dd></div>
  <div><dt>% of {r.year_signed} cap</dt><dd>{pct(r.apy_pct)}</dd></div>
  <div><dt>Full guarantee at signing</dt><dd>{"not reported yet" if getattr(r, "details_pending", False) else money(r.guaranteed)}</dd></div>
  <div><dt>Age at signing</dt><dd>{r.age:.1f}</dd></div>
</dl>"""

    # ---- the money
    dir_word = "above" if diff >= 0 else "below"
    money_body = f"""<p><span class="money">{money(r.apy)}</span> a year is <span class="money">{pct(r.apy_pct)}</span> of the {r.year_signed} salary cap (<span class="money">${cap:.1f}M</span>). Comparable deals put a fair price at <span class="money">{money(to_m(lo))}</span> to <span class="money">{money(to_m(hi))}</span>, with the middle at <span class="money">{money(to_m(mid))}</span>.</p>
{range_strip(r.apy_pct, lo, mid, hi, rec.get("dots", []))}
<p class="legend">Gray band: fair range. Dashed line: the middle. Grey dots: comparable deals, adjusted to his production and age and to the {r.year_signed} market. Red line: what he signed for.</p>"""
    if abs(diff) < 4:
        money_note = f"Right on the market. He signed within {abs(diff):.0f}% of the middle of the fair range."
        if r.verdict != "FAIR":
            money_note += " " + verdict_line(r)
    else:
        money_note = f"He signed for {abs(diff):.0f}% {dir_word} the middle of the fair range. " + verdict_line(r)
    if r.money_ratio >= 2 or r.money_ratio <= 0.5:
        money_note += (" A gap this big usually means the team saw something the stats can't: tape, medicals, scheme fit, or a young player's upside."
                       " Read this grade as what the numbers say, not what the team knew.")
    chapters = []  # (id, title, takeaway, html, deep_only)
    chapters.append(("money", "The money", money_note,
                     terms_dl + clause("Against comparable deals", money_body, money_note, good=diff < -10) + drag_price(r, rec, cap)
                     + VZ.comps_scatter(r, rec, deals, url_of), False))
    chapters.append(("grades", "How the grades were built",
                     grades_take(r),
                     VZ.grade_breakdown(r) + SM.panel(SMART.get(r.deal_id), esc), False))
    parts = []

    # ---- guarantee
    g25, g50, g75 = fair["gtd_share"]
    gr = rec["gtd_pct_rank"]
    gtd_body = f"""<p><span class="money">{money(r.guaranteed)}</span> was fully guaranteed at signing, <span class="money">{pct(r.gtd_share, 0)}</span> of the <span class="money">{money(r.value)}</span> total. Comparable deals guaranteed <span class="money">{g25:.0f}%</span> to <span class="money">{g75:.0f}%</span> (middle <span class="money">{g50:.0f}%</span>).</p>"""
    if getattr(r, "details_pending", False):
        said = f'<span class="money">{money(r.gtd_reported)}</span> is guaranteed, according to news reports. ' if pd.notna(getattr(r, "gtd_reported", np.nan)) else ""
        gtd_body = f"""<p>{said}The full guarantee at signing isn't reported yet. Comparable deals fully guaranteed <span class="money">{g25:.0f}%</span> to <span class="money">{g75:.0f}%</span> of the total (middle <span class="money">{g50:.0f}%</span>).</p>"""
        gn = "Not graded yet: the full guarantee isn't reported."
    elif gr >= 70:
        gn = "More security than most comparable deals. That's a win for the player's side."
    elif gr <= 30:
        gn = "Less guaranteed money than comparable deals. The team kept its options open."
    else:
        gn = "A normal guarantee for this kind of deal."
    parts.append(clause("Guaranteed money", gtd_body, gn, good=False))
    struct_note = gn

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
    chapters.append(("guarantee", "Guarantee and cash", struct_note, "".join(parts), False))
    parts = []
    exit_note = None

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
        exit_note = out_note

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
    chapters.append(("exit", "Way out and length", (exit_note + " " if exit_note else "") + ln, "".join(parts), False))

    if len(closest):
        n = len(closest)
        chapters.append(("similar", "Players like him, and what they signed",
                         f"The {n} closest in age and production when he signed.", closest_table(r, closest, deals, url_of), False))

    # ---- production
    grp = production.GROUP.get(r.position)
    recipe = ", ".join(f"{production.LABELS[c]} ({int(w * 100)}%)" for c, w, _ in production.RECIPES.get(grp, []))
    played = r.year_signed <= last_season
    prod_html = f"""<section class="panel reveal">
<p>Per-game production percentile at his position, 0 to 100 (regular starters rank 30 to 100). The model priced this deal on <span class="money">{r.prod_pct:.0f}</span>: the last season before signing counts 60% and the one before 40%, each weighted by the share of games he played. Quarterbacks are the exception: their market pays for last season, so it counts 75% and the one before 25%, and a one-year prove-it deal isn't used as a quarterback's last price (Baker Mayfield and Sam Darnold each broke out on one). This costs a little accuracy across all quarterbacks but stops the method from pricing a breakout starter like a backup.{' Seasons after the red line came later and did not affect the grade.' if played else ''}</p>
{VZ.production_timeline(r, table, last_season, all_pro)}
{VZ.since_signed(r, last_season, table)}
{VZ.war_panel(r, last_season)}
<p class="small">What counts for {esc(a_pos(r.position))}: {esc(recipe)}, plus a bonus for All-Pro selections.</p>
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
    comps_html = f"""<section class="panel reveal">
<p>The {len(crow)} closest of {rec['n_comps']} comparable deals. These feed the fair price, so the kind of deal and its length count as well as age and production. "Adjusted" moves each deal to {esc(r.player)}'s production and age and to the {r.year_signed} market.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Team</th><th class="num">Signed</th><th>Type</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">APY</th><th class="num">% cap</th><th class="num">Adjusted</th><th>Closeness</th></tr></thead>
<tbody>{''.join(crow)}</tbody></table></div></section>"""
    chapters.append(("comps", "The deals behind the price", f"The fair range comes from {rec['n_comps']} deals; the closest are here.", comps_html, False))

    calc_html = calc_panel(r, rec, cap)

    links = ""
    if isinstance(r.player_page, str) and r.player_page.startswith("http"):
        links = f'<p class="small">Check the full contract at <a href="{esc(r.player_page)}" rel="noopener">Over The Cap</a>.</p>'

    import cba as CBA
    nkeys = []
    if r.deal_type == "rookie_ext":
        nkeys.append("rookie_ext")
    elif getattr(r, "otc_type", None) == "Extension":
        nkeys.append("extension")
    if getattr(r, "otc_type", None) in ("Franchise", "Transition"):
        nkeys.append("tag")
    nkeys.append("bonus")
    notes = "".join(CBA.note(k) for k in nkeys[:2])
    links += (f'<p class="small"><a href="/compare/?a={url_of.get(r.deal_id, "")}">Compare this deal with another</a> '
              f'&middot; <a href="/cba/">Contract terms from the CBA</a></p>')
    chapters.append(("production", f"Production, before{' and after' if played else ''} he signed",
                     f"Priced on production {r.prod_pct:.0f} of 100 at his position.", prod_html, False))
    chap_html = "".join(chapter(*c) for c in chapters)
    calc_html = calc_html.replace('<details class="panel" id="calculation">', '<details class="panel deep-only" id="calculation">', 1)
    chips = "".join(f'<a href="#ch-{cid}">{t.split(",")[0]}</a>' for cid, t, _, _, _ in chapters)
    chips += '<a class="deep-only" href="#calculation">The calculation</a>'
    head = head.replace("CHAPTER_LINKS", chips).replace("SHARE_BTN", share_card(r, rec, deals, diff, yrs, type_label, closest))
    body = head + notes + chap_html + calc_html + links + '<script src="/static/deal.js" defer></script><script src="/static/share.js" defer></script>'
    desc = f"{r.player}'s {r.year_signed} deal with the {r.team}: {money(r.apy).replace('&ndash;', '')} a year. Player grade {r.player_grade}, team grade {r.team_grade}, {r.verdict}."
    return layout(f"{r.player} {r.year_signed}", body, description=html.unescape(desc),
                  share=f"{r.player}'s {r.year_signed} deal: {r.verdict.capitalize()}")


STEP_LABEL = {"comps": "Weighted middle of the adjusted comps",
              "floor": "Top-of-market floor for a proven star",
              "anchor": "Released: the deal he signed after the cut counts {w}%",
              "prior": "His last contract ({p} of the cap) counts {w}%",
              "smooth": "Smoothed over production 8 points either side",
              "m2": "Second opinion formula ({p}) counts {w}%"}


def calc_panel(r, rec, cap):
    """Show the calculation: every input and intermediate number behind this
    deal's fair range and grades, so a reader can redo it by hand."""
    fair = rec["fair"]
    to_m = lambda p: p * cap / 100
    num = lambda x, f="{:.1f}": "&ndash;" if x is None or (isinstance(x, float) and math.isnan(x)) else f.format(x)
    inputs = [("Position", esc(POS_NAME.get(r.position, r.position))),
              ("Kind of deal", esc(V.TYPE_LABEL.get(r.deal_type, r.deal_type))),
              ("Age at signing", num(r.age)),
              ("Length used for comps", f"{int(r.term)} yr{'s' if r.term != 1 else ''}" if pd.notna(r.term) else "&ndash;"),
              ("Production (per game, last two seasons)", num(getattr(r, "prod_quality", None), "{:.1f}")),
              ("Share of games available", num(getattr(r, "availability", None) and r.availability * 100, "{:.0f}%")),
              ("Injury-history trim applied", "yes" if bool(getattr(r, "injury_flag", False)) and r.prod_pct < (getattr(r, "prod_quality", r.prod_pct) or r.prod_pct) - 0.05 else "no"),
              ("Production used for pricing", num(r.prod_pct)),
              ("Proven star (top-of-market rule)", "yes" if bool(getattr(r, "proven_elite", False)) else "no"),
              ("Last veteran contract", (pct(r.prior_pct) + " of the cap, " + f"{int(r.prior_ago)} league year{'s' if r.prior_ago != 1 else ''} before")
               if pd.notna(getattr(r, "prior_pct", np.nan)) else "none"),
              ("Cut from a veteran deal in the last two years", "yes" if bool(getattr(r, "released_recent", False)) else "no")]
    irows = "".join(f"<tr><td>{k}</td><td class='num'>{v}</td></tr>" for k, v in inputs)
    srows = []
    prev = None
    for key, mid in fair.get("steps", []):
        w = {"anchor": V.ANCHOR_WEIGHT, "prior": fair.get("prior_w"), "m2": V.MODEL2_W}.get(key)
        p = {"prior": fair.get("prior"), "m2": fair.get("m2")}.get(key)
        label = STEP_LABEL.get(key, key).format(w=int(round((w or 0) * 100)), p=pct(p) if p else "")
        chg = "" if prev is None else f"{VZ._nz((mid / prev - 1) * 100):+.1f}%"
        srows.append(f"<tr><td>{label}</td><td class='num'>{pct(mid)}</td><td class='num'>{money(to_m(mid))}</td><td class='num'>{chg}</td></tr>")
        prev = mid
    g = fair.get("growth") or 0.0
    if getattr(r, "details_pending", False):
        structure = "<p>Structure counts as zero until the full guarantee and the yearly pay are reported.</p>"
    else:
        structure = f"""<p class="money">player structure = 0.3 &times; (0.6 &times; {r.gtd_pct_rank:.0f} + 0.4 &times; {r.cash_pct_rank:.0f} &minus; 50) = {r.p_struct:+.1f} &nbsp;&nbsp; team structure = 0.3 &times; (0.5 &times; {100 - r.gtd_pct_rank:.0f} + 0.5 &times; {r.flex_pct_rank:.0f} &minus; 50) = {r.t_struct:+.1f}</p>"""
    return f"""<details class="panel" id="calculation"><summary><h2>Show the calculation</h2></summary>
<p>Every number behind this deal's price and grades, in order. The formulas are in the <a href="/methods/#formulas">technical appendix</a>; the settings are the ones the site runs on today ({SITE_VERSION}).</p>
<h3>Inputs</h3>
<div class="table-wrap"><table><tbody>{irows}</tbody></table></div>
<h3>Comps</h3>
<p>{rec.get('n_comps', 0)} comparable deals, worth <strong>{num(fair.get('n_eff'))}</strong> effective comps{' (a thin market, so the search widened)' if rec.get('widened') else ''}. Fitted pay line: {num((fair.get('slope') or 0) * 100, '{:+.2f}')}% per production point and {num(VZ._nz((fair.get('age_slope') or 0) * 100), '{:+.1f}')}% per year of age. Older comps moved forward {g * 100:+.1f}% a year for market growth at this position. The 15 closest are listed above.</p>
<h3>From comps to the fair middle</h3>
<div class="table-wrap"><table><thead><tr><th>Step</th><th class="num">Middle, % cap</th><th class="num">In {r.year_signed} dollars</th><th class="num">Change</th></tr></thead><tbody>{''.join(srows)}</tbody></table></div>
<p>Fair range {pct(fair['apy_pct_lo'])} to {pct(fair['apy_pct_hi'])} of the cap. Spread s = {fair['spread']:.3f}.</p>
<h3>From price to grades</h3>
<p class="money">z = log({pct(r.apy_pct)} / {pct(fair['apy_pct_mid'])}) / {min(fair['spread'], V.GRADE_MAX_SPREAD):.3f} = {r.money_z:+.2f} &nbsp;&rarr;&nbsp; money = {r.money_score:.1f}</p>
{structure}
<p class="money">player {r.player_score:.1f} ({esc(r.player_grade)}) &nbsp; team {r.team_score:.1f} ({esc(r.team_grade)}) &nbsp; verdict score {r.net:.1f} &rarr; {esc(r.verdict)}</p>
<p class="small">Inputs come from nflverse stats and Over The Cap contract data as of the build date. Spot something wrong? <a href="{REPORT_URL}">Report a data error</a>.</p>
</details>"""


# ------------------------------------------------------------------ boards
def _wv(g, s):
    w = W.get(g, s)
    return -1.0 if w is None else w


def board_rows(g, url_of):
    out = []
    for r in g.itertuples():
        out.append(f"""<tr data-year="{r.year_signed}" data-verdict="{esc(r.verdict)}">
<td data-v="{esc(r.player)}"><a href="{url_of[r.deal_id]}">{esc(r.player)}</a><span class="ph-row">{esc(r.team)}, {r.year_signed}</span><span class="ph-row">{chip(r.verdict)}{close_tag(r)}</span></td>
<td>{esc(r.team)}</td><td class="num">{r.year_signed}</td><td>{esc(V.TYPE_LABEL.get(r.deal_type, ''))}</td>
<td class="num">{r.age:.1f}</td><td class="num">{int(r.years) if pd.notna(r.years) else ''}</td>
<td class="num" data-v="{r.apy:.4f}">{money(r.apy)}<span class="ph-row">{vs_fair(r)} vs fair</span></td><td class="num" data-v="{r.apy_pct:.4f}">{pct(r.apy_pct)}</td>
<td class="num" data-v="{r.fair_apy_pct_mid:.4f}">{pct(r.fair_apy_pct_mid)}</td>
<td class="num" data-v="{r.money_ratio:.4f}">{vs_fair(r)}</td>
<td class="num" data-v="{_wv(r.gsis_id, r.year_signed - 1):.3f}">{W.fmt(W.get(r.gsis_id, r.year_signed - 1))}</td>
<td data-v="{r.player_score:.2f}"><span class="stamp sm"><span class="grade">{esc(r.player_grade)}</span></span></td>
<td data-v="{r.team_score:.2f}"><span class="stamp sm team"><span class="grade">{esc(r.team_grade)}</span></span></td>
<td data-v="{r.player_score - r.team_score:.2f}">{chip(r.verdict)}{close_tag(r)}</td>
<td data-v="{(SMART.get(r.deal_id) or {}).get('smart_pts', 0)}">{SM.chip(SMART.get(r.deal_id))}</td></tr>""")
    return "".join(out)


# On phones the boards show the answer first; this brings back the full table.
COLS_BTN = '<button type="button" class="cols-btn" aria-pressed="false">Show every column</button>'
BOARD_HEAD = """<thead><tr>
<th data-sort="text">Deal</th><th data-sort="text">Team</th><th class="num" data-sort="num">Signed</th><th data-sort="text">Type</th>
<th class="num" data-sort="num">Age</th><th class="num" data-sort="num">Yrs</th><th class="num" data-sort="num">APY</th>
<th class="num" data-sort="num">% cap</th><th class="num" data-sort="num">Fair</th><th class="num" data-sort="num">vs fair</th>
<th class="num" data-sort="num" title="Wins above replacement in the season before he signed">WAR</th>
<th data-sort="num">Player</th><th data-sort="num">Team</th><th data-sort="num">Verdict</th><th data-sort="num" title="Was it a good idea for the team at the time?">Smart move?</th></tr></thead>"""


def board_page(pos, g, url_of):
    years = sorted(g.year_signed.unique(), reverse=True)
    yopts = "".join(f'<option value="{y}">{y}</option>' for y in years)
    vopts = "".join(f'<option>{v}</option>' for _, v in V.VERDICTS)
    body = f"""<p class="kicker">Position board</p>
<h1>{esc(POS_NAME[pos])}</h1>
<p class="lede">{len(g)} graded veteran deals signed {min(years)} to {max(years)}. Click any column to sort. "Fair" is the middle of the fair range as a share of the cap; "vs fair" is how far above or below it he signed. WAR is his <a href="/guide/#war">wins above replacement</a> the season before he signed.</p>
{VZ.board_scatter(g, url_of, POS_NAME[pos].lower())}
<div class="filters">
  <label>Signed <select id="f-year" data-filter="year"><option value="">All years</option>{yopts}</select></label>
  <label>Verdict <select id="f-verdict" data-filter="verdict"><option value="">All verdicts</option>{vopts}</select></label>
  <span class="small" id="f-count"></span>{COLS_BTN}
</div>
<div class="table-wrap"><table class="board b-lead b-deals" id="board">{BOARD_HEAD}<tbody>{board_rows(g.sort_values("apy", ascending=False, kind="stable"), url_of)}</tbody></table></div>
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
<div class="pos-grid">{links}</div>
<p><a class="button" href="/compare/">Compare two deals side by side</a></p>"""
    return layout("Position boards", body, active="/positions/")


# ------------------------------------------------------------------ home
def mini_table(rows, url_of):
    out = []
    for r in rows.itertuples():
        out.append(f"""<tr><td><a href="{url_of[r.deal_id]}">{esc(r.player)}</a><br><span class="small">{esc(r.position)} &middot; {esc(r.team)} &middot; {r.year_signed}</span><span class="ph-row">{chip(r.verdict)}</span></td>
<td class="num">{money(r.apy)}</td><td class="num">{vs_fair(r)}</td>
<td><span class="stamp sm"><span class="grade">{esc(r.player_grade)}</span></span></td><td><span class="stamp sm team"><span class="grade">{esc(r.team_grade)}</span></span></td><td>{chip(r.verdict)}</td></tr>""")
    return f"""<div class="table-wrap"><table class="b-mini"><thead><tr><th>Deal</th><th class="num">APY</th><th class="num">vs fair</th><th>Player</th><th>Team</th><th>Verdict</th></tr></thead><tbody>{''.join(out)}</tbody></table></div>"""


def find_deal(graded, url_of, player, year):
    g = graded[(graded.player == player) & (graded.year_signed == year)]
    return g.iloc[0] if len(g) else None


SIGNING_DATES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "signing_dates.csv")
FIRST_SEEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "first_seen.json")

# Veteran deals with nothing to grade them against. Rookie, minimum, tag and tender prices are set by rule.
UNGRADED = ("THIN", "NO_DATA")


def recent_deals(graded, url_of, ungraded=None, n=10):
    """Newest deals first, with veteran deals we couldn't grade (UNGRADED) in their place by date.
    Each deal's first-seen date is kept in data/first_seen.json; a deal Over The Cap hasn't added
    to its history yet is brand new."""
    import players as PL
    try:
        seen = json.load(open(FIRST_SEEN))
    except (OSError, ValueError):
        seen = {}
    if ungraded is not None:
        ungraded = ungraded[(ungraded.apy >= 2) & (ungraded.year_signed == graded.year_signed.max()) & ungraded.deal_id.isin(PL.PAGE_OF)]
        graded = pd.concat([graded, ungraded]) if len(ungraded) else graded
    today, had = date.today().isoformat(), bool(seen)
    latest = int(graded.year_signed.max())
    # Older ids carried a traded player's two-team code, which Over The Cap
    # sometimes flips; find those by player and league year.
    by_prefix = {}
    for k, v in seen.items():
        pre = "-".join(k.split("-")[:2]) + "-"
        by_prefix[pre] = min(v, by_prefix.get(pre, v))
    keep = {}
    for r in graded.itertuples():
        if r.deal_id in seen:
            keep[r.deal_id] = seen[r.deal_id]
        elif f"{r.otc_id}-{r.year_signed}-" in by_prefix:
            keep[r.deal_id] = by_prefix[f"{r.otc_id}-{r.year_signed}-"]
        elif int(r.year_signed) < latest or not (getattr(r, "is_new", False) or had):
            # A deal from an earlier league year can't be news today.
            keep[r.deal_id] = f"{r.year_signed}-03-01"
        else:
            keep[r.deal_id] = today
    # Keep ids no longer graded too, so a deal that drops out and comes back keeps its date.
    seen = {**seen, **keep}
    try:
        json.dump(dict(sorted(seen.items())), open(FIRST_SEEN, "w"), indent=0)
    except OSError:
        pass
    # Signing dates checked against news reports (data/signing_dates.csv) beat
    # the date a build first saw the deal: Over The Cap's data carries no dates.
    signed = {}
    try:
        sd = pd.read_csv(SIGNING_DATES)
        signed = {(r.player, r.team, int(r.year)): r.date for r in sd.itertuples()}
    except (OSError, ValueError):
        pass
    big = graded[graded.apy >= 2]
    dated = [signed.get((r.player, r.team, int(r.year_signed))) for r in big.itertuples()]
    g = big.assign(seen=[d or seen[i] for d, i in zip(dated, big.deal_id)], signed=[d is not None for d in dated])
    g = g.sort_values(["seen", "apy"], ascending=False).head(n)
    rows = []
    for i, r in enumerate(g.itertuples()):
        when = (date.fromisoformat(r.seen).strftime("%b %-d")) if r.signed or not r.seen.endswith("-03-01") else f"{r.year_signed}"
        yrs = int(r.years) if pd.notna(r.years) else 1
        team = r.team + (f", now {r.team_now}" if isinstance(getattr(r, "team_now", None), str) and r.team_now != r.team else "")
        has_grade = r.deal_id in url_of
        href = url_of[r.deal_id] if has_grade else PL.PAGE_OF[r.deal_id][0]
        note = "" if has_grade else f'<span class="small">{esc(PL.STATUS_NOTE[r.status])}</span>'
        rows.append(f'<a class="deal-row" href="{href}" style="--i:{i}">'
                    f'<span class="dr-main"><b>{esc(r.player)}</b><span class="small">{esc(r.position)} &middot; {esc(team)} &middot; {esc(when)}</span>{note}</span>'
                    f'<span class="dr-money"><b>{money(r.apy)}</b><span class="small">{yrs} yr{"s" if yrs != 1 else ""}</span></span>'
                    + ('<span class="dr-grades" aria-hidden="true"><span>&ndash;</span><span>&ndash;</span></span></a>' if not has_grade else
                    f'<span class="dr-grades"><span><span class="stamp sm" title="Player grade" aria-label="Player grade {esc(r.player_grade)}"><span class="grade">{esc(r.player_grade)}</span></span></span>'
                    f'<span><span class="stamp sm team" title="Team grade" aria-label="Team grade {esc(r.team_grade)}"><span class="grade">{esc(r.team_grade)}</span></span></span></span>'
                    f'<span class="dr-chip">{chip(r.verdict)}</span></a>'))
    return (f'<div class="sec-head"><h2>Newest deals</h2><a href="/positions/">Every contract &rarr;</a></div>'
            f'<div class="newest-cols" aria-hidden="true"><span class="dr-main">Newest first</span><span class="dr-money">Per year</span>'
            f'<span class="dr-grades"><span class="dh-player">Player</span><span class="dh-team">Team</span></span></div>'
            f'<div class="deal-list">{"".join(rows)}</div>')


def home_calls(fa, ny):
    """The most expensive big name under each of three verdicts, on the home page."""
    picks = []
    for key in ("good", "risky", "bad"):
        xs = [x for x in fa or [] if x.get("likely") and x.get("own") and x["own"]["key"] == key]
        if xs:
            picks.append(max(xs, key=lambda x: x["own"]["market"]))
    if not picks:
        return ""
    rows = "".join(
        f'<a class="call-row" href="/free-agents/{x["slug"]}/"><span class="call-who"><b>{esc(x["player"])}</b><span class="small">{esc(x["position"])}, {esc(x["team"])}</span></span>'
        f'<span class="call-pay money"><b>{money(x["own"]["value"])}</b></span><span class="call-market money">{money(x["own"]["market"])}</span>'
        f'<span class="call-chip">{verdict_chip(x["own"])}</span></a>'
        for x in sorted(picks, key=lambda x: -x["own"]["market"]))
    right, no, n = OV.unsigned()
    return f"""<section class="home-calls"><div class="sec-head"><h2>Our calls on {ny} free agents</h2><a href="/free-agents/">All {len(fa)} &rarr;</a></div>
<div class="call-row call-head" aria-hidden="true"><span class="call-who">A year</span><span class="call-pay">We'd pay</span><span class="call-market">Market's guess</span><span class="call-chip">Our call</span></div>
{rows}
<p class="small">Judged this way, before a player signs, we were right on {right * 100:.0f}% of the {n:,} past deals where we took a side. Always saying "won't pay off" would have scored {no * 100:.0f}%. <a href="/guide/#hit-rate">What that means</a>.</p></section>"""


def home(graded, url_of, summary=None, next_year=None, fa=None, ungraded=None):
    latest = int(graded.year_signed.max())
    big = graded[graded.apy >= 5]
    cur = big[big.year_signed == latest]
    steals = cur.sort_values("money_z", kind="stable").head(8)
    over = cur.sort_values("money_z", ascending=False, kind="stable").head(8)
    biggest = graded[graded.year_signed == latest].sort_values("apy", ascending=False, kind="stable").head(10)
    counts = graded.position.value_counts()
    poslinks = "".join(f'<a href="/positions/{slug(p)}/">{esc(n)}<span>{counts.get(p, 0)}</span></a>'
                       for p, n in POSITIONS if counts.get(p, 0))
    import teams as TM
    teams = "".join(f'<a href="/teams/{slug(n)}/"><small>{esc(TM.CITY[n])}</small>{esc(n)}</a>' for n in sorted(TM.CITY, key=lambda n: TM.CITY[n] + n))
    famous = []
    for p, y, why in [("Dak Prescott", 2024, "The record-setting quarterback deal"), ("Brock Purdy", 2025, "From last pick in the draft to a big extension"),
                      ("Lamar Jackson", 2023, "Negotiated without an agent")]:
        d = find_deal(graded, url_of, p, y)
        if d is not None and d.deal_id in url_of:
            famous.append(f'<a class="path" href="{url_of[d.deal_id]}"><span class="who">{y} &middot; {esc(d.team)}</span><h3>{esc(p)}</h3>'
                          f'<p>{esc(why)}. {chip(d.verdict)}</p></a>')
    ny = next_year or latest + 1
    import updates as UP
    ex = find_deal(graded, url_of, "Dak Prescott", 2024)
    first = int(graded.year_signed.min())
    up = UP.section({"graded_from": first, "ny": ny, "has_history": first < 2022,
                     "has_team_now": "team_now" in graded.columns,
                     "deal": url_of[ex.deal_id] if ex is not None and ex.deal_id in url_of else "/positions/"})
    starts = f"""<div class="starts">
  <a href="/guide/"><span class="who">New here?</span><b>Start here</b><span>How to read a grade in three minutes.</span></a>
  <a href="/free-agents/"><span class="who">Following free agency?</span><b>The {ny} class</b><span>What each free agent should get.</span></a>
  <a href="/teams/"><span class="who">Rooting for a team?</span><b>Your team's books</b><span>Who to keep, cut, re-sign or tag.</span></a>
  <a href="/builder/"><span class="who">Got a deal in mind?</span><b>Build a deal</b><span>Price any player from his comps.</span></a>
  <a href="/arena/"><span class="who">Want practice?</span><b>Negotiation Game</b><span>Negotiate a real contract.</span></a>
  <a href="/agents/"><span class="who">Representing a player?</span><b>Agent tools</b><span>Briefs, timing and CBA terms.</span></a>
</div>"""
    how = f"""<div class="how how-col">
  <div><b>1. The verdict</b>Who got the better price on signing day. {chip("PLAYER-FRIENDLY")} means the player got more than comparable players; {chip("TEAM-FRIENDLY")} means the team paid less. {chip("FAIR")} is market money. It's about the price, not how good the player is.</div>
  <div><b>2. Two stamps</b>A letter grade, A+ to F, for each side: <span class="stamp sm"><span class="grade">B+</span></span> for the player, <span class="stamp sm team"><span class="grade">C</span></span> for the team. Money counts most; guarantees, cash timing and length count too.</div>
  <div><b>3. Wins</b>Each deal shows the wins above replacement (WAR) it pays for, and how many the player has given since he signed.</div>
</div>
<p class="small">Blue &#9650; leans to the player, gray &#9679; is fair, copper &#9660; leans to the team. <a href="/guide/">The full three-minute guide</a>.</p>"""
    # What's new keeps "Also changed" and "Coming soon" one small click away.
    subs = [("new-features", "New", up["new"]), ("also-changed", "Also changed", up["also"]), ("coming-soon", "Coming soon", up["soon"])]
    news = (f'<div class="subtabs" role="tablist" aria-label="What\'s new">'
            + "".join(f'<button type="button" role="tab" data-sub="{i}" aria-selected="{"true" if k == 0 else "false"}">{esc(l)}</button>'
                      for k, (i, l, _) in enumerate(subs))
            + '</div>' + "".join(f'<div class="subpanel" id="{i}" data-label="{esc(l)}">{h}</div>' for i, l, h in subs))
    tabs_items = [("where-to-start", "Where to start", starts), ("whats-new", "What's new", news),
                  ("read-a-grade", "Reading a grade", how), ("by-the-numbers", "By the numbers", home_kpis(graded, summary))]
    tnav = "".join(f'<a role="tab" href="#{i}" data-tab="{i}"{" aria-selected=\"true\"" if k == 0 else ""}>{esc(l)}</a>' for k, (i, l, _) in enumerate(tabs_items))
    tpan = "".join(f'<section class="tabpanel" id="{i}" role="tabpanel" data-label="{esc(l)}">{h}</section>' for i, l, h in tabs_items)
    body = f"""<div class="hero">
<p class="kicker as-is">Football contracts, graded from both sides of the table</p>
<h1>Every contract has two sides.</h1>
<p class="lede">We grade every veteran deal twice, for the player and for the team. For free agents, we name our own price before anyone signs.</p>
<div class="hero-acts"><button type="button" class="hero-find" data-find>{_svg("search")}<span>Look up a player, team or term</span><kbd>/</kbd></button>
<a class="button" href="/free-agents/">The {ny} free agents, priced</a></div>
</div>
<div class="home-split">
  <div class="home-tabs"><nav class="tabs" role="tablist" aria-label="Fair Catch news and guides">{tnav}</nav><div class="tabpanels" data-default="where-to-start">{tpan}</div>{home_calls(fa, ny)}</div>
  <aside class="home-deals">{recent_deals(graded, url_of, ungraded)}</aside>
</div>
<script src="/static/tabs.js" defer></script>
<div class="sec-head"><h2>Pick your team</h2><a href="/teams/">All 32, ranked &rarr;</a></div>
<div class="team-grid-home">{teams}</div>
<h2>Try a famous deal</h2>
<div class="paths">{''.join(famous)}</div>
{VZ.market_map(big[big.year_signed >= latest - 1], url_of, f"{latest - 1} and {latest}")}
<h2>The biggest deals of {latest}</h2>
{mini_table(biggest, url_of)}
<div class="grid-2">
  <div><h2>{latest}'s best buys</h2>{mini_table(steals, url_of)}</div>
  <div><h2>{latest}'s priciest</h2>{mini_table(over, url_of)}</div>
</div>
<h2>Every contract, by position</h2>
<div class="pos-grid">{poslinks}</div>
<p class="opinion">Grades are opinion and analysis, judged at signing. Deals of $5M a year and up are shown in the lists above.</p>
<button type="button" class="more-cue" id="more-cue" aria-label="Scroll to see more"><span>More below</span><i aria-hidden="true">&darr;</i></button>"""
    return layout(SITE_NAME, body, active="/")


def guide_page(graded, url_of, meta):
    import war as Wm
    ly = meta["last_season"]
    full = ly if Wm.STATE["games"].get(ly, 17) >= 16 else ly - 1
    lead = sorted([(w, g) for (g, s), w in Wm.STATE["war"].items() if s == full], reverse=True)[:1]
    price = Wm.win_price_m(full)
    ex = find_deal(graded, url_of, "Dak Prescott", 2024)
    ex_link = f'<a href="{url_of[ex.deal_id]}">Dak Prescott\'s 2024 deal</a>' if ex is not None else "any deal page"
    body = f"""<p class="kicker">Start here</p>
<h1>How to use Fair Catch</h1>
<p class="lede">Fair Catch answers one question about veteran NFL contracts signed since {V.GRADED_FROM}: was it a fair deal, and for whom? Here's how to read it in a few minutes.</p>
<p class="small">What's graded: rookie extensions, free agent signings and re-signings. Rookie-scale deals, franchise and transition tags, restricted free agent tenders and deals near the veteran minimum aren't, because there's nothing negotiated to grade. <a href="/methods/#scope">Full rules</a>.</p>
<section class="panel"><h2>Three ways in</h2>
<ol class="steps">
<li><strong>Look up a player.</strong> Type a name in the search box at the top. Every graded deal has its own page; every upcoming free agent has a projection.</li>
<li><strong>Pick your team.</strong> <a href="/teams/">Teams</a> shows how each roster is built, what it's worth in wins, and who to keep, cut, re-sign or tag this offseason.</li>
<li><strong>Price a deal yourself.</strong> The <a href="/builder/">deal builder</a> takes a position, age and production and gives you a smart, fair and strong-ask deal.</li>
</ol></section>
<section class="panel"><h2>Reading a contract page</h2>
<p>Open {ex_link} and read it top to bottom:</p>
<ol class="steps">
<li><strong>The stamps.</strong> Two letter grades, one for the player and one for the team, plus a verdict from {chip("BARGAIN")} to {chip("OVERPAID")}.</li>
<li><strong>The money.</strong> His pay a year (APY) as a share of that year's salary cap, against the fair range from comparable deals.</li>
<li><strong>The structure.</strong> How much is guaranteed, how fast the cash comes, and when the team can get out.</li>
<li><strong>Production and wins.</strong> How he played before and after he signed, and his WAR against the wins the deal pays for.</li>
<li><strong>The comps.</strong> The actual deals the price came from, so you can check the work.</li>
</ol></section>
<section class="panel" id="our-verdict"><h2>Our verdict on free agents</h2>
<p>Before a player signs, we name what <strong>we'd pay</strong> him a year. It comes from his play, his age, the games he's missed, and how much of their price past players like him gave back. Then we compare it with the market's guess and say whether that price is a good one.</p>
{hit_rates()}</section>
<section class="panel"><h2>Reading a free agent page</h2>
<p>Each <a href="/free-agents/">free agent</a> gets prices before he signs: what a fair deal looks like to re-sign with his team, on the open market, and on the franchise tag. Each price comes as zones, from a steal for the team to an overpay, with a <strong>smart deal</strong> (the model's target for the team) and a <strong>strong ask</strong> (the model's opening number for his side). Both are starting points from comparable deals, not advice: they can't see medicals, scheme, cap plans or what either side wants most.</p></section>
<section class="panel"><h2>Reading a team page</h2>
<p>Five tabs: <strong>Overview</strong> (the team's direction and its wins above replacement), <strong>Roster &amp; cap</strong> (where the money goes, and how that compares with teams that reached the final four), <strong>Free agents</strong> (who's up in the next three classes, with fair prices and tag costs), <strong>Offseason</strong> (cut or keep) and <strong>History</strong> (results and their best and worst deals). Pick an earlier season at the top to see how that roster was built.</p></section>
<section class="panel no-gloss" id="glossary"><h2>Words you'll see</h2><p class="small">Every term, A to Z, is in the <a href="/glossary/">glossary</a>.</p>
<dl class="glossary">
<dt id="apy">APY</dt><dd>Average per year: the total value divided by the years. Fair Catch compares APY as a share of the salary cap, so a 2019 deal and a 2026 deal are on the same scale.</dd>
<dt id="cap">Salary cap</dt><dd>The most a team can spend on its players in a season (${V.CAP[max(V.CAP)]:.1f}M in {max(V.CAP)}).</dd>
<dt id="guarantee">Guarantee</dt><dd>Money he gets even if he's cut. Fair Catch uses the full guarantee at signing, the part that's truly locked in.</dd>
<dt id="cap-hit">Cap hit</dt><dd>What a player counts against the cap in one season: his salary plus his share of any signing bonus, which is spread over the deal.</dd>
<dt id="dead-money">Dead money</dt><dd>Cap space charged for a player who's no longer on the team: bonus money already paid plus salary that was guaranteed.</dd>
<dt id="june-1">June 1 release</dt><dd>A release after June 1 (or designated as one) splits the dead money over this year and next, so it saves more cap now.</dd>
<dt id="franchise-tag">Franchise tag</dt><dd>A one-year salary a team can use to keep one of its own free agents, set by the top salaries at his position. <a href="/free-agents/#franchise-tag">How it works and when it makes sense</a>.</dd>
<dt id="production">Production</dt><dd>How well he played per game, as a percentile among players at his position, 0 to 100. Built from the stats that matter for each position, plus All-Pro selections. Regular starters rank about 30 to 100. A deal is priced on his last two seasons (60% the latest, 40% the one before, each weighted by games played); if one was cut short by injury, the season before counts too.
<details><summary>What counts at each position</summary><div class="table-wrap"><table><tbody>{"".join(f"<tr><td>{esc(g)}</td><td>{esc(', '.join(production.LABELS[c] + ' ' + str(int(w * 100)) + '%' for c, w, _ in rec))}</td></tr>" for g, rec in production.RECIPES.items())}</tbody></table></div>
<p class="small">Offensive linemen have no good public stats, so their production leans on snaps, penalties and All-Pro picks. That's the weakest spot in the method.</p></details></dd>
<dt id="comps">Comps</dt><dd>Comparable deals: same position, similar age and production, same kind of deal, signed in the last four league years. Closer comps count more.</dd>
<dt id="war">WAR (wins above replacement)</dt><dd>How many wins a player added over a fill-in a team could sign for the minimum. Football has no box score for a guard's wins, so Fair Catch puts every position on one scale using the market: what teams pay for each level of production at each position. A team of fill-ins wins about 3 games in 17, so the whole league's WAR adds up to about 176 a season. In {full} a win above replacement cost about {money(price)}; the top player was worth about {lead[0][0]:.1f} WAR. Most good starters are worth 0.3 to 1 WAR; top quarterbacks 1.5 to 2. Because it's built from pay, it's a market-implied number: it shows positions the way the market values them, not a count of wins a player directly caused.</dd>
<dt id="scarcity">Scarcity premium</dt><dd>The best few free agents at a position sign for more than comparable deals suggest, because every team with cap space bids on them. Fair Catch measures it on past classes and adds it to their open-market price.</dd>
<dt id="verdicts">The verdicts</dt><dd>{chip("BARGAIN")} far under the market price, {chip("TEAM-FRIENDLY")} priced in the team's favor, {chip("FAIR")} market money, {chip("PLAYER-FRIENDLY")} priced in the player's favor, {chip("OVERPAID")} far over the market price. Verdicts compare the price with Fair Catch's estimate from comparable deals on signing day. They aren't a judgment of how good the player is, or of how he turned out; the <a href="/track-record/">track record</a> shows how each deal held up.</dd>
<dt id="grades">Letter grades</dt><dd>A+ to F for each side. The money counts most; the guarantee, how fast the cash comes and the length move it up or down.</dd>
</dl></section>
<p>Want every number behind it? Read <a href="/methods/">How it works</a>, the <a href="/track-record/">track record</a>, and the <a href="/cba/">contract terms from the CBA</a>.</p>
"""
    return layout("Start here", body, active="/guide/", description="How to read Fair Catch: grades, free agent prices, team pages, WAR and the words agents use.")


def home_kpis(graded, summary):
    items = [(len(graded), "int", f"{len(graded):,}", f"veteran contracts graded, signed {int(graded.year_signed.min())} on"),
             (graded.position.nunique(), "int", str(graded.position.nunique()), "positions, QB to long snapper")]
    if summary:
        pr = summary["price"]
        items += [(round(pr["median_abs_err"] * 100), "pct", f"{pr['median_abs_err'] * 100:.0f}%",
                   f"typical miss pricing {pr['n']:,} deals signed 2019 on, before they signed"),
                  (round(pr["baseline_median_abs_err"] * 100), "pct", f"{pr['baseline_median_abs_err'] * 100:.0f}%",
                   "typical miss using the position average")]
    k = VZ.kpis(items)
    more = ('<p class="small">Typical miss: half of the deals signed within this much of Fair Catch\'s fair middle (as a share of the cap), and half missed by more. It measures how well we predict what teams pay, not whether they paid the right price. '
            'The test reprices each deal using only contracts from earlier league years; the settings were picked on 2019 to 2022 deals, so 2023 on is a clean test. '
            '<a href="/track-record/#definitions">How it\'s measured</a> and every call against what happened next.</p>') if summary else ""
    return k + more


# ------------------------------------------------------------------ track record
def _release_line(held):
    cut = {x["verdict"]: x["cut_early"] for x in held}
    lo = [cut[v] for v in ("OVERPAID", "PLAYER-FRIENDLY") if v in cut]
    hi = [cut[v] for v in ("TEAM-FRIENDLY", "BARGAIN") if v in cut]
    if not lo or not hi:
        return ""
    return (f"Players on deals stamped overpaid or player-friendly were cut early less often ({min(lo) * 100:.0f} to {max(lo) * 100:.0f}%) "
            f"than players on team-friendly deals and bargains ({min(hi) * 100:.0f} to {max(hi) * 100:.0f}%): a big contract also buys a longer leash.")


def _honest_line(pr):
    bits = []
    if pr.get("late_n"):
        bits.append(f"On the {pr['late_n']:,} deals signed from {backtest.HOLDOUT_FROM} on, the typical miss was {pr['late_median_abs_err'] * 100:.0f}%.")
    if pr.get("prior_n"):
        bits.append(f"Against a tougher yardstick, his own last contract as a share of the cap, Fair Catch missed by {pr['prior_ours'] * 100:.0f}% and the last contract by {pr['prior_base'] * 100:.0f}% (the {pr['prior_n']:,} deals where he had one).")
    return ("<p class=\"small\"><strong>A fair warning about these numbers.</strong> Fair Catch's settings were picked by testing on the deals signed 2019 to 2022, which flatters those years a little; deals from 2023 on are a clean test (<a href=\"#held-out\">the held-out test</a>). "
            + " ".join(bits) + "</p>") if bits else ""


def _definitions(pr):
    return f"""<details class="defs" id="definitions"><summary>What these numbers mean</summary>
<dl class="glossary">
<dt>The sample</dt><dd>{pr['n']:,} veteran deals signed from 2019 on that Fair Catch would grade (no rookie-scale deals, tags, tenders or near-minimum deals). Each is priced using only contracts from earlier league years. The grades on contract pages cover a smaller set, deals signed from {V.GRADED_FROM} on, and can use comps from the same league year.</dd>
<dt>Miss</dt><dd>How far what he signed for (APY as a share of that year's cap) landed from Fair Catch's fair middle, measured as a ratio so that signing for double and for half count as the same size of miss. Example: a fair middle of 5% of the cap and a deal at 6% is a 20% miss; a deal at 4.17% is also a 20% miss.</dd>
<dt>Typical miss</dt><dd>The median miss: half of the deals landed closer than this, half further away. A small miss means we predicted the market well. It doesn't prove the contract was fair, because the whole market can pay a position too much or too little.</dd>
<dt>Called within 20%</dt><dd>The share of deals that signed between the fair middle divided by 1.2 and the fair middle times 1.2.</dd>
<dt>Position average</dt><dd>The simple alternative Fair Catch is tested against: the median deal at his position over the four previous league years, as a share of the cap. Same sample, same measures.</dd>
<dt>Earned</dt><dd>What he was paid under the deal as a share of its listed total, from Over The Cap. It can top 100% when incentives paid out, or when the listed total counts only an extension's new money while the pay counts every year he played under it.</dd>
</dl></details>"""


def _price_test(pr, bt):
    """What the typical miss means in dollars, and what it doesn't prove."""
    m = pr["median_abs_err"]
    open_ = np.log(bt.apy_pct / bt.fair_mid_open).abs().dropna() if "fair_mid_open" in bt else []
    fa = (f" For free agents it's much wider: {np.expm1(open_.median()) * 100:.0f}% on {len(open_):,} signings when we price them before the contract length is known."
          if len(open_) else "")
    return f"""<section class="panel" id="price-test"><h2>How far off our prices are</h2>
<p>Our typical miss is <strong>{m * 100:.0f}%</strong> across {pr['n']:,} deals. If we say <span class="money">$10M</span> a year, about half of players sign between <span class="money">{money(10 / (1 + m))}</span> and <span class="money">{money(10 * (1 + m))}</span>, and half land outside that.{fa}</p>
<p><strong>What this doesn't show.</strong> It measures how well we predict what teams pay. It doesn't prove a contract was fair, because the whole market can pay a position too much or too little. Whether past deals paid off is a separate test: <a href="/guide/#hit-rate">how often our verdicts are right</a>.</p></section>"""


def holdout_section():
    """The locked, held-out test from pipeline/holdout.py (data/holdout.json)."""
    path = os.path.join(os.path.dirname(__file__), "..", "data", "holdout.json")
    if not os.path.exists(path):
        return ""
    h = json.load(open(path))
    s, l = h["site_result"], h["locked_result"]
    d0, d1 = h["dev_years"]
    t0, t1 = h["test_years"]
    adopted = h["site"] == h["locked"]
    row = lambda name, r: (f"<tr><td>{name}</td><td class='num'>{r['dev'] * 100:.1f}%</td>"
                           f"<td class='num'><strong>{r['test'] * 100:.1f}%</strong></td><td class='num'>{r['test_within20'] * 100:.0f}%</td></tr>")
    rows = row(f"Picked on {d0}&ndash;{d1} only, then frozen" + (" (what the site uses now)" if adopted else ""), l)
    if not adopted:
        rows += row("The site's settings (tuned on every year)", s)
    if "previous" in h:
        rows += row("The site's earlier settings (tuned on every year)", h["previous_result"])
    ref = h.get("previous_result") if adopted else s
    read = ""
    if ref:
        gap = (l["test"] - ref["test"]) * 100
        if gap < -0.5:
            read = (f"On the held-out years the frozen settings missed {-gap:.1f} points less than the settings tuned on every year, so that tuning wasn't flattering the headline"
                    + (", and the site switched to the frozen settings in December 2026." if adopted else "."))
        elif gap > 0.5:
            read = f"On the held-out years the frozen settings missed {gap:.1f} points more: roughly how much tuning on every year flatters the headline."
        else:
            read = "On the held-out years the frozen settings missed about as much as the settings tuned on every year."
    return f"""<section class="panel reveal" id="held-out">
<h2>The held-out test</h2>
<p>Settings tuned on the same deals they're scored on can look better than they are. So Fair Catch's main settings ({len(h['grid'])} of them, from recency to the second-opinion weight) were picked again using only deals signed {d0} to {d1}, then frozen and scored on the {l['n_test']:,} deals signed {t0} to {t1}, which the search never saw. Each deal is still priced using only contracts from earlier league years.</p>
<div class="table-wrap"><table><thead><tr><th>Settings</th><th class="num">Typical miss, {d0}&ndash;{d1} (picked on)</th><th class="num">Typical miss, {t0}&ndash;{t1} (held out)</th><th class="num">Within 20%, held out</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>{read} The {t0}&ndash;{t1} figures are a clean test of the frozen settings; the {d0}&ndash;{d1} figures are where they were picked. Run {h['run']}, method {esc(h['method'])}; the code is <code>pipeline/holdout.py</code>.</p>
</section>"""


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
    h = bt[bt.year_signed.isin(list(backtest.HELD_UP_YEARS)) & (bt.apy >= 15)].sort_values("apy", ascending=False, kind="stable").head(80)
    status_word = {"Active": "Active", "Terminated": "Released", "June 1 Terminated": "Released",
                   "Expired": "Ran out", "Traded": "Traded"}
    prow = []
    for r in h.itertuples():
        name = f'<a href="{url_of[r.deal_id]}">{esc(r.player)}</a>' if r.deal_id in url_of else esc(r.player)
        earned = r.percent_earned * 100 if pd.notna(r.percent_earned) else float("nan")
        prow.append(f"""<tr data-verdict="{esc(r.verdict)}"><td data-v="{esc(r.player)}">{name}<br><span class="small">{esc(r.position)} &middot; {esc(r.team)}<span class="ph-row">signed {r.year_signed}, {esc(status_word.get(r.status, r.status or '')).lower()}</span></span><span class="ph-row">{chip(r.verdict)}</span></td>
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
{_price_test(pr, bt)}
{_definitions(pr)}
{_honest_line(pr)}
{holdout_section()}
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
<p><strong>What this shows, plainly.</strong> Deals stamped OVERPAID went to players whose box-score production was modest, and those players often played better after signing than before. Deals stamped BARGAIN went to players coming off strong numbers who often slipped after signing. Teams know things box scores don't, like the tape, the medical file and the scheme fit, and the market price carries that information. So read a grade as "what the numbers say this deal should cost," not as a prediction of how he'll play. {_release_line(held)}</p>
</section>
<section class="panel reveal">
<h2>The big deals, then and now</h2>
<p>Every deal of $15M a year or more signed 2019 to 2024: the fair price Fair Catch would have set before he signed, the verdict, and what happened. Click a column to sort.</p>
<div class="filters"><label>Verdict <select data-filter="verdict"><option value="">All verdicts</option>{vopts}</select></label><span class="small" id="f-count"></span>{COLS_BTN}</div>
<div class="table-wrap"><table class="board b-lead b-track" id="board" data-default="2" data-noun="deals"><thead><tr>
<th data-sort="text">Player</th><th class="num" data-sort="num">Signed</th><th class="num" data-sort="num">APY</th><th class="num" data-sort="num">Fair (% cap)</th><th data-sort="num">Verdict</th>
<th class="num" data-sort="num">Prod. before</th><th class="num" data-sort="num">Prod. after</th><th data-sort="text">Status</th><th class="num" data-sort="num">Earned</th></tr></thead>
<tbody>{''.join(prow)}</tbody></table></div>
<p class="small">Production after: per-game production in the first two seasons of the deal, weighted by games played (0 if he didn't play). Status and money earned from Over The Cap; Earned is pay received as a share of the deal's listed total, and can top 100% (see <a href="#definitions">what these numbers mean</a>). Grades shown here use only earlier deals as comps, so they can differ slightly from the grade on the contract page, which uses comps from the same league year too.</p>
</section>
<p class="opinion">Grades and fair prices are opinion and analysis.</p>
<script src="/static/board.js" defer></script>"""
    return layout("Track record", body, active="/track-record/",
                  description="How Fair Catch's fair prices compare with real contracts, and how its calls held up.")


# ------------------------------------------------------------------ builder
def cap_note(meta):
    """How next year's dollars are figured, for the small print."""
    ny, cap = meta["next_year"], meta["cap_guess"]
    if ny in V.CAP:
        return f"the {ny} cap (${cap:.1f}M)"
    if ny in V.CAP_ESTIMATE:
        return f'an expected {ny} cap of ${cap:.0f}M (<a href="{V.CAP_ESTIMATE_SOURCE}" rel="noopener">what teams are planning on</a>)'
    return f"an estimated {ny} cap of ${cap:.0f}M"


def cap_projection(first, n=4):
    """League years from `first` on, with an estimated cap for each (see V.cap_for)."""
    return {y: V.cap_for(y) for y in range(first, first + n)}, V.cap_growth()


def builder_page(meta):
    ny = meta["next_year"]
    proj, rate = cap_projection(ny)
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
  <div><label for="b-prod">Production percentile</label><input type="number" id="b-prod" min="0" max="100" step="0.1" value="80"></div>
  <div><label for="b-type">Kind of deal</label><select id="b-type"><option value="rookie_ext">Rookie extension</option><option value="re_sign" selected>Re-sign / extension</option><option value="free_agent">Free agent</option></select></div>
  <div><label for="b-role">Role on the team</label><select id="b-role"><option value="any">Any</option><option value="starter" selected>Starter</option><option value="rotation">Rotation player</option><option value="backup">Backup</option></select></div>
  <div><label for="b-len">Contract length</label><select id="b-len"><option value="0" selected>Any length</option><option value="1">1 year</option><option value="2">2 years</option><option value="3">3 years</option><option value="4">4 years</option><option value="5">5+ years</option></select></div>
  <div><label for="b-dir">Team direction</label><select id="b-dir"><option value="contend">Contending now</option><option value="middle" selected>In the middle</option><option value="rebuild">Rebuilding</option></select></div>
  <div><label for="b-year">Signing league year</label><select id="b-year" data-market="{ny}" data-caps='{json.dumps({y: round(c, 1) for y, c in proj.items()})}'>{"".join(f'<option value="{y}"{" selected" if y == ny else ""}>{y} ({f"cap ${c:.1f}M" if y in V.CAP else f"est. ${c:.0f}M"})</option>' for y, c in proj.items())}</select></div>
  <div><label for="b-cap">Cap that year ($M)</label><input type="number" id="b-cap" step="0.1" value="{proj[ny]:.1f}"></div>
  <div><button type="submit">Find the fair deal</button></div>
</form>
<p class="small">More tools: <a href="/tools/">rookie scale, tag or long-term, restructure and incentive calculators</a>.</p>
<p class="small" id="b-help">Role leans the comps toward players in the same kind of role (starters are compared mostly with starters). Contract length leans them toward deals of the same length: a one-year deal pays less per year than a long one. Team direction doesn't change what's fair; it changes the smart deal: a contender should keep it short, a rebuilding team should only go long for a young player. Production percentile: 30 is a fringe starter, 60 a solid starter, 80 a Pro Bowl-level season, 95+ one of the very best at the position. Picking a player fills it in from his last two seasons.</p>
</div>
<div id="b-result"></div>
<p class="small">Caps from {ny} on aren't set yet. {ny} uses {cap_note(meta)}; later years grow {100 * rate:.1f}% a year, the cap's average since {min(V.CAP)}. Type your own if you have a better projection. The price is a share of the cap set by today's market, so a later signing year changes the dollars, not the share. Player production uses seasons through {meta['last_season']}{', which is still in progress' if meta['in_progress'] else ''}.</p>
<p class="opinion">A fair range is opinion and analysis, not a prediction.</p>
<script src="/static/builder.js" defer></script>"""
    return layout("Deal builder", body, active="/builder/",
                  description="Build a fair contract from comparable deals: APY, guarantee and length.")


def graded_csv(graded, url_of):
    """Every graded deal with its inputs, fair range and grades, for outside checking."""
    cols = {"player": "player", "position": "position", "team": "team", "year_signed": "year_signed",
            "deal_type": "kind", "years": "years", "apy": "apy_m", "apy_pct": "apy_pct_cap", "guaranteed": "full_gtd_m",
            "age": "age", "prod_quality": "production_per_game", "availability": "availability", "prod_pct": "production_used",
            "prior_pct": "last_contract_pct_cap", "n_comps": "n_comps", "fair_n_eff": "effective_comps",
            "fair_apy_pct_lo": "fair_lo_pct_cap", "fair_apy_pct_mid": "fair_mid_pct_cap", "fair_apy_pct_hi": "fair_hi_pct_cap",
            "fair_spread": "spread", "money_z": "money_z", "money_score": "money_score", "gtd_pct_rank": "gtd_rank",
            "cash_pct_rank": "cash_rank", "flex_pct_rank": "exit_rank", "p_struct": "player_structure", "t_struct": "team_structure",
            "player_score": "player_score", "team_score": "team_score", "player_grade": "player_grade",
            "team_grade": "team_grade", "net": "verdict_score", "verdict": "verdict"}
    d = graded[[c for c in cols if c in graded]].rename(columns=cols).copy()
    d.insert(0, "method", V.METHOD_VERSION)
    d["url"] = [("https://fair-catch.5models.workers.dev" + url_of.get(i, "")) for i in graded.deal_id]
    return d.round(4).to_csv(index=False)


def changes_page():
    rows = "".join(f"<tr><td>{d}</td><td>{esc(v)}</td><td>{esc(k)}</td><td>{esc(t)}</td></tr>" for d, v, k, t in CHANGES)
    body = f"""<p class="kicker">Change log</p>
<h1>What's changed</h1>
<p class="lede">Every change that moves published prices or grades: data corrections, method changes and new disclosures. Prices and grades are always recomputed from the current method and data; this page is the record of when and why they moved.</p>
<div class="table-wrap"><table><thead><tr><th>Date</th><th>Method</th><th>Kind</th><th>What changed</th></tr></thead><tbody>{rows}</tbody></table></div>
<p>Found a wrong contract, team or stat? <a href="{REPORT_URL}">Report a data error</a> (needs a free GitHub account). Disagreeing with a grade is fine too, but the fix goes into the method for every deal, not into one grade.</p>"""
    return layout("What's changed", body, description="Fair Catch's change log: data corrections and method changes.")


# ------------------------------------------------------------------ methods
def technical_appendix():
    """Every formula behind a fair price and a grade, with the live settings,
    so the method can be rebuilt from this page alone."""
    apb = production.ALL_PRO_BONUS
    names = {"default": "Every other position", "OL": "Offensive line", "LS": "Long snapper", "K": "Kicker",
             "P": "Punter", "FB": "Fullback"}
    ap_rows = "".join(f"<tr><td>{names.get(k, k)}</td><td class='num'>+{v[1]:.2f}</td><td class='num'>+{v[2]:.2f}</td></tr>"
                      for k, v in apb.items())
    sm = ", ".join(f"{d:+d}" for d, _ in V.SMOOTH)
    smw = ", ".join(str(int(w)) for _, w in V.SMOOTH)
    verd = "; ".join(f"{v} at {c} or more" for c, v in V.VERDICTS[:-1]) + f"; {V.VERDICTS[-1][1]} below {V.VERDICTS[-2][0]}"
    return f"""<h2 id="formulas">Technical appendix: the exact formulas</h2>
<p>Everything above in symbols, with the settings the site runs on today. Logs are natural logs; APY is always a share of that year's cap.</p>
<details open><summary><strong>All-Pro bonus</strong></summary>
<p>Each ingredient is ranked within the position and season (0 to 1), the ranks are blended with the weights in section 3, and an All-Pro selection adds this to the blend before the final ranking. Picks are matched by name within his position group for that season; if two players there share a name, the more productive one gets it. A player named to both teams counts the larger bonus.</p>
<div class="table-wrap" style="max-width:420px"><table><thead><tr><th>Group</th><th class="num">1st team</th><th class="num">2nd team</th></tr></thead><tbody>{ap_rows}</tbody></table></div>
<p>Regulars (players who cleared the position's playing-time cut) are then ranked among themselves onto 30 to 100, everyone else onto 0 to 30.</p></details>
<details open><summary><strong>Comp weights</strong></summary>
<p>For a comp with age gap &Delta;a, production gap &Delta;p, league-year gap &Delta;y and length gap &Delta;t:</p>
<p class="money">w = position &times; exp(&minus;&frac12;(&Delta;a / 2.5)&sup2;) &times; exp(&minus;&frac12;(&Delta;p / {V.PROD_BW})&sup2;) &times; kind &times; {V.RECENCY}<sup>&Delta;y</sup> &times; {V.LEN_DECAY}<sup>|&Delta;t|</sup> &times; draft &times; role</p>
<p>So one bandwidth apart (2.5 years, or {V.PROD_BW} points) is exp(&minus;&frac12;) = 61%, two apart 14%. Position: 1 for the same spot, 0.5 for the sibling (LT/RT, LG/RG). Kind: 1 for the same kind of deal, 0.4 between free agent and re-sign, 0.15 between a rookie extension and anything else. Draft (rookie extensions): same band 1, one band away 0.5, two 0.25; first market deals: same band 1, one band 0.6, two 0.35, veterans' later deals {V.FIRST_DEAL_W}. Role (quarterbacks only): {V.STARTER_W} when one started {int(V.STARTER_CUT * 100)}%+ of last season's games and the other didn't. Comps under 0.01 are dropped.</p>
<p><strong>Effective comps</strong> n<sub>eff</sub> = (&Sigma;w)&sup2; / &Sigma;w&sup2;: ten equal comps count 10; one comp carrying almost all the weight counts about 1. Under {V.THIN_N:.0f} widens the search as section 4 says.</p></details>
<details open><summary><strong>Fair range</strong></summary>
<ol>
<li>Each comp's log APY is moved to today's market: + &Delta;y &times; log(1 + g), with g the position's growth rate (fit on the top five deals of each of the last eight league years, kept within &plusmn;3%).</li>
<li>With n<sub>eff</sub> 6 or more, a weighted least-squares line of log APY on production and age gives slopes b<sub>p</sub> (kept within 0 to {V.MAX_SLOPE}) and b<sub>a</sub> (kept within &minus;{V.MAX_AGE_SLOPE} to 0). Each comp moves by b<sub>p</sub>(his production &minus; comp's) + b<sub>a</sub>(his age &minus; comp's), at most log(1.25) either way.</li>
<li>Low, middle and high are the weighted 25th, 50th and 75th percentiles of the moved comps. The middle can't pass {V.CEIL_LIFT} &times; the richest same-position comp.</li>
<li><strong>Spread</strong> s = log(high / low) / 1.35, kept within {V.MIN_SPREAD} to {V.MAX_SPREAD}. (For a bell curve, the middle half spans 1.35 standard deviations, so s reads like a standard deviation of log pay.)</li>
<li><strong>Smoothing:</strong> the middle is the weighted average, on a log scale, of the middles found at production offsets {sm} (weights {smw}).</li>
<li><strong>Market checks</strong> multiply low, middle and high by the same factor k, in this order: top-of-market floor (section 6); released, k = (post-release price / middle)<sup>{V.ANCHOR_WEIGHT}</sup>; otherwise last contract, k = (last price / middle)<sup>w</sup> with w = {V.PRIOR_WEIGHT} &times; {V.PRIOR_FADE}<sup>max(0, years since &minus; 2)</sup>; then the second opinion, k = (formula price / middle)<sup>{V.MODEL2_W}</sup> (ridge regression, penalty {V.MODEL2_RIDGE}, each league year back weighted {V.MODEL2_DECAY}, fit on the {V.MODEL2_YEARS} league years before; not for quarterbacks or unknown length).</li>
</ol></details>
<details open><summary><strong>Grades and verdicts</strong></summary>
<p class="money">z = log(APY / middle) / min(s, {V.GRADE_MAX_SPREAD}) &nbsp;&nbsp; money = 50 + 50 &times; tanh(z / 1.5)</p>
<p>G, C and F are his weighted percentile ranks among the comps for guarantee share, cash in the first three seasons, and how early the team can get out (earlier = higher F).</p>
<p class="money">player structure = 0.3 &times; (0.6G + 0.4C &minus; 50) &nbsp;&nbsp; team structure = 0.3 &times; (0.5(100 &minus; G) + 0.5F &minus; 50)</p>
<p>Player score = money + player structure; team score = 100 &minus; money + team structure; both kept within 0 to 100, then lettered. Verdict score = money + &frac12;(player structure &minus; team structure): {verd}. Before guarantees are reported for a brand-new deal, both structure terms are 0.</p></details>
<p class="small">Every setting here is a modeling choice, picked by testing on past deals (see the <a href="/track-record/">track record</a> for how those choices hold up on deals they weren't picked on). The tender amounts, the cap and the veteran minimum come from the CBA and the league.</p>"""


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
<p>Each grade judges the deal against the market around the time it was signed: the deals signed that league year and the few before it. The contract data has the league year of each deal but not the day it was signed, so a grade can lean on a deal from the same league year that was signed a few weeks or months later. It's a comparison with that year's market, not a call made the morning he signed. The <a href="/track-record/">track record</a> is the strict test: there, every deal is priced using only contracts from earlier league years.</p>

<h2 id="scope">1. Which deals are graded</h2>
<p>Veteran contracts signed from {V.GRADED_FROM} on: rookie extensions, free agent signings and re-signings. These aren't graded: rookie-scale contracts (set by the CBA), franchise and transition tags, restricted free agent tenders, and deals within 10% of the veteran minimum, because there's nothing negotiated to grade. A restricted free agent who signs another team's offer sheet, and isn't matched, signed a real negotiated deal, so that one is graded.</p>

<h2>2. Scale to the cap</h2>
<p>Every deal is measured as APY (average per year) divided by the league salary cap in the year it was signed. A $30M deal in 2022 (cap $208.2M) is a bigger share than a $30M deal in 2026 (cap $301.2M).</p>

<h2>3. Production</h2>
<p>Each season, each player gets a production percentile at his position. Each ingredient below is ranked within the position, the ranks are blended with these weights, and the blend is ranked again. Regular starters are ranked among themselves from 30 to 100, and part-timers fill 0 to 30, so the scale separates stars from ordinary starters. His position is the one on his most recent contract by that season, corrected when his team's depth charts, roster and snap counts all say it's wrong. If he signed at two positions in one year, it's the one his team's roster listed him at, or the bigger deal's when the roster can't settle it.</p>
<div class="table-wrap"><table><thead><tr><th>Group</th><th>Ingredients</th></tr></thead><tbody>{''.join(rec_rows)}</tbody></table></div>
<p>Box scores say little about linemen and specialists, so Associated Press All-Pro selections add a bonus, worth the most for offensive linemen, long snappers, kickers and punters.</p>
<p>For a contract, production is measured <strong>per game he played</strong>: the last season before signing counts 60% and the one before 40%, each weighted by the share of games he played. Quarterbacks are the exception: their market pays for last season, so it counts 75% and the one before 25%, and a one-year prove-it deal isn't used as a quarterback's last price (Baker Mayfield and Sam Darnold each broke out on one). This costs a little accuracy across all quarterbacks but stops the method from pricing a breakout starter like a backup. One injury doesn't wreck the number. A real injury history does: if he was out hurt (on injured reserve or PUP, or ruled out or doubtful on the injury report) for 30% or more of a season in two of his last three, his production is cut by up to 30%, depending on how much he missed. The exception is a star: a player who was elite per game in at least two of his last three seasons isn't cut. Stars with injury histories have kept getting paid near the top of the market (Chris Godwin, Tee Higgins, Derek Stingley Jr.); teams protect themselves in the deal's structure instead, with smaller guarantees at signing and per-game roster bonuses. Games a healthy backup spent on the bench don't count as missed time. Injuries can't be predicted, so a single bad-luck season never counts against him.</p>

<h2>4. Comparable deals</h2>
<p>Comps are deals at the same position (left and right tackles and guards count half for each other), signed in the same league year or the three before it. Each comp is weighted by how close it is:</p>
<ul>
<li><strong>Age:</strong> two and a half years apart counts about 60%.</li>
<li><strong>Production:</strong> {V.PROD_BW} percentile points apart counts about 60%.</li>
<li><strong>Kind of deal:</strong> the same kind counts fully. Free agent and re-sign deals count 40% for each other. Rookie extensions are their own market (15%).</li>
<li><strong>Recency:</strong> each league year back counts {int(V.RECENCY * 100)}%.</li>
<li><strong>Contract length:</strong> a one-year prove-it deal and a four-year commitment are different markets. One-year deals run about a quarter below the price of a similar player's multi-year deal, and three-year-plus deals well above it. So a comp one year longer or shorter counts {int(V.LEN_DECAY * 100)}%, two years apart {int(V.LEN_DECAY ** 2 * 100)}% (five years and up count as five; an extension counts one year longer than its new years, since he was already under contract). Free agent projections and the deal builder don't know the length yet, so they use every length unless you pick one. Added December 2026: in the backtest, matching length was the single biggest accuracy gain.</li>
<li><strong>Draft pedigree:</strong> for a player's first market deal (rookie extensions and players with no earlier veteran contract), comps drafted in the same band (round 1, rounds 2 to 3, later or undrafted) count fully, one band away 60%, and veterans' later deals 50%.</li>
</ul>
<p>Each page also has a list of <strong>players like him</strong>. It answers a simpler question, so it uses only position, age and production (6 points apart counts about 60%), with a small lean toward newer deals. It never looks at pay, and it doesn't set any price or grade.</p>
<p>A deal needs at least 5 comps to be graded. If only a few are close (fewer than 4 effective comps), the search looks back two more league years and lets other kinds of deals count more. If that still leaves fewer than 5, it widens once more (age within 5 years, production within 15 points).</p>

<h2>5. The fair range</h2>
<p>Pay rises faster than production at the top of every position and falls with age. So across the weighted comps we fit a line between the log of APY as a share of the cap and both production and age, capped at +{V.MAX_SLOPE * 100:.1f}% pay per production point and &minus;10% per year of age. Each comp is moved along that line to this player's production and age (never more than 25% either way). Older comps are also moved forward by how fast the top of that position's market has grown each year (table below). The fair range is the weighted middle half (25th to 75th percentile) of those adjusted comps, and it can't run past the richest comparable deal at the position. Fair ranges for the guarantee, early cash and length come from the same weighted comps.</p>
<div class="table-wrap" style="max-width:320px"><table><thead><tr><th>Position</th><th class="num">Market growth per year</th></tr></thead><tbody>{grow_rows}</tbody></table></div>

<h2>6. Market checks</h2>
<p>Comps alone can miss things the market sees. Three checks, all from real contracts, then adjust the fair range:</p>
<ul>
<li><strong>His last contract.</strong> If he signed a veteran deal before, what the market paid him then (as a share of that year's cap) counts {int(V.PRIOR_WEIGHT * 100)}%{'' if V.PRIOR_FADE >= 1 else f', fading {int(round((1 - V.PRIOR_FADE) * 100))}% a year once it' + chr(39) + 's more than two league years old'}. Teams see tape and medicals that box scores don't, and his last price carries some of that. In testing this cut the typical miss by about three points.</li>
<li><strong>Released.</strong> If he was cut from a real veteran deal in the last two league years, the contract he signed afterward counts {int(V.ANCHOR_WEIGHT * 100)}% instead. A starter who was cut and then signed as a backup isn't priced like a starter. This is why Daniel Jones, extended, hurt, cut and now a backup, projects at a couple of million dollars and not $50M.</li>
<li><strong>A second opinion.</strong> Comps see the handful of deals closest to him. A plain formula, fit on every deal of the six league years before (position, production, age, kind of deal, length, his last contract, draft range, star status and availability), sees the shape of the whole market. When the length is known, the fair range moves {int(V.MODEL2_W * 100)}% of the way (on a log scale) toward the formula's price. In the backtest this cut the typical miss by about a point and helped at every position except quarterback, whose pay jumps from backup to starter money; quarterbacks are left to the comps, and a quarterback who started most of last season is compared mostly with others who did.</li>
<li><strong>Top of the market.</strong> The best players at a position get the richest deals, and comps can't always see that. For a proven star (elite per game in each of his last two seasons, playing at least half of each), the middle of the fair range can't fall below 70% (at production 90) to 90% (at 100) of the richest comparable deal. It phases in from production 85, so a fraction of a point can't swing the price by millions. A star with an injury history who was elite in two of his last three seasons counts as proven too. The floor is full strength through age 30 and fades out by 33, so a year of age doesn't swing the price. The richest comparable deal also caps the fair middle, with 5% of room, since record contracts do get signed.</li>
</ul>

<h2>7. The grades</h2>
<p><strong>Money</strong> is how far the APY sits from the middle of the fair range, measured in units of how spread out comparable deals are (at least {int(V.MIN_SPREAD * 100)}%). The money score runs from 0 to 100, and 50 means he signed exactly at the middle.</p>
<p><strong>Structure</strong> moves each grade by up to 15 points:</p>
<ul>
<li><strong>Player:</strong> the full guarantee at signing as a share of total value (60%) and cash paid in the first three seasons (40%), each ranked against the comps.</li>
<li><strong>Team:</strong> a smaller guarantee (50%) and an earlier cheap way out (50%), meaning the season after the full guarantee has been paid out.</li>
</ul>
<p>Player grade = money score + player structure. Team grade = (100 &minus; money score) + team structure. Letters: {letters}.</p>
<p id="close-calls">A verdict is marked a <strong>close call</strong> when a price up to {V.CLOSE_CALL * 100:.0f}% higher or lower, with the same guarantee and terms, would have changed it. Our <a href="/track-record/#price-test">typical miss</a> is several times bigger than that, so read a close call as sitting between two verdicts. A verdict without the label can still be wrong.</p>
<p>The verdict comes from the gap between the two grades: OVERPAID, PLAYER-FRIENDLY, FAIR, TEAM-FRIENDLY or BARGAIN. Without structure, the cut points sit at 0.5 and 1.3 spreads above or below the middle of the fair range.</p>

<h2>8. Testing it</h2>
<p>Every deal since 2019 is priced again using only contracts from earlier league years, as if Fair Catch had published the day he signed, and the call is compared with what he actually got and with what happened next. The results, good and bad, are on the <a href="/track-record/">track record page</a>.</p>

<h2>9. Free agent prices and team reads</h2>
<p><strong>Free agents</strong> are priced the same way as signed deals, as if he signed next league year: once as a re-signing with his own team (a rookie extension if he's coming off his rookie deal) and once on the open market. The five price zones (bargain, team-friendly, fair, player-friendly, overpaid) use the same cut points as the grades. The <strong>smart deal</strong> for the team sits a little under the fair middle (0.3 spreads); the <strong>strong ask</strong> for the player sits the same distance above it. <strong>Smart length</strong> comes from age curves: for each position, how per-game production changes from one age to the next for every player who played 8+ games in back-to-back seasons. The smart length is the years before he's expected to slip more than 12 points, kept inside what comparable deals ran.</p>
<p><strong>Dollars</strong> for deals not yet signed use {cap_note(meta)}. <strong>The market's guess:</strong> for the big names with published projections, it's halfway between our fair price and the average of those projections. The fair price in that comparison is the higher of staying and the open market, since a player takes the better offer. Floors, ceilings and asking prices are listed on his page but not averaged. It's a forecast, not a price we endorse, and it doesn't touch any grade.</p>
<h3 id="own-value">What we'd pay, and the verdict</h3>
<p>Prices from similar deals only say what teams have been paying. To say whether that's too much, we looked at how past deals turned out. A deal <strong>paid off</strong> if the player gave back at least 90% of his price over its first three seasons, counting how well he played and how many games he played. A typical player on these deals plays {OV.FIT['typical_games'] * 100:.0f}% of the games, so that much missed time is already allowed for.</p>
<p><strong>What we'd pay</strong> is the going rate for his play (the average of staying and leaving) times the share of it that players like him gave back. That share depends on his age, the games he's missed hurt, how much he played last season, and whether he's coming off a rookie deal. On past deals it missed what players gave back by {(1 - OV.FIT['miss_ours'] / OV.FIT['miss_going_rate']) * 100:.0f}% less than the going rate did. The bidding premium for the best free agents is left out, and we only do this from {OV.FIT['min_pct']:.0f}% of the cap up.</p>
<p>The verdict is the chance the deal pays off, judged on the same things plus the price. The price is the market's guess, or the going rate if nobody has published a projection. A chance of 65% or better is a <strong>good deal</strong>, 50% is <strong>worth it</strong>, 40% is <strong>risky</strong>, and less is a <strong>bad deal</strong>.</p>
{hit_rates()}
<p>Each year was judged with only the deals whose three seasons had already been played. Recent deals are scored on the seasons finished so far. It's still a rough guide: single positions have few big deals to learn from (quarterbacks most of all), and we picked the 65%, 50% and 40% lines and the inputs after looking at these same years, so expect new deals to do a little worse. The team-building answer is our opinion, not something we tested.</p>
<p><strong>Teams</strong> are read from each player's cap hit by season. The blueprint compares the teams that reached the conference championship games since 2016 with everyone else. Where a team stands ("in the window" to "rebuilding") blends this season's record (65%) with last season's (35%). These are rough reads for discussion, not predictions.</p>

<h2>10. Wins above replacement (WAR)</h2>
<p>Football has no clean box score for how many wins a guard or a safety adds, so Fair Catch builds WAR from the market, which already prices every position:</p>
<ol>
<li><strong>A value curve for each position:</strong> the median pay (share of the cap) of veteran deals since 2019 at each production level, forced to rise with production and carried on to the very top.</li>
<li><strong>Replacement level</strong> is the 30th production percentile at the position: the kind of player a team can sign for about the minimum at any point in the year.</li>
<li><strong>A season's value</strong> is the curve at his production per game minus the curve at replacement level, times the share of games he played, so a missed game counts once. Below replacement counts as zero.</li>
<li><strong>Wins.</strong> A team of replacement players wins about 3 games in 17, so the league's 32 teams add up to 32 &times; (8.5 &minus; 3) = 176 wins above replacement a season. Each season's value is shared out to match, which also gives a price per win.</li>
</ol>
<p>Check against real results: across {meta.get('war_n', 0)} finished team-seasons, a roster's total WAR plus 3 tracks its actual wins with a correlation of <span class="money">{meta.get('war_r', 0):.2f}</span>, missing by {meta.get('war_mae', 0):.1f} wins on a typical season. WAR shows each position the way the market values it, so it puts quarterbacks lower than models built from play-by-play do.</p>

<h2>11. The franchise tag and the scarcity premium</h2>
<p><strong>Tag prices</strong> start from the league's announced {O.TAG_BASE_YEAR} numbers. The estimate for {meta['next_year']} moves each by how much the formula's inputs moved: the five biggest cap numbers in the position group for each of the last five years, as a share of each year's cap (the ten biggest for defensive ends and linebackers together, since teams list edge rushers either way). A player's tag is the larger of that and 120% of his own cap number last year; a second straight tag is 120% of his last salary, and a third the larger of 144% or the quarterback tag. The tag <strong>works</strong> when it costs no more than his open-market fair middle, is a way to <strong>buy time</strong> up to 20% above it, and is <strong>too pricey</strong> beyond that.</p>
<p><strong>The scarcity premium</strong> is measured, not assumed. In the backtest, open-market deals are ranked by production within each position and year. The top {O.SCARCE_TOP} signed a median {meta['scarce']['top'] * 100:+.1f}% against their fair price (log scale) and everyone else {meta['scarce']['rest'] * 100:+.1f}%, a premium of {(meta['scarce']['factor'] - 1) * 100:.1f}% (capped at {(O.SCARCE_MAX - 1) * 100:.0f}%). It lifts the open-market range for the top {O.SCARCE_TOP} free agents at each position in the coming class, on their pages and in the deal builder.</p>

<h2 id="cut-math">12. Cut or keep</h2>
<p>For each of a team's biggest cap hits next season: <strong>savings</strong> are the cap hit minus dead money (bonus proration still to come plus guaranteed salary; a June 1 release leaves only this year's share). <strong>His value</strong> is his open-market fair price at next year's age and his current production. A <strong>fill-in</strong> is a {O.FILLIN_AGE}-year-old starting-level veteran (production {O.FILLIN_PROD}) at his position, priced the same way. Cutting comes out ahead when savings &minus; the fill-in's price + (fill-in WAR &minus; his WAR) &times; the price of a win is more than $1M. If not, he's a <strong>keep</strong> when his value is within 10% of his cap hit or more, <strong>stuck</strong> when cutting costs more than keeping, and <strong>trade or rework</strong> otherwise.</p>

<h2 id="smart">13. Smart move at the time?</h2>
<p>A grade says whether the price was fair. A fair price can still be a bad idea: a rebuilding team paying a 31-year-old, or a team already out of cap room. So every graded deal also gets a call, from what the team knew the day it signed. Points:</p>
<ul>
<li><strong>Price</strong> (team side of the money): a steal +2, below market +1, market 0, above &minus;1, well over &minus;2.</li>
<li><strong>Situation and fit</strong> (last season's record 65%, the one before 35%): a rebuilding team paying a 29+ player 4%+ of the cap &minus;1, or &minus;2 for three or more years; a rebuilding or retooling team signing a player 26 or under +1; a winning team giving a 30+ veteran a short deal +1; a winning team spending big while its quarterback is on a rookie deal +1. A deal of four or more years for a 31+ player at 4%+ of the cap &minus;1.</li>
<li><strong>Finances</strong>: a big deal for a team that ended up spending 98%+ of that season's cap on its roster &minus;1.</li>
<li><strong>Form</strong>: his WAR the season before against the wins the deal pays for: already earned it +1; under half of it &minus;1.</li>
</ul>
<p>Total +2 or more: <strong>Smart move</strong>. 0 to +1: <strong>Reasonable</strong>. &minus;1: <strong>Risky</strong>. &minus;2 or less: <strong>Bad idea</strong>.</p>

{technical_appendix()}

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


FA_LENGTHS = (1, 2, 3, 4)


def length_prices(t, pool, growth, fr):
    """What the open-market price looks like for each contract length.
    The projection itself doesn't know the length, so it uses deals of every
    length; this redoes the comps leaning on deals of one length at a time and
    returns each as a multiple of that blended price (smoothing is applied on
    top, the same way for every length)."""
    k = fr.get("smooth_k") or 1.0
    base = fr["apy_pct_mid"] / k
    out = {}
    for n in FA_LENGTHS:
        t2 = t.copy()
        t2["term"] = float(n)
        g = V.fair_for(t2, pool, growth, smooth=False)
        if g is not None and base > 0 and g[1]["apy_pct_mid"] > 0:
            out[n] = g[1]["apy_pct_mid"] / base
    return out


def upcoming_free_agents(contracts, c, prod, players, growth, next_year):
    """Players whose current deal ends after the season before `next_year`,
    with a fair range two ways: re-signing with his team, or on the open market."""
    a = contracts[(contracts.is_active == True) & contracts.gsis_id.notna()].copy()  # noqa: E712
    a = a.sort_values("year_signed", kind="stable").groupby("gsis_id").tail(1)
    a["end"] = a.apply(contract_end, axis=1)
    # A brand-new multi-year deal may not have its later seasons in Over The
    # Cap's year-by-year table yet: trust its length instead.
    fresh = (a.end.isna() | (a.end <= a.year_signed)) & (a.years.fillna(1) > 1)
    a.loc[fresh, "end"] = a.year_signed[fresh] + a.years[fresh] - 1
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
        import teams as TM
        cur_team = TM.ABBR.get(r.team.split("/")[-1], r.team) if "/" in str(r.team) else r.team
        out = {"player": r.player, "position": r.position, "team": cur_team, "age": b[2], "prod": b[3],
               "apy": r.apy, "rookie": on_rookie, "gsis": r.gsis_id, "years": r.years, "value": r.value,
               "guaranteed": r.guaranteed, "year_signed": r.year_signed, "player_page": r.player_page,
               "elite": b[5], "detail": {}}
        from types import SimpleNamespace
        released, anchor = V.release_signal(SimpleNamespace(
            contract_history=r.contract_history, year_signed=next_year, apy=-1))
        out["released"] = released
        out["times_tagged"] = O.tagged_before(r.contract_history, next_year)
        prev = [s for s in (r.season_history if r.season_history is not None else [])
                if str(s.get("year")) == str(next_year - 1) and s.get("cap_number")]
        out["prev_cap"] = float(prev[0]["cap_number"]) if prev else float(r.apy or 0)
        out["war_last"] = W.get(r.gsis_id, next_year - 1)
        out["war_prev"] = W.get(r.gsis_id, next_year - 2)
        prior_pct, prior_ago = V.prior_signal(SimpleNamespace(
            contract_history=r.contract_history, year_signed=next_year, position=r.position))
        for kind in (("rookie_ext" if on_rookie else "re_sign"), "free_agent"):
            t = pd.Series({"deal_id": "target", "position": r.position, "year_signed": next_year,
                           "draft_round": r.draft_round,
                           "deal_type": kind, "age": b[2], "prod_pct": b[3],
                           "released_recent": released, "anchor_pct": anchor, "proven_elite": b[5],
                           "prior_pct": prior_pct, "prior_ago": prior_ago})
            got = V.fair_for(t, pool, growth)
            if got is None:
                break
            comps, fr, _ = got
            key = "stay" if kind != "free_agent" else kind
            if kind == "free_agent":
                out["by_len"] = length_prices(t, pool, growth, fr)
            out[key] = (fr["apy_pct_lo"], fr["apy_pct_mid"], fr["apy_pct_hi"])
            out["detail"][key] = {"kind": kind, "fr": {k: v for k, v in fr.items() if k != "apy_pct_adj"},
                                  "comps": [(d, float(w)) for d, w in zip(comps.deal_id.values[:12], comps.weight.values[:12])],
                                  "n": len(comps)}
        if "free_agent" in out:
            rows.append(out)
    return sorted(rows, key=lambda x: -x["free_agent"][1])


def tag_cell(x):
    if not x.get("tag"):
        return "&ndash;"
    lab = x.get("tag_label") or ""
    cls = {"Tag works": "v-tf", "Tag to buy time": "v-fair", "Tag is too pricey": "v-pf"}.get(lab, "v-fair")
    return f"{money(x['tag'])}<br><span class='small {cls}-t'>{esc(lab)}</span>"


def tag_explainer(meta):
    tags, cap = meta["tags"], meta["cap_guess"]
    rows = "".join(f"<tr><td>{esc(O.TAG_LABEL[g])}</td><td class='num'>{money(O.TAG_2026[g])}</td>"
                   f"<td class='num'>{money(v * cap / 100)}</td><td class='num'>{v:.1f}%</td></tr>" for g, v in tags.items())
    return f"""<section class="panel reveal" id="franchise-tag"><h2>The franchise tag</h2>
<p>Once a year, before free agency opens, each team can put a <strong>franchise tag</strong> on one of its own free agents. He can't sign with anyone else (or, with the non-exclusive tag, another team can sign him only by giving up two first-round picks). In return, the team pays him a one-year salary set by formula: the average of the top cap numbers at his position over the last five years, as a share of the cap. If his own cap number last year was higher, the tag is 120% of that instead.</p>
<div class="grid-2"><div>
<h3>When tagging makes sense</h3>
<ul class="checks">
<li><strong>The tag costs about what he'd get on the open market.</strong> The team pays a fair price for one year and takes no long-term risk.</li>
<li><strong>The two sides need more time.</strong> The tag holds his rights while they work on a long deal (the deadline is mid-July).</li>
<li><strong>Not at a position the tag overprices.</strong> Every lineman shares one number, so a guard or center costs a tackle's price. Running backs are cheap to tag but rarely worth it.</li>
<li><strong>Not twice.</strong> A second straight tag costs 120% of the first and a third 144% of the second (or the quarterback tag), so tagging the same player again gets expensive fast.</li>
</ul></div>
<div><h3>Tag prices</h3>
<div class="table-wrap"><table><thead><tr><th>Position</th><th class="num">{O.TAG_BASE_YEAR} (actual)</th><th class="num">{meta['next_year']} (est.)</th><th class="num">% of cap</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="small">{O.TAG_BASE_YEAR} numbers as the league announced them (<a href="{O.TAG_SOURCE}" rel="noopener">reported by Pro Football Talk</a>). The {meta['next_year']} estimate moves each one by how much the top of that position's pay moved, and uses {cap_note(meta)}.</p></div></div>
</section>"""


def future_page(future, meta):
    ny = meta["next_year"]
    def row(x):
        opt = f"{money(x['option'])}<br><span class='small'>{esc(x.get('option_basis', ''))}</span>" if x.get("option") else "&ndash;"
        tag = '<span class="small">rookie deal</span>' if x["rookie"] else '<span class="small">veteran deal</span>'
        return (f"<tr><td><strong>{esc(x['player'])}</strong><br>{tag}</td><td>{esc(x['team'])}</td><td class='num'>{x['age']:.1f}</td>"
                f"<td class='num'>{x['prod']:.0f}</td><td class='num'>{W.fmt(x['war'])}</td><td class='num'>{money(x['apy'])}</td>"
                f"<td class='num'><strong>{money(x['value'])}</strong><br><span class='small'>{esc(x['kind'].lower())}</span>{likely_note(x)}</td><td class='num'>{opt}</td>"
                f"<td class='small'>{esc(x['note'])}</td></tr>")
    head = lambda fy: (f"<thead><tr><th>Player</th><th>Team</th><th class='num'>Age in {fy}</th><th class='num'>Prod.</th><th class='num'>WAR {meta['last_season']}</th>"
                       "<th class='num'>Current APY</th><th class='num'>Going rate now</th><th class='num'>5th-year option</th><th>Timing</th></tr></thead>")
    secs, ynav = [], []
    for fy, rows in future.items():
        ynav.append(f'<a href="#class-{fy}">{fy} class</a>')
        by = {}
        for x in rows:
            by.setdefault(x["position"], []).append(x)
        pnav = "".join(f'<a href="#c{fy}-{slug(p)}">{esc(p)} <span class="small">{len(by[p])}</span></a>' for p, _ in POSITIONS if p in by)
        top = sorted(rows, key=lambda x: -x["value"])[:10]
        groups = "".join(f"""<details class="pos-group" id="c{fy}-{slug(p)}"><summary><h3>{esc(n)} <span class="small">{len(by[p])} player{'s' if len(by[p]) != 1 else ''}</span></h3></summary>
<div class="table-wrap"><table>{head(fy)}<tbody>{''.join(row(x) for x in by[p])}</tbody></table></div></details>"""
                         for p, n in POSITIONS if p in by)
        secs.append(f"""<section class="panel reveal" id="class-{fy}"><h2>The {fy} class</h2>
<p>{len(rows)} players whose deals run out after the {fy - 1} season. Open a position to see everyone.</p>
<h3>The ten most valuable</h3>
<div class="table-wrap"><table>{head(fy).replace('<th>Team</th>', '<th>Pos</th><th>Team</th>')}<tbody>{''.join(row(x).replace('</td><td>', '</td><td>' + esc(x['position']) + '</td><td>', 1) for x in top)}</tbody></table></div>
<h3>By position</h3><nav class="team-pick">{pnav}</nav>
{groups}</section>""")
    body = f"""<p class="kicker"><a href="/free-agents/">Free agents</a> &middot; looking ahead</p>
<h1>Future free agent classes</h1>
<p class="lede">Who's up after the {ny} class, and what they're worth now. Many will sign extensions, get a 5th-year option picked up or get tagged first. That's the point: these are the decisions coming.</p>
<div class="how">
  <div><b>Veterans</b>"Going rate now" is what he'd sign for on the open market at his current production and the age he'll be when his deal ends, with his current contract weighed the way the free agent pages weigh a last deal.</div>
  <div><b>Rookie deals</b>"Going rate now" is an extension, priced against other rookie extensions by players drafted in the same range. Teams can extend after a player's third season.</div>
  <div><b>5th-year option</b>First-round picks only. One more year at a set price, decided by May of his fourth season. The price shown is the basic or playing-time level; one Pro Bowl lifts it to the transition tag, two to the franchise tag.</div>
</div>
<nav class="years">{''.join(ynav)}</nav>
{''.join(secs)}
<p class="small">Values use {cap_note(meta)} and production through {meta['last_season']}. Production will change before then, so treat these as a starting point. Players under 40 production or over 34 are left out. Option prices are estimates from this season's cap numbers.</p>
<p class="opinion">Projections are opinion and analysis.</p>"""
    return layout("Future free agents", body, active="/free-agents/",
                  description="Who's up for free agency after next year, what they're worth now, and their 5th-year options.")


def verdict_chip(own):
    return f"<span class='chip {own['cls']}'>{own['label']}</span>"


def likely_note(x):
    """Small lines under a going rate: our own value and verdict, then the
    market's guess with its sources."""
    out = ""
    if x.get("own"):
        out += f"<br><span class='small'>we'd pay {money(x['own']['value'])}</span><br>{verdict_chip(x['own'])}"
    lk = x.get("likely")
    if lk:
        src = ", ".join(f'<a href="{esc(p["url"])}" rel="noopener">{esc(p["name"])}</a>' for p in lk["entry"]["projections"])
        out += f"<br><span class='small'>market's guess {money(lk['price'])}, with projections from {src}</span>"
    return out


def verdict_table(rows, meta):
    """The big names: our verdict and what we'd pay, beside the market's guess."""
    xs = sorted([x for x in rows if x.get("likely") and x.get("own")], key=lambda x: -x["likely"]["price"])
    if not xs:
        return ""
    tr = "".join(
        f"<tr><td><a href='/free-agents/{x['slug']}/'><strong>{esc(x['player'])}</strong></a><br><span class='small'>{esc(x['position'])}, {esc(x['team'])}</span></td>"
        f"<td class='num'><strong>{money(x['own']['value'])}</strong><br>{verdict_chip(x['own'])}</td>"
        f"<td class='num'>{money(x['likely']['price'])}</td></tr>" for x in xs)
    return f"""<section class="panel reveal" id="verdicts"><h2>The big names: our verdict</h2>
<p><strong>We'd pay</strong> is our own number for a year, from his play, his age, the games he's missed and how deals like his turned out. The label says whether the market's guess is a good price.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th class="num">We'd pay</th><th class="num">Market</th></tr></thead><tbody>{tr}</tbody></table></div>
<p class="small">The market's guess is halfway between what similar players get and the average published projection. Each player's page links the sources.</p>
{hit_rates()}</section>"""


def hit_rates():
    """What our verdicts' hit rates measure, and each verdict's record before
    he signs and once the price and length are known."""
    F, U, L = OV.FIT, OV.FIT["unsigned"], OV.FIT["same_length"]
    known, n = OV.hit_rate()
    early, early_no, m = OV.unsigned()
    p100 = lambda x: f"{x * 100:.0f}%"

    def cell(k, test):
        p, d = OV.odds(k, test)
        return (f"<td><strong>{p100(1 - p if k == 'bad' else p)}</strong>"
                f"<br><span class='small'>{d} deals</span></td>")
    rows = "".join(f"<tr><td><span class='chip {cls}'>{label}</span><br><span class='small'>{'didn&rsquo;t pay off' if k == 'bad' else 'paid off'}</span></td>{cell(k, U)}{cell(k, F)}</tr>" for _, k, label, cls in OV.VERDICTS)
    return f"""<h3 id="hit-rate">How often our verdicts are right</h3>
<p><strong>Before a player signs: {p100(early)}.</strong> This is the number to use for free agents. We judged past deals the way we judge an unsigned player, with our own guess at the price and no contract length, and took a side on {m:,} of {U['n']:,}. Saying "won't pay off" every time would have been right {p100(early_no)} of the time.</p>
<p><strong>Once the price and length are known: {p100(known)}.</strong> Same verdicts, given what each player really signed for, on {n:,} deals. Saying "won't pay off" every time would have scored {p100(OV.always_no())}.</p>
<div class="table-wrap"><table><thead><tr><th>We'd have said</th><th>Unsigned</th><th>Price known</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="small">Risky means close to a coin flip, so it isn't counted as taking a side.</p>
<p><strong>Read these as a rough guide.</strong> The edge over always saying "won't pay off" depends on how we value a season. Scored another reasonable way, it disappears.</p>
<details><summary>What the {p100(known)} measures, and what it doesn't</summary>
<ul>
<li><strong>The sample:</strong> {F['tested']:,} veteran deals signed from {F['test_years'][0]} to {F['test_years'][1]}, for players priced at {F['min_pct']:.0f}% of the cap or more. We took a side on {n:,} and called the other {F['tested'] - n:,} Risky.</li>
<li><strong>Paid off:</strong> over up to three seasons, the player gave back at least 90% of his price, counting how well he played and how many games he played.</li>
<li><strong>Right:</strong> a Good deal or Worth it that paid off, or a Bad deal that didn't.</li>
<li><strong>What it can't settle:</strong> how much a season was worth. We price each season at what players on deals of the same length get, which gives more credit to players on long deals. Price every season as a {L['years']}-year deal instead and the same verdicts are right {p100(L['right'] / L['sided'])} of the time, against {p100(L['always_no'] / L['sided'])} for always saying "won't pay off".</li>
<li><strong>What it doesn't claim:</strong> that a price was fair, or that the next class will turn out the same way.</li>
</ul>
<p class="small"><a href="/methods/#own-value">The full method</a>. How close our prices come is a separate test: <a href="/track-record/#price-test">the typical miss</a>.</p></details>"""


def fa_page(rows, meta):
    cap = meta["cap_guess"]
    m = lambda p: money(p * cap / 100)
    sc = meta["scarce"]
    ly = meta["last_season"]
    body_rows = []
    for x in rows:
        rs, fa = x.get("stay"), x["free_agent"]
        now = money(x["apy"]) + ('<br><span class="small">rookie deal</span>' if x["rookie"] else "")
        if fa[1] * cap / 100 > 5 * max(x["apy"], 0.5):
            now += '<br><span class="small red">breakout: wide range</span>'
        if x.get("times_tagged"):
            now += '<br><span class="small">on the franchise tag</span>'
        if x.get("released"):
            now += '<br><span class="small">released recently</span>'
        top = f'<br><span class="small gold-t">&#9733; top {O.SCARCE_TOP} {esc(x["position"])}</span>' if x.get("scarce", 1) > 1 else ""
        wl = x.get("war_last")
        bl = x.get("by_len") or {}
        one = f'<br><span class="small">1-yr deal: {m(fa[1] * bl[1])}</span>' if 1 in bl else ""
        own = f"<strong>{money(x['own']['value'])}</strong><span class='own-call'>{verdict_chip(x['own'])}</span>" if x.get("own") else "&ndash;"
        call = f'<span class="ph-row">{verdict_chip(x["own"])}</span>' if x.get("own") else ""
        market = x["own"]["market"] if x.get("own") else fa[1] * cap / 100
        body_rows.append(f"""<tr data-pos="{x['position']}">
<td data-v="{esc(x['player'])}"><a href="/free-agents/{x['slug']}/"><strong>{esc(x['player'])}</strong></a><span class="ph-row">{esc(x['position'])}, {esc(x['team'])}, age {x['age']:.1f}</span>{call}</td><td>{esc(x['position'])}</td><td>{esc(x['team'])}</td>
<td class="num">{x['age']:.1f}</td><td class="num">{x['prod']:.0f}</td><td class="num" data-v="{wl if wl is not None else -1:.3f}">{W.fmt(wl)}</td>
<td class="num" data-v="{x['apy']:.3f}">{now}</td>
<td class="num" data-v="{x['own']['value'] if x.get('own') else 0:.3f}">{own}</td>
<td class="num" data-v="{rs[1] if rs else 0:.3f}">{m(rs[1]) if rs else '&ndash;'}<br><span class="small">{m(rs[0]) + ' &ndash; ' + m(rs[2]) if rs else ''}</span></td>
<td class="num" data-v="{fa[1]:.3f}"><strong>{m(fa[1])}</strong><br><span class="small">{m(fa[0])} &ndash; {m(fa[2])}</span>{one}{top}</td>
<td class="num" data-v="{x.get('tag') or 0:.3f}">{tag_cell(x)}</td>
<td class="num ph-only" data-v="{market:.3f}">{money(market)}</td></tr>""")
    popts = "".join(f'<option value="{p}">{esc(n)}</option>' for p, n in POSITIONS)
    cands = [x for x in rows if x.get("tag_label") == "Tag works" and x["prod"] >= 60]
    cands = sorted(cands, key=lambda x: -x["free_agent"][1])[:10]
    cand_rows = "".join(f"<tr><td><a href='/free-agents/{x['slug']}/'>{esc(x['player'])}</a></td><td>{esc(x['position'])}</td><td>{esc(x['team'])}</td>"
                        f"<td class='num'>{money(x['tag'])}</td><td class='num'>{m(x['free_agent'][1])}</td></tr>" for x in cands)
    cand_html = (f"""<h3>Tag candidates</h3><p>Starters whose tag costs no more than their open-market price: a team can keep them a year at a fair price.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th>Team</th><th class="num">Tag</th><th class="num">Open market</th></tr></thead><tbody>{cand_rows}</tbody></table></div>""" if cand_rows else "")
    body = f"""<p class="kicker">Before they sign</p>
<h1>The {meta['next_year']} free agent class, priced</h1>
<p class="note"><strong>What's settled, and what can move.</strong> The way we reach a verdict is tested on past deals: see our <a href="#hit-rate">hit rate</a>. The prices can still move until March, when we lock in every call before free agency and then score it.</p>
<p class="lede">{len(rows)} veterans whose contracts run out after the {meta['next_year'] - 1} season, with what a fair deal looks like before anyone signs. Three prices for each: re-signing with his own team, going to the open market, and the franchise tag.</p>
<div class="facts">
  <div><span>Stay</span><b>Re-sign</b><em>priced against re-signings (rookie extensions if he's on his rookie deal)</em></div>
  <div><span>Open market</span><b>Free agency</b><em>priced against deals other teams gave</em></div>
  <div><span>&#9733; Top {O.SCARCE_TOP}</span><b class="money">+{(sc['factor'] - 1) * 100:.0f}%</b><em>the best few at each position get bid up</em></div>
  <div><span>Tag</span><b>One year</b><em>the franchise tag's price for him</em></div>
</div>
<p class="small">Looking further ahead? <a href="/free-agents/future/">The {meta['next_year'] + 1} and {meta['next_year'] + 2} classes</a>. Players on rookie deals: <a href="/free-agents/extensions/">extension watch and 5th-year option calls</a>.{' <a href="/free-agents/calls/">Our calls, frozen and scored</a>.' if meta.get('calls_live') else ''} <a href="/free-agents/franchise-tag/">Franchise tags: who's tagged now, who should be</a>. Jump to: <a href="#franchise-tag">the franchise tag</a> &middot; <a href="#scarcity">why the best cost more</a></p>
{verdict_table(rows, meta)}
<h2 id="class">The whole class</h2>
<div class="filters">
  <label>Position <select id="f-pos" data-filter="pos"><option value="">All positions</option>{popts}</select></label>
  <span class="small" id="f-count"></span>{COLS_BTN}
</div>
<div class="table-wrap"><table class="board b-lead b-fa" id="board" data-default="9" data-phone-default="11" data-noun="players"><thead><tr>
<th data-sort="text">Player</th><th data-sort="text">Pos</th><th data-sort="text">Team</th><th class="num" data-sort="num">Age</th><th class="num" data-sort="num">Prod.</th>
<th class="num" data-sort="num" title="Wins above replacement in {ly}">WAR {ly}</th>
<th class="num" data-sort="num">Current APY</th><th class="num" data-sort="num" title="Our own value. Shown from 2% of the cap up">We'd pay</th><th class="num" data-sort="num">Stay (re-sign)</th><th class="num" data-sort="num">Open market</th><th class="num" data-sort="num">Tag</th><th class="num ph-only" data-sort="num">Market</th>
</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>
{('<p class="small"><strong>How close are these?</strong> Tested on ' + format(meta['fa_blind_n'], ',') + ' past free agent signings, a price made before the length is known missed by ' + f"{meta['fa_blind_miss'] * 100:.0f}%" + ' in a typical case; once the length is known (each player page lists a price per length) the typical miss was ' + f"{meta['fa_known_miss'] * 100:.0f}%" + '.' + (f" For the top of the market (players priced at 4% of the cap or more before signing, {meta['fa_top_n']} deals) the typical miss was {meta['fa_top_miss'] * 100:.0f}% before the length was known." if meta.get('fa_top_miss') else '') + ' Most of the miss is in the middle of the market, where a player can take a one-year prove-it deal or a multi-year one. Free agency is the hardest market to call: these are a starting point for a negotiation, not a forecast.</p>') if meta.get('fa_blind_miss') else ''}
<section class="panel reveal" id="scarcity"><h2>Why the best free agents cost more</h2>
<p>Every team with cap space chases the same few players at the top of a class. When we price past free agents with comparable deals, the top {O.SCARCE_TOP} at each position (by production) signed for <span class="money">{(sc['factor'] - 1) * 100:.1f}%</span> more, relative to their fair price, than everyone else in their class ({sc['n']} top deals vs {sc['n_rest']} others since {V.BACKTEST_FROM}). So the open-market price for the top {O.SCARCE_TOP} at each position this year includes that premium. Re-signing prices don't: his own team isn't bidding against anyone yet.</p></section>
{tag_explainer(meta)}
{('<section class="panel reveal">' + cand_html + '</section>') if cand_html else ''}
<p class="small">Dollar figures use {cap_note(meta)}. Production and WAR use seasons through {ly}{', still in progress' if meta['in_progress'] else ''}. Players who retire, get tagged or extend early drop off the list. "Breakout" marks a player whose projection is more than five times his current pay: he is priced mostly on one or two big seasons, so the range is wide.</p>
<p class="opinion">Projections are opinion and analysis. Published before they sign.</p>
<script src="/static/board.js" defer></script>"""
    return layout(f"{meta['next_year']} free agents", body, active="/free-agents/",
                  description=f"Fair contract ranges for the {meta['next_year']} free agent class, before they sign, with franchise tag prices.")


# ------------------------------------------------------------------ builder data
def _num(v, d=3):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), d)


def _m2_params(c, next_year):
    pool = V.comp_pool(c)
    beta = {}
    for y in range(2023, next_year + 1):
        b = V.m2_fit(pool, y)
        if b is not None:
            beta[str(y)] = [round(float(v), 5) for v in b]
    return {"beta": beta, "last": next_year, "pos": list(V.M2_POS), "types": list(V.M2_TYPES),
            "skip": list(V.MODEL2_SKIP), "w": V.MODEL2_W if V.MODEL2_W > 0 else 0}


def builder_data(c, prod, players, growth, next_year, contracts=None):
    pool = V.comp_pool(c)
    pool = pool[pool.year_signed >= next_year - V.COMP_YEARS - 6]  # builder years go back 4, thin markets look back 2 more
    deals = [[r.player, r.position, int(r.year_signed), r.deal_type, round(r.age, 1),
              round(r.prod_pct, 1), round(r.apy_pct, 3), round(r.gtd_share, 1),
              int(r.years) if pd.notna(r.years) else 1, r.team, round(r.apy, 3),
              V.draft_band(r.draft_round), int(pd.isna(r.prior_pct)), int(r.term)]
             for r in pool.itertuples()]
    latest = {}
    if contracts is not None:
        from types import SimpleNamespace
        cc = contracts[contracts.gsis_id.notna()].sort_values("year_signed", kind="stable").groupby("gsis_id").tail(1)
        for r in cc.itertuples():
            ns = SimpleNamespace(contract_history=r.contract_history, year_signed=next_year, apy=-1, position=r.position)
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
        pos = grp.sort_values("season", kind="stable").position.iloc[-1]
        info = V.production_for(table, g, next_year, long=(pos == "QB"))
        pr = info["prod_pct"] if info["quality"] is not None else None
        age = V.age_at(dob.get(g), next_year)
        if pr is None or age is None or g not in names:
            continue
        rows.append([names[g], pos, round(age, 1), round(pr, 1), g, info["proven_elite"]]
                    + list(latest.get(g, (2, None, None, None))))
    rows.sort(key=lambda r: r[0])
    return {"deals": deals, "players": rows,
            "players_public": [r[:4] + [int(r[5])] + r[6:] for r in rows], "players_gsis": [r[4] for r in rows], "growth": growth,
            "params": {"THIN_N": V.THIN_N, "COMP_YEARS": V.COMP_YEARS, "RECENCY": V.RECENCY, "PROD_BW": V.PROD_BW,
                       "MAX_SLOPE": V.MAX_SLOPE, "MAX_AGE_SLOPE": V.MAX_AGE_SLOPE, "MAX_SHIFT": V.MAX_SHIFT,
                       "MIN_SPREAD": V.MIN_SPREAD, "MAX_SPREAD": V.MAX_SPREAD, "FIRST_DEAL_W": V.FIRST_DEAL_W,
                       "TOP_FLOOR_FROM": V.TOP_FLOOR_FROM, "TOP_FLOOR_RAMP": V.TOP_FLOOR_RAMP, "TOP_FLOOR_MAX_AGE": V.TOP_FLOOR_MAX_AGE,
                       "TOP_FLOOR_FADE_FROM": V.TOP_FLOOR_FADE_FROM, "TOP_FLOOR_FADE_TO": V.TOP_FLOOR_FADE_TO, "CEIL_LIFT": V.CEIL_LIFT,
                       "M2": _m2_params(c, next_year),
                       "ANCHOR_WEIGHT": V.ANCHOR_WEIGHT, "PRIOR_WEIGHT": V.PRIOR_WEIGHT, "PRIOR_FADE": V.PRIOR_FADE, "LEN_DECAY": V.LEN_DECAY,
                       "SIBLINGS": V.SIBLINGS}}


def war_check(T):
    """Does a roster's WAR track its real wins? Finished seasons only."""
    xs, ys = [], []
    for t in T["teams"]:
        for y, S in t["seasons"].items():
            rec = S["record"]
            if y >= T["season"] or rec is None or W.STATE["games"].get(y, 0) < 16:
                continue
            ro = S["roster"]
            tw = sum((W.get(g, y) or 0) for g in ro.gsis_id if isinstance(g, str))
            xs.append(3.0 * W.STATE["games"][y] / 17 + tw)
            ys.append(rec["w"] + 0.5 * (rec.get("t") or 0))
    if len(xs) < 10:
        return {"war_r": 0, "war_mae": 0, "war_n": 0}
    xs, ys = np.array(xs), np.array(ys)
    return {"war_r": float(np.corrcoef(xs, ys)[0, 1]), "war_mae": float(np.median(np.abs(xs - ys))), "war_n": len(xs),
            "war_bias": float(np.mean(xs - ys))}


# ------------------------------------------------------------------ main
def generate(c, res, prod, players, growth, out, contracts=None, bt=None):
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(out, "static"))

    graded = c[c.status == "GRADED"].copy()
    deals = {r.deal_id: r for r in c.itertuples()}
    W.init(prod, c)
    pre = None
    if contracts is not None:
        import teams as TM0
        cache = os.environ.get("FC_CACHE", "cache")
        played = {(g, int(s)): int(n) for g, s, n in prod[["gsis_id", "season", "games"]].itertuples(index=False)}
        cap0 = TM0.cap_rows(contracts, played)
        rec0 = TM0.records(TM0.load_games(cache))
        SMART.clear()
        SMART.update(SM.evaluate_all(graded, rec0, TM0.team_metrics(cap0)))
        pre = cap0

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
    import players as PL  # one search entry and one page per player (pipeline/players.py)
    roster = PL.plan(c, url_of, contracts)  # who gets a page and where, so contract pages can link to it
    pool = V.comp_pool(c)
    by_pos = {p: g for p, g in pool.groupby("position")}
    for r in graded.itertuples():
        close = O.closest_players(r.position, r.age, r.prod_pct, by_pos.get(r.position, pool), r.year_signed, exclude=[r.gsis_id])
        write(out, url_of[r.deal_id].strip("/") + "/index.html",
              deal_page(r, res[r.deal_id], deals, prod_lookup, url_of, table, last_season, all_pro, list(close.deal_id)))
    summary = backtest.summarize(bt) if bt is not None and len(bt) else None
    if summary:
        write(out, "track-record/index.html", track_record_page(bt, summary, url_of))

    for pos, _ in POSITIONS:
        g = graded[graded.position == pos]
        if len(g):
            write(out, f"positions/{slug(pos)}/index.html", board_page(pos, g, url_of))
    write(out, "positions/index.html", positions_index(graded))

    next_year = max(V.CAP) + 1
    scarce = O.scarcity(bt)
    meta = {"scarce": scarce, "next_year": next_year, "last_cap": V.CAP[max(V.CAP)], "cap_guess": V.cap_for(next_year),
            "last_season": last_season, "in_progress": last_season >= next_year - 1 and date.today().month >= 8,
            "updated": date.today().strftime("%B %-d, %Y")}
    if bt is not None and len(bt) and "fair_mid_open" in bt:
        fb = bt[(bt.deal_type == "free_agent") & (bt.fair_mid_open > 0)]
        if len(fb):
            e = np.log(fb.apy_pct / fb.fair_mid_open).abs()
            ek = np.log(fb.apy_pct / fb.fair_mid).abs()
            meta["fa_blind_miss"] = float(np.expm1(e.median()))
            meta["fa_known_miss"] = float(np.expm1(ek.median()))
            meta["fa_blind_n"] = int(len(fb))
            top = fb.fair_mid_open >= 4  # priced at 4%+ of the cap before signing: the names people follow
            if top.sum() >= 50:
                meta["fa_top_miss"] = float(np.expm1(e[top].median()))
                meta["fa_top_n"] = int(top.sum())
    write(out, "builder/index.html", builder_page(meta))
    write(out, "404.html", layout("Not found", '<h1>No such page</h1><p class="lede">That page isn\'t in the file. Try the <a href="/positions/">position boards</a>.</p>'))

    search = [[r.player, f"{r.position} · {r.team} · {r.year_signed} deal", url_of[r.deal_id]]
              for r in graded.sort_values("year_signed", ascending=False, kind="stable").itertuples()]
    if contracts is not None:
        import aging
        import pages_extra as PX
        PX.ACC.update(meta)
        import teams as TM
        fa = upcoming_free_agents(contracts, c, prod, players, growth, next_year)
        O.apply_scarcity(fa, scarce["factor"])
        LK.attach(fa, next_year, meta["cap_guess"])
        OV.attach(fa, table, next_year, meta["cap_guess"])
        used = set()
        for x in fa:
            sl = PX.fa_slug(x)
            if sl in used:
                sl = f"{sl}-{slug(x['team'])}"
            used.add(sl)
            x["slug"] = sl
        curves = aging.curves(prod, players)
        T = TM.build(contracts, os.environ.get("FC_CACHE", "cache"), fa, graded, prod, cap=pre)
        meta["tags"] = O.tag_prices(T["cap"], next_year)
        for x in fa:
            x["tag"] = O.player_tag(x, meta["tags"], x["prev_cap"], x["times_tagged"], meta["cap_guess"])
            stay = x["stay"][1] * meta["cap_guess"] / 100 if x.get("stay") else None
            x["tag_label"], x["tag_text"] = O.tag_read(x["tag"], x["free_agent"][1] * meta["cap_guess"] / 100,
                                                       x["free_agent"][2] * meta["cap_guess"] / 100, stay)
        import tools as TL
        meta["calls_live"] = TL.load_calls(next_year) is not None
        write(out, "free-agents/index.html", fa_page(fa, meta))
        bdp = {r_[4]: r_ for r_ in builder_data(c, prod, players, growth, next_year, contracts)["players"]}
        pool = V.comp_pool(c)
        curve_cache = {}
        for x in fa:
            key = (x["position"], round(x["age"]))
            if key not in curve_cache:
                pts = []
                for pr in range(30, 101, 10):
                    v = O.open_market(x["position"], round(x["age"]), pr, next_year, pool, growth)
                    if v:
                        pts.append((pr, v * meta["cap_guess"] / 100))
                curve_cache[key] = pts
            x["curve"] = curve_cache[key]
            close = O.closest_players(x["position"], x["age"], x["prod"], pool, next_year, exclude=[x["gsis"]])
            x["closest"] = list(close.deal_id)
            sim = O.similar_deals(x["position"], x["age"], x["prod"], pool, next_year - V.COMP_YEARS + 1, n=8, exclude=set(close.gsis_id) | {x["gsis"]})
            x["similar"] = list(sim.deal_id) if len(sim) else []
        future = O.future_classes(contracts, bdp, pool, growth, next_year, meta["cap_guess"], contract_end, POS_NAME, prod=prod, cap=T["cap"])
        LK.attach_future(future, next_year)
        OV.attach_future(future, table, next_year, meta["cap_guess"])
        write(out, "free-agents/future/index.html", future_page(future, meta))
        import tools as TL
        write(out, "free-agents/extensions/index.html",
              TL.extension_page(TL.extension_watch(fa, future, contracts, prod, T["cap"], meta), meta))
        write(out, "tools/index.html", TL.calculators_page(contracts, meta))
        search.append(["Contract calculators", "Tool", "/tools/"])
        write(out, "data/calls-current.json", json.dumps(TL.calls_snapshot(fa, meta), separators=(",", ":")))
        cp = TL.calls_page(TL.load_calls(next_year), contracts, meta, {x["gsis"]: f"/free-agents/{x['slug']}/" for x in fa})
        if cp:
            write(out, "free-agents/calls/index.html", cp)
        for t in T["teams"]:
            O.cut_decisions(t, bdp, pool, growth, next_year, meta["cap_guess"])
        meta.update(war_check(T))
        tinfo = {t["team"]: t for t in T["teams"]}
        fa_url = lambda x: f"/free-agents/{x['slug']}/"
        for x in fa:
            team = tinfo.get(x["team"].split("/")[-1])
            write(out, f"free-agents/{x['slug']}/index.html",
                  PX.fa_player_page(x, meta, curves, team, deals, url_of, table, all_pro))
            write(out, f"free-agents/{x['slug']}/brief/index.html", TL.brief_page(x, meta, deals))
            search.append([x["player"], f"{x['position']} · {meta['next_year']} free agent", fa_url(x)])
        write(out, "free-agents/franchise-tag/index.html", TL.tag_page(fa, meta))
        import arena as AR
        arena_json = AR.data(fa, meta, deals, tinfo, prod)
        write(out, "data/arena.json", arena_json)
        write(out, "arena/index.html", AR.page(meta, len(json.loads(arena_json)["cases"])))
        search.append(["Negotiation Game", "Tool: negotiate a contract", "/arena/"])
        search.append(["Franchise tag", "Who's tagged, tag prices by position", "/free-agents/franchise-tag/"])
        write(out, "teams/index.html", PX.teams_index(T))
        for t in T["teams"]:
            search.append([f"{t['city']} {t['team']}", "Team", f"/teams/{slug(t['team'])}/"])
    write(out, "index.html", home(graded, url_of, summary, next_year, fa if contracts is not None else None,
                                   c[c.status.isin(UNGRADED)]))
    meta.setdefault("tags", {})
    import tools as TL
    write(out, "methods/index.html", methods_page(meta, growth))
    write(out, "changes/index.html", changes_page())
    write(out, "data/graded-deals.csv", graded_csv(graded, url_of))
    write(out, "cba/index.html", TL.cba_page())
    write(out, "compare/index.html", TL.compare_page(graded, url_of))
    write(out, "agents/index.html", TL.agents_page(graded, url_of, meta))
    search.append(["Agent tools", "Tool", "/agents/"])
    write(out, "data/deals.json", TL.deals_json(graded, url_of))
    search.append(["Contract terms (CBA)", "Glossary", "/cba/"])
    search.append(["Compare two deals", "Tool", "/compare/"])
    write(out, "guide/index.html", guide_page(graded, url_of, meta))
    import site_pages as SP
    updated = SP.POLICY_DATE
    write(out, "glossary/index.html", SP.glossary_page(layout))
    write(out, "data/glossary.json", json.dumps(SP.glossary_json(), separators=(",", ":")))
    write(out, "about/index.html", SP.about_page(layout, len(graded), REPORT_URL))
    write(out, "contact/index.html", SP.contact_page(layout, REPORT_URL))
    write(out, "faq/index.html", SP.faq_page(layout))
    write(out, "terms/index.html", SP.terms_page(layout, updated))
    write(out, "privacy/index.html", SP.privacy_page(layout, updated))
    write(out, "accessibility/index.html", SP.accessibility_page(layout, updated))
    search += [["Glossary", "Learn", "/glossary/"], ["About", "Page", "/about/"], ["Contact", "Page", "/contact/"],
               ["FAQ", "Learn", "/faq/"], ["How it works", "Learn", "/methods/"], ["Track record", "Learn", "/track-record/"],
               ["Build a deal", "Tool", "/builder/"], ["Free agents", "Page", "/free-agents/"], ["Teams", "Page", "/teams/"],
               ["Every position", "Page", "/positions/"], ["Future free agents", "Page", "/free-agents/future/"],
               ["What's changed", "Page", "/changes/"]]
    search += [[pos_plural(p), "Every graded deal", f"/positions/{slug(p)}/"] for p, _ in POSITIONS if (graded.position == p).any()]
    search += SP.search_entries()
    search.append(["Start here", "Guide and glossary", "/guide/"])
    bd = builder_data(c, prod, players, growth, next_year, contracts)
    sc_by = {x["gsis"]: x.get("scarce", 1.0) for x in (fa if contracts is not None else [])}
    bd_gsis = bd.pop("players_gsis")
    bd["example"] = next((x["player"] for x in sorted((x for x in (fa if contracts is not None else []) if x.get("own")),
                                                      key=lambda x: -x["own"]["market"])), None)
    bd["players"] = [p + [round(sc_by.get(g, 1.0), 4)] for p, g in zip(bd.pop("players_public"), bd_gsis)]
    search = PL.build(out, search, c, url_of, fa if contracts is not None else [],
                      lambda x: f"/free-agents/{x['slug']}/", roster)
    if contracts is not None:
        # team pages last, so they can link each upcoming free agent to his player page
        for t in T["teams"]:
            write(out, f"teams/{slug(t['team'])}/index.html", PX.team_page(t, T, url_of, fa_url, future=future, player_url=PL.URL_BY_GSIS))
            for y in t["seasons"]:
                if y != T["season"]:
                    write(out, f"teams/{slug(t['team'])}/{y}/index.html", PX.team_page(t, T, url_of, fa_url, y))
    write(out, "data/search.json", json.dumps(search, separators=(",", ":")))
    write(out, "data/builder.json", json.dumps(bd, separators=(",", ":")))
    write(out, "_redirects", old_addresses(out, pd.read_csv(position_audit.FIXES), roster or []))
    sitemap(out)
    return {"pages": len(graded) + len(POSITIONS) + 5, "url_of": url_of}
