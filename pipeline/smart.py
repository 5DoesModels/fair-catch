"""Smart move at the time? A second question, separate from the grade.

The grade asks whether the price was fair. This asks whether signing the
deal was a good idea for the team that day, given four things it knew:

1. The price: the team's side of the money (from the grade).
2. Where the team stood: its last two records, and whether its quarterback
   was on a rookie deal.
3. Fit: the player's age and the deal's length against that situation.
4. Finances: how much of that season's cap the team had already spent, and
   whether his recent play (WAR) already earned the wins the deal pays for.

Each part adds or takes away points, with a reason. The points add up to a
call: Smart move, Reasonable, Risky or Bad idea. Rules, not a model, so
every call shows its reasons.
"""
import pandas as pd

import war as W

CALLS = [(2, "Smart move", "smart-yes"), (0, "Reasonable", "smart-ok"), (-1, "Risky", "smart-risk"), (-99, "Bad idea", "smart-no")]
BIG = 4.0  # a deal of 4%+ of the cap is a big commitment


def situation(rec, team, year):
    """The team's standing when the deal was signed (the offseason before
    `year`): last season's win share 65%, the one before 35%."""
    def pct(y):
        r = rec[(rec.team == team) & (rec.season == y)]
        return float(r.pct.iloc[0]) if len(r) else None
    a, b = pct(year - 1), pct(year - 2)
    if a is None:
        return None, None
    blend = 0.65 * a + 0.35 * (b if b is not None else a)
    label = ("contender" if blend >= 0.62 else "on the edge" if blend >= 0.5 else
             "retooling" if blend >= 0.38 else "rebuilding")
    r = rec[(rec.team == team) & (rec.season == year - 1)].iloc[0]
    return label, f"{int(r.w)}-{int(r.l)}{'-' + str(int(r.t)) if r.t else ''} in {year - 1}"


def evaluate(r, rec, tm):
    team = str(r.team).split("/")[-1]
    y = int(r.year_signed)
    age, yrs = float(r.age), int(r.years) if pd.notna(r.years) else 1
    big = r.apy_pct >= BIG
    pts, why = 0, []

    # 1. price
    z = r.money_z
    if z <= -1.3:
        pts += 2; why.append((+2, "The price was a steal for the team."))
    elif z <= -0.5:
        pts += 1; why.append((+1, "The price was below the market."))
    elif z < 0.5:
        why.append((0, "The price was market money."))
    elif z < 1.3:
        pts -= 1; why.append((-1, "The team paid above the market."))
    else:
        pts -= 2; why.append((-2, "The team paid well over the market."))

    # 2-3. situation and fit
    label, rtxt = situation(rec, team, y)
    m = tm[(tm.team == team) & (tm.season == y)]
    m = m.iloc[0] if len(m) else None
    if label:
        if label == "rebuilding" and big and age >= 29:
            p = -2 if yrs >= 3 else -1
            pts += p; why.append((p, f"A rebuilding team ({rtxt}) paying big money to a {age:.0f}-year-old" + (" for years." if yrs >= 3 else ".")))
        elif label in ("rebuilding", "retooling") and age <= 26:
            pts += 1; why.append((+1, f"A {label} team ({rtxt}) locking up a {age:.0f}-year-old who fits the next good team."))
        elif label in ("contender", "on the edge") and age >= 30 and yrs <= 2:
            pts += 1; why.append((+1, f"A short deal for a veteran on a team trying to win now ({rtxt})."))
        elif label in ("contender", "on the edge") and big and m is not None and m.qb_rookie > 0:
            pts += 1; why.append((+1, f"Quarterback on a rookie deal and a winning team ({rtxt}): the cheapest time to spend."))
        else:
            what = {"contender": "a contender", "on the edge": "on the edge", "retooling": "retooling", "rebuilding": "rebuilding"}[label]
            why.append((0, f"The team was {what} ({rtxt}); nothing about the fit stands out."))
    if big and age >= 31 and yrs >= 4:
        pts -= 1; why.append((-1, f"A {yrs}-year deal running into his mid-30s."))

    # 4. finances and form
    if m is not None and big:
        if m.spent_pct >= 98:
            pts -= 1; why.append((-1, f"The team had already spent {m.spent_pct:.0f}% of the {y} cap on its roster."))
        elif m.spent_pct <= 85:
            why.append((0, f"The team had room: {m.spent_pct:.0f}% of the {y} cap spent on its roster."))
    paid = W.wins_paid(r.apy_pct, y, r.position)
    before = W.get(r.gsis_id, y - 1)
    if paid and paid >= 0.15:
        if before is not None and before >= paid:
            pts += 1; why.append((+1, f"His last season ({before:.1f} WAR) already earned the {paid:.1f} wins a year the deal pays for."))
        elif before is None or before < 0.5 * paid:
            pts -= 1; why.append((-1, f"The deal pays for {paid:.1f} wins a year; " + (f"his last season gave {before:.1f}." if before is not None else "he didn't play the season before.")))
    for cut, name, cls in CALLS:
        if pts >= cut:
            return {"smart": name, "smart_cls": cls, "smart_pts": pts, "smart_why": why}


def evaluate_all(graded, rec, tm):
    return {r.deal_id: evaluate(r, rec, tm) for r in graded.itertuples()}


def chip(s):
    if not s:
        return ""
    icon = {"smart-yes": "&#10003;", "smart-ok": "&#126;", "smart-risk": "!", "smart-no": "&#10007;"}[s["smart_cls"]]
    return f'<span class="chip {s["smart_cls"]}"><i>{icon}</i>{s["smart"]}</span>'


def panel(s, esc):
    if not s:
        return ""
    items = "".join(f'<li><span class="pts">{p:+d}</span> {esc(t)}</li>' for p, t in s["smart_why"])
    return f"""<section class="panel reveal smart"><h2>Smart move at the time? {chip(s)}</h2>
<p>The grade asks if the price was fair. This asks if signing it was a good idea for the team that day: the price, where the team stood, how he fit, and the team's cap. Points add up to the call ({s['smart_pts']:+d}).</p>
<ul class="why">{items}</ul>
<p class="small">Judged on what the team knew at signing. Opinion and analysis. <a href="/methods/#smart">How the call is made</a>.</p></section>"""
