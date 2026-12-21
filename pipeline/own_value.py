"""Our own value: what we'd pay a player, whatever the market pays.

The going rate (the "fair" price elsewhere in the code) is what teams paid
similar players, so on its own it can't say a whole market pays too much.
This takes the going rate and multiplies it by the share of the price that
players like him gave back once they signed: their play and their games over
the first three seasons of the deal, allowing for the games a typical player
misses. The share depends on what's known before he signs: his age, how many
games he has missed hurt, and whether he's coming off a rookie deal.

The numbers live in data/own_value.json, written by fit_value.py, which also
tests the method on past deals. Rerun that once a season is complete.
"""
import json
import os

PATH = os.path.join(os.path.dirname(__file__), "..", "data", "own_value.json")
SHARE_LIMITS = (0.4, 1.15)

# Asking price over our value, up to each limit.
VERDICTS = [
    (0.90, "good", "Good deal", "smart-yes"),
    (1.10, "worth", "Worth it", "smart-ok"),
    (1.25, "risky", "Risky", "smart-risk"),
    (float("inf"), "bad", "Bad deal", "smart-no"),
]

with open(PATH) as _f:
    FIT = json.load(_f)


def features(age, availability, off_rookie_deal):
    """The three things the share depends on, plus a slower slide past 29."""
    return [1.0, (age - 27) / 4, max(age - 29, 0) / 4, (availability - 0.9) / 0.15, float(bool(off_rookie_deal))]


def share(age, availability, off_rookie_deal, coef=None):
    """Share of the going rate a player like him gives back."""
    s = sum(a * b for a, b in zip(coef or FIT["coef"], features(age, availability, off_rookie_deal)))
    return min(max(s, SHARE_LIMITS[0]), SHARE_LIMITS[1])


def verdict(ratio):
    """(key, label, chip class) for an asking price divided by our value."""
    return next(v[1:] for v in VERDICTS if ratio <= v[0])


def judge(rate_pct, market_m, cap_m, age, availability, off_rookie_deal):
    """Our value and verdict, or None for a player too cheap to have been tested.

    rate_pct: the going rate as a share of the cap, averaged over staying and
    leaving, since we don't know yet which he'll do.
    market_m: what he's expected to cost, $M a year."""
    if not rate_pct or not market_m or rate_pct < FIT["min_pct"]:
        return None
    sh = share(age, availability, off_rookie_deal)
    value = rate_pct * cap_m / 100 * sh
    ratio = market_m / value
    key, label, cls = verdict(ratio)
    return {"value": value, "share": sh, "market": market_m, "ratio": ratio, "key": key, "label": label, "cls": cls,
            "limit": value * VERDICTS[1][0], "rate": rate_pct * cap_m / 100, "availability": availability}


def attach(rows, table, year, cap_m):
    """Adds x["own"] to each free agent. The open-market bidding premium for
    the top of a class is left out: it's what bidding adds, not what he gives."""
    import valuation as V
    for x in rows:
        av = V.production_for(table, x["gsis"], year, long=x["position"] == "QB")["availability"]
        rates = [(x.get("free_agent_base") or x["free_agent"])[1]] + ([x["stay"][1]] if x.get("stay") else [])
        top = max(x["free_agent"][1], x["stay"][1] if x.get("stay") else 0) * cap_m / 100
        market = x["likely"]["price"] if x.get("likely") else top
        x["own"] = judge(sum(rates) / len(rates), market, cap_m, x["age"], av, x["rookie"])
    return rows


def attach_future(future, table, year, cap_m):
    """Later classes: players on rookie deals, judged on an extension now."""
    import valuation as V
    for rows in future.values():
        for x in rows:
            x["own"] = None
            if not x.get("rookie") or not x.get("open_pct"):
                continue
            av = V.production_for(table, x["gsis"], year, long=x["position"] == "QB")["availability"]
            market = x["likely"]["price"] if x.get("likely") else x["value"]
            x["own"] = judge((x["value"] / cap_m * 100 + x["open_pct"]) / 2, market, cap_m, x["age_now"], av, True)
    return future


def odds(key):
    """(share of past deals at this verdict that paid off, how many deals)."""
    o = FIT["odds"][key]
    return o["paid_off"] / o["n"], o["n"]
