"""Free agent player pages, team pages, and the search index."""
import html
import math

import numpy as np
import pandas as pd

import aging
import charts as C
import teams as TM
import valuation as V
import visuals as VZ
import war as W
import offseason as O
import smart as SM
import own_value as OV
from render import (MODE_SWITCH, POS_NAME, POSITIONS, SMART, a_grade, a_pos, cap_note, chapter, chip, close_text, esc, layout, money, pct, slug, surname, verdict_chip, write)

Z_FAIR = 0.497   # money score 34-66: FAIR
Z_FRIENDLY = 1.30  # money score 15-85: TEAM-/PLAYER-FRIENDLY


def _yr_range(y):
    lo, hi = f"{y[0]:.0f}", f"{y[2]:.0f}"
    return (lo if lo == hi else f"{lo}&ndash;{hi}") + (" yr" if hi == "1" else " yrs")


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
    floor_note = ("<p class='small'>The proven-star rule did more to set his price than these deals did.</p>" if fr.get("floor") else "")
    checks_html = "".join(f"<li>{esc(c)}</li>" for c in checks)
    return f"""<section class="panel reveal">
<h2>{title}</h2>
{C.zone_bar(cuts, markers, aria="Price zones from bargain to overpaid")}
<div class="sides">
  <div class="side-card"><h3>For {esc(surname(x['player']))}'s side</h3>
    <p><strong>Good for {esc(surname(x['player']))}:</strong> more than <span class="money">{money(cuts[2])}</span> a year.</p>
    <p><strong>Fair:</strong> <span class="money">{money(cuts[1])}</span> to <span class="money">{money(cuts[2])}</span>.</p>
    <p><strong>Bad for {esc(surname(x['player']))}:</strong> less than <span class="money">{money(cuts[1])}</span>; under <span class="money">{money(cuts[0])}</span> is a steal for the team.</p>
    <p class="small">Strong ask: <span class="money">{money(ask)}</span> a year for {ask_years} year{'s' if ask_years != 1 else ''}, with <span class="money">{g75:.0f}%</span> guaranteed.</p></div>
  <div class="side-card"><h3>For the team's side</h3>
    <p><strong>Good for the team:</strong> less than <span class="money">{money(cuts[1])}</span> a year.</p>
    <p><strong>Fair:</strong> <span class="money">{money(cuts[1])}</span> to <span class="money">{money(cuts[2])}</span>.</p>
    <p><strong>Bad for the team:</strong> more than <span class="money">{money(cuts[2])}</span>; over <span class="money">{money(cuts[3])}</span> is an overpay.</p>
    <p class="small">Smart deal: <span class="money">{money(smart)}</span> a year for {yrs} year{'s' if yrs > 1 else ''}, with about <span class="money">{g25:.0f}%</span> guaranteed.</p></div>
</div>
<p class="small">Smart deal and strong ask are the model's starting points, 0.3 spreads below and above the fair middle. They aren't advice for a particular team or player, and they can't see medicals, scheme, cap plans or what either side wants most.</p>
{team_line}
<div class="facts">
  <div><span>Fair middle</span><b class="money">{money(mid)}</b><em>{pct(fr['apy_pct_mid'])} of the cap</em></div>
  <div><span>Guarantee</span><b class="money">{g25:.0f}&ndash;{g75:.0f}%</b><em>of total value, comps' middle half</em></div>
  <div><span>Length, comps</span><b class="money">{_yr_range(fr['years'])}</b><em>smart length {yrs}</em></div>
  <div><span>Comparable deals</span><b class="money">{d['n']}</b><em>{'checks: ' + str(len(checks)) if checks else 'no special checks'}</em></div>
</div>
{length_table(x, mid, fr, yrs) if key == "free_agent" else ''}
{'<ul class="checks">' + checks_html + '</ul>' if checks_html else ''}
<details><summary>The deals behind this price</summary>{floor_note}<div class="table-wrap"><table><thead><tr><th>Player</th><th>Team</th><th class="num">Signed</th><th class="num">Age</th><th class="num">Prod.</th><th class="num">APY</th><th class="num">% cap</th></tr></thead><tbody>{''.join(comps)}</tbody></table></div></details>
</section>"""


ACC = {}
try:
    import json as _json, os as _os
    NOTES = _json.load(open(_os.path.join(_os.path.dirname(__file__), "..", "data", "player_notes.json")))
except FileNotFoundError:
    NOTES = {}


def length_table(x, mid, fr, smart_yrs):
    """Open-market price for each contract length."""
    bl = x.get("by_len") or {}
    if len(bl) < 2:
        return ""
    likely = int(round(fr["years"][1]))
    cells = []
    for n, r in sorted(bl.items()):
        lab = f"{n} year{'s' if n > 1 else ''}" + ("+" if n == max(bl) else "")
        tags = []
        if n == min(max(likely, 1), max(bl)):
            tags.append("most likely")
        if n == min(max(smart_yrs, 1), max(bl)):
            tags.append("smart length")
        cells.append(f"<div><span>{lab}</span><b class='money'>{money(mid * r)}</b><em>{' &middot; '.join(tags) if tags else '&nbsp;'}</em></div>")
    return (f"<h3>Price by contract length</h3><p>The fair middle above uses deals of every length, because nobody knows his length yet. "
            f"A one-year prove-it deal pays less per year than a long commitment, so once the length is known, this is the number to hold it to. "
            + (f"Tested on past free agents, the typical miss was {ACC['fa_blind_miss'] * 100:.0f}% before the length was known and {ACC['fa_known_miss'] * 100:.0f}% once it was." if ACC.get('fa_blind_miss') else "") + "</p>"
            f"<div class='facts'>{''.join(cells)}</div>")


def _prod_words(p):
    if p >= 90:
        return "elite, one of the very best at his position"
    if p >= 80:
        return "Pro Bowl level"
    if p >= 65:
        return "a clearly above-average starter"
    if p >= 45:
        return "a solid, middle-of-the-pack starter"
    if p >= 25:
        return "below the typical starter"
    return "a backup-level number"


def summary_box(x, meta, curves, table, deals):
    """Plain-English summary at the top of a free agent's page, for fans who
    just want the short version: what he should get, why, and what moves it."""
    cap = meta["cap_guess"]
    m = lambda p: p * cap / 100
    last = surname(x["player"])
    team = x["team"].split("/")[-1]
    pos_word = POS_NAME.get(x["position"], x["position"]).lower()
    fa = (x["detail"].get("free_agent") or {}).get("fr")
    st = (x["detail"].get("stay") or {}).get("fr")
    if not fa:
        return ""

    def price_line(fr, label):
        c = [m(v) for v in zones(fr)]
        return (f"<div class='sum-price'><h3>{label}</h3>"
                f"<p class='sum-mid'><span class='money'>{money(m(fr['apy_pct_mid']))}</span> a year</p>"
                f"<ul><li><strong>Going rate:</strong> <span class='money'>{money(c[1])}</span> to <span class='money'>{money(c[2])}</span></li>"
                f"<li><strong>Below the market:</strong> under <span class='money'>{money(c[1])}</span></li>"
                f"<li><strong>High side:</strong> <span class='money'>{money(c[2])}</span> to <span class='money'>{money(c[3])}</span></li>"
                f"<li><strong>Above the market:</strong> over <span class='money'>{money(c[3])}</span></li></ul></div>")

    prices = ""
    if st:
        prices += price_line(st, f"If he stays with the {esc(team)}")
    prices += price_line(fa, "If he hits the open market")

    # production, in words
    pf = V.production_for(table, x["gsis"], meta["next_year"], long=(x["position"] == "QB"))
    played = [sd for sd in pf["seasons"][:2] if sd["rate"] is not None]
    seasons_txt = " and ".join(f"{sd['season']} ({sd['games']} of {sd['of']} games{', season still going' if sd['season'] == meta['last_season'] and meta['in_progress'] else ''})" for sd in played)
    prod_p = (f"<p><strong>Production {x['prod']:.0f} out of 100.</strong> That means he played better per game than about "
              f"{x['prod']:.0f}% of {pos_word}s, which is {_prod_words(round(x['prod']))}. It comes from his per-game play in "
              f"{seasons_txt or 'his recent seasons'}{', with the latest season counting most' if len(played) > 1 else ''}.</p>") if x["prod"] > 0 else ""

    up, down, risks = [], [], []
    for n in (NOTES.get(x["gsis"]) or {}).get("risks", []):
        risks.append(f'{esc(n["text"])} (<a href="{esc(n["source"])}" rel="noopener">{esc(n["source_name"])}</a>)')
    if x["prod"] >= 70:
        up.append(f"His play. Production {x['prod']:.0f} puts him near the top of his position, and that's the biggest driver of the price.")
    elif x["prod"] < 40:
        down.append(f"His play. Production {x['prod']:.0f} is below most starters, and that's the biggest driver of the price.")
    curve = curves.get(x["position"])
    if curve:
        peak = curve["peak"]
        if x["age"] < peak - 0.5:
            up.append(f"His age. He's {x['age']:.0f}, and {pos_word}s usually peak around {peak}, so his best years should still be ahead or just starting.")
        elif x["age"] >= peak + 1.5:
            down.append(f"His age. He's {x['age']:.0f}, past the usual {pos_word} peak of {peak}, so teams expect him to slip over a long deal.")
        else:
            up.append(f"His age. At {x['age']:.0f} he's right at the usual {pos_word} peak, so teams are paying for his prime.")
    if pf["chronic"] and pf.get("star_exempt"):
        risks.append("He missed big parts of two of the last three seasons. Because he plays at a star level when healthy, his yearly price isn't cut for it: "
                     "teams have kept paying stars like him near the top of the market.")
    elif pf["chronic"]:
        down.append("Injuries. He missed 30% or more of a season hurt in two of the last three years, so his number is trimmed for that pattern.")
    elif pf["availability"] < 0.85:
        down.append(f"Missed time. He was out hurt for about {(1 - pf['availability']) * 100:.0f}% of games over his last three seasons. "
                    "One injury alone doesn't cut his price, but teams will ask about it.")
    elif pf["availability"] >= 0.95 and len(played) == 2 and sum(sd["games"] for sd in played) >= 0.85 * sum(sd["of"] for sd in played):
        up.append("Health. He's barely missed a game, so there's no injury discount.")
    if x.get("scarce", 1) > 1:
        up.append(f"Few like him. He's one of the top {O.SCARCE_TOP} {pos_word}s in this free agent class, and the best ones draw the most bidders "
                  f"(about +{(x['scarce'] - 1) * 100:.0f}% on the open market).")
    if fa.get("floor"):
        up.append("Star floor. A proven star in his prime isn't priced far below the top deal at his position.")
    if fa.get("anchor"):
        down.append("He was recently released, and the deal he signed after that counts toward his price.")
    elif fa.get("prior"):
        now_pct = fa["apy_pct_mid"]
        (up if fa["prior"] > now_pct else down).append(
            f"His last contract. His last veteran deal was {fa['prior']:.1f}% of the cap, and teams lean on that number a little.")
    if x.get("tag") and (x.get("times_tagged") or x["tag"] <= 1.3 * m(fa["apy_pct_mid"])):
        up.append(f"The franchise tag. The {esc(team)} can keep him for one year at about {money(x['tag'])}, which gives them leverage either way.")

    def lis(items):
        return "".join(f"<li>{i}</li>" for i in items)
    drivers = ""
    if up or down:
        drivers = ("<div class='sum-drivers'>"
                   + (f"<div><h3>Pushes his price up</h3><ul>{lis(up)}</ul></div>" if up else "")
                   + (f"<div><h3>Pulls his price down</h3><ul>{lis(down)}</ul></div>" if down else "")
                   + "</div>")

    protect = ""
    if risks:
        g25, g50, g75 = fa["gtd_share"]
        protect = (f"<div class='sum-risk'><h3>What a team should protect against</h3><ul>{lis(risks)}</ul>"
                   f"<p>These don't lower his fair yearly price. They change how the deal should be built: less guaranteed at signing "
                   f"(toward the low end of comparable deals, about {g25:.0f}% of the total), per-game roster bonuses so he's paid for the games he plays, "
                   f"and guarantees that become locked in one year at a time.</p></div>")

    # the bottom line
    fa_mid = m(fa["apy_pct_mid"])
    fc = [m(v) for v in zones(fa)]
    bottom = []
    if st:
        st_mid = m(st["apy_pct_mid"])
        gap = (fa_mid - st_mid) / fa_mid
        if gap > 0.05:
            bottom.append(f"If the {esc(team)} keep him at around {money(st_mid)}, they're getting a discount of about {gap * 100:.0f}% "
                          f"against the open market, because no other team gets to bid.")
        elif gap < -0.05:
            names = [deals[d].player for d, _ in (x["detail"]["stay"].get("comps") or [])[:6] if d in deals]
            names = list(dict.fromkeys(names))[:2]
            like = f", like {esc(' and '.join(names))}," if names else ""
            if x.get("rookie"):
                bottom.append(f"He's coming off his rookie deal ({money(x['apy'])} a year). Keeping him would cost the {esc(team)} about {money(st_mid)}, "
                              f"more than the open market's {money(fa_mid)}. Teams extending their own players coming off rookie deals{like} have paid a premium "
                              f"so the player never reaches free agency" + (", while open-market prices for a player with his injury history run lower." if pf["chronic"] and not pf.get("star_exempt") else "."))
            else:
                bottom.append(f"Keeping him would cost the {esc(team)} about {money(st_mid)}, a bit more than the open market's {money(fa_mid)}. "
                              f"Teams re-signing their own players{like} have often paid a premium to avoid losing them.")
        else:
            bottom.append(f"Staying or leaving, his price is about the same: around {money(fa_mid)} a year.")
    bottom.append(f"If your team signs him in free agency, {money(fc[1])} to {money(fc[2])} a year is the going rate. "
                  f"Over {money(fc[3])} is more than similar players get"
                  + (", which happens most with the top names in a class, where the highest bidder wins." if x.get("scarce", 1) > 1 else "."))

    return f"""<section class="panel summary reveal">
<p class="small">These are going rates from similar deals, not what we'd pay.</p>
<div class="sum-prices">{prices}</div>
{prod_p}
{drivers}
{protect}
<p class="sum-bottom"><strong>What the market will likely pay:</strong> {' '.join(bottom)}</p>
<p class="small">Opinion and analysis, from comparable deals. The details are below. <a href="/guide/">How it works</a>.</p>
</section>"""


def _own_reasons(x):
    """What moved our number away from the going rate, in plain words."""
    o, last = x["own"], surname(x["player"])
    age = x["age"]
    out = [f"<strong>His play:</strong> production {x['prod']:.0f} out of 100. Players like him go for about {money(o['rate'])} a year."]
    if age < 27.5:
        out.append(f"<strong>His age:</strong> he'll be {age:.0f}, and deals signed this young have held up best.")
    elif age < 29:
        out.append(f"<strong>His age:</strong> he'll be {age:.0f}. Deals signed past 27 give back less.")
    else:
        out.append(f"<strong>His age:</strong> he'll be {age:.0f}. Players this old have usually given back much less than they were paid, and that's the biggest cut to our number.")
    missed = 1 - o["availability"]
    if missed >= 0.05:
        cost = o["healthy"] - o["value"]
        out.append(f"<strong>His injuries:</strong> he's missed {missed * 100:.0f}% of games hurt over three seasons. "
                   + (f"If he'd never been hurt, we'd pay about {money(cost)} a year more." if cost >= 1 else "That only lowers our number a little."))
    else:
        out.append("<strong>His health:</strong> he's barely missed a game hurt.")
    if o["played_last"] < 0.75:
        out.append(f"<strong>Last season:</strong> {'he played ' + format(o['played_last'] * 100, '.0f') + '% of the games' if o['played_last'] else 'he hasn&rsquo;t played'}. Players coming off a short season have paid off less often.")
    return out, last


def _team_building(x):
    """Is paying this price a good way to build a team? Our opinion, by rule."""
    k, old = x["own"]["key"], x["age"] >= 29.5
    if k == "bad":
        return "No. The price is well past what he's likely to give back, so the rest of the roster pays for it."
    if x["position"] == "QB" and k == "risky":
        return "Maybe. Good quarterbacks are hard to find, so a team without another option can live with it. We'd still hold the line near our number."
    if k == "risky":
        return ("Only for a team that's ready to win now, and only on a short deal." if old else
                "Only for a team that's ready to win now, ideally with a quarterback on a rookie deal. A rebuilding team should pass at this price.")
    if old:
        return "Yes, on a short deal for a team trying to win now. A rebuilding team shouldn't pay for these years."
    return "Yes. He's young enough to help for the whole deal, and the price leaves money for the rest of the roster."


def verdict_box(x, meta):
    """Our own verdict, first on the page: what we'd pay, whether the expected
    price is a good idea, who it helps, the risk, and the team-building call."""
    o = x.get("own")
    if not o:
        return ""
    reasons, last = _own_reasons(x)
    lk = x.get("likely")
    k, ask, val = o["key"], money(o["market"]), money(o["value"])
    worth = {"good": f"Yes. We think he'll give back about {val}.",
             "worth": f"Yes. We think he'll give back about {val}.",
             "risky": (f"Not quite. We think he'll give back about {val}." if o["market"] > o["value"] else
                       f"Maybe. He could give back about {val}, but deals like his fail about as often as they work."),
             "bad": f"No. We think he'll give back only about {val}."}[k]
    who = {"good": "The team. He should give back more than he's paid.",
           "worth": f"Both sides. {esc(last)} gets paid for what he does, and the team gets what it pays for.",
           "risky": f"{esc(last)}, more than the team.",
           "bad": f"{esc(last)}. The team is likely to regret it."}[k]
    p, n = OV.odds(k, OV.FIT["unsigned"])
    risk = (f"We'd have called {n} past deals a bad deal, and {(1 - p) * 100:.0f}% of them didn't pay off." if k == "bad" else
            f"We'd have called {n} past deals {'a good deal' if k == 'good' else o['label'].lower()}, and {p * 100:.0f}% of them paid off.")
    risk += (" That's a small sample." if n < 30 else "") + ' <a href="/free-agents/#hit-rate">How often our verdicts are right</a>.'
    for note in (NOTES.get(x["gsis"]) or {}).get("risks", []):
        risk += f' {esc(note["text"])} (<a href="{esc(note["source"])}" rel="noopener">{esc(note["source_name"])}</a>)'
    if lk:
        src = lambda q: f'<a href="{esc(q["url"])}" rel="noopener">{esc(q["name"])}</a>'
        ps = "".join(f"<li>{esc(q['terms'])} ({src(q)})</li>" for q in lk["entry"]["projections"])
        also = "".join(f"<li>{esc(q['text'][0].upper() + q['text'][1:])} ({src(q)}). Not counted: it's a floor, a ceiling or an asking price.</li>"
                       for q in lk["entry"].get("also", []))
        market = f"""<p class="small">Market's guess, not ours: <span class="money">{ask}</span> a year.</p>
<details><summary>Where the market's guess comes from</summary>
<p class="small">Halfway between what similar players get ({money(lk['fair'])}) and the average of these published projections:</p>
<ul class="small">{ps}{also}</ul></details>"""
    else:
        market = f'<p class="small">Going rate, not our number: <span class="money">{ask}</span> a year. It comes from similar deals. Nobody we trust has published a projection for him yet.</p>'
    return f"""<section class="panel reveal verdict-box" id="verdict">
<p class="kicker">Our verdict</p>
<h2>{verdict_chip(o)} at {"the market's guess of" if lk else "the going rate of"} {ask} a year</h2>
{close_text(o["close"], "we'd say")}
<div class="sum-prices"><div class="sum-price"><h3>What we'd pay</h3><p class="sum-mid"><span class="money">{val}</span> a year</p></div></div>
<dl class="verdict-qa">
<div><dt>Is he worth {ask}?</dt><dd>{worth}</dd></div>
<div><dt>Who does it help?</dt><dd>{who}</dd></div>
<div><dt>How risky is it?</dt><dd>{risk}</dd></div>
<div><dt>Is it a good way to build a team?</dt><dd>{_team_building(x)}</dd></div>
</dl>
<h3>Why we'd pay {val}</h3><ul>{''.join(f'<li>{r}</li>' for r in reasons)}</ul>
{market}
<p class="small">Our opinion, from how past deals turned out. <a href="/methods/#own-value">How we got it</a>.</p></section>"""


def fa_player_page(x, meta, curves, team_info, deals, url_of, table, all_pro):
    cap = meta["cap_guess"]
    pos = x["position"]
    curve = curves.get(pos)
    head = f"""<p class="kicker"><a href="/free-agents/">{meta['next_year']} free agents</a> &middot; {esc(POS_NAME.get(pos, pos))}</p>
<div class="deal-head"><div><h1>{esc(x['player'])}</h1>
<p class="lede">{esc(x['team'])}. Age {x['age']:.1f} next season. Production {x['prod']:.0f} at his position, from his last two seasons.</p></div></div>
<p class="opinion">Projections are opinion and analysis, published before he signs. Dollar figures use {cap_note(meta)}.</p>
<dl class="terms">
  <div><dt>Current deal</dt><dd>{money(x['apy'])}/yr{'<br><a class="small" href="/free-agents/franchise-tag/">on the franchise tag</a>' if x.get('times_tagged') else ''}</dd></div>
  <div><dt>Signed</dt><dd>{int(x['year_signed'])}</dd></div>
  <div><dt>Years</dt><dd>{int(x['years']) if pd.notna(x['years']) else '&ndash;'}</dd></div>
  <div><dt>{"We'd pay" if x.get('own') else 'Going rate'}</dt><dd>{money(x['own']['value'] if x.get('own') else x['free_agent'][1] * cap / 100)}</dd></div>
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
        age_html = f"""<section class="panel reveal">
<p>How production changes with age for {esc(a_pos(pos))}, from every player who played two seasons in a row (0 = the peak, at {peak}). He's {x['age']:.0f}, {where}. If he follows the usual curve his production goes {proj_txt}. The smart length is the years before he's expected to slip more than 12 points, kept within what comparable deals ran.</p>
{C.age_curve(curve['level'], x['age'], yrs, pos_label=POS_NAME.get(pos, pos), aria='Age curve for the position')}
<p class="small">Players who get cut after a bad year drop out of the data, so curves like this flatter older players a little. That's why the smart length stays on the short side.</p></section>"""
    wins_html = fa_wins_tag(x, meta)
    links = (f'<p><a class="button" href="/builder/?player={esc(x["player"])}">Open him in the deal builder</a> '
             f'<a class="button" href="/free-agents/{x["slug"]}/brief/">Printable negotiation brief</a></p>')
    if isinstance(x.get("player_page"), str) and x["player_page"].startswith("http"):
        links += f'<p class="small">Check his contract history at <a href="{esc(x["player_page"])}" rel="noopener">Over The Cap</a>.</p>'
    # ---- our verdict stays open; everything about the market folds into chapters
    last = surname(x["player"])
    lo, hi = (html.unescape(money(v * cap / 100)) for v in zones(x["detail"]["free_agent"]["fr"])[1:3])
    n_sim = len(x.get("closest", [])) + len(x.get("similar", []))
    market_title, market = f"What the market pays players like {esc(last)}", summary_box(x, meta, curves, table, deals)
    chapters = [
        ("market", market_title, f"Similar deals point to {lo} to {hi} a year on the open market.", market),
        ("ranges", "Good and bad prices for each side", f"Where a price starts to favor {last} or the team, if he stays or leaves.", scen),
        ("similar", "Players like him, and what they signed", f"{n_sim} past deals, and how they turned out.", similar_section(x, meta, deals, url_of)),
        ("wins", "Wins and the franchise tag", x.get("tag_text") or "How many wins his play is worth, and what the tag would cost.", wins_html),
        ("length", "How long to sign him for", f"Our smart length is {yrs} year{'s' if yrs != 1 else ''}." if curve else "", age_html),
        ("production", "How he's played, and how we built his number", f"Production {x['prod']:.0f} out of 100 at his position.", prod_html + math_panel(x, meta, table)),
    ]
    lead = verdict_box(x, meta)
    if not lead:  # too small a price for a verdict of ours, so the market's answer leads
        lead, chapters = f"<h2>{market_title}</h2>" + market, chapters[1:]
    chapters = [c for c in chapters if c[3]]
    nav = {"market": "The market", "ranges": "Price ranges", "similar": "Similar deals", "wins": "Wins and tag", "length": "Length", "production": "Production"}
    chips = "".join(f'<a href="#ch-{c[0]}">{nav[c[0]]}</a>' for c in chapters)
    foot = f"""<div class="tsv-foot fa-foot"><nav class="chap-nav" aria-label="Chapters">{chips}</nav>{MODE_SWITCH}</div>"""
    body = (head + lead + foot + "".join(chapter(*c) for c in chapters) + links
            + '<script src="/static/deal.js" defer></script>')
    return layout(f"{x['player']}: {meta['next_year']} free agent", body, active="/free-agents/",
                  description=(f"We'd pay {x['player']} {money(x['own']['value'])} a year. {'The market\'s guess' if x.get('likely') else 'The going rate'} is {money(x['own']['market'])}. Our verdict: {x['own']['label']}." if x.get("own")
                               else f"What a fair deal looks like for {x['player']} in {meta['next_year']}, for the player and for the team."),
                  share=f"{x['player']}, {meta['next_year']} free agent" + (f": {x['own']['label']}" if x.get("own") else ""))


def similar_section(x, meta, deals, url_of):
    cap = meta["cap_guess"]
    def row(did):
        c = deals.get(did)
        if c is None:
            return ""
        name = f'<a href="{url_of[did]}">{esc(c.player)}</a>' if did in url_of else esc(c.player)
        verdict = chip(c.verdict) if isinstance(c.verdict, str) and c.verdict else '<span class="small">before grades</span>'
        sm = SM.chip(SMART.get(did)) if did in SMART else ""
        return (f"<tr><td>{name}</td><td class='num'>{c.age:.1f}</td><td class='num'>{c.prod_pct:.0f}</td><td class='num'>{money(c.apy)}</td>"
                f"<td class='num'>{money(c.apy_pct * cap / 100)}</td><td>{esc(str(c.team).split('/')[-1])}</td><td class='num'>{c.year_signed}</td><td>{esc(V.TYPE_LABEL.get(c.deal_type, ''))}</td><td>{verdict}{(' ' + sm) if sm else ''}</td><td class='small'>{esc(O.outcome(c))}</td></tr>")
    recent = "".join(row(did) for did in x.get("closest", []))
    hist = "".join(row(did) for did in x.get("similar", []))
    head = ("<thead><tr><th>Player</th><th class='num'>Age</th><th class='num'>Prod.</th>"
            f"<th class='num'>APY</th><th class='num'>In {meta['next_year']} $</th><th>Team</th><th class='num'>Signed</th><th>Type</th><th>Grade</th><th>What happened</th></tr></thead>")
    if not recent and not hist:
        return ""
    return f"""<section class="panel reveal">
<p>Same position, closest in age and production. Pay plays no part in who makes these lists. "In {meta['next_year']} $" puts each deal's share of the cap in {meta['next_year']} money, so a 2016 deal and a 2026 deal compare fairly.</p>
{('<h3>Most like him, last few years</h3><p class="small">For comparison. The price weighs the kind of deal too, so it leans on a different set, listed under each price in <a href="#ch-ranges">Good and bad prices for each side</a>.</p><div class="table-wrap"><table>' + head + '<tbody>' + recent + '</tbody></table></div>') if recent else ''}
{('<h3>From past years</h3><p class="small">Older deals don\'t set his price (markets move), but they show how deals like this have worked out.</p><div class="table-wrap"><table>' + head + '<tbody>' + hist + '</tbody></table></div>') if hist else ''}
</section>"""


def math_panel(x, meta, table):
    """How his production and price were built, step by step."""
    pf = V.production_for(table, x["gsis"], meta["next_year"], long=(x["position"] == "QB"))
    ss = pf["seasons"]
    use = list(zip(ss[:2], V.SEASON_W))
    reach = any(sd["games"] < 0.5 * sd["of"] for sd in ss[:2])
    if reach:
        use.append((ss[2], V.REACH_BACK_W))
    rows, den = [], 0.0
    parts = []
    for sd, w in use:
        if sd["rate"] is None:
            rows.append(f"<tr><td>{sd['season']}</td><td class='num'>&ndash;</td><td class='num'>0 of {sd['of']}</td><td class='num'>{w * 100:.0f}%</td><td class='num'>0%</td></tr>")
            continue
        share = min(1.0, sd["games"] / sd["of"])
        parts.append((sd, w * share))
        den += w * share
    for sd, ww in parts:
        rows.append(f"<tr><td>{sd['season']}{' (in progress)' if sd['season'] == meta['last_season'] and meta['in_progress'] else ''}</td>"
                    f"<td class='num'>{sd['rate']:.0f}</td><td class='num'>{sd['games']} of {sd['of']}</td>"
                    f"<td class='num'>{dict(zip([s['season'] for s, _ in use], [w for _, w in use]))[sd['season']] * 100:.0f}%</td>"
                    f"<td class='num'><strong>{ww / den * 100:.0f}%</strong></td></tr>")
    chronic = (" He was out hurt for 30%+ of a season in two of the last three. He's elite per game in two of his last three seasons, so, like other stars, he isn't trimmed for it." if pf.get("star_exempt")
               else " He was out hurt for 30%+ of a season in two of the last three, so the number is trimmed for availability." if pf["chronic"] else "")
    reach_txt = (" One of his last two seasons was cut short (under half the games), so the season before that counts too: one injury shouldn't define him."
                 if reach else "")
    cap = meta["cap_guess"]
    fa = x["detail"].get("free_agent", {}).get("fr", {})
    checks = []
    if fa.get("smooth_k") and abs(fa["smooth_k"] - 1) >= 0.03:
        checks.append(f"Smoothed {'down' if fa['smooth_k'] < 1 else 'up'} {abs(fa['smooth_k'] - 1) * 100:.0f}%: the price is averaged with players 4 and 8 production points either side, so a small gap can't swing it.")
    if fa.get("floor"):
        checks.append("Top-of-market floor: a proven star in his prime can't be priced below most of the top deal at his position.")
    if fa.get("anchor"):
        checks.append("Recently released: the deal he signed after counts toward the price.")
    elif fa.get("prior"):
        checks.append(f"His last veteran deal ({fa['prior']:.1f}% of the cap) counts {fa['prior_w'] * 100:.0f}%.")
    if x.get("scarce", 1) > 1:
        checks.append(f"Top {O.SCARCE_TOP} at his position in this class: +{(x['scarce'] - 1) * 100:.0f}% on the open market.")
    curve = ""
    if x.get("curve"):
        curve = (f"<h3>How the price moves with production</h3><p>The gray line is the open-market price for {esc(a_pos(x['position']))} his age at each production level, "
                 f"before any player-specific checks. The red dot is him{' (after his checks)' if checks else ''}. A steep stretch means a few points of production matter a lot there.</p>"
                 + C.price_curve(x["curve"], x["prod"], x["free_agent"][1] * cap / 100))
    return f"""<section class="panel reveal"><h2>How his number is built</h2>
<p><strong>Production {x['prod']:.0f}</strong> is how well he played per game, as a percentile against every {esc(POS_NAME.get(x['position'], x['position']).lower())} that season (0 to 100). Each season counts by its weight times the share of games he played.{reach_txt}{chronic} <a href="/guide/#production">What goes into it</a>.</p>
<div class="table-wrap"><table><thead><tr><th>Season</th><th class="num">Per-game production</th><th class="num">Games</th><th class="num">Base weight</th><th class="num">Counts</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
<p><strong>Price.</strong> Fair Catch finds the deals signed by players at his position closest to him in age and production (and, for an extension, draft range), moves each to the {meta['next_year']} market, and takes the weighted middle. Then the checks:</p>
{'<ul class="checks">' + ''.join(f'<li>{esc(c)}</li>' for c in checks) + '</ul>' if checks else '<p class="small">No special checks applied.</p>'}
{curve}</section>"""


def fa_wins_tag(x, meta):
    cap = meta["cap_guess"]
    ly = meta["last_season"]
    proj = W.wins_for_prod(x["position"], x["prod"])
    fa_mid = x["free_agent"][1]
    paid = W.wins_paid(fa_mid, meta["next_year"] - 1, x["position"])
    scarce = ""
    if x.get("scarce", 1) > 1:
        scarce = (f"<p><strong>&#9733; Top {O.SCARCE_TOP} at his position in this class</strong> (number {x['class_rank']} of {x['class_n']} by production). "
                  f"The best free agents at a position draw the most bidders, so his open-market price includes a {(x['scarce'] - 1) * 100:.0f}% premium, "
                  f"measured on past classes. Without it the middle would be {money(x['free_agent_base'][1] * cap / 100)}.</p>")
    tag = ""
    if x.get("tag"):
        times = x.get("times_tagged", 0)
        tt = {0: "", 1: " He was tagged last year, so a second tag costs 120% of his last salary.",
              2: " He's been tagged two years running, so a third tag costs 144% or the quarterback tag."}.get(min(times, 2), "")
        tag = f"""<h3>The franchise tag</h3>
<p>Tagging him would cost about <span class="money">{money(x['tag'])}</span> for one year, against an open-market middle of <span class="money">{money(fa_mid * cap / 100)}</span>.{tt}
<strong>{esc(x.get('tag_label', ''))}.</strong> {esc(x.get('tag_text', ''))} <a href="/free-agents/#franchise-tag">How the tag works</a>.</p>"""
    return f"""<section class="panel reveal">
<div class="facts">
  <div><span>WAR {ly}</span><b class="money">{W.fmt(x.get('war_last'))}</b><em>wins above replacement{', season in progress' if meta['in_progress'] else ''}</em></div>
  <div><span>WAR {ly - 1}</span><b class="money">{W.fmt(x.get('war_prev'))}</b><em>the season before</em></div>
  <div><span>Projected WAR</span><b class="money">{W.fmt(proj)}</b><em>a full season at production {x['prod']:.0f}</em></div>
  <div><span>Wins the fair price buys</span><b class="money">{W.fmt(paid)}</b><em>at {money(W.win_price_m(meta['next_year'] - 1, cap))} a win</em></div>
</div>
<p class="small">{'He projects to give more wins than his fair price pays for.' if proj is not None and paid is not None and proj > paid * 1.1 else 'His projected wins and his fair price line up.' if proj is not None and paid is not None and proj >= paid * 0.9 else 'His fair price pays for more wins than his production projects to give: the market pays some players for upside or position.' if proj is not None and paid is not None else ''} <a href="/guide/#war">What WAR means here</a>.</p>
{scarce}{tag}</section>"""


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
<h2>All 32 teams, {T['season']}</h2>
<div class="team-grid">{''.join(cards)}</div>
<details class="panel reveal blueprint">
<summary><h2>The blueprint, measured</h2><span class="small">What the teams that went furthest spent their cap on.</span></summary>
<p>Every season from {TM.FIRST} to {T['done']}, grouped by how far each team went. Medians, except the rookie-deal row, which is the share of teams. Cap hits are for players on the roster that season, from Over The Cap's year-by-year tables; results from nflverse. Champions in this span: {esc(champs)}.</p>
<div class="table-wrap"><table><thead><tr><th>Measure</th>{head}</tr></thead><tbody>{''.join(rows)}<tr><td class="small">Team seasons</td>{nrow}</tr></tbody></table></div>
<p><strong>What stands out:</strong> the further a team went, the more it spent on the quarterback ({bp['qb_pct']['tiers']['champ']:.1f}% of the cap for champions, {bp['qb_pct']['tiers']['won1']:.1f}% for teams that won a playoff game, {bp['qb_pct']['tiers']['missed']:.1f}% for teams that missed). Teams that missed spent more on their top running back ({bp['rb_pct']['tiers']['missed']:.1f}% against {bp['rb_pct']['tiers']['final4']:.1f}% for the final four). On most other measures the winners look a lot like everyone else, so <em>how well</em> the money is spent matters more than where it goes. That's what the contract grades measure.</p>
<p class="small">Build checks on each team page ask whether the team sits inside the middle half of the final-four teams. It's a pattern from past winners, not a rule.</p>
</details>
<p class="opinion">Team reads and grades are opinion and analysis.</p>"""
    return layout("Teams", body, active="/teams/", description="How every team's cap is built, compared with the teams that win.")


def _year_nav(t, year, now):
    links = []
    for y in sorted(t["seasons"], reverse=True):
        href = f"/teams/{slug(t['team'])}/" + ("" if y == now else f"{y}/")
        cur = ' aria-current="page"' if y == year else ""
        links.append(f'<a href="{href}"{cur}>{y}</a>')
    return f'<nav class="years" aria-label="Season">{"".join(links)}</nav>'


def team_war(ro, year):
    """WAR of the players on a team's roster that season."""
    rows = []
    for r in ro.itertuples():
        w = W.get(r.gsis_id, year) if isinstance(r.gsis_id, str) else None
        rows.append((r, w))
    total = sum(w for _, w in rows if w)
    return total, sorted([x for x in rows if x[1]], key=lambda x: -x[1])


def tabs(items, default):
    """items: [(id, label, html)]. Without JavaScript every panel shows, one after another."""
    nav = "".join(f'<a role="tab" href="#{i}" data-tab="{i}"{" aria-selected=\"true\"" if i == default else ""}>{esc(l)}</a>' for i, l, _ in items)
    panels = "".join(f'<section class="tabpanel" id="{i}" role="tabpanel" data-label="{esc(l)}">{h}</section>' for i, l, h in items)
    return f'<nav class="tabs" role="tablist" aria-label="Team sections">{nav}</nav><div class="tabpanels" data-default="{default}">{panels}</div><script src="/static/tabs.js" defer></script>'


def upcoming_fa_section(t, now, fa_url, future, player_url):
    """Every upcoming free agent on this roster: next year's class in full,
    then the classes after it (rookie deals and veterans), with what each costs."""
    capn = V.cap_for(now + 1)
    player_url = player_url or {}
    fas = sorted(t["fas"], key=lambda x: -(x["stay"][1] if x.get("stay") else 0))
    team = t["team"]
    later = {fy: [x for x in rows if x["team"] == team] for fy, rows in (future or {}).items()}
    if not fas and not any(later.values()):
        return "", ""
    keep_all = sum(x["stay"][1] * capn / 100 for x in fas if x.get("stay"))

    def link(name, gsis, fallback=None):
        u = fallback or player_url.get(str(gsis))
        return f"<a href='{u}'>{esc(name)}</a>" if u else esc(name)

    rows = "".join(
        f"<tr><td>{link(x['player'], x.get('gsis'), fa_url(x))}</td><td>{esc(x['position'])}</td><td class='num'>{x['age']:.1f}</td><td class='num'>{W.fmt(x.get('war_last'))}</td>"
        f"<td class='num'>{money(x['stay'][1] * capn / 100) if x.get('stay') else '&ndash;'}</td>"
        f"<td class='num'>{money(x['tag']) if x.get('tag') else '&ndash;'}<br><span class='small'>{esc(x.get('tag_label') or '')}</span></td></tr>" for x in fas)
    kp = VZ.kpis([(len(fas), "int", str(len(fas)), f"free agents after the {now} season"),
                  (keep_all, "money", money(keep_all), "a year to re-sign all of them at fair prices"),
                  (None, "text", esc(fas[0]["player"]) if fas[0].get("stay") else "&ndash;",
                   f"the priciest to keep ({money(fas[0]['stay'][1] * capn / 100)} a year)" if fas[0].get("stay") else "no fair price yet")]) if fas else ""
    html = [f"""<section class="panel reveal"><h2>Free agents in {now + 1}</h2>
<p>Every player whose deal runs out after the {now} season: what a fair re-signing costs, and what the <a href="/free-agents/franchise-tag/">franchise tag</a> would cost for one year. Names link to each player's full free agent page.</p>
{kp}
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Age</th><th class="num">WAR {now}</th><th class="num">Fair to re-sign</th><th class="num">Tag</th></tr></thead><tbody>{rows}</tbody></table></div>
<p class="small">Dollars at the expected {now + 1} cap (${capn:.0f}M). Opinion and analysis.</p></section>""" if fas else ""]
    for fy, xs in later.items():
        if not xs:
            continue
        r2 = "".join(
            f"<tr><td>{link(x['player'], x.get('gsis'))}<br><span class='small'>{'rookie deal' if x['rookie'] else 'veteran deal'}</span></td><td>{esc(x['position'])}</td>"
            f"<td class='num'>{x['age']:.1f}</td><td class='num'>{W.fmt(x.get('war'))}</td><td class='num'>{money(x['apy'])}</td>"
            f"<td class='num nowrap'><strong>{money(x['value'])}</strong><br><span class='small'>{esc(x['kind'].lower())}</span></td>"
            f"<td class='num'>{money(x['option']) if x.get('option') else '&ndash;'}</td><td class='small'>{esc(x['note'])}</td></tr>" for x in xs)
        html.append(f"""<section class="panel reveal"><h2>Free agents in {fy}</h2>
<p>{len(xs)} player{'s' if len(xs) != 1 else ''} whose deal{'s run' if len(xs) != 1 else ' runs'} out after the {fy - 1} season. Rookie deals show what an extension is worth now; veterans show what they'd sign for on the open market at the age they'll be. See the whole league's <a href="/free-agents/future/#class-{fy}">{fy} class</a>.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Age in {fy}</th><th class="num">WAR {now}</th><th class="num">Current APY</th><th class="num">Fair now</th><th class="num">5th-year option</th><th>Timing</th></tr></thead><tbody>{r2}</tbody></table></div></section>""")
    # a short strip for the Overview tab: the biggest names up next
    top = fas[:5]
    strip = ""
    if top:
        chips = "".join(f"<li><a href='{fa_url(x)}'><strong>{esc(x['player'])}</strong> <span class='small'>{esc(x['position'])}"
                        f"{', fair ' + money(x['stay'][1] * capn / 100) if x.get('stay') else ''}</span></a></li>" for x in top)
        strip = (f'<section class="panel reveal"><h2>Up next in free agency</h2><p>{len(fas)} player{"s" if len(fas) != 1 else ""} '
                 f'can leave after the {now} season. The biggest:</p><ul class="fa-strip">{chips}</ul>'
                 f'<p class="small"><a href="#free-agents">All of their upcoming free agents, through {max(later) if later else now + 1}</a></p></section>')
    return "".join(html), strip


def team_page(t, T, url_of, fa_url, year=None, future=None, player_url=None):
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
    twar, wrows = team_war(ro, year)
    wmap = {r.otc_id: w for r, w in wrows}
    grp = ro.groupby("position").cap.sum().sort_values(ascending=False, kind="stable")
    bars = [{"label": p, "value": float(v), "part": float(ro[(ro.position == p) & ro.own].cap.sum()),
             "tip": f"{POS_NAME.get(p, p)}|{money(v)} ({100 * v / capy:.1f}% of cap)|Drafted here: {money(float(ro[(ro.position == p) & ro.own].cap.sum()))}"}
            for p, v in grp.items() if p in POS_NAME]
    spend_svg = C.columns(bars, ylabel="Cap hits, $M", aria="Cap spending by position")
    top_rows = "".join(f"<tr><td>{esc(r.player)}</td><td>{esc(r.position)}</td><td class='num'>{money(r.cap)}</td>"
                       f"<td class='num'>{100 * r.cap / capy:.1f}%</td><td class='num'>{W.fmt(wmap.get(r.otc_id))}</td><td>{'Drafted here' if r.own else ''}{' &middot; rookie deal' if r.rookie else ''}</td></tr>"
                       for r in ro.head(15).itertuples())
    price = W.win_price_m(year)
    games = W.STATE["games"].get(year, 17)
    full = games >= 16
    war_rows = "".join(f"<tr><td>{esc(r.player)}</td><td>{esc(r.position)}</td><td class='num'>{w:.1f}</td><td class='num'>{money(r.cap)}</td>"
                       f"<td>{'rookie deal' if r.rookie else ''}</td></tr>" for r, w in wrows[:10])
    rookie_war = sum(w for r, w in wrows if r.rookie)
    head = f"""<p class="kicker"><a href="/teams/">Teams</a> &middot; {year}</p>
<div class="deal-head"><div><h1>{esc(t['city'])} {esc(t['team'])}</h1>
<p class="lede">{year}: {rtxt}. {esc(S['result'])}.{(' <strong>' + esc(t['window']) + '.</strong> ' + esc(t['window_note'])) if is_now else ''}</p></div>
<div class="stamps">{_stamp('Build', bg)}{_stamp('Deals', t['fo_grade']) if is_now else ''}</div></div>
{_year_nav(t, year, now)}"""
    terms = f"""<dl class="terms">
  <div><dt>{year} cap on the roster</dt><dd>{money(m['spent'])}</dd></div>
  <div><dt>Roster WAR</dt><dd>{twar:.1f}</dd></div>
  <div><dt>Highest-paid QB</dt><dd>{esc(m['qb_name'])}</dd></div>
  <div><dt>QB cap hit</dt><dd>{m['qb_pct']:.1f}%</dd></div>
  <div><dt>On players they drafted</dt><dd>{m['own_share']:.0f}%</dd></div>
  {f"<div><dt>Committed for {now + 1}</dt><dd>{money(t['next_committed'])}</dd></div>" if is_now else ''}
  {f"<div><dt>{now + 1} room at the expected cap</dt><dd>{money(V.cap_for(now + 1) - t['next_committed'])}</dd></div>" if is_now else ''}
</dl>"""
    war_html = f"""<section class="panel reveal"><h2>Wins above replacement</h2>
<p>Add up every player's <a href="/guide/#war">WAR</a> and you get what this roster gave above a team of minimum-salary fill-ins, which would win about 3 games in 17. This roster: <span class="money">{twar:.1f}</span> WAR{', so far this season' if not full else ''}, so about <span class="money">{3.0 * games / 17 + twar:.1f}</span> wins expected{(' against ' + str(int(rec['w'])) + ' actual') if rec else ''}. Players on rookie deals gave <span class="money">{rookie_war:.1f}</span> of it.</p>
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">WAR</th><th class="num">Cap hit</th><th></th></tr></thead><tbody>{war_rows}</tbody></table></div>
<p class="small">A win above replacement cost about {money(price)} in {year} on the open market. WAR is spread across positions the way the market pays them, so it's a guide, not a box score.</p></section>"""
    build_html = f"""<section class="panel reveal"><h2>Built like a winner?</h2>
<p>Each row compares the {year} roster with the middle half of the final-four teams since {TM.FIRST} (gray band, with the median marked). The dot is this team: inside the band is a check. Build grade: {bg} ({sum(1 for c in S['checks'] if c[-1])} of {len(S['checks'])} checks).</p>
{chk}</section>"""
    money_html = f"""<section class="panel reveal"><h2>Where the money went in {year}</h2>
<p>Cap hits by position for players on the roster. The red part went to players the team drafted. Dead money for players who'd left isn't in the free data, so totals run below the cap.</p>
{spend_svg}
<div class="table-wrap"><table><thead><tr><th>Player</th><th>Pos</th><th class="num">Cap hit</th><th class="num">% of cap</th><th class="num">WAR</th><th></th></tr></thead><tbody>{top_rows}</tbody></table></div></section>"""
    if not is_now:
        body = head + terms + tabs([("overview", "Overview", war_html), ("roster", "Roster & cap", money_html + build_html)], "overview")
        body += '<p class="opinion">Team reads and grades are opinion and analysis. Cap figures from Over The Cap via nflverse.</p>'
        return layout(f"{t['city']} {t['team']} {year}", body, active="/teams/", description=f"How the {t['team']} roster was built in {year}.")

    # ---- current season
    fa_html, fa_strip = upcoming_fa_section(t, now, fa_url, future, player_url)
    advice = f'<section class="panel reveal"><h2>This offseason</h2>{offseason_advice(t, T["blueprint"])}<p class="small">See the <a href="#offseason">{now + 1} offseason</a> tab for who to cut or keep, and <a href="#free-agents">Free agents</a> for every player whose deal runs out.</p></section>'
    hist = t["history"]
    series = [(str(int(r.season)), float(r.pct * 100), f"{int(r.season)}|{int(r.w)}-{int(r.l)}|Point diff {int(r.diff):+d}|"
               + ("Won the title" if r.champion else TM.RESULT.get(int(r.reached), "")))
              for r in hist.itertuples()]
    results = (f'<section class="panel reveal"><h2>Results since {TM.FIRST}</h2>{C.line(series, ylabel="Win %", aria="Win percentage by season")}'
               f'<p class="small">Pick a year at the top to see how that season\'s roster was built.</p></section>')
    g = t["deals"].sort_values("team_score", ascending=False, kind="stable")

    def deal_rows(df):
        return "".join(f"<tr><td><a href='{url_of[r.deal_id]}'>{esc(r.player)}</a><br><span class='small'>{esc(r.position)} &middot; {r.year_signed}</span><span class='ph-row'>{chip(r.verdict)}</span><span class='ph-row'>{SM.chip(SMART.get(r.deal_id))}</span></td>"
                       f"<td class='num'>{money(r.apy)}</td><td><span class='stamp sm team'><span class='grade'>{esc(r.team_grade)}</span></span></td><td>{chip(r.verdict)}</td><td>{SM.chip(SMART.get(r.deal_id))}</td></tr>"
                       for r in df.itertuples() if r.deal_id in url_of)
    best, worst = deal_rows(g[g.apy >= 3].head(6)), deal_rows(g[g.apy >= 3].tail(6).iloc[::-1])
    deals_html = f"""<section class="panel reveal"><h2>Their deals, graded</h2><p>The team's side of every veteran deal they've signed since {V.GRADED_FROM}, weighted by dollars, ranks <strong>{t.get('fo_rank', '&ndash;')} of 32</strong>: {a_grade(t['fo_grade']).split()[0]} <strong>{esc(t['fo_grade'])}</strong> on a curve against the other teams. (Averaged straight, almost every team lands at a B, because hundreds of deals even out; this one: {esc(t.get('fo_avg_grade', t['fo_grade']))}.)</p><div class="grid-2"><div><h3>Best deals they signed</h3><div class="table-wrap"><table class="b-team"><tbody>{best}</tbody></table></div></div>
<div><h3>Worst deals they signed</h3><div class="table-wrap"><table class="b-team"><tbody>{worst}</tbody></table></div></div></div></section>"""
    body = head + terms + tabs([
        ("overview", "Overview", advice + fa_strip + war_html),
        ("roster", "Roster & cap", money_html + build_html + gone_section(t, now)),
        ("free-agents", "Free agents", fa_html or '<section class="panel"><p>No upcoming free agents on this roster.</p></section>'),
        ("offseason", f"{now + 1} offseason", cut_section(t, now) or '<section class="panel"><p>No big cap hits to weigh.</p></section>'),
        ("history", "History", results + deals_html),
    ], "overview")
    body += '<p class="opinion">Team reads and grades are opinion and analysis. Cap figures from Over The Cap via nflverse.</p>'
    return layout(f"{t['city']} {t['team']}", body, active="/teams/",
                  description=f"How the {t['team']} roster is built, what it's worth in wins, and who to keep, cut or tag in {now + 1}.")


def _sv(v):
    if abs(v) < 0.05:
        return "$0"
    return ("+" if v > 0 else "&minus;") + money(abs(v))


CUT_GROUPS = [
    ("Cut", "Cutting him frees more than he's worth, even after paying a fill-in."),
    ("Cut after June 1", "Only a June 1 release, which pushes part of the dead money to the next year, makes it worth it."),
    ("Trade or rework", "Paid more than he's worth, but cutting doesn't come out ahead. Shop him or ask for a pay cut."),
    ("Stuck: keep", "Paid more than he's worth, and the guarantees make cutting him cost more than keeping him."),
    ("Keep", "Worth his cap hit or close to it."),
    ("Can't value yet", "Too few recent snaps to measure."),
]


def cut_section(t, now):
    xs = [x for x in t["cuts"][:18] if x["cap"] >= 2 and x.get("call")]
    if not xs:
        return ""
    by = {}
    for x in xs:
        by.setdefault(x["call"], []).append(x)
    cut_now = sum(x["save"] for x in by.get("Cut", []))
    cut_june = sum(x["save_post"] for x in by.get("Cut after June 1", []))
    fill = sum(x["fill_cost"] or 0 for k in ("Cut", "Cut after June 1") for x in by.get(k, []))
    over = sum(-x["surplus"] for x in xs if x.get("surplus") is not None and x["surplus"] < 0)
    kp = VZ.kpis([(len(by.get("Cut", [])) + len(by.get("Cut after June 1", [])), "int", str(len(by.get("Cut", [])) + len(by.get("Cut after June 1", []))), "players worth releasing"),
                  (cut_now + cut_june, "money", money(cut_now + cut_june), f"cap freed in {now + 1} if they do"),
                  (fill, "money", money(fill), "to sign starting-level fill-ins"),
                  (over, "money", money(over), "paid above value across these deals")])
    groups = []
    for name, expl in CUT_GROUPS:
        g = by.get(name)
        if not g:
            continue
        rows = []
        for x in g:
            age = f", {x['age']:.0f}" if x.get("age") else ""
            worth = f"{money(x['value'])} <span class='small'>({W.fmt(x.get('war'))} WAR)</span>" if x.get("value") else "&ndash;"
            fillc = f"{money(x['fill_cost'])} <span class='small'>({W.fmt(x.get('fill_war'))} WAR)</span>" if x.get("fill_cost") else "&ndash;"
            rows.append(f"<tr><td><strong>{esc(x['player'])}</strong> <span class='small'>{esc(x['position'])}{age}</span><br><span class='small'>{esc(x['why'])}</span></td>"
                        f"<td class='num'>{money(x['cap'])}</td><td class='num'>{_sv(x['save'])}</td><td class='num'>{_sv(x['save_post'])}</td>"
                        f"<td class='num'>{worth}</td><td class='num'>{fillc}</td></tr>")
        cls = g[0]["cls"]
        groups.append(f"""<div class="cut-group"><h3><span class='chip {cls}'>{esc(name)}</span> <span class="small">{len(g)} player{'s' if len(g) > 1 else ''}</span></h3>
<p class="small">{esc(expl)}</p>
<div class="table-wrap"><table class="cuts"><thead><tr><th>Player</th><th class="num">{now + 1} cap hit</th><th class="num">Saves if cut</th><th class="num">After June 1</th><th class="num">He's worth</th><th class="num">Fill-in costs</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></div>""")
    return f"""<section class="panel reveal"><h2>Cut or keep: {now + 1}</h2>
<p>Every big {now + 1} cap hit, sorted by the call. Each call weighs four numbers: what he costs (cap hit), what cutting him saves after dead money, what he's worth on the open market (and his WAR), and what a starting-level fill-in at his position costs (and his WAR). <a href="/methods/#cut-math">How the call is made</a>.</p>
{kp}
{''.join(groups)}
<p class="small">Dead money from Over The Cap's year-by-year table. Values use the {now} cap until the {now + 1} cap is set and production through {now}. Injury guarantees, offsets and trade value can change the real answer. Opinion and analysis.</p></section>"""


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


@C.both_sizes
def blueprint_chart(rows, w=720, phone=False):
    l, r, t = 260, 40, 10
    rh = 34
    if phone:  # the name sits above its bar
        w, l, r, rh = C.PHONE_W, 2, 34, 54
    h = t + rh * len(rows) + 10
    parts = []
    for i, (label, v, lo, hi, med, ok) in enumerate(rows):
        y = t + i * rh + rh / 2 + (8 if phone else 0)
        top = max(v, hi) * 1.25 or 1
        xs = lambda x: l + x / top * (w - l - r)
        mark = "&#10003;" if ok else "&#10007;"
        parts.append(f'<g class="pt" style="--i:{i}" data-tip="{esc(label)}|This team {v:.1f}|Final four middle half {lo:.1f} to {hi:.1f} (median {med:.1f})">'
                     f'<text x="0" y="{y - 14 if phone else y + 4:.1f}" class="row-label">{mark} {esc(label)}</text>'
                     f'<line x1="{l}" x2="{w - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{C.GRID}"/>'
                     f'<rect class="grow-x" x="{xs(lo):.1f}" y="{y - 8:.1f}" width="{max(xs(hi) - xs(lo), 2):.1f}" height="16" rx="4" fill="{C.V_FAIR}" fill-opacity="0.3"/>'
                     f'<line x1="{xs(med):.1f}" x2="{xs(med):.1f}" y1="{y - 8:.1f}" y2="{y + 8:.1f}" stroke="#5e594f" stroke-width="2"/>'
                     f'<circle cx="{xs(v):.1f}" cy="{y:.1f}" r="7" fill="{C.INK if ok else C.RED}" stroke="{C.SURFACE}" stroke-width="2"/>'
                     f'<text x="{w - r + 6}" y="{y + 4:.1f}" class="val">{v:.0f}</text>'
                     f'<rect x="0" y="{y - rh / 2:.1f}" width="{w}" height="{rh}" fill="transparent"/></g>')
    return C.svg(w, h, "Blueprint checks", parts, "y")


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
