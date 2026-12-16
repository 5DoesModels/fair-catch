"""Inline SVG charts for Fair Catch pages.

Every chart is plain SVG written at build time, so pages load fast and work
without JavaScript. static/charts.js adds the hover tooltips (from each
mark's data-tip) and the entrance motion.

Color jobs:
  ink       context marks (comps, other deals)
  red       this deal / the player-side verdicts
  green     bargains (team-side verdicts)
Red and green are hard to tell apart for some readers, so a verdict is
never shown by color alone: it also gets a shape and a text label.
"""
import html
import math

INK = "#1d1b18"
INK2 = "#4a463f"
INK3 = "#8a8478"
GRID = "#ddd3bc"
RED = "#b3261e"
RED_L = "#d98a7f"
GREEN = "#2a8a4a"
GREEN_L = "#8fbf9c"
NEUTRAL = "#8a8478"
SURFACE = "#f5efe0"

# Verdict colors: blue for the player's side, green for fair (the green
# standard: both sides did fine), black for the team's side. Neither side
# reads as good or bad news. Checked with the dataviz palette validator;
# shape carries the side as well (up = player's side, down = team's side).
V_OVER, V_PF, V_FAIR, V_TF, V_BAR = "#2a5ea8", "#5b93e0", "#3f8f5a", "#6b6f76", "#1d1b18"
VERDICT_STYLE = {   # color, shape
    "OVERPAID": (V_OVER, "tri-up"),
    "PLAYER-FRIENDLY": (V_PF, "tri-up"),
    "FAIR": (V_FAIR, "circle"),
    "TEAM-FRIENDLY": (V_TF, "tri-down"),
    "BARGAIN": (V_BAR, "tri-down"),
}


def esc(s):
    return html.escape(str(s), quote=True)


def nice_ticks(lo, hi, n=5):
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw), default=mag * 10)
    start = math.ceil(lo / step) * step
    out, v = [], start
    while v <= hi + 1e-9:
        out.append(round(v, 10))
        v += step
    return out


def fmt_num(v, suffix=""):
    if abs(v - round(v)) < 1e-9:
        return f"{int(round(v))}{suffix}"
    return f"{v:.1f}{suffix}"


def shape(kind, x, y, r, fill, extra=""):
    if kind == "circle":
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="{SURFACE}" stroke-width="2" {extra}/>'
    h = r * 1.25
    if kind == "tri-up":
        pts = f"{x:.1f},{y - h:.1f} {x - h:.1f},{y + h * 0.75:.1f} {x + h:.1f},{y + h * 0.75:.1f}"
    else:
        pts = f"{x:.1f},{y + h:.1f} {x - h:.1f},{y - h * 0.75:.1f} {x + h:.1f},{y - h * 0.75:.1f}"
    return f'<polygon points="{pts}" fill="{fill}" stroke="{SURFACE}" stroke-width="2" stroke-linejoin="round" {extra}/>'


def frame(w, h, m, xs, ys, xticks, yticks, xlabel, ylabel, xfmt, yfmt):
    """Axes, hairline grid and labels."""
    l, t, r, b = m
    parts = []
    for v in yticks:
        y = ys(v)
        parts.append(f'<line x1="{l}" x2="{w - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{l - 8}" y="{y + 4:.1f}" text-anchor="end" class="tick">{esc(yfmt(v))}</text>')
    for v in xticks:
        x = xs(v)
        parts.append(f'<text x="{x:.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{esc(xfmt(v))}</text>')
    parts.append(f'<line x1="{l}" x2="{w - r}" y1="{h - b}" y2="{h - b}" stroke="{INK3}" stroke-width="1"/>')
    parts.append(f'<text x="{(l + w - r) / 2:.1f}" y="{h - 6}" text-anchor="middle" class="axis-label">{esc(xlabel)}</text>')
    parts.append(f'<text x="14" y="{(t + h - b) / 2:.1f}" text-anchor="middle" class="axis-label" transform="rotate(-90 14 {(t + h - b) / 2:.1f})">{esc(ylabel)}</text>')
    return "".join(parts)


def scatter(points, *, w=720, h=360, xlabel="", ylabel="", xdom=None, ydom=None,
            xfmt=lambda v: fmt_num(v), yfmt=lambda v: fmt_num(v, "%"), band=None, highlight=None,
            diagonal=False, logy=False, logx=False, aria="", hline=None, curve=None, band_label=None,
            diag_label=None):
    """points: dicts with x, y, tip, and optional r, color, shape, href, opacity.
    band: (x0, x1, y0, y1) shaded fair zone. highlight: one point drawn as the
    red 'this deal' stamp."""
    m = (66, 16, 16, 44)
    l, t, r, b = m
    allx = [p["x"] for p in points] + ([highlight["x"]] if highlight else [])
    ally = [p["y"] for p in points] + ([highlight["y"]] if highlight else [])
    if band:
        ally += [band[2], band[3]]
    x0, x1 = xdom or (min(allx), max(allx))
    y0, y1 = ydom or (0, max(ally) * 1.08)
    if logy:
        y0 = max(y0, 0.05)
    tx = (lambda v: math.log(v)) if logx else (lambda v: v)
    ty = (lambda v: math.log(max(v, 1e-6))) if logy else (lambda v: v)
    xs = lambda v: l + (tx(v) - tx(x0)) / ((tx(x1) - tx(x0)) or 1) * (w - l - r)
    ys = lambda v: h - b - (ty(v) - ty(y0)) / ((ty(y1) - ty(y0)) or 1) * (h - t - b)
    if logy:
        yt = [v for v in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40) if y0 <= v <= y1]
    else:
        yt = nice_ticks(y0, y1)
    if logx:
        xt = [v for v in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40) if x0 <= v <= x1]
    else:
        xt = nice_ticks(x0, x1)
    parts = [frame(w, h, m, xs, ys, xt, yt, xlabel, ylabel, xfmt, yfmt)]
    if band:
        bx0, bx1, by0, by1 = band
        parts.append(f'<rect class="grow-y" x="{xs(bx0):.1f}" y="{ys(by1):.1f}" width="{xs(bx1) - xs(bx0):.1f}" height="{ys(by0) - ys(by1):.1f}" fill="{V_FAIR}" fill-opacity="0.16" stroke="{V_FAIR}" stroke-opacity="0.7" stroke-width="1" rx="3"/>')
        if band_label:
            parts.append(f'<text x="{xs(bx1) - 6:.1f}" y="{ys(by1) - 6:.1f}" text-anchor="end" class="tick gold">{esc(band_label)}</text>')
    if curve:
        d = " ".join(f"{'M' if i == 0 else 'L'}{xs(cx):.1f},{ys(cy):.1f}" for i, (cx, cy) in enumerate(curve))
        parts.append(f'<path class="draw" d="{d}" fill="none" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
    if diagonal:
        a, z = max(x0, y0), min(x1, y1)
        parts.append(f'<line class="draw" x1="{xs(a):.1f}" y1="{ys(a):.1f}" x2="{xs(z):.1f}" y2="{ys(z):.1f}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        if diag_label:
            parts.append(f'<text x="{xs(z) - 10:.1f}" y="{ys(z) + 28:.1f}" text-anchor="end" class="tick">{esc(diag_label)}</text>')
    if hline is not None:
        yv, label = hline
        parts.append(f'<line x1="{l}" x2="{w - r}" y1="{ys(yv):.1f}" y2="{ys(yv):.1f}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        parts.append(f'<text x="{w - r}" y="{ys(yv) - 6:.1f}" text-anchor="end" class="tick">{esc(label)}</text>')
    for i, p in enumerate(points):
        x, y = xs(p["x"]), ys(p["y"])
        col = p.get("color", INK3)
        op = p.get("opacity", 0.75)
        tip = esc(p.get("tip", ""))
        mark = shape(p.get("shape", "circle"), x, y, p.get("r", 4.5), col, f'fill-opacity="{op}"')
        hit = f'<circle cx="{x:.1f}" cy="{y:.1f}" r="12" fill="transparent"/>'
        g = f'<g class="pt" style="--i:{min(i, 80)}" data-tip="{tip}" tabindex="0">{mark}{hit}</g>'
        if p.get("href"):
            g = f'<a href="{esc(p["href"])}">{g}</a>'
        parts.append(g)
    if highlight:
        x, y = xs(highlight["x"]), ys(highlight["y"])
        parts.append(f'<g class="pt hl" data-tip="{esc(highlight.get("tip", ""))}" tabindex="0">'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{RED}" stroke="{SURFACE}" stroke-width="3"/>'
                     f'<circle cx="{x:.1f}" cy="{y:.1f}" r="16" fill="none" stroke="{RED}" stroke-width="1.5" class="pulse"/>'
                     f'<text x="{x + 14:.1f}" y="{y - 12:.1f}" class="hl-label">{esc(highlight.get("label", ""))}</text></g>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}" '
            f'preserveAspectRatio="xMidYMid meet">{"".join(parts)}</svg></figure>')


def columns(bars, *, w=720, h=240, ylabel="", yfmt=lambda v: f"${fmt_num(v)}M", marker=None, aria=""):
    """bars: dicts with label, value, part (highlighted lower portion), tip, faded."""
    m = (58, 16, 16, 40)
    l, t, r, b = m
    n = max(len(bars), 1)
    ymax = max([bb["value"] for bb in bars] + [1]) * 1.1
    ys = lambda v: h - b - v / ymax * (h - t - b)
    slot = (w - l - r) / n
    bw = min(24 if n > 10 else 40, slot * 0.6)
    yt = nice_ticks(0, ymax, 4)
    parts = [frame(w, h, m, lambda v: v, ys, [], yt, "", ylabel, str, yfmt)]
    for i, bb in enumerate(bars):
        cx = l + slot * (i + 0.5)
        x = cx - bw / 2
        v = bb["value"]
        top = ys(v)
        fill = INK3 if bb.get("faded") else INK2
        parts.append(f'<g class="col" style="--i:{i}" data-tip="{esc(bb.get("tip", ""))}" tabindex="0">')
        if v > 0:
            parts.append(f'<path d="{bar_path(x, top, bw, ys(0) - top)}" fill="{fill}" fill-opacity="{0.35 if bb.get("faded") else 0.85}"/>')
        part = bb.get("part", 0)
        if part > 0:
            pt = ys(part)
            parts.append(f'<rect x="{x:.1f}" y="{pt:.1f}" width="{bw:.1f}" height="{ys(0) - pt:.1f}" fill="{RED}" fill-opacity="0.85"/>')
        parts.append(f'<rect x="{cx - slot / 2:.1f}" y="{t}" width="{slot:.1f}" height="{h - t - b}" fill="transparent"/>')
        parts.append(f'<text x="{cx:.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{esc(bb["label"])}</text>')
        if bb.get("show_value") and v > 0:
            parts.append(f'<text x="{cx:.1f}" y="{top - 6:.1f}" text-anchor="middle" class="val">{esc(yfmt(v))}</text>')
        parts.append("</g>")
    if marker is not None:
        i, label = marker
        x = l + slot * (i + 1)
        parts.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{t}" y2="{h - b}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        parts.append(f'<text x="{x + 6:.1f}" y="{t + 12}" class="tick">{esc(label)}</text>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


def bar_path(x, y, w, hgt, r=4):
    """Column with a 4px rounded top, square at the baseline."""
    r = min(r, w / 2, hgt)
    return (f"M{x:.1f},{y + hgt:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + hgt:.1f} Z")


def line(series, *, w=720, h=240, ylabel="", ydom=(0, 100), split=None, aria=""):
    """series: list of (label, value or None, tip). split: index after which
    points are 'after signing' (drawn dashed)."""
    m = (58, 20, 24, 40)
    l, t, r, b = m
    n = len(series)
    xs = lambda i: l + (i + 0.5) * (w - l - r) / n
    ys = lambda v: h - b - (v - ydom[0]) / (ydom[1] - ydom[0]) * (h - t - b)
    parts = [frame(w, h, m, xs, ys, [], [0, 25, 50, 75, 100], "", ylabel, str, lambda v: fmt_num(v))]
    for i, (lab, _, _) in enumerate(series):
        parts.append(f'<text x="{xs(i):.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{esc(lab)}</text>')
    if split is not None:
        x = (xs(split) + xs(split + 1)) / 2
        parts.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{t}" y2="{h - b}" stroke="{RED}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        parts.append(f'<text x="{x + 6:.1f}" y="{t + 10}" class="tick red">signed</text>')
    pts = [(i, v) for i, (_, v, _) in enumerate(series) if v is not None]
    for (i0, v0), (i1, v1) in zip(pts, pts[1:]):
        dash = ' stroke-dasharray="5 4"' if split is not None and i1 > split else ""
        parts.append(f'<line class="draw" x1="{xs(i0):.1f}" y1="{ys(v0):.1f}" x2="{xs(i1):.1f}" y2="{ys(v1):.1f}" stroke="{INK}" stroke-width="2" stroke-linecap="round"{dash}/>')
    for i, (lab, v, tip) in enumerate(series):
        if v is None:
            parts.append(f'<g class="pt" data-tip="{esc(tip)}" tabindex="0"><text x="{xs(i):.1f}" y="{ys(4):.1f}" text-anchor="middle" class="tick">did not play</text>'
                         f'<rect x="{xs(i) - 20:.1f}" y="{t}" width="40" height="{h - t - b}" fill="transparent"/></g>')
            continue
        after = split is not None and i > split
        col = INK3 if after else INK
        parts.append(f'<g class="pt" style="--i:{i}" data-tip="{esc(tip)}" tabindex="0">'
                     f'<circle cx="{xs(i):.1f}" cy="{ys(v):.1f}" r="5" fill="{col}" stroke="{SURFACE}" stroke-width="2"/>'
                     f'<text x="{xs(i):.1f}" y="{ys(v) - 11:.1f}" text-anchor="middle" class="val">{v:.0f}</text>'
                     f'<rect x="{xs(i) - 20:.1f}" y="{t}" width="40" height="{h - t - b}" fill="transparent"/></g>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


def verdict_legend():
    items = []
    for v, (col, shp) in VERDICT_STYLE.items():
        items.append(f'<span class="lg"><svg width="16" height="16" viewBox="0 0 16 16">{shape(shp, 8, 8, 4.5, col)}</svg>{esc(v.title().replace("-F", "-f"))}</span>')
    return f'<div class="legend-row">{"".join(items)}</div>'


# ------------------------------------------------------------------ grade tracks
ZONES = [(0, 12, "F"), (12, 24, "D"), (24, 42, "C"), (42, 75, "B"), (75, 100, "A")]


def score_tracks(rows, *, w=720, aria=""):
    """Grade breakdown. rows: (label, money_part, nudge, final, letter).
    Each row is a 0-100 track split into letter zones. A hollow marker shows
    where the money alone put him; the arrow shows the structure nudge; the
    red stamp is the final score."""
    l, r = 120, 24
    row_h = 74
    h = row_h * len(rows) + 30
    xs = lambda v: l + max(0, min(100, v)) / 100 * (w - l - r)
    parts = []
    for k, (lo, hi, lab) in enumerate(ZONES):
        parts.append(f'<text x="{(xs(lo) + xs(hi)) / 2:.1f}" y="16" text-anchor="middle" class="tick">{lab}</text>')
    for i, (label, base, nudge, final, let) in enumerate(rows):
        y = 30 + i * row_h + 30
        parts.append(f'<text x="0" y="{y + 5}" class="row-label">{esc(label)}</text>')
        for k, (lo, hi, lab) in enumerate(ZONES):
            parts.append(f'<rect x="{xs(lo) + 1:.1f}" y="{y - 9}" width="{xs(hi) - xs(lo) - 2:.1f}" height="18" rx="4" '
                         f'fill="{INK3}" fill-opacity="{0.08 + 0.05 * k:.2f}"/>')
        tip = f"{label}: money {base:.0f} {'+' if nudge >= 0 else '-'} structure {abs(nudge):.0f} = {final:.0f} ({let})"
        parts.append(f'<g class="pt" data-tip="{esc(tip)}" tabindex="0">')
        parts.append(f'<circle cx="{xs(base):.1f}" cy="{y}" r="6" fill="{SURFACE}" stroke="{INK2}" stroke-width="2"/>')
        if abs(xs(final) - xs(base)) > 10:
            dirn = 1 if final > base else -1
            parts.append(f'<line class="draw" x1="{xs(base) + 8 * dirn:.1f}" y1="{y}" x2="{xs(final) - 12 * dirn:.1f}" y2="{y}" '
                         f'stroke="{INK2}" stroke-width="2" marker-end="url(#arrow)"/>')
        parts.append(f'<g class="slam" style="transform-origin:{xs(final):.1f}px {y}px">'
                     f'<circle cx="{xs(final):.1f}" cy="{y}" r="11" fill="{RED}" stroke="{SURFACE}" stroke-width="2"/>'
                     f'<text x="{xs(final):.1f}" y="{y + 4}" text-anchor="middle" class="dot-label">{final:.0f}</text>'
                     f'<text x="{xs(final) + (16 if final < 90 else -16):.1f}" y="{y - 14}" text-anchor="{"start" if final < 90 else "end"}" class="hl-label">{esc(let)}</text></g>')
        parts.append(f'<rect x="{l}" y="{y - 20}" width="{w - l - r}" height="40" fill="transparent"/></g>')
        parts.append(f'<text x="0" y="{y + 24}" class="tick">money {base:.0f}, structure {nudge:+.0f}</text>')
    defs = (f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker></defs>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">{defs}'
            f'{"".join(parts)}</svg></figure>')


# ------------------------------------------------------------------ paired bars
def hbars_pair(rows, *, labels=("Fair Catch", "Baseline"), w=720, fmt=lambda v: f"{v:.0f}%", aria="", xmax=None):
    """Horizontal paired bars. rows: (label, a, b, tip). a is drawn in ink, b in light grey."""
    l, r, t = 130, 56, 8
    bh, gap = 10, 2
    row_h = bh * 2 + gap + 12
    h = t + row_h * len(rows) + 8
    xmax = xmax or max(max(a, b) for _, a, b, _ in rows) * 1.05
    xs = lambda v: l + v / xmax * (w - l - r)
    parts = []
    for i, (lab, a, b, tip) in enumerate(rows):
        y = t + i * row_h
        parts.append(f'<g class="col" style="--i:{i}" data-tip="{esc(tip)}" tabindex="0">')
        parts.append(f'<text x="{l - 10}" y="{y + bh + 5}" text-anchor="end" class="row-label">{esc(lab)}</text>')
        for k, (v, col, op) in enumerate(((a, INK, 0.85), (b, INK3, 0.45))):
            yy = y + k * (bh + gap)
            wd = max(xs(v) - l, 1)
            parts.append(f'<path class="grow-x" d="{hbar_path(l, yy, wd, bh)}" fill="{col}" fill-opacity="{op}"/>')
            parts.append(f'<text x="{l + wd + 6:.1f}" y="{yy + bh - 1}" class="val small">{esc(fmt(v))}</text>')
        parts.append(f'<rect x="0" y="{y}" width="{w}" height="{row_h}" fill="transparent"/></g>')
    parts.append(f'<line x1="{l}" x2="{l}" y1="{t - 4}" y2="{h - 4}" stroke="{INK3}"/>')
    legend = (f'<div class="legend-row"><span class="lg"><i style="background:{INK};opacity:.85"></i>{esc(labels[0])}</span>'
              f'<span class="lg"><i style="background:{INK3};opacity:.45"></i>{esc(labels[1])}</span></div>')
    return (f'<figure class="chart">{legend}<svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


def hbar_path(x, y, w, h, r=4):
    """Bar anchored at the left with a 4px rounded right end."""
    r = min(r, h / 2, w)
    return (f"M{x:.1f},{y:.1f} H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} "
            f"V{y + h - r:.1f} Q{x + w:.1f},{y + h:.1f} {x + w - r:.1f},{y + h:.1f} H{x:.1f} Z")


# ------------------------------------------------------------------ dumbbell
def dumbbell(rows, *, w=720, xdom=(0, 100), xlabel="", aria=""):
    """rows: (label, before, after, verdict, tip). Hollow = before, shape = after."""
    l, r, t, b = 150, 30, 24, 40
    row_h = 40
    h = t + row_h * len(rows) + b
    xs = lambda v: l + (v - xdom[0]) / (xdom[1] - xdom[0]) * (w - l - r)
    parts = []
    for v in nice_ticks(*xdom, 5):
        parts.append(f'<line x1="{xs(v):.1f}" x2="{xs(v):.1f}" y1="{t - 10}" y2="{h - b}" stroke="{GRID}"/>')
        parts.append(f'<text x="{xs(v):.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{fmt_num(v)}</text>')
    parts.append(f'<text x="{(l + w - r) / 2:.1f}" y="{h - 6}" text-anchor="middle" class="axis-label">{esc(xlabel)}</text>')
    for i, (lab, a, z, verdict, tip) in enumerate(rows):
        y = t + i * row_h + row_h / 2 - 6
        col, shp = VERDICT_STYLE.get(verdict, (INK3, "circle"))
        parts.append(f'<g class="pt" style="--i:{i}" data-tip="{esc(tip)}" tabindex="0">')
        parts.append(f'<text x="{l - 14}" y="{y + 4:.1f}" text-anchor="end" class="row-label">{esc(lab)}</text>')
        parts.append(f'<line class="draw" x1="{xs(a):.1f}" x2="{xs(z):.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="{INK3}" stroke-width="2"/>')
        parts.append(f'<circle cx="{xs(a):.1f}" cy="{y:.1f}" r="6" fill="{SURFACE}" stroke="{INK2}" stroke-width="2"/>')
        parts.append(shape(shp, xs(z), y, 7, col))
        parts.append(f'<rect x="0" y="{y - row_h / 2:.1f}" width="{w}" height="{row_h}" fill="transparent"/></g>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


# ------------------------------------------------------------------ price zones
def zone_bar(cuts, markers, *, w=720, fmt=lambda v: f"${v:.1f}M", aria=""):
    """A price line split into the five verdict zones.
    cuts: the four prices between BARGAIN | TEAM-FRIENDLY | FAIR | PLAYER-FRIENDLY | OVERPAID.
    markers: (value, label, style) with style one of 'mid', 'smart', 'ask', 'now'."""
    l, r = 16, 16
    h = 150
    top = max(cuts[3] * 1.3, max(v for v, _, _ in markers) * 1.08)
    bot = min(cuts[0] * 0.55, min(v for v, _, _ in markers) * 0.9)
    xs = lambda v: l + (max(bot, min(v, top)) - bot) / (top - bot) * (w - l - r)
    edges = [bot] + list(cuts) + [top]
    order = ["BARGAIN", "TEAM-FRIENDLY", "FAIR", "PLAYER-FRIENDLY", "OVERPAID"]
    parts = []
    y0, bh = 70, 26
    for i, v in enumerate(order):
        col, _ = VERDICT_STYLE[v]
        a, b = xs(edges[i]), xs(edges[i + 1])
        tip = (f"{v.title()}|" + (f"under {fmt(edges[1])}" if i == 0 else f"{fmt(edges[i])} to {fmt(edges[i + 1])}" if i < 4 else f"over {fmt(edges[4])}"))
        parts.append(f'<g class="pt" style="--i:{i}" data-tip="{esc(tip)}" tabindex="0">'
                     f'<rect class="grow-x" x="{a + 1:.1f}" y="{y0}" width="{max(b - a - 2, 1):.1f}" height="{bh}" rx="4" fill="{col}" fill-opacity="{0.9 if v == "FAIR" else 0.75}"/>'
                     f'<text x="{(a + b) / 2:.1f}" y="{y0 + bh + 16}" text-anchor="middle" class="tick">{esc(v.title()) if b - a > 70 else ""}</text></g>')
    for v in cuts:
        parts.append(f'<text x="{xs(v):.1f}" y="{y0 + bh + 32}" text-anchor="middle" class="val">{esc(fmt(v))}</text>')
    styles = {"mid": (INK, "fair middle"), "smart": (V_BAR, ""), "ask": (V_OVER, ""), "now": (INK2, "")}
    used = []
    for v, label, st in sorted(markers, key=lambda m: m[0]):
        col = styles.get(st, (INK, ""))[0]
        x = xs(v)
        row = 0
        while any(abs(x - ux) < 120 and ur == row for ux, ur in used):
            row += 1
        used.append((x, row))
        ty = 58 - row * 17
        parts.append(f'<g class="pt" data-tip="{esc(label)}|{esc(fmt(v))}" tabindex="0">'
                     f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{ty + 4}" y2="{y0 + bh + 4}" stroke="{col}" stroke-width="2"'
                     f'{" stroke-dasharray=\"4 3\"" if st == "now" else ""}/>'
                     f'<text x="{x:.1f}" y="{ty}" text-anchor="middle" class="mk" fill="{col}">{esc(label)} {esc(fmt(v))}</text></g>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


def age_curve(level, age, years, *, w=720, h=220, pos_label="", aria=""):
    """Position age curve (0 = peak), his age marked, the smart contract years shaded."""
    l, t, r, b = 58, 16, 16, 40
    ages = sorted(level)
    lo = min(min(level.values()), -10)
    xs = lambda a: l + (a - ages[0]) / (ages[-1] - ages[0]) * (w - l - r)
    ys = lambda v: t + (0 - v) / (0 - lo) * (h - t - b)
    parts = []
    for v in nice_ticks(lo, 0, 4):
        parts.append(f'<line x1="{l}" x2="{w - r}" y1="{ys(v):.1f}" y2="{ys(v):.1f}" stroke="{GRID}"/>')
        parts.append(f'<text x="{l - 8}" y="{ys(v) + 4:.1f}" text-anchor="end" class="tick">{fmt_num(v)}</text>')
    for a in ages[::2]:
        parts.append(f'<text x="{xs(a):.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{a}</text>')
    parts.append(f'<text x="{(l + w - r) / 2:.1f}" y="{h - 6}" text-anchor="middle" class="axis-label">Age</text>')
    a0 = int(round(age))
    a1 = min(a0 + years, ages[-1])
    parts.append(f'<rect class="grow-x" x="{xs(a0):.1f}" y="{t}" width="{xs(a1) - xs(a0):.1f}" height="{h - t - b}" fill="{V_FAIR}" fill-opacity="0.16" rx="3"/>')
    parts.append(f'<text x="{(xs(a0) + xs(a1)) / 2:.1f}" y="{h - b - 8}" text-anchor="middle" class="tick gold">smart length: {years} yr{"s" if years > 1 else ""}</text>')
    d = " ".join(f"{'M' if i == 0 else 'L'}{xs(a):.1f},{ys(level[a]):.1f}" for i, a in enumerate(ages))
    parts.append(f'<path class="draw" d="{d}" fill="none" stroke="{INK}" stroke-width="2"/>')
    for a in ages:
        parts.append(f'<g class="pt" data-tip="Age {a}|{round(level[a], 1) + 0.0:+.1f} points vs peak{" (" + pos_label + ")" if pos_label else ""}" tabindex="0">'
                     f'<circle cx="{xs(a):.1f}" cy="{ys(level[a]):.1f}" r="3" fill="{INK2}"/>'
                     f'<rect x="{xs(a) - 12:.1f}" y="{t}" width="24" height="{h - t - b}" fill="transparent"/></g>')
    aa = min(max(age, ages[0]), ages[-1])
    lv = level[min(max(a0, ages[0]), ages[-1])]
    parts.append(f'<g class="pt hl" data-tip="Now: age {age:.1f}" tabindex="0"><circle cx="{xs(aa):.1f}" cy="{ys(lv):.1f}" r="8" fill="{RED}" stroke="{SURFACE}" stroke-width="3"/>'
                 f'<circle cx="{xs(aa):.1f}" cy="{ys(lv):.1f}" r="14" fill="none" stroke="{RED}" stroke-width="1.5" class="pulse"/>'
                 f'<text x="{xs(aa) + 12:.1f}" y="{ys(lv) + 22:.1f}" class="hl-label">now</text></g>')
    parts.append(f'<text x="14" y="{(t + h - b) / 2:.1f}" text-anchor="middle" class="axis-label" transform="rotate(-90 14 {(t + h - b) / 2:.1f})">Points vs peak</text>')
    return (f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">'
            f'{"".join(parts)}</svg></figure>')


# ------------------------------------------------------------------ price vs production
def price_curve(points, his_prod, his_val, *, w=720, h=260, aria="Fair price by production"):
    """points: [(production, $M)]. Draws how the fair price moves with
    production for a player like him, with his spot marked."""
    l, r, t, b = 64, 24, 20, 44
    xs = lambda v: l + (v - 30) / 70 * (w - l - r)
    top = max([v for _, v in points] + [his_val]) * 1.12 or 1
    ticks = nice_ticks(0, top, 5)
    top = max(top, ticks[-1])
    ys = lambda v: h - b - v / top * (h - t - b)
    parts = []
    for v in ticks:
        parts.append(f'<line x1="{l}" x2="{w - r}" y1="{ys(v):.1f}" y2="{ys(v):.1f}" stroke="{GRID}"/>'
                     f'<text x="{l - 8}" y="{ys(v) + 4:.1f}" text-anchor="end" class="tick">${fmt_num(v)}M</text>')
    for p in range(30, 101, 10):
        parts.append(f'<text x="{xs(p):.1f}" y="{h - b + 18}" text-anchor="middle" class="tick">{p}</text>')
    parts.append(f'<text x="{(l + w - r) / 2:.1f}" y="{h - 6}" text-anchor="middle" class="axis-label">Production</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{xs(p):.1f},{ys(v):.1f}" for i, (p, v) in enumerate(points))
    parts.append(f'<path class="draw" d="{path}" fill="none" stroke="{V_FAIR}" stroke-width="3" stroke-linejoin="round"/>')
    for p, v in points:
        parts.append(f'<g class="pt" data-tip="Production {p:.0f}|Fair price {v:.1f}M" tabindex="0"><circle cx="{xs(p):.1f}" cy="{ys(v):.1f}" r="4" fill="{V_FAIR}"/>'
                     f'<rect x="{xs(p) - 18:.1f}" y="{t}" width="36" height="{h - t - b}" fill="transparent"/></g>')
    parts.append(f'<g class="pt" data-tip="Him|Production {his_prod:.0f}|Fair price {his_val:.1f}M" tabindex="0">'
                 f'<line x1="{xs(his_prod):.1f}" x2="{xs(his_prod):.1f}" y1="{t}" y2="{h - b}" stroke="{RED}" stroke-dasharray="5 4"/>'
                 f'<circle cx="{xs(his_prod):.1f}" cy="{ys(his_val):.1f}" r="7" fill="{RED}" stroke="{SURFACE}" stroke-width="2"/>'
                 f'<text x="{xs(his_prod) + 10:.1f}" y="{ys(his_val) - 10:.1f}" class="val red">him: ${his_val:.1f}M</text></g>')
    return f'<figure class="chart"><svg viewBox="0 0 {w} {h}" role="img" aria-label="{esc(aria)}">{"".join(parts)}</svg></figure>'
