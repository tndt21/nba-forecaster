"""Rate each team by the players it should have tonight, not by what the team did in the past.

Every player carries one rating from game to game and from team to team: how many points better than
average they make a team over 48 minutes. It starts from their box scores. Plus-minus then moves it,
after allowing for how good their teammates and opponents were. A team's rating adds up its
available players, weighted by the minutes they usually play.

Like Elo, this goes through the games in order. A day's games are all rated before any of them
changes a rating.
"""

from collections import defaultdict
from dataclasses import dataclass

import pandas as pd

# Settings were chosen on 2018-19 to 2023-24. Most of them barely matter: moving any one of them
# within reason changed the log loss by less than 0.001.
BOX_MEMORY = 0.985  # how much of the past a player keeps after each game
IMPACT_MEMORY = 0.995
MINUTES_MEMORY = 0.85
BOX_PRIOR = 300  # minutes of below-average play every player starts with
NEWCOMER_LEVEL = 0.7  # a player we know nothing about, as a share of the average
IMPACT_PRIOR = 3000  # minutes of plus-minus it takes to count as much as the box scores
POINTS_PER_GAME_SCORE = 0.45
HOME_EDGE = 2.5
RECENT_GAMES = 5
FILL_IN_LEVEL = -3.0  # whoever covers minutes that nobody on the list accounts for
OUT = 0.4  # a chance of missing the game this high means an absence was injury, not a benching
TEAM_MINUTES = 240


@dataclass
class Player:
    team: str = ""
    season: int = 0  # when a team last listed them
    minutes: float = 0.0
    game_score: float = 0.0
    impact: float = 0.0
    impact_minutes: float = 0.0
    usual_minutes: float = 0.0


class Ratings:
    def __init__(self) -> None:
        self.players: dict[str, Player] = {}
        # A dict used as an ordered set: a set's order changes from run to run, and with it the
        # last digit of every sum.
        self.rosters: dict[str, dict[str, None]] = defaultdict(dict)
        self.recent: dict[str, list[dict]] = defaultdict(list)
        # The league's average Game Score per minute, which drifts over the years.
        self.minutes, self.game_score = 1e4, 4e3

    @property
    def average(self) -> float:
        return self.game_score / self.minutes

    def new_season(self) -> None:
        self.recent.clear()

    def value(self, key: str) -> float:
        """Points better than average over 48 minutes."""
        p = self.players.get(key) or Player()
        score = p.game_score + BOX_PRIOR * NEWCOMER_LEVEL * self.average
        box = (score / (p.minutes + BOX_PRIOR) - self.average) * 48 * POINTS_PER_GAME_SCORE
        return (p.impact + IMPACT_PRIOR * box) / (p.impact_minutes + IMPACT_PRIOR)

    def expected(self, team: str, season: int, miss_chances: dict[str, float]) -> dict[str, float]:
        """Minutes to expect from each player, from what was known before the game."""
        recent = self.recent[team][-RECENT_GAMES:]
        # Before a team's first game of the season, last season's players are the best guess.
        since = season if recent else season - 1
        out = {}
        for key in self.rosters[team]:
            player = self.players[key]
            if player.season < since or player.usual_minutes <= 0:
                continue
            listed = [game[key] for game in recent if key in game]
            healthy = [minutes for minutes in listed if minutes is not None]
            if healthy:
                chance = sum(minutes > 0 for minutes in healthy) / len(healthy)
            else:
                # Out hurt all this time: only tonight's report matters. Not listed: gone.
                chance = 1.0 if listed or key in miss_chances or len(recent) < 3 else 0.0
            out[key] = player.usual_minutes * chance * (1 - miss_chances.get(key, 0.0))
        return out

    def strength(self, expected: dict[str, float]) -> float | None:
        """Points better than an average team over a full game."""
        total = sum(expected.values())
        if not total:
            return None
        shrink = min(1.0, TEAM_MINUTES / total)
        missing = max(0.0, TEAM_MINUTES - total)
        points = sum(minutes * shrink * self.value(key) for key, minutes in expected.items())
        return (points + missing * FILL_IN_LEVEL) / 48

    def update(self, season: int, boxes: dict[str, list], edges: dict, hurt: dict) -> None:
        """Learn from one finished game. `boxes` holds (player, minutes, score, plus-minus)."""
        scale, strength = {}, {}
        for team, box in boxes.items():
            scale[team] = TEAM_MINUTES / (sum(row[1] for row in box) or 1)
            strength[team] = sum(m * scale[team] * self.value(key) for key, m, *_ in box) / 48
        learned = []
        for team, box in boxes.items():
            (other,) = (strength[t] for t in boxes if t != team)
            for key, minutes, _, plus_minus in box:
                if minutes <= 0 or pd.isna(plus_minus):
                    continue
                share = minutes * scale[team] / 48
                teammates = (strength[team] - share * self.value(key)) * 4 / max(5 - share, 1)
                context = teammates - other + edges[team]
                learned.append((key, minutes, plus_minus * 48 / minutes - context))
        for team, box in boxes.items():
            self.remember(team, season, box, hurt.get(team, {}))
        for key, minutes, impact in learned:
            p = self.players[key]
            p.impact = p.impact * IMPACT_MEMORY + minutes * impact
            p.impact_minutes = p.impact_minutes * IMPACT_MEMORY + minutes

    def remember(self, team: str, season: int, box: list, hurt: dict[str, float]) -> None:
        # None marks a game missed through injury, so it isn't mistaken for a benching.
        lineup = {
            key: None if not minutes and hurt.get(key, 0) >= OUT else minutes
            for key, minutes, *_ in box
        }
        lineup |= {k: None for k, chance in hurt.items() if chance >= OUT and k not in lineup}
        self.recent[team].append(lineup)
        for key, minutes, score, _ in box:
            p = self.players.setdefault(key, Player())
            if p.team != team:
                self.rosters[p.team].pop(key, None)
                self.rosters[team][key] = None
                p.team = team
            p.season = season
            if minutes <= 0:
                continue
            p.minutes = p.minutes * BOX_MEMORY + minutes
            p.game_score = p.game_score * BOX_MEMORY + score
            p.usual_minutes = (
                MINUTES_MEMORY * p.usual_minutes + (1 - MINUTES_MEMORY) * minutes
                if p.usual_minutes
                else minutes
            )
            self.minutes = self.minutes * 0.9999 + minutes
            self.game_score = self.game_score * 0.9999 + score


def run(games: pd.DataFrame, players: pd.DataFrame, injuries: pd.DataFrame) -> pd.DataFrame:
    """Both teams' ratings before each game. Unfinished games are rated but teach nothing."""
    boxes: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    for game, team, key, minutes, score, plus_minus in (
        players[["game_key", "team_key", "player_key", "minutes", "game_score", "plus_minus"]]
        .sort_values(["game_key", "team_key", "player_key"])
        .itertuples(index=False, name=None)
    ):
        played = minutes and score is not None and not pd.isna(score)
        boxes[game][team].append((key, minutes or 0.0, float(score) if played else 0.0, plus_minus))
    reports: dict[str, dict] = defaultdict(lambda: defaultdict(dict))
    for game, team, key, chance in (
        injuries[["game_key", "team_key", "player_key", "miss_chance"]]
        .dropna()
        .sort_values(["game_key", "team_key", "player_key"])
        .itertuples(index=False, name=None)
    ):
        reports[game][team][key] = chance

    ratings, season, out = Ratings(), None, []
    order = games.sort_values(["game_date", "tipoff_at", "game_key"])
    for _, day in order.groupby("game_date", sort=True):
        finished = []
        for game, year, home, away, neutral, status in day[
            ["game_key", "season", "home_team_key", "away_team_key", "is_neutral_site", "status"]
        ].itertuples(index=False, name=None):
            if year != season:
                ratings.new_season()
                season = year
            row = [
                ratings.strength(ratings.expected(team, year, reports[game][team]))
                for team in (home, away)
            ]
            out.append((game, *row))
            if status == "final" and all(boxes[game][team] for team in (home, away)):
                finished.append((game, home, away, 0.0 if neutral else HOME_EDGE))
        for game, home, away, edge in finished:
            box = {team: boxes[game][team] for team in (home, away)}
            ratings.update(season, box, {home: edge, away: -edge}, reports[game])
    return pd.DataFrame(out, columns=["game_key", "home_roster_rating", "away_roster_rating"])
