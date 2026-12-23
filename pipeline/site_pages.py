"""The glossary and the standard site pages: About, Contact, FAQ, Terms,
Privacy and Accessibility.

GLOSSARY feeds three things: the /glossary/ page, the hover definitions that
static/glossary.js adds to terms on every page (from /data/glossary.json),
and the search box.
"""
import html
import re

import own_value as OV
import valuation as V

POLICY_DATE = "December 17, 2026"  # change when Terms, Privacy or Accessibility change
esc = lambda s: html.escape(str(s), quote=True)

# (id, term, words that trigger a hover definition, short definition, more, link)
# "words" are matched whole-word and case-sensitively where case matters (APY, WAR).
GLOSSARY = [
    ("apy", "APY", ["APY"],
     "Average per year: the total value divided by the years.",
     "Fair Catch compares APY as a share of that year's salary cap, so a 2019 deal and a 2026 deal sit on the same scale.", "/methods/"),
    ("salary-cap", "Salary cap", ["salary cap"],
     "The most a team can spend on its players in a season.",
     "It rises most years. Every price on this site is first turned into a share of the cap in the year the deal was signed.", None),
    ("share-of-cap", "Share of the cap", ["% of cap", "share of the cap"],
     "A salary divided by that year's salary cap.",
     "The way Fair Catch puts deals from different years on one scale. 10% of the cap is a lot more money in 2026 than in 2019, but it buys the same slice of a roster.", None),
    ("total-value", "Total value", ["total value"],
     "Every dollar in the contract if he plays it out, including years the team may never pay.",
     "Headline totals often pad the back end. APY and the guarantee say more about what a deal is really worth.", None),
    ("full-guarantee", "Full guarantee at signing", ["full guarantee", "fully guaranteed"],
     "Money he gets even if he's cut the day after signing.",
     "The part of a deal that's truly locked in, and the guarantee Fair Catch compares. Other reported guarantees often only kick in later or only for injury.", None),
    ("guarantee", "Guaranteed money", ["guaranteed money"],
     "Money he gets even if he's cut.",
     "Reports often mix several kinds. Fair Catch uses the full guarantee at signing, the part that's truly locked in.", None),
    ("signing-bonus", "Signing bonus", ["signing bonus", "signing-bonus"],
     "Cash paid up front, spread evenly against the cap over the deal, five years at most.",
     "Because it's spread out, cutting a player early speeds up the rest of it as dead money.", "/cba/"),
    ("cap-hit", "Cap hit", ["cap hit"],
     "What a player counts against the cap in one season.",
     "His salary for the year plus his share of any signing bonus.", None),
    ("dead-money", "Dead money", ["dead money", "dead cap"],
     "Cap space charged for a player who's no longer on the team.",
     "Bonus money already paid plus any salary that was guaranteed. It's the price of cutting someone.", None),
    ("june-1", "June 1 release", ["June 1"],
     "A release after June 1, or designated as one, splits the dead money over this year and next.",
     "It saves more cap now and pushes the rest to next season.", "/cba/"),
    ("restructure", "Restructure", ["restructure"],
     "Turning salary into a signing bonus to lower this year's cap hit.",
     "The money is the same for the player; the team pushes cap charges into later years.", None),
    ("cash-early", "Cash in the early years", ["early cash", "front-loaded", "back-loaded"],
     "How much of the money is paid in the first three seasons.",
     "Front-loaded deals pay early, which is worth more to the player. Back-loaded deals put value in years the team may never pay.", None),
    ("way-out", "The team's way out", ["way out"],
     "The first season the team can cut him and owe only leftover bonus money.",
     "Estimated from cash by season against the full guarantee. An early way out makes the back years more option than promise.", None),
    ("comps", "Comparable deals (comps)", ["comparable deals", "comps"],
     "Deals at the same position, for similar age and production, of the same kind, signed in the last four league years.",
     "Closer comps count more. Fair Catch adjusts each one to the player's production and age and to the market in his signing year, then prices from them.", "/methods/"),
    ("fair-range", "Fair range", ["fair range"],
     "The band of prices comparable deals support for this player.",
     "Built from the adjusted comps. The middle is the single fairest number; the band shows how much room there is to negotiate.", "/methods/"),
    ("fair-middle", "Fair middle", ["fair middle", "middle of the fair range"],
     "The single price comparable deals point to.",
     "A deal signed right at the middle scores 50 on money for both sides.", "/methods/"),
    ("money-score", "Money score", ["money score"],
     "0 to 100: where the price landed against the fair range. 50 is right at the middle.",
     "Higher is better for the player. The team's money score is 100 minus the player's.", "/methods/"),
    ("structure", "Structure", ["structure"],
     "The guarantee, how fast the cash comes, and the team's way out.",
     "Structure moves each side's grade by up to 15 points after the money is scored.", "/methods/"),
    ("grades", "Player and team grades", ["player grade", "team grade"],
     "A+ to F for each side of the deal. The money counts most; structure moves it up or down.",
     "A deal can be good for both sides, or bad for both, but usually one side wins.", "/guide/"),
    ("verdict", "Verdict", ["verdict"],
     "One word for who won the price: Bargain, Team-friendly, Fair, Player-friendly or Overpaid.",
     "It compares the price with Fair Catch's estimate from comparable deals on signing day. It isn't a judgment of how good the player is, or of how he turned out.", "/guide/"),
    ("production", "Production", ["production percentile"],
     "How well he played per game, as a percentile among players at his position, 0 to 100.",
     "Built from the stats that matter for each position, plus All-Pro selections. Regular starters rank about 30 to 100. A deal is priced on his last two seasons.", "/guide/"),
    ("war", "WAR", ["WAR"],
     "Wins above replacement: how many wins a player added over a fill-in signed for the minimum.",
     "Fair Catch builds it from what the market pays for each level of production at each position, so it shows positions the way the market values them.", "/guide/"),
    ("all-pro", "All-Pro", ["All-Pro"],
     "The Associated Press's picks for the best player at each position in a season.",
     "Fair Catch adds a bonus to production for All-Pro selections.", None),
    ("rookie-extension", "Rookie extension", ["rookie extension"],
     "A player's first big deal, signed while still on his rookie contract.",
     "Teams can extend after a player's third season. These are graded against other rookie extensions.", "/cba/"),
    ("fifth-year-option", "5th-year option", ["5th-year option", "fifth-year option"],
     "One more year at a set price that a team can add to a first-round pick's rookie deal.",
     "Decided by May of his fourth season. One Pro Bowl lifts the price to the transition tag, two to the franchise tag.", "/cba/"),
    ("franchise-tag", "Franchise tag", ["franchise tag"],
     "A one-year salary a team can use to keep one of its own free agents, set by the top salaries at his position.",
     "Expensive for most players, a bargain for a few. The franchise tag page shows who's worth it.", "/free-agents/franchise-tag/"),
    ("transition-tag", "Transition tag", ["transition tag"],
     "A cheaper one-year tag. Other teams can make him an offer, and his team can match it.",
     None, "/cba/"),
    ("free-agent", "Free agent", ["free agent", "open market"],
     "A player whose contract has run out and who can sign with any team.",
     "Fair Catch prices each upcoming free agent three ways: re-signing with his team, the open market, and the franchise tag.", "/free-agents/"),
    ("offer-sheet", "Offer sheet", ["offer sheet"],
     "A contract another team offers a restricted free agent. His own team can match it or let him go.",
     None, "/cba/"),
    ("scarcity", "Scarcity premium", ["scarcity premium"],
     "Extra money the best few free agents at a position get because every team with cap space bids on them.",
     "Fair Catch measures it on past classes and adds it to their open-market price.", "/free-agents/#scarcity"),
    ("league-year", "League year", ["league year"],
     "The football business calendar. A new league year starts in March, when free agency opens.",
     "A deal signed in March 2026 belongs to the 2026 league year and is measured against the 2026 cap.", None),
]


def glossary_json():
    return [{"id": i, "t": t, "w": w, "d": d} for i, t, w, d, _, _ in GLOSSARY]


def search_entries():
    return [[t, "Glossary", f"/glossary/#{i}"] for i, t, _, _, _, _ in GLOSSARY]


def glossary_page(layout):
    items = sorted(GLOSSARY, key=lambda g: (not g[1][0].isalpha(), g[1].lower()))
    groups = {}
    for g in items:
        groups.setdefault(g[1][0].upper() if g[1][0].isalpha() else "#", []).append(g)
    secs = []
    for l, gs in groups.items():
        rows = []
        for i, t, _, d, more, link in gs:
            extra = f" {esc(more)}" if more else ""
            lk = f' <a href="{link}">More</a>' if link else ""
            rows.append(f'<div class="gl-item" id="{i}"><dt>{esc(t)}</dt><dd>{esc(d)}{extra}{lk}</dd></div>')
        secs.append(f'<section class="gl-group" id="gl-{"num" if l == "#" else l}"><h2 class="gl-letter">{l}</h2><dl class="glossary">{"".join(rows)}</dl></section>')
    az = "".join(f'<a href="#gl-{"num" if l == "#" else l}">{l}</a>' for l in groups)
    body = f"""<p class="kicker">Learn</p>
<h1>Glossary</h1>
<p class="lede">Every term the site uses, in plain words. You'll also see these underlined with red dots around the site: hover or tap one for its meaning without leaving the page.</p>
<div class="gl-tools"><label class="gl-find"><span class="sr">Filter terms</span><input type="search" id="gl-q" placeholder="Filter terms, e.g. cap" autocomplete="off"></label><nav class="gl-az" aria-label="Jump to letter">{az}</nav></div>
<div id="gl-list">{"".join(secs)}</div>
<p class="small" id="gl-none" hidden>No term matches. Try a shorter word.</p>
<p class="small">Missing a term? <a href="/contact/">Tell us</a>. For the contract rules themselves, see <a href="/cba/">contract terms from the CBA</a>.</p>
<script src="/static/glossary-page.js" defer></script>"""
    return layout("Glossary", body, active="/glossary/",
                  description="Plain-language definitions of every contract and football money term on Fair Catch: APY, guarantees, dead money, comps, WAR and more.")


def _page(layout, path, kicker, title, lede, sections, description, updated=None):
    secs = "".join(f'<section class="std" id="{re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-")}"><h2>{esc(h)}</h2>{b}</section>' for h, b in sections)
    upd = f'<p class="small">Last updated {updated}.</p>' if updated else ""
    body = f"""<p class="kicker">{esc(kicker)}</p>
<h1>{esc(title)}</h1>
<p class="lede">{lede}</p>
<div class="std-wrap">{secs}</div>
{upd}"""
    return layout(title, body, active=path, description=description)


def about_page(layout, n_graded, report_url):
    return _page(layout, "/about/", "About", "About Fair Catch",
                 "Two grades for every veteran football contract: one for the player, one for the team.",
                 [("What it is",
                   f"<p>Fair Catch grades {n_graded:,} veteran NFL contracts signed since {V.GRADED_FROM}. Each deal is priced against comparable deals, the ones signed by players at the same position with similar age and production, and then graded twice: once from the player's side of the table and once from the team's.</p>"
                   "<p>It also prices next year's free agents before they sign, and shows each team what its money buys in wins.</p>"),
                  ("Why two grades",
                   "<p>Most contract coverage asks whether a deal was good. That depends on who you ask. A price that's great for the team is usually a poor one for the player. Fair Catch shows both sides so you can see who won the negotiation.</p>"),
                  ("How it works",
                   '<p>Every number comes from a public method. The <a href="/guide/">three-minute guide</a> covers how to read a page; <a href="/methods/">How it works</a> has every formula; the <a href="/track-record/">track record</a> tests the method against what deals actually signed for; and <a href="/changes/">What\'s changed</a> logs every correction.</p>'),
                  ("Where the data comes from",
                   '<p>Contracts: <a href="https://overthecap.com">Over The Cap</a>, through the open <a href="https://github.com/nflverse/nflverse-data">nflverse</a> data project. Stats and snap counts: nflverse. All-Pro teams: the Associated Press, entered by hand. Cross-check any deal at Over The Cap or <a href="https://www.spotrac.com">Spotrac</a>.</p>'),
                  ("Independence",
                   "<p>Fair Catch is a free, non-commercial project. It isn't affiliated with the NFL, the NFLPA, any team, agent or player, and nobody pays for a grade. Grades are opinion and analysis.</p>"),
                  ("Found a mistake?",
                   f'<p><a href="{report_url}">Report a data error</a>. Fixes that move a grade are dated on <a href="/changes/">What\'s changed</a>.</p>')],
                 "What Fair Catch is, how it grades contracts, where the data comes from and who it's for.")


def contact_page(layout, report_url):
    issues = report_url.split("/issues/")[0] + "/issues/new"
    return _page(layout, "/contact/", "Contact", "Contact",
                 "The fastest way to reach Fair Catch is a short report on GitHub. It's free to sign up, and every report is read.",
                 [("A number looks wrong",
                   f'<p><a class="button" href="{report_url}">Report a data error</a></p><p>Tell us the player, the deal and what you think is off. Contract details sometimes change after signing (restructures, corrected guarantees), and those reports are the quickest way to fix a grade.</p>'),
                  ("A question or an idea",
                   f'<p><a class="button" href="{issues}">Ask a question or suggest something</a></p><p>Questions about the method, a term you\'d like explained, or a feature you want.</p>'),
                  ("Before you write",
                   '<p>Many questions are already answered in the <a href="/faq/">FAQ</a>, the <a href="/glossary/">glossary</a> and <a href="/methods/">How it works</a>.</p>'
                   "<p class=\"small\">Reports on GitHub are public. Please don't include anything private.</p>")],
                 "How to report a data error or ask a question about Fair Catch.")


def faq_page(layout):
    qa = [
        ("Why does a great player have a bad player grade?",
         "Grades judge the price, not the player. A great player who signed for less than comparable deals gets a low player grade and a high team grade: his side left money on the table. The verdict works the same way."),
        ("Why are there two grades?",
         "Because every contract has two sides. A price that's great for the team is usually a poor one for the player, and the other way around. Seeing both shows who won the negotiation."),
        ("What does \"fair\" mean here?",
         'It means the price sits inside the range that comparable deals support: same position, similar age and production, the same kind of deal, signed in the last four league years. See the <a href="/glossary/#fair-range">fair range</a> and <a href="/glossary/#comps">comps</a>.'),
        ("Do you make your own calls on free agents?",
         'Yes. For players priced high enough to test, we name what we\'d pay a year, then call the market\'s guess a Good deal, Worth it, Risky or a Bad deal. Our price and the market\'s are always shown separately, and the market\'s never sets ours. See the <a href="/free-agents/">free agent list</a>.'),
        ("How often are those calls right?",
         f'Before a player signs, {OV.unsigned()[0] * 100:.0f}% of the time, on {OV.unsigned()[2]:,} past deals where we took a side. Always saying "won\'t pay off" would have scored {OV.unsigned()[1] * 100:.0f}%. Once the price and length are known, it\'s {OV.hit_rate()[0] * 100:.0f}% on {OV.hit_rate()[1]:,} deals, against {OV.always_no() * 100:.0f}%. <a href="/guide/#hit-rate">What these numbers measure</a>.'),
        ("Which contracts are graded?",
         f'Veteran deals signed since {V.GRADED_FROM}: rookie extensions, free agent signings and re-signings. Rookie-scale deals, franchise and transition tags, restricted free agent tenders and deals near the veteran minimum aren\'t graded, because there\'s nothing negotiated to grade. <a href="/methods/">Full rules</a>.'),
        ("Do grades change after a player signs?",
         'Grades are judged at signing, so how he plays afterwards doesn\'t change them. They can move when the data or the method is corrected, and every such change is dated on <a href="/changes/">What\'s changed</a>. The <a href="/track-record/">track record</a> shows how the calls held up.'),
        ("Why do offensive linemen grade as pricey?",
         "No public stat separates a good lineman from a great one, so their production number mostly measures how much they played. A record-setting line deal will usually grade as pricey here. It's the weakest spot in the method, and the site says so on every line deal."),
        ("How accurate are the prices?",
         'The <a href="/track-record/">track record</a> tests the method against thousands of past deals, priced before they signed, and shows the typical miss. Free agency is the hardest market to call: treat a price as a starting point for a negotiation, not a forecast. Coming close to what teams paid doesn\'t prove a contract was fair. It shows we predicted the market.'),
        ("Can I price a deal myself?",
         'Yes. <a href="/builder/">Build a deal</a> takes a position, age and production and runs the same comp math in your browser. On any contract page, open "The money" and drag the price to see how the grades would change.'),
        ("Is this betting, financial or legal advice?",
         "No. Grades are opinion and analysis for fans, writers and anyone curious about how football contracts work."),
        ("What's the difference between Fan view and Analyst view?",
         "Fan view folds each contract page into short chapters and hides the heaviest tables. Analyst view opens everything, including the comps deal by deal and the full calculation. The switch is at the top of every contract page and your pick is remembered on this device."),
        ("Something moves too much on screen.",
         'Use the "Calm motion" switch at the bottom of every page, or turn on reduced motion in your device settings. Fair Catch respects both.'),
    ]
    items = "".join(f'<details class="faq"><summary>{esc(q)}</summary><div><p>{a}</p></div></details>' for q, a in qa)
    body = f"""<p class="kicker">Learn</p>
<h1>Questions people ask</h1>
<p class="lede">Short answers. Each one links to the page that goes deeper.</p>
<div class="faqs">{items}</div>
<p class="small">Didn't find it? <a href="/contact/">Ask</a>.</p>"""
    return layout("FAQ", body, active="/faq/", description="Answers to common questions about Fair Catch's contract grades, verdicts and prices.")


def terms_page(layout, updated):
    return _page(layout, "/terms/", "The fine print", "Terms of use",
                 "The short version: use it, share it, link to it, and remember the grades are opinion.",
                 [("Grades are opinion",
                   "<p>Grades, verdicts, fair ranges, free agent prices and WAR on Fair Catch are opinion and analysis produced by a published method. They aren't statements of fact about any player, team or agent, and they aren't a judgment of anyone's ability or conduct.</p>"),
                  ("Not advice",
                   "<p>Nothing here is financial, legal, betting or negotiating advice. Don't rely on it for any decision that matters without checking the facts yourself.</p>"),
                  ("Data and accuracy",
                   '<p>Contract and stats data come from third parties (see <a href="/about/#where-the-data-comes-from">About</a>) and can contain errors or change after a deal is signed. Fair Catch is provided as is, with no promise that it is complete, current or error-free. <a href="/contact/">Report anything that looks wrong</a>.</p>'),
                  ("Using what you find here",
                   "<p>You're welcome to quote, link to and share grades and charts, with credit to Fair Catch and a link back. The underlying contract data belongs to its sources and is subject to their terms.</p>"),
                  ("No affiliation",
                   "<p>Fair Catch isn't affiliated with or endorsed by the NFL, the NFLPA, any team, agent or player. Team and player names are used only to identify them.</p>"),
                  ("Changes",
                   "<p>These terms may change. The date below shows the latest version.</p>")],
                 "Terms of use for Fair Catch: grades are opinion and analysis, not advice.", updated)


def privacy_page(layout, updated):
    return _page(layout, "/privacy/", "The fine print", "Privacy",
                 "Fair Catch has no accounts, no ads, no cookies and no analytics. Here is everything that touches your data.",
                 [("What we don't collect",
                   "<p>No sign-up, no tracking scripts, no advertising, no cookies. Fair Catch doesn't know who you are.</p>"),
                  ("What stays on your device",
                   "<p>A few preferences are saved in your browser's local storage so the site remembers them: Fan or Analyst view, the Calm motion switch, and your last few searches. They never leave your device, and clearing your browser's site data removes them.</p>"),
                  ("Services the site uses",
                   '<p>The site is hosted on <a href="https://www.cloudflare.com/privacypolicy/">Cloudflare</a>, which handles each request and may keep standard technical logs, such as IP address and browser type, under its own policy. Fonts load from <a href="https://policies.google.com/privacy">Google Fonts</a>, which sees the same kind of request information.</p>'),
                  ("Reports and questions",
                   '<p>Reports and questions go through GitHub and are public. GitHub\'s <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement">privacy statement</a> applies there.</p>'),
                  ("Changes",
                   "<p>If this ever changes, this page will say so first. The date below shows the latest version.</p>")],
                 "Fair Catch's privacy notice: no accounts, ads, cookies or analytics.", updated)


def accessibility_page(layout, updated):
    return _page(layout, "/accessibility/", "The fine print", "Accessibility",
                 "Fair Catch should work for everyone, with a keyboard, a screen reader, a phone or a large font.",
                 [("What the site does",
                   "<ul><li>Every page works with a keyboard. A skip link jumps past the menu, and press <kbd>/</kbd> to search from anywhere.</li>"
                   "<li>Verdicts never rely on color alone: each carries a word and a symbol (&#9650; &#9679; &#9660;).</li>"
                   "<li>Text meets contrast guidelines against the paper background.</li>"
                   "<li>Charts carry text labels, and the key numbers behind them are written out beside them.</li>"
                   "<li>Motion stops if your device asks for reduced motion, and the Calm motion switch at the bottom of every page stops it too.</li></ul>"),
                  ("Known gaps",
                   "<p>Some wide tables scroll sideways on small screens, and a few charts are easier to read with a mouse than by touch. We're working on both.</p>"),
                  ("Tell us",
                   '<p>If anything gets in your way, <a href="/contact/">let us know</a> and say what device and browser you use.</p>')],
                 "How Fair Catch supports keyboards, screen readers, reduced motion and small screens.", updated)
