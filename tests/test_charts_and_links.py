"""Charts drawn for phones and keyboards, and the links between contract, player, team and position pages."""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))

import charts as C  # noqa: E402
import render as R  # noqa: E402

DOTS = [{"x": x, "y": x / 10, "tip": f"Deal {x}", "href": f"/deals/{x}/"} for x in range(40, 100, 5)]
FIGURES = {
    "scatter": C.scatter(DOTS, xlabel="Production percentile before signing", ylabel="APY, % of cap", highlight={"x": 99, "y": 9, "label": "this deal"}),
    "columns": C.columns([{"label": p, "value": 10 + i, "tip": p, "show_value": True} for i, p in enumerate("QB RB WR TE LT LG C RG RT IDL ED LB CB S K P LS".split())]),
    "line": C.line([(str(y), None if y == 2020 else 60, str(y)) for y in range(2012, 2027)], split=12),
    "score_tracks": C.score_tracks([("Player", 50, 3, 53, "B"), ("Team", 50, -3, 47, "B")]),
    "hbars_pair": C.hbars_pair([("Interior defensive line", 20, 35, "tip")]),
    "dumbbell": C.dumbbell([("Player-Friendly", 60, 55, "PLAYER-FRIENDLY", "tip")], xlabel="Median production percentile: hollow = two seasons before, shape = two seasons after"),
    "zone_bar": C.zone_bar([20, 23, 27, 31], [(25, "fair middle", "mid"), (22, "smart", "smart"), (28, "ask", "ask")]),
    "price_curve": C.price_curve([(p, p / 3) for p in range(30, 101, 10)], 95, 31),
    "age_curve": C.age_curve({a: -abs(a - 27) for a in range(21, 39)}, 37, 2),
}


def test_every_chart_has_a_wide_and_a_phone_drawing():
    for name, fig in FIGURES.items():
        assert fig.count('<svg viewBox="0 0 720') == 1, name
        assert fig.count(f'<svg class="ph" viewBox="0 0 {C.PHONE_W} ') == 1, name


def test_marks_are_not_tab_stops():
    for name, fig in FIGURES.items():
        assert 'tabindex="0"' not in fig, name
    assert FIGURES["scatter"].count("<a href") == FIGURES["scatter"].count('tabindex="-1"')


def test_phone_labels_stay_inside():
    """Roughly: 7.4px a letter is the widest the phone charts' 12px text gets."""
    for name, fig in FIGURES.items():
        phone = fig[fig.index('<svg class="ph" viewBox'):]
        for attrs, text in re.findall(r"<text ([^>]*)>([^<]*)</text>", phone):
            x = float(re.search(r'x="([-\d.]+)"', attrs)[1])
            wide = len(text) * (6.0 if "axis-label" in attrs else 7.4)
            left = {"middle": x - wide / 2, "end": x - wide}.get((re.search(r'text-anchor="(\w+)"', attrs) or [0, ""])[1], x)
            assert left > -8 and left + wide < C.PHONE_W + 8, (name, text)


def test_position_names_in_the_plural():
    names = {p: R.pos_plural(p) for p, _ in R.POSITIONS}
    assert names["QB"] == "Quarterbacks" and names["S"] == "Safeties" and names["IDL"] == "Interior defensive linemen"


def test_team_names_link_only_to_real_pages():
    assert R.team_link("Chiefs") == '<a href="/teams/chiefs/">Chiefs</a>'
    assert R.team_link("KC/SF") == "KC/SF"


def test_a_hair_under_fair_never_reads_as_minus_zero():
    from types import SimpleNamespace as N
    assert R.vs_fair(N(money_ratio=0.998)) == "+0%" and R.vs_fair(N(money_ratio=0.9)) == "-10%"
