"""Our own value: what we'd pay a player, whatever the market pays.

The going rate (the "fair" price elsewhere in the code) is what teams paid
similar players, so on its own it can't say a whole market pays too much.
So we look at what past players gave back over the first three seasons of a
deal, in play and games, allowing for the games a typical player misses.

What we'd pay is the going rate times the share players like him gave back.
The verdict is the chance the deal pays off (he gives back at least 90% of the
price) at what he's expected to cost. Both depend on what's known before he
signs: his age, how many games he has missed hurt, how much he played last
season, and whether he's coming off a rookie deal.

The numbers live in data/own_value.json, written by fit_value.py, which also
tests the method on past deals. Rerun that once a season is complete.
"""
import json
import math
import os

SHARE_LIMITS = (0.4, 1.15)
PATH = os.path.join(os.path.dirname(__file__), "..", "data", "own_value.json")

# Lowest chance of paying off for each verdict.
VERDICTS = [
    (0.65, "good", "Good deal", "smart-yes"),
    (0.50, "worth", "Worth it", "smart-ok"),
    (0.40, "risky", "Risky", "smart-risk"),
    (0.00, "bad", "Bad deal", "smart-no"),
]

CLOSE_CALL = 0.05  # same rule as valuation.CLOSE_CALL

with open(PATH) as _f:
    FIT = json.load(_f)


def features(age, availability, off_rookie_deal, played_last):
    """What both depend on besides price. played_last: share of last
    season's games he played."""
    return [1.0, (age - 27) / 4, max(age - 29, 0) / 4, (availability - 0.9) / 0.15,
            float(bool(off_rookie_deal)), (played_last - 0.9) / 0.2]


def chance(price_over_rate, age, availability, off_rookie_deal, played_last, fit=None):
    """Chance a deal at this multiple of the going rate pays off."""
    f = fit or FIT
    s = sum(a * b for a, b in zip(f["coef"], features(age, availability, off_rookie_deal, played_last)))
    return 1 / (1 + math.exp(-(s - f["price_coef"] * math.log(price_over_rate))))


def share(age, availability, off_rookie_deal, played_last, fit=None):
    """Share of the going rate a player like him gives back."""
    f = fit or FIT
    s = sum(a * b for a, b in zip(f["share_coef"], features(age, availability, off_rookie_deal, played_last)))
    return min(max(s, SHARE_LIMITS[0]), SHARE_LIMITS[1])


def verdict(p):
    """(key, label, chip class) for a chance of paying off."""
    return next(v[1:] for v in VERDICTS if p >= v[0])


def close_call(price_over_rate, *who):
    """(the verdict next door, the price that would earn it as a multiple of
    this one) when a price within CLOSE_CALL would change the verdict, else None."""
    p = chance(price_over_rate, *who)
    best = None
    for i, (cut, *_) in enumerate(VERDICTS[:-1]):
        k = math.exp((math.log(p / (1 - p)) - math.log(cut / (1 - cut))) / FIT["price_coef"])
        if abs(math.log(k)) <= math.log(1 + CLOSE_CALL) and (best is None or abs(math.log(k)) < abs(math.log(best[1]))):
            best = (VERDICTS[i + 1 if p >= cut else i][2], k)
    return best


def judge(rate_pct, market_m, cap_m, age, availability, off_rookie_deal, played_last):
    """What we'd pay and our verdict, or None for a player too cheap to
    have been tested.

    rate_pct: the going rate as a share of the cap, averaged over staying and
    leaving, since we don't know yet which he'll do.
    market_m: what he's expected to cost, $M a year."""
    if not rate_pct or not market_m or rate_pct < FIT["min_pct"]:
        return None
    rate = rate_pct * cap_m / 100
    who = (age, availability, off_rookie_deal, played_last)
    key, label, cls = verdict(chance(market_m / rate, *who))
    return {"close": close_call(market_m / rate, *who), "value": rate * share(*who), "market": market_m, "key": key, "label": label, "cls": cls, "rate": rate,
            "healthy": rate * share(age, 1.0, off_rookie_deal, played_last), "availability": availability, "played_last": played_last}


def _record(table, x, year):
    """(share of games not missed hurt, share of last season's games played)."""
    import valuation as V
    pf = V.production_for(table, x["gsis"], year, long=x["position"] == "QB")
    last = pf["seasons"][0]
    return pf["availability"], min(1.0, last["games"] / last["of"])


def attach(rows, table, year, cap_m):
    """Adds x["own"] to each free agent. The open-market bidding premium for
    the top of a class is left out: it's what bidding adds, not what he gives."""
    for x in rows:
        av, played = _record(table, x, year)
        rates = [(x.get("free_agent_base") or x["free_agent"])[1]] + ([x["stay"][1]] if x.get("stay") else [])
        top = max(x["free_agent"][1], x["stay"][1] if x.get("stay") else 0) * cap_m / 100
        market = x["likely"]["price"] if x.get("likely") else top
        x["own"] = judge(sum(rates) / len(rates), market, cap_m, x["age"], av, x["rookie"], played)
    return rows


def attach_future(future, table, year, cap_m):
    """Later classes: players on rookie deals, judged on an extension now."""
    for rows in future.values():
        for x in rows:
            x["own"] = None
            if not x.get("rookie") or not x.get("open_pct"):
                continue
            av, played = _record(table, x, year)
            market = x["likely"]["price"] if x.get("likely") else x["value"]
            x["own"] = judge((x["value"] / cap_m * 100 + x["open_pct"]) / 2, market, cap_m, x["age_now"], av, True, played)
    return future


def odds(key, test=FIT):
    """(share of past deals at this verdict that paid off, how many deals).
    test: FIT (price and length known) or FIT["unsigned"] (neither known)."""
    o = test["odds"][key]
    return o["paid_off"] / o["n"], o["n"]


def hit_rate():
    """(share right, how many deals) over the verdicts that take a side: a good
    deal or worth it that paid off, or a bad deal that didn't."""
    o = FIT["odds"]
    right = o["good"]["paid_off"] + o["worth"]["paid_off"] + o["bad"]["n"] - o["bad"]["paid_off"]
    n = o["good"]["n"] + o["worth"]["n"] + o["bad"]["n"]
    return right / n, n


def always_no():
    """Share of those same deals that didn't pay off: the score for saying so every time."""
    o = [FIT["odds"][k] for k in ("good", "worth", "bad")]
    return 1 - sum(x["paid_off"] for x in o) / sum(x["n"] for x in o)


def unsigned():
    """The same two scores and the number of deals, for calls made the way an
    unsigned player gets them: (share right, share for always saying no, deals)."""
    u = FIT["unsigned"]
    return u["right"] / u["sided"], u["always_no"] / u["sided"], u["sided"]
