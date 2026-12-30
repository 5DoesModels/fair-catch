"""The homepage's "What's new" tab (with "Also changed" and "Coming soon" inside it): plain-language dev notes.

New features lead; redesigns and fixes follow in a smaller list. Add a line
here when something ships (newest first). Method changes that move prices or
grades also go in render.CHANGES, which feeds the What's changed page.
"""
from html import escape as esc

# (date, kind, title, what it does, link). kind: "new", "redesign" or "fix".
# A link of None means no link. A callable entry is only shown when it returns
# True for the build's context (used for work that ships in its own PR).
UPDATES = [
    ("Dec 30", "fix", "Missed games count once in WAR",
     "Our wins number was marking players down twice for games they missed. Lamar Jackson's 2025 goes from 0.3 wins to 0.8. No letter grades or prices changed, but 255 \"Smart move\" calls did.", "/changes/"),
    ("Dec 30", "fix", "Free agent verdicts use the corrected positions",
     "We retrained them on the contracts we fixed today. Eight close calls drop one step, including Karl Brooks and Yaya Diaby, now Risky. No grades changed.", "/changes/"),
    ("Dec 30", "fix", "Elijah Higgins is a tight end",
     "We graded his Cardinals deal against wide receivers. It's now a Fair deal, not Team-friendly. We checked every contract for the same mistake and fixed 355, which moved some other grades.", "/changes/"),
    ("Dec 30", "new", "Why Aidan O'Connell has no grade",
     "His page now explains it in plain words and lists what 13 other backup quarterbacks signed for, with sources. It's market context, not a grade.", "/players/aidan-o-connell-qb/#why-no-grade"),
    ("Dec 30", "fix", "Newest deals had gaps",
     "The home page list now includes new veteran deals we can't grade, with the reason. Aidan O'Connell's was missing, and so was Elijah Higgins's graded one. "
     "Spencer Shrader's now shows the day he signed, Dec 19, and counts on our 2027 calls page, as a miss. No grades changed.", "/free-agents/calls/"),
    ("Dec 23", "new", "Aidan O'Connell's new Raiders deal",
     "Three years, $20 million, now on his page. It isn't graded, because too few backup quarterbacks have signed a deal like it. It's the first result for our 2027 free agent calls.", "/players/aidan-o-connell-qb/"),
    ("Dec 23", "redesign", "What our hit rate really means",
     "Our free agent calls now show how often they're right before a player signs, next to the score for always saying no. No grades changed.", "/guide/#hit-rate"),
    ("Dec 23", "new", "Close calls",
     "When a slightly different price would have changed a verdict, the contract page says so and names that price.", "/methods/#close-calls"),
    ("Dec 23", "redesign", "Easier to read",
     "Notes that ran in small capitals are normal sentences now, the smallest labels are bigger, and the More below button goes away once you scroll.", None),
    ("Dec 23", "redesign", "Search that knows what you mean",
     "Try JSN, pat mahomes, mahommes, dead cap or QB. Nicknames, short names, positions, common terms and small typos all find the right page.", None),
    ("Dec 23", "redesign", "Every deal on one player page",
     "Each player's page opens with all his contracts, both grades and the verdict. Contract pages now link to his other deals, his team and his position.", None),
    ("Dec 23", "redesign", "Charts that fit your phone",
     "Charts are redrawn for small screens, so nothing is cut off. On a keyboard, arrow keys read each mark.", "/positions/wr/"),
    ("Dec 23", "redesign", "Tools that open with an example",
     "Compare two deals and Build a deal now start with real players. Type a name to swap in your own.", "/compare/"),
    ("Dec 23", "redesign", "Closer matches in \"Players like him\"",
     "Free agent and contract pages now list the recent signers closest in age and production, whatever kind of deal they got. "
     "The deals behind each price keep their own list. No prices or grades changed.", "/free-agents/"),
    ("Dec 23", "redesign", "Our free agent calls, on the home page",
     "The home page now shows three of our calls: what we'd pay, the market's guess and the verdict. Start here and the FAQ explain them.", "/guide/#our-verdict"),
    ("Dec 23", "new", "Links that show what they are",
     "Share any page and the message shows a picture, a title and, for contracts, the verdict.", None),
    ("Dec 22", "redesign", "Our verdict first, on phones too",
     "Lists of deals and free agents now open with the price, the grades and the verdict. Every other column is one tap away.", "/free-agents/"),
    ("Dec 22", "redesign", "Clearer free agent pages",
     "Each page leads with our verdict and what we'd pay, and says which number is the market's guess. The rest folds into chapters.", "/free-agents/"),
    ("Dec 22", "fix", "Contract summaries say what decided it",
     "The sentence under each name now tells you whether the price or the terms drove the verdict. No grades changed.", None),
    ("Dec 17", "new", "Negotiation Game",
     "Negotiate a real contract against an easy, medium or hard opponent, for the player's side or the team's. "
     "Each side gets the shared facts plus its own private ones, and you're scored on the deal and how you got there.", "/arena/"),
    ("Dec 17", "new", "Save deal photo",
     "One image with everything that matters about a contract: the money, both grades and the fair range. "
     "Ready to text when someone asks whether that deal was any good.", "{deal}"),
    ("Dec 17", "new", "Upcoming free agents on every team page",
     "A Free agents tab shows who's up in the next three classes, what re-signing each one costs, "
     "the tag price and the 5th-year options.", "/teams/"),
    ("Dec 17", "new", "Grades back to {graded_from}",
     "Contracts are now graded from the {graded_from} league year on, so you can see how older deals aged.", "/positions/"),
    ("Dec 17", "new", "Build a deal with future caps",
     "Pick a signing year from {ny} on: each one comes with an estimated cap, and a table shows the deal against every season it covers.",
     "/builder/"),
    ("Dec 17", "redesign", "Tabs, rebuilt", "One bar that stays under the header. Tap anywhere on a tab.", None),
    ("Dec 17", "redesign", "A new homepage", "Tabs on the left for what's new, where to start and the numbers; newest deals on the right; more below.", None),
    ("Dec 22", "fix", "Grades that never depend on the computer",
     "A few players signed twice in one year at different positions, and some grades could change with the computer that built the site. "
     "Now the team's roster settles his position, and the same data always gives the same grades.", "/changes/"),
    ("Dec 22", "fix", "Contract pages on phones", "The summary at the top of each contract reads normally again instead of running under the grades.", None),
    ("Dec 17", "fix", "Newest deals follow trades", "A player who has moved shows both teams, and old deals no longer show up as new.", None),
    ("Dec 17", "fix", "Future free agent prices", "Veterans in the 2028 and later classes now count their current contract.", "/changes/"),
    ("Dec 17", "fix", "Cleaner sentences", "About 1,000 pages fixed: \"an edge rusher\", \"1 year\", surnames without Jr.", None),
    ("Dec 16", "redesign", "Menus, search and Fan view", "Press / to search anything. Fan view shows each contract in ten seconds.", None),
]

COMING = [
    ("Replay famous negotiations", "Take a real contract from the past into the Negotiation Game and see if you'd have done better."),
    ("Coaching contracts", "NFL and college head coach deals, graded for the coach and the school or team."),
    ("Fifth-year option calculator", "Pick any first-round pick and see his option price with and without a Pro Bowl."),
    ("College and high school", "Tools for players and families earlier in the process, starting with what a fair deal looks like."),
    ("Pressure stats for linemen", "Better grades for blockers and pass rushers once enough seasons of charting data exist."),
]


def section(ctx):
    """ctx: graded_from, ny, deal (a deal page URL for the photo example), and
    flags: has_history (grades reach back before 2022), has_team_now (newest deals follow trades)."""
    keep = []
    for d, kind, title, text, link in UPDATES:
        if title.startswith("Grades back to") and not ctx.get("has_history"):
            continue
        if title == "Newest deals follow trades" and not ctx.get("has_team_now"):
            continue
        keep.append((d, kind, title.format(**ctx), text.format(**ctx), link.format(**ctx) if link else None))
    new = [x for x in keep if x[1] == "new"]
    rest = [x for x in keep if x[1] != "new"]

    def card(i, x):
        d, _, title, text, link = x
        tag = "a" if link else "div"
        href = f' href="{esc(link)}"' if link else ""
        return (f'<{tag} class="new-card" style="--i:{i}"{href}><span class="new-badge">New</span><span class="new-date">{esc(d)}</span>'
                f'<h3>{esc(title)}</h3><p>{esc(text)}</p></{tag}>')

    def line(x):
        d, kind, title, text, link = x
        name = f'<a href="{esc(link)}">{esc(title)}</a>' if link else esc(title)
        return (f'<li><span class="kind {kind}">{"Redesign" if kind == "redesign" else "Fix"}</span>'
                f'<span><b>{name}</b> {esc(text)}</span><span class="new-date">{esc(d)}</span></li>')

    soon = "".join(f'<div class="soon" style="--i:{i}"><b>{esc(t)}</b><span>{esc(s)}</span></div>' for i, (t, s) in enumerate(COMING))
    return {
        "new": f'<div class="new-grid">{"".join(card(i, x) for i, x in enumerate(new))}</div>'
               f'<p class="small"><a href="/changes/">Every change to prices and grades &rarr;</a></p>',
        "also": f'<ul class="new-list">{"".join(line(x) for x in rest)}</ul>',
        "soon": f'<div class="soon-grid">{soon}</div><p class="small">Ideas, not promises. Tell us what you\'d use on the <a href="/contact/">contact page</a>.</p>',
    }
