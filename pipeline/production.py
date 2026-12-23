"""Production percentiles: how productive was each player in a season,
ranked against everyone at his position that season (0 = least, 100 = most).

Every position uses its own recipe (see RECIPES below). Each ingredient is
turned into a percentile rank within the position for that season, the
ingredients are blended with the weights shown, and the blend is ranked
again so the final number is a clean 0-100 percentile.

Positions with thin box scores (offensive line, long snapper) lean on snap
share, games started and penalties. Kickers and punters use accuracy,
distance and net yards.
"""
import os

import numpy as np
import pandas as pd

# Contract position -> recipe group
GROUP = {
    "QB": "QB", "RB": "RB", "FB": "FB", "WR": "WR", "TE": "TE",
    "LT": "OL", "LG": "OL", "C": "OL", "RG": "OL", "RT": "OL",
    "IDL": "DL", "ED": "DL", "LB": "LB", "CB": "CB", "S": "S",
    "K": "K", "P": "P", "LS": "LS",
}

# (column, weight, higher_is_better)
RECIPES = {
    "QB": [("total_epa", .20, True), ("epa_per_play_shrunk", .40, True),
           ("cpoe", .25, True), ("off_share", .15, True)],
    "RB": [("scrimmage_yds", .35, True), ("rb_epa", .15, True),
           ("touches", .15, True), ("off_share", .35, True)],
    "WR": [("receiving_yards", .35, True), ("receiving_epa", .15, True),
           ("target_share", .20, True), ("off_share", .30, True)],
    "TE": [("receiving_yards", .30, True), ("receiving_epa", .10, True),
           ("target_share", .15, True), ("off_share", .45, True)],
    "FB": [("off_share", .60, True), ("st_share", .40, True)],
    "OL": [("off_share", .55, True), ("starts", .30, True),
           ("pen_per_1000", .15, False)],
    "DL": [("def_sacks", .25, True), ("def_qb_hits", .25, True),
           ("def_tfl", .10, True), ("def_share", .40, True)],
    "LB": [("tackles", .25, True), ("def_tfl", .15, True), ("def_sacks", .10, True),
           ("def_pass_defended", .10, True), ("def_share", .40, True)],
    "CB": [("def_pass_defended", .25, True), ("def_interceptions", .15, True),
           ("tackles", .05, True), ("def_share", .55, True)],
    "S": [("tackles", .20, True), ("def_pass_defended", .20, True),
          ("def_interceptions", .15, True), ("def_share", .45, True)],
    "K": [("fg_over_expected", .40, True), ("fg_made_50plus", .20, True),
          ("fg_att", .20, True), ("pat_pct", .20, True)],
    "P": [("net_avg", .50, True), ("inside20_rate", .20, True), ("pt_att", .30, True)],
    "LS": [("st_snaps", .60, True), ("games", .40, True)],
}

# Plain-English names for the methods page and contract pages
LABELS = {
    "total_epa": "total EPA (pass + rush)",
    "epa_per_play_shrunk": "EPA per play",
    "cpoe": "completion % over expected",
    "off_share": "offensive snap share",
    "def_share": "defensive snap share",
    "st_share": "special teams snap share",
    "scrimmage_yds": "yards from scrimmage",
    "rb_epa": "rushing + receiving EPA",
    "touches": "touches",
    "receiving_yards": "receiving yards",
    "receiving_epa": "receiving EPA",
    "target_share": "target share",
    "starts": "games started (50%+ of snaps)",
    "pen_per_1000": "penalties per 1,000 snaps",
    "def_sacks": "sacks",
    "def_qb_hits": "QB hits",
    "def_tfl": "tackles for loss",
    "tackles": "tackles",
    "def_pass_defended": "passes defended",
    "def_interceptions": "interceptions",
    "fg_over_expected": "field goals made over expected (by distance)",
    "fg_made_50plus": "field goals made from 50+",
    "fg_att": "field goal attempts",
    "pat_pct": "extra point %",
    "net_avg": "net punting average",
    "inside20_rate": "punts inside the 20 rate",
    "pt_att": "punts",
    "st_snaps": "special teams snaps",
    "games": "games played",
}

FG_BUCKETS = ["0_19", "20_29", "30_39", "40_49", "50_59", "60_"]


def load_season(cache, season, pfr_to_gsis):
    st = pd.read_parquet(os.path.join(cache, f"stats_{season}.parquet"))
    st = st[st.season_type == "REG"].copy()
    sn = pd.read_parquet(os.path.join(cache, f"snaps_{season}.parquet"))
    sn = sn[sn.game_type == "REG"].copy()
    sn["gsis_id"] = sn.pfr_player_id.map(pfr_to_gsis)
    sn = sn[sn.gsis_id.notna()]

    team_games = sn.groupby("team").game_id.nunique()
    season_games = int(team_games.max()) if len(team_games) else 17

    sn["start"] = ((sn.offense_pct >= 0.5) | (sn.defense_pct >= 0.5)).astype(int)
    agg = sn.groupby("gsis_id").agg(
        off_pct_sum=("offense_pct", "sum"), def_pct_sum=("defense_pct", "sum"),
        st_pct_sum=("st_pct", "sum"), off_snaps=("offense_snaps", "sum"),
        def_snaps=("defense_snaps", "sum"), st_snaps=("st_snaps", "sum"),
        starts=("start", "sum"), games=("game_id", "nunique"))
    agg["off_share"] = agg.off_pct_sum / season_games
    agg["def_share"] = agg.def_pct_sum / season_games
    agg["st_share"] = agg.st_pct_sum / season_games

    keep = ["player_id", "passing_epa", "rushing_epa", "receiving_epa", "passing_cpoe",
            "attempts", "sacks_suffered", "carries", "rushing_yards", "receiving_yards",
            "receptions", "targets", "target_share", "def_sacks", "def_qb_hits",
            "def_tackles_for_loss", "def_tackles_solo", "def_tackle_assists",
            "def_pass_defended", "def_interceptions", "penalties", "fg_made", "fg_att",
            "pat_made", "pat_att", "pt_att", "pt_net_yards", "pt_inside_20", "games"]
    keep += [f"fg_made_{b}" for b in FG_BUCKETS] + [f"fg_missed_{b}" for b in FG_BUCKETS]
    s = st[[c for c in keep if c in st.columns]].rename(
        columns={"player_id": "gsis_id", "games": "stat_games"})
    s = s.groupby("gsis_id").sum(numeric_only=True)

    df = agg.join(s, how="outer").fillna(0)
    df["games"] = np.maximum(df.games, df.stat_games)
    df["season"] = season
    df["season_games"] = season_games
    return df.reset_index()


def add_metrics(df):
    plays = df.attempts + df.sacks_suffered + df.carries
    df["total_epa"] = df.passing_epa + df.rushing_epa
    df["epa_per_play_shrunk"] = df.total_epa / (plays + 150)
    df["cpoe"] = np.where(df.attempts >= 100, df.passing_cpoe, df.passing_cpoe.where(df.attempts >= 100).min())
    df["scrimmage_yds"] = df.rushing_yards + df.receiving_yards
    df["rb_epa"] = df.rushing_epa + df.receiving_epa
    df["touches"] = df.carries + df.receptions
    df["def_tfl"] = df.def_tackles_for_loss
    df["tackles"] = df.def_tackles_solo + df.def_tackle_assists
    total_snaps = df.off_snaps + df.def_snaps + df.st_snaps
    # Shrink toward a league-typical rate so 1 penalty in 30 snaps isn't extreme
    df["pen_per_1000"] = 1000 * (df.penalties + 3) / (total_snaps + 600)
    # Kickers: makes over what an average kicker would make from the same distances
    made = sum(df[f"fg_made_{b}"] for b in FG_BUCKETS)
    exp = 0
    for b in FG_BUCKETS:
        att_b = df[f"fg_made_{b}"] + df[f"fg_missed_{b}"]
        tot_att = att_b.sum()
        rate = df[f"fg_made_{b}"].sum() / tot_att if tot_att else 0
        exp = exp + att_b * rate
    df["fg_over_expected"] = made - exp
    df["fg_made_50plus"] = df.fg_made_50_59 + df.fg_made_60_
    df["pat_pct"] = (df.pat_made + 2) / (df.pat_att + 2.2)
    df["net_avg"] = (df.pt_net_yards + 40 * 20) / (df.pt_att + 20)
    df["inside20_rate"] = (df.pt_inside_20 + 6) / (df.pt_att + 20)
    return df


# A team's weekly roster says where he lined up. OLB isn't here: it can mean
# an edge rusher or a linebacker, depending on the defense.
ROSTER_SPOT = {"T": ("LT", "RT"), "G": ("LG", "RG"), "DE": ("ED",), "DT": ("IDL",), "NT": ("IDL",),
               "ILB": ("LB",), "MLB": ("LB",), "FS": ("S",), "SS": ("S",),
               **{p: (p,) for p in ("QB", "RB", "FB", "WR", "TE", "C", "CB", "K", "P", "LS")}}


def position_on(contracts):
    """For each player, the positions on his contracts by year signed, oldest
    year first. A player can sign two in one year at different positions; the
    bigger deal's comes first. Every tie has a rule, because a plain sort leaves
    ties in an order that depends on the computer's processor."""
    c = contracts[contracts.gsis_id.notna()][["gsis_id", "year_signed", "position", "value", "apy"]]
    c = c.sort_values(["year_signed", "value", "apy", "position"], ascending=[True, False, False, True])
    out = {}
    for g, y, p in zip(c.gsis_id, c.year_signed, c.position):
        h = out.setdefault(g, [])
        if not h or h[-1][0] != y:
            h.append((y, []))
        if p not in h[-1][1]:
            h[-1][1].append(p)
    return out


def roster_spots(cache, season):
    """Where each player's team listed him that season, most weeks."""
    path = os.path.join(cache, f"roster_{season}.parquet")
    if not os.path.exists(path):
        return {}
    r = pd.read_parquet(path, columns=["gsis_id", "game_type", "depth_chart_position"])
    r = r[(r.game_type == "REG") & r.gsis_id.notna() & r.depth_chart_position.notna()]
    n = r.groupby(["gsis_id", "depth_chart_position"]).size().reset_index(name="weeks")
    n = n.sort_values(["weeks", "depth_chart_position"], ascending=[False, True]).drop_duplicates("gsis_id")
    return dict(zip(n.gsis_id, n.depth_chart_position))


def pos_for(hist, season, spot=None):
    """His position that season: the one on his most recent contract. If he
    signed for two positions that year, the one his team's roster listed him at
    (`spot`), or the bigger deal's when the roster can't settle it."""
    if not hist:
        return None
    options = hist[0][1]
    for y, ps in hist:
        if y <= season:
            options = ps
    listed = [p for p in options if p in ROSTER_SPOT.get(spot, ())]
    return (listed or options)[0]


# Who counts as a regular at each position. Percentiles spread out among
# regulars (30-100); part-timers are ranked below them (0-30). Without this,
# every starter lands in the 90s and stars can't be told apart from starters.
QUALIFY = {
    "QB": ("off_share", .40), "RB": ("off_share", .30), "WR": ("off_share", .40),
    "TE": ("off_share", .40), "FB": ("off_share", .15), "OL": ("off_share", .50),
    "DL": ("def_share", .40), "LB": ("def_share", .40), "CB": ("def_share", .40),
    "S": ("def_share", .40), "K": ("fg_att", 15), "P": ("pt_att", 30),
    "LS": ("st_snaps", 150),
}
QUAL_FLOOR = 30

# All-Pro bonus added to the 0-1 blend before the final ranking. It counts
# more where box scores say little (line, specialists).
ALL_PRO_BONUS = {"default": {1: .20, 2: .10}, "OL": {1: .80, 2: .50},
                 "LS": {1: .60, 2: .40}, "K": {1: .25, 2: .15}, "P": {1: .25, 2: .15},
                 "FB": {1: .35, 2: .25}}


# Names the AP uses that differ from the nflverse display name
ALIASES = {"patrick surtain": "pat surtain", "darius leonard": "shaquille leonard",
           "justin madubuike": "nnamdi madubuike"}


def norm_name(n):
    n = str(n).lower().replace(".", " ").replace("'", "").replace("-", " ")
    parts = [x for x in n.split() if x not in ("jr", "sr", "ii", "iii", "iv", "v")]
    # join initials: "a j brown" -> "aj brown"
    out = []
    for x in parts:
        if len(x) == 1 and out and len(out[-1]) <= 2 and out[-1].isalpha() and len(out) == 1:
            out[-1] += x
        else:
            out.append(x)
    key = " ".join(out)
    return ALIASES.get(key, key)


def load_all_pro(path, players):
    """All-Pro picks (AP first and second team) matched to player IDs."""
    if not os.path.exists(path):
        return pd.DataFrame(columns=["season", "team", "key"])
    ap = pd.read_csv(path)
    ap["key"] = ap.player.map(norm_name)
    return ap


def blend(sub, recipe):
    score = 0
    n = len(sub)
    for col, w, higher in recipe:
        r = sub[col].rank(pct=True)
        score = score + w * (r if higher else 1 - r + 1 / n)
    return score


# Columns that are season totals (or shares of the whole season). For the
# per-game view they're divided by games played; everything else is already a rate.
VOLUME = {"total_epa", "off_share", "def_share", "st_share", "scrimmage_yds", "rb_epa",
          "touches", "receiving_yards", "receiving_epa", "starts", "def_sacks", "def_qb_hits",
          "def_tfl", "tackles", "def_pass_defended", "def_interceptions", "fg_over_expected",
          "fg_made_50plus", "fg_att", "pt_att", "st_snaps", "target_share"}
MIN_GAMES_RATE = 4  # fewer games than this and a season has no per-game grade


def per_game(df):
    r = df.copy()
    g = df.games.clip(lower=1)
    for col in VOLUME:
        if col == "target_share":
            continue  # already a share of targets in games he played
        if col in ("off_share", "def_share", "st_share"):
            r[col] = df[col] * df.season_games / g
        else:
            r[col] = df[col] / g
    r["games"] = df.games
    return r


def score(sub, recipe, q, bonus):
    """Percentiles: regulars (q) 30-100, everyone else 0-30."""
    pct = pd.Series(np.nan, index=sub.index)
    if q.sum() >= 5:
        qs = blend(sub[q], recipe) + bonus[q]
        pct[q] = QUAL_FLOOR + (100 - QUAL_FLOOR) * qs.rank(pct=True)
        if (~q).sum():
            ns = blend(sub, recipe)[~q] + bonus[~q]
            pct[~q] = QUAL_FLOOR * ns.rank(pct=True)
    else:
        pct = 100 * (blend(sub, recipe) + bonus).rank(pct=True)
    return pct.round(1)


def build(cache, contracts, seasons, all_pro_path=None):
    """One row per player-season with two percentiles:
    production_pct  the whole season (missed games count against him)
    rate_pct        per game he played (how good he was when on the field);
                    blank if he played fewer than MIN_GAMES_RATE games
    """
    players = pd.read_parquet(os.path.join(cache, "players.parquet"))
    pfr_to_gsis = dict(players.dropna(subset=["pfr_id", "gsis_id"])[["pfr_id", "gsis_id"]].values)
    names = dict(players.dropna(subset=["gsis_id"])[["gsis_id", "display_name"]].values)
    ap = load_all_pro(all_pro_path or "", players)
    hist = position_on(contracts)
    out = []
    for season in seasons:
        df = add_metrics(load_season(cache, season, pfr_to_gsis))
        spots = roster_spots(cache, season)
        df["position"] = [pos_for(hist.get(g), season, spots.get(g)) for g in df.gsis_id]
        df["group"] = df.position.map(GROUP)
        df = df[df.group.notna()].copy()
        df["key"] = df.gsis_id.map(lambda g: norm_name(names.get(g, "")))
        df["all_pro"] = 0
        df["production_pct"] = np.nan
        df["rate_pct"] = np.nan
        pg = per_game(df)
        for grp, recipe in RECIPES.items():
            m = df.group == grp
            if grp == "LS":
                m &= df.position == "LS"
            sub = df[m]
            if len(sub) < 5:
                continue
            col, cut = QUALIFY[grp]
            base = blend(sub, recipe)
            # All-Pro: match by name within this position group; if two
            # players share a name, credit the more productive one
            bonus = pd.Series(0.0, index=sub.index)
            team = pd.Series(0, index=sub.index)
            for _, a in ap[ap.season == season].iterrows():
                hits = sub.index[sub.key == a.key]
                if len(hits):
                    h = base.loc[hits].idxmax()
                    tbl = ALL_PRO_BONUS.get(grp, ALL_PRO_BONUS["default"])
                    if tbl[a.team] > bonus.loc[h]:
                        bonus.loc[h] = tbl[a.team]
                        team.loc[h] = a.team
            df.loc[sub.index, "all_pro"] = team
            df.loc[sub.index, "production_pct"] = score(sub, recipe, sub[col] >= cut, bonus)

            # per game: only seasons with enough games; the regular cut-off is
            # judged per game too (fg/punt attempt cut-offs scale to a full season)
            psub = pg[m & (pg.games >= MIN_GAMES_RATE)]
            if len(psub) >= 5:
                pcut = cut / psub.season_games.iloc[0] if col in ("fg_att", "pt_att", "st_snaps") else cut
                df.loc[psub.index, "rate_pct"] = score(psub, recipe, psub[col] >= pcut, bonus[psub.index])
        out.append(df)
    return add_injuries(pd.concat(out, ignore_index=True), cache)


def injured_games(cache, season, season_games):
    """Regular-season weeks each player was out hurt: on a reserve list (injured
    reserve, PUP, non-football injury) or ruled out or doubtful on the injury
    report. A healthy backup who sat on the bench isn't counted."""
    hurt = {}
    rp = os.path.join(cache, f"roster_{season}.parquet")
    if os.path.exists(rp):
        r = pd.read_parquet(rp, columns=["gsis_id", "week", "status", "game_type"])
        r = r[(r.game_type == "REG") & (r.status == "RES") & r.gsis_id.notna()]
        for g, w in zip(r.gsis_id, r.week):
            hurt.setdefault(g, set()).add(int(w))
    ip = os.path.join(cache, f"injuries_{season}.parquet")
    if os.path.exists(ip):
        i = pd.read_parquet(ip, columns=["gsis_id", "week", "report_status", "game_type"])
        i = i[(i.game_type == "REG") & i.report_status.isin(["Out", "Doubtful"]) & i.gsis_id.notna()]
        for g, w in zip(i.gsis_id, i.week):
            hurt.setdefault(g, set()).add(int(w))
    return {g: len(ws) for g, ws in hurt.items()}


def add_injuries(df, cache):
    """inj_games: games missed hurt, capped at the games he didn't play."""
    df = df.copy()
    df["inj_games"] = 0
    for season, idx in df.groupby("season").groups.items():
        sub = df.loc[idx]
        hurt = injured_games(cache, int(season), int(sub.season_games.iloc[0]))
        missed = (sub.season_games - sub.games).clip(lower=0)
        df.loc[idx, "inj_games"] = np.minimum(sub.gsis_id.map(hurt).fillna(0).astype(int), missed)
    return df
