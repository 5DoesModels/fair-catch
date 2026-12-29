"""Chart sections for Fair Catch pages: each function returns an HTML block.

render.py lays out the pages; this file turns the numbers behind each grade
into pictures. All charts are inline SVG from charts.py.
"""
import math

import numpy as np
import pandas as pd

import charts as C
import valuation as V
import war as W


def _nz(x, d=1):
    """Round to d places so a tiny negative prints as +0.0, not -0.0."""
    return round(x, d) + 0.0


def _m(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "-"
    return f"${v:,.1f}M" if abs(v) >= 1 else f"${v * 1000:,.0f}K"


# ------------------------------------------------------------------ deal page
def grade_breakdown(r):
    """How the two letter grades were built: money first, then structure."""
    base_p = float(r.money_score)
    base_t = 100 - base_p
    rows = [("Player", base_p, float(r.p_struct), float(r.player_score), r.player_grade),
            ("Team", base_t, float(r.t_struct), float(r.team_score), r.team_grade)]
    rank = (lambda x: "&ndash;") if getattr(r, "details_pending", False) else "{:.0f}".format
    svg = C.score_tracks(rows, aria=f"Player score {r.player_score:.0f}, team score {r.team_score:.0f}")
    return f"""<section class="panel reveal">
<h2>How the grades were built</h2>
<p>Money decides most of each grade. The hollow dot is where the money alone put each side: 50 means he signed right at the middle of the fair range. Structure (guarantees, early cash and the team's way out) then moves each grade by up to 15 points. The red stamp is the final score.</p>
{svg}
<div class="facts">
  <div><span>Money score</span><b class="money">{base_p:.0f}</b><em>{round((r.money_ratio - 1) * 100) + 0.0:+.0f}% vs fair middle</em></div>
  <div><span>Guarantee rank</span><b class="money">{rank(r.gtd_pct_rank)}</b><em>of 100 vs comps</em></div>
  <div><span>Early cash rank</span><b class="money">{rank(r.cash_pct_rank)}</b><em>of 100 vs comps</em></div>
  <div><span>Team exit rank</span><b class="money">{rank(r.flex_pct_rank)}</b><em>higher = earlier way out</em></div>
</div>
</section>"""


def comps_scatter(r, rec, deals, url_of):
    """Every top comp: production vs pay, moved to this year's market. The
    dashed curve is the pay line the model fit through them."""
    fair = rec["fair"]
    g = fair.get("growth", 0.0) or 0.0
    comps = rec["comps"]
    if not comps:
        return ""
    maxw = max(w for _, w, _ in comps)
    pts = []
    for did, w, adj in comps:
        c = deals.get(did)
        if c is None:
            continue
        moved = c.apy_pct * (1 + g) ** (r.year_signed - c.year_signed)
        tip = (f"{c.player}, {c.team} {c.year_signed}|{_m(c.apy)} a year, {c.apy_pct:.1f}% of cap"
               f"|Production {c.prod_pct:.0f}, age {c.age:.1f}|Closeness {100 * w / maxw:.0f}%")
        pts.append({"x": c.prod_pct, "y": moved, "tip": tip, "r": 3 + 5 * math.sqrt(w / maxw),
                    "opacity": 0.35 + 0.5 * w / maxw, "href": url_of.get(did)})
    lo, mid, hi = fair["apy_pct_lo"], fair["apy_pct_mid"], fair["apy_pct_hi"]
    xs = [p["x"] for p in pts] + [r.prod_pct]
    x0, x1 = max(0, min(xs) - 5), min(100, max(xs) + 5)
    slope = fair.get("slope", 0) or 0
    curve = [(x, mid * math.exp(slope * (x - r.prod_pct))) for x in np.linspace(x0, x1, 24)]
    ymax = max([p["y"] for p in pts] + [r.apy_pct, hi]) * 1.12
    hl = {"x": r.prod_pct, "y": r.apy_pct, "label": "this deal",
          "tip": f"{r.player}, {r.team} {r.year_signed}|{_m(r.apy)} a year, {r.apy_pct:.1f}% of cap|Fair {lo:.1f}% to {hi:.1f}%"}
    svg = C.scatter(pts, xlabel="Production percentile before signing", ylabel=f"APY, % of cap ({r.year_signed} market)",
                    xdom=(x0, x1), ydom=(0, ymax), band=(x0, x1, lo, hi), band_label="fair range",
                    curve=curve, highlight=hl, aria="Comparable deals by production and pay")
    return f"""<section class="panel reveal">
<h2>Where he sits among the comps</h2>
<p>Each dot is one of the {len(pts)} closest comparable deals; bigger and darker means closer to him. Pay is shown as a share of the cap, moved forward to the {r.year_signed} market. The dashed line is the pay curve the model fit through them, and the gray band is the fair range at his production. Hover a dot for the deal; click it to open it.</p>
{svg}
</section>"""


def _cash_by_year(r):
    hist = r.season_history
    if hist is None:
        return []
    yrs = int(r.years) if pd.notna(r.years) else 1
    cash = {}
    for s in hist:
        try:
            y = int(s["year"])
        except (ValueError, TypeError):
            continue
        if r.year_signed <= y < r.year_signed + yrs:
            cash[y] = cash.get(y, 0) + (s.get("cash_paid") or 0)
    return [(y, cash.get(y, 0.0)) for y in range(r.year_signed, r.year_signed + yrs)]


def cash_chart(r, last_season):
    rows = _cash_by_year(r)
    if not rows or sum(v for _, v in rows) <= 0:
        return ""
    left = float(r.guaranteed or 0)
    bars = []
    for i, (y, v) in enumerate(rows):
        part = min(v, max(left, 0))
        left -= v
        tip = f"{y}|Cash {_m(v)}|Guaranteed part (est.) {_m(part)}" + ("|Already paid" if y <= last_season else "")
        bars.append({"label": str(y), "value": v, "part": part, "tip": tip, "show_value": len(rows) <= 8,
                     "faded": False})
    marker = None
    if pd.notna(r.out_year) and int(r.out_year) < len(rows):
        marker = (int(r.out_year) - 1, "guarantee paid out")
    svg = C.columns(bars, ylabel="Cash, $M", marker=marker, aria="Cash paid by season")
    return f"""<section class="panel reveal">
<h2>Cash by season</h2>
<div class="legend-row"><span class="lg"><i style="background:{C.RED};opacity:.85"></i>Covered by the full guarantee (estimated)</span><span class="lg"><i style="background:{C.INK2};opacity:.85"></i>Not guaranteed at signing</span></div>
{svg}
<p class="small">Cash by season from Over The Cap's current year-by-year table, so it reflects any later restructure. The guaranteed part fills seasons in order until the full guarantee at signing ({_m(r.guaranteed)}) is used up.</p>
</section>"""


def production_timeline(r, table, last_season, all_pro, show_split=True):
    """Per-game production in the seasons around the deal."""
    first = r.year_signed - 4
    last = min(last_season, r.year_signed + 3)
    series = []
    split = None
    for s in range(first, last + 1):
        row = table.get((r.gsis_id, s))
        ap = {1: ", First-team All-Pro", 2: ", Second-team All-Pro"}.get(all_pro.get((r.gsis_id, s), 0), "")
        if row is None:
            series.append((str(s), None, f"{s}|Did not play"))
        else:
            rp, pp, gm, sg = row[:4]
            v = float(rp) if pd.notna(rp) else (float(pp) if pd.notna(pp) else None)
            wv = W.get(r.gsis_id, s)
            wt = f"|WAR {wv:.1f}" if wv is not None else ""
            tip = f"{s}{ap}|Per-game production {v:.0f}|{int(gm)} of {int(sg)} games{wt}" if v is not None else f"{s}|{int(gm)} games{wt}"
            series.append((str(s), v, tip))
        if s == r.year_signed - 1 and show_split:
            split = len(series) - 1
    if all(v is None for _, v, _ in series):
        return ""
    svg = C.line(series, ylabel="Production percentile", split=split, aria="Production by season")
    return svg


def since_signed(r, last_season, table):
    """What happened after he signed, for deals with a season played since."""
    if r.year_signed > last_season:
        return ""
    status, earned, total = None, None, None
    for c in (r.contract_history if r.contract_history is not None else []):
        if c["year_signed"] == r.year_signed and abs((c["apy"] or 0) - r.apy) < 0.01:
            status, earned, total = c["status"], c.get("percent_earned"), c.get("total")
    after = V.production_for(table, r.gsis_id, min(last_season, r.year_signed + 1) + 1)
    seasons = [s for s in after["seasons"] if r.year_signed <= s["season"] <= last_season][:2]
    rates = [s["rate"] for s in seasons if s["rate"] is not None]
    games = sum(s["games"] for s in seasons)
    of = sum(s["of"] for s in seasons)
    q = f"{np.mean(rates):.0f}" if rates else "-"
    label = {"Active": "Still active", "Terminated": "Released", "June 1 Terminated": "Released (June 1)",
             "Expired": "Ran its course", "Traded": "Traded"}.get(status, status or "-")
    earned_txt = f"{earned * 100:.0f}%" if earned is not None and not pd.isna(earned) else "-"
    return f"""<div class="facts">
  <div><span>Status</span><b>{label}</b><em>per Over The Cap</em></div>
  <div><span>Money earned so far</span><b class="money">{earned_txt}</b><em>of {_m(total) if total else 'the total'}</em></div>
  <div><span>Production since</span><b class="money">{q}</b><em>vs {r.prod_pct:.0f} going in</em></div>
  <div><span>Games since</span><b class="money">{games}</b><em>of {of} possible</em></div>
</div>"""


def war_panel(r, last_season):
    """Wins: what he gave the season before, what the deal pays for, and
    what he's given since."""
    before = W.get(r.gsis_id, r.year_signed - 1)
    paid = W.wins_paid(r.apy_pct, r.year_signed, r.position)
    price = W.win_price_m(r.year_signed)
    yrs = int(r.years) if pd.notna(r.years) else 1
    since = [(s, W.get(r.gsis_id, s)) for s in range(r.year_signed, min(last_season, r.year_signed + yrs - 1) + 1)]
    since = [(s, w if w is not None else 0.0) for s, w in since]
    full = [w for s, w in since if s < last_season or len(since) == 1]
    avg = float(np.mean([w for _, w in since])) if since else None
    if paid is None:
        return ""
    if avg is None:
        read = "No seasons played on the deal yet."
    elif avg >= paid * 1.15:
        read = f"He's given more wins than the deal pays for, about {avg:.1f} a season against {paid:.1f}."
    elif avg >= paid * 0.85:
        read = f"He's given about what the deal pays for: {avg:.1f} wins a season against {paid:.1f}."
    else:
        read = f"He's given fewer wins than the deal pays for: {avg:.1f} a season against {paid:.1f}."
    return f"""<div class="facts">
  <div><span>WAR the season before</span><b class="money">{W.fmt(before)}</b><em>{r.year_signed - 1}, wins above replacement</em></div>
  <div><span>Wins the deal pays for</span><b class="money">{paid:.1f}</b><em>a year, at {_m(price)} a win in {r.year_signed}</em></div>
  <div><span>WAR a season since</span><b class="money">{W.fmt(avg)}</b><em>{len(since)} season{'s' if len(since) != 1 else ''} on the deal{', latest still in progress' if since and since[-1][0] == last_season else ''}</em></div>
</div>
<p class="small">{esc_txt(read)} <a href="/guide/#war">What WAR means here</a>.</p>"""


def esc_txt(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;")


def inputs_panel(r, rec):
    fair = rec["fair"]
    flags = []
    if r.injury_flag:
        flags.append(f"<li><strong>Injury history.</strong> He was out hurt (injured reserve, or ruled out) for 30% or more of two of his last three seasons, so his production was cut to {r.prod_pct:.0f} from {r.prod_quality:.0f} (availability {r.availability * 100:.0f}%).</li>")
    if fair.get("anchor"):
        flags.append(f"<li><strong>Recently released.</strong> He was cut from a veteran deal in the last two years, so the contract he signed after that ({fair['anchor']:.2f}% of cap) counts 30% toward the fair price.</li>")
    if fair.get("prior"):
        flags.append(f"<li><strong>His last contract.</strong> His previous veteran deal paid {fair['prior']:.1f}% of the cap. What the market paid him last time counts {fair['prior_w'] * 100:.0f}% toward the fair price, because teams see tape and medicals that box scores miss.</li>")
    if fair.get("floor"):
        flags.append(f"<li><strong>Top of the market.</strong> A proven star (elite per game in each of his last two seasons, age {r.age:.1f}), so the fair middle can't drop below {fair['floor']:.1f}% of cap, a set share of the richest comparable deal ({fair['ceiling_raw']:.1f}%).</li>")
    if rec.get("widened"):
        flags.append("<li><strong>Thin market.</strong> Only a few close comps, so the search looked back two more league years and let other kinds of deals count more (and, if still short, widened to age within 5 years and production within 15 points).</li>")
    if not flags:
        flags.append("<li>No special checks applied. The fair range is the comps alone.</li>")
    slope = fair.get("slope", 0) or 0
    age_slope = fair.get("age_slope", 0) or 0
    tiles = [
        ("Age at signing", f"{r.age:.1f}", ""),
        ("Production used", f"{r.prod_pct:.0f}", "0 to 100 at his position"),
        ("Per-game quality", f"{r.prod_quality:.0f}" if pd.notna(r.prod_quality) else "-", "last season 60%, the one before 40%"),
        ("Availability", f"{r.availability * 100:.0f}%" if pd.notna(r.availability) else "-", "games not missed hurt, last 3 seasons"),
        ("Comparable deals", f"{rec['n_comps']}", f"worth about {fair['n_eff']:.0f} exact matches"),
        ("Pay per production point", f"{_nz((math.exp(slope) - 1) * 100):+.1f}%", "from the comps"),
        ("Pay per year of age", f"{_nz((math.exp(age_slope) - 1) * 100):+.1f}%", "from the comps"),
        ("Market growth", f"{_nz(fair.get('growth', 0) * 100):+.1f}%/yr", f"top of the {r.position} market"),
        ("Spread of comps", f"&plusmn;{(math.exp(fair['spread']) - 1) * 100:.0f}%", "one unit on the money scale"),
        ("Richest comp", f"{fair['ceiling_raw']:.1f}%", "of cap, as signed"),
    ]
    tile_html = "".join(f"<div><span>{a}</span><b class=\"money\">{b}</b><em>{c}</em></div>" for a, b, c in tiles)
    return f"""<section class="panel reveal">
<h2>What went into this grade</h2>
<div class="facts wide">{tile_html}</div>
<h3>Checks</h3>
<ul class="checks">{''.join(flags)}</ul>
</section>"""


# ------------------------------------------------------------------ boards
def verdict_point(r, url_of, x, y):
    col, shp = C.VERDICT_STYLE[r.verdict]
    tip = (f"{r.player}, {r.team} {r.year_signed}|{_m(r.apy)} a year, {r.apy_pct:.1f}% of cap"
           f"|Fair middle {r.fair_apy_pct_mid:.1f}%|{r.verdict.title()}, player {r.player_grade} / team {r.team_grade}")
    return {"x": x, "y": y, "tip": tip, "color": col, "shape": shp, "r": 4.5, "opacity": 0.85,
            "href": url_of.get(r.deal_id)}


def board_scatter(g, url_of, pos_name):
    pts = [verdict_point(r, url_of, r.prod_pct, r.apy_pct) for r in g.itertuples()]
    ymax = max(p["y"] for p in pts) * 1.08
    svg = C.scatter(pts, xlabel="Production percentile before signing", ylabel="APY, % of cap",
                    xdom=(min(30, min(p["x"] for p in pts)), 100), ydom=(0, ymax),
                    aria=f"Every graded {pos_name} deal by production and pay")
    return f"""<section class="panel reveal">
<h2>The market at a glance</h2>
<p>Every graded deal: production going in against pay as a share of the cap. Shape and color give the verdict. Hover for the deal, click to open it.</p>
{C.verdict_legend()}
{svg}
</section>"""


def market_map(g, url_of, years):
    pts = [verdict_point(r, url_of, r.fair_apy_pct_mid, r.apy_pct) for r in g.itertuples()]
    lo = 0.4
    hi = max(max(p["x"] for p in pts), max(p["y"] for p in pts)) * 1.1
    svg = C.scatter(pts, xlabel="Fair price, % of cap (log scale)", ylabel="Actual price, % of cap (log scale)",
                    xdom=(lo, hi), ydom=(lo, hi), logx=True, logy=True, diagonal=True,
                    diag_label="paid exactly fair", w=720, h=480,
                    xfmt=lambda v: C.fmt_num(v, "%"), aria="Fair price against actual price for recent deals")
    return f"""<section class="panel reveal">
<h2>The market map: {years}</h2>
<p>Every deal of $5M a year or more. Across: what Fair Catch says was fair. Up: what he actually signed for. Above the dashed line, the price favored the player; below it, the team.</p>
{C.verdict_legend()}
{svg}
</section>"""


# ------------------------------------------------------------------ track record
def kpis(items):
    out = "".join(f'<div class="kpi reveal"><b class="money" data-count="{v}" data-fmt="{f}" data-final="{t}">{t}</b><span>{lab}</span></div>'
                  for v, f, t, lab in items)
    return f'<div class="kpis">{out}</div>'


def track_scatter(bt, url_of):
    d = bt[bt.apy >= 5].copy()
    pts = []
    for r in d.itertuples():
        miss = (r.apy_pct / r.fair_mid - 1) * 100
        tip = (f"{r.player}, {r.team} {r.year_signed}|Fair Catch said {r.fair_mid:.1f}% of cap (before he signed)"
               f"|He signed for {r.apy_pct:.1f}% ({_m(r.apy)})|Miss {miss:+.0f}%")
        inside = r.fair_lo <= r.apy_pct <= r.fair_hi
        pts.append({"x": r.fair_mid, "y": r.apy_pct, "tip": tip, "r": 3.5,
                    "color": C.INK if inside else C.INK3, "opacity": 0.7 if inside else 0.45,
                    "href": url_of.get(r.deal_id)})
    lo = 1.0
    hi = max(d.fair_mid.max(), d.apy_pct.max()) * 1.1
    return C.scatter(pts, xlabel="Fair middle, priced before he signed (% of cap, log)",
                     ylabel="What he signed for (% of cap, log)", xdom=(lo, hi), ydom=(lo, hi),
                     logx=True, logy=True, diagonal=True, diag_label="perfect call", h=480,
                     xfmt=lambda v: C.fmt_num(v, "%"), aria="Predicted against actual price")


def accuracy_by_position(summary, pos_order):
    byp = {x["position"]: x for x in summary["by_position"]}
    rows = []
    for p, name in pos_order:
        if p not in byp or byp[p]["n"] < 20:
            continue
        x = byp[p]
        rows.append((name, x["err"] * 100, x["base"] * 100,
                     f"{name}: {x['n']} deals|Fair Catch typical miss {x['err'] * 100:.0f}%|Position-average baseline {x['base'] * 100:.0f}%"))
    return C.hbars_pair(rows, labels=("Fair Catch: typical miss", "Position average: typical miss"),
                        aria="Typical pricing miss by position")


def held_up_chart(summary):
    rows = []
    for x in summary["held_up"]:
        tip = (f"{x['verdict'].title()}: {x['n']} deals|Production before {x['prod_before']:.0f}, after {x['prod_after']:.0f}"
               f"|Cut early {x['cut_early'] * 100:.0f}%")
        rows.append((x["verdict"].title(), x["prod_before"], x["prod_after"], x["verdict"], tip))
    return C.dumbbell(rows, xlabel="Median production percentile: hollow = two seasons before, shape = two seasons after",
                      aria="Production before and after signing by verdict")
