"""Likely price: the market's guess at what a player will sign for, not ours.

What we'd pay is in own_value.py. The fair price comes from comparable deals. For the big names other people
publish projections too (data/projections/<year>.json, entered by hand with
sources). The likely price is halfway between our fair price and the average
of those projections. Players nobody has projected only get a fair price.
"""
import json
import os

DIR = os.path.join(os.path.dirname(__file__), "..", "data", "projections")


def load(year):
    try:
        with open(os.path.join(DIR, f"{int(year)}.json")) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"players": {}}


def price(fair_m, entry):
    """Likely yearly price in $M, or None without a published projection."""
    ps = [p["apy"] for p in (entry or {}).get("projections", [])]
    if not ps or not fair_m:
        return None
    return (fair_m + sum(ps) / len(ps)) / 2


def headline_fair(x, cap_m):
    """The one fair price to set beside the likely price: whichever pays him
    more, staying or the open market, since a player takes the better offer.
    Returns ($M a year, "stay" or "free_agent")."""
    opts = [(x[k][1] * cap_m / 100, k) for k in ("stay", "free_agent") if x.get(k)]
    return max(opts)


def attach_future(future, year):
    """Later classes: players on rookie deals, beside what an extension is worth now."""
    players = load(year).get("players", {})
    for rows in future.values():
        for x in rows:
            e = players.get(x["gsis"]) if x.get("rookie") else None
            v = price(x["value"], e)
            x["likely"] = None if v is None else {"price": v, "fair": x["value"], "path": "stay", "entry": e}
    return future


def attach(rows, year, cap_m):
    """Adds x["likely"] to each free agent with a published projection."""
    players = load(year).get("players", {})
    for x in rows:
        e = players.get(x["gsis"])
        fair, path = headline_fair(x, cap_m)
        v = price(fair, e)
        x["likely"] = None if v is None else {"price": v, "fair": fair, "path": path, "entry": e}
    return rows
