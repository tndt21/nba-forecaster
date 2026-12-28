"""Elo ratings: each team has one number, and it moves after every game."""

from dataclasses import dataclass

import pandas as pd

START = 1500.0


@dataclass(frozen=True)
class EloParams:
    k: float  # how far one game moves a rating
    home_edge: float  # rating points added to the home team
    carryover: float  # share of last season's rating kept over the summer


# Chosen by betting.train on the 2018-19 to 2023-24 seasons. It fails if these stop being the best.
PARAMS = EloParams(k=18, home_edge=50, carryover=0.6)


def win_prob(home_rating: float, away_rating: float, home_edge: float) -> float:
    return 1 / (1 + 10 ** (-(home_rating + home_edge - away_rating) / 400))


def margin_multiplier(margin: int, winner_rating_gap: float) -> float:
    """Big wins count for more, but less so when the winner was already the favorite."""
    return (abs(margin) + 3) ** 0.8 / (7.5 + 0.006 * winner_rating_gap)


def run(games: pd.DataFrame, params: EloParams = PARAMS) -> pd.DataFrame:
    """Ratings before each game. Games without a score get a rating but never change one."""
    ratings: dict[str, float] = {}
    season = None
    out = []
    order = games.sort_values(["tipoff_at", "game_key"])
    for key, year, home, away, neutral, home_score, away_score in order[
        ["game_key", "season", "home_team_key", "away_team_key", "is_neutral_site",
         "home_score", "away_score"]
    ].itertuples(index=False, name=None):  # fmt: skip
        if year != season:
            ratings = {t: START + (r - START) * params.carryover for t, r in ratings.items()}
            season = year
        home_rating, away_rating = ratings.get(home, START), ratings.get(away, START)
        edge = 0.0 if neutral else params.home_edge
        prob = win_prob(home_rating, away_rating, edge)
        out.append((key, home_rating, away_rating, prob))
        if pd.isna(home_score) or pd.isna(away_score):
            continue
        margin = int(home_score - away_score)
        gap = home_rating + edge - away_rating
        shift = (
            params.k
            * margin_multiplier(margin, gap if margin > 0 else -gap)
            * ((margin > 0) - prob)
        )
        ratings[home], ratings[away] = home_rating + shift, away_rating - shift
    return pd.DataFrame(out, columns=["game_key", "home_elo", "away_elo", "elo_home_win_prob"])
