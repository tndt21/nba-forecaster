"""Small made-up raw files with the same columns as the real ones, so tests need no download.

Eight teams with fixed strengths play every season. The two current-season dates after "today" are
games still to come.
"""

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

TEAMS = pd.read_csv(Path(__file__).parent.parent / "dbt" / "seeds" / "team_ids.csv").head(8)
PLAYERS_PER_TEAM = 3
SEASONS = range(2018, 2028)


def write(raw: Path, seed: int = 0, days: int = 40) -> None:
    rng = np.random.default_rng(seed)
    strength = dict(zip(TEAMS["espn_team_id"], np.linspace(-8, 8, len(TEAMS)), strict=True))
    nba = TEAMS.set_index("espn_team_id")
    for season in SEASONS:
        games, teams, players, injuries, odds, kalshi, live = [], [], [], [], [], [], []
        for day in range(days):
            game_date = pd.Timestamp(season - 1, 11, 1) + pd.Timedelta(days=2 * day)
            tipoff = (game_date + pd.Timedelta(hours=19)).tz_localize("America/New_York")
            order = rng.permutation(TEAMS["espn_team_id"])
            is_final = season < 2027 or day < days - 2
            for slot in range(len(TEAMS) // 2):
                home, away = int(order[2 * slot]), int(order[2 * slot + 1])
                game_id = season * 10_000 + day * 10 + slot
                margin = round(3 + strength[home] - strength[away] + rng.normal(0, 11)) or 1
                base = int(rng.integers(100, 120))
                score = {home: base + max(margin, 0), away: base + max(-margin, 0)}
                games.append(
                    {
                        "game_id": game_id,
                        "season": season,
                        "season_type": 2,
                        "type_abbreviation": "STD",
                        "game_date": game_date.date(),
                        "game_date_time": tipoff,
                        "home_id": home,
                        "away_id": away,
                        "neutral_site": False,
                        "venue_full_name": "Test Arena",
                        "status_type_name": "STATUS_FINAL" if is_final else "STATUS_SCHEDULED",
                        "status_type_completed": is_final,
                        "home_score": score[home] if is_final else 0,
                        "away_score": score[away] if is_final else 0,
                    }
                )
                for team in (home, away):
                    if season >= 2019:
                        star = f"Star{chr(96 + team)}, Pat"
                        # The daily file stops a day before the last games. The live report is
                        # newer: one team has sent its list and the other has not.
                        is_last_day = season == 2027 and day == days - 1
                        if is_last_day:
                            live.append(
                                {
                                    "season": season,
                                    "report_datetime": tipoff.tz_localize(None)
                                    - pd.Timedelta(hours=1),
                                    "game_date": game_date.date(),
                                    "home_team_abbr": nba.loc[home, "abbreviation"],
                                    "away_team_abbr": nba.loc[away, "abbreviation"],
                                    "team_id": int(nba.loc[team, "nba_team_id"]),
                                    "report_player_name": star if team == home else None,
                                    "current_status": "Out" if team == home else None,
                                    "reason": "Test" if team == home else "NOT YET SUBMITTED",
                                }
                            )
                        for hours in (24,) if is_last_day else (24, 2, -1):
                            injuries.append(
                                {
                                    "season": season,
                                    "report_datetime": tipoff.tz_localize(None)
                                    - pd.Timedelta(hours=hours),
                                    "game_date": game_date.date(),
                                    "home_team_abbr": nba.loc[home, "abbreviation"],
                                    "away_team_abbr": nba.loc[away, "abbreviation"],
                                    "game_id": f"002{game_id}",
                                    "team_id": int(nba.loc[team, "nba_team_id"]),
                                    "person_id": 9000 + team * 10,
                                    "report_player_name": star,
                                    # Changes to Out after tipoff, which no feature may see.
                                    "current_status": "Out" if hours < 0 else "Questionable",
                                    "reason": "Test",
                                }
                            )
                    if not is_final:
                        continue
                    makes = int(rng.integers(36, 46))
                    teams.append(
                        {
                            "game_id": game_id,
                            "team_id": team,
                            "team_score": score[team],
                            "field_goals_made": makes,
                            "field_goals_attempted": 88,
                            "three_point_field_goals_made": 12,
                            "three_point_field_goals_attempted": 34,
                            "free_throws_made": 17,
                            "free_throws_attempted": int(rng.integers(15, 28)),
                            "offensive_rebounds": int(rng.integers(6, 14)),
                            "defensive_rebounds": 33,
                            "assists": 25,
                            "steals": 7,
                            "blocks": 5,
                            "turnovers": int(rng.integers(9, 18)),
                            "fouls": 20,
                        }
                    )
                    for number in range(PLAYERS_PER_TEAM):
                        kind = ("Star", "Guard", "Bench")[number]
                        players.append(
                            {
                                "game_id": game_id,
                                "season": season,
                                "game_date": game_date.date(),
                                "team_id": team,
                                "athlete_id": team * 10 + number,
                                "athlete_display_name": f"Pat {kind}{chr(96 + team)}",
                                "athlete_position_abbreviation": "G",
                                "minutes": 30.0 - 8 * number,
                                "starter": number < 2,
                                "points": int(rng.integers(5, 30)),
                                "field_goals_made": 6,
                                "field_goals_attempted": 13,
                                "free_throws_made": 3,
                                "free_throws_attempted": 4,
                                "offensive_rebounds": 1,
                                "defensive_rebounds": 4,
                                "rebounds": 5,
                                "assists": 4,
                                "steals": 1,
                                "blocks": 1,
                                "turnovers": 2,
                                "fouls": 2,
                                "plus_minus": f"{margin if team == home else -margin:+d}",
                            }
                        )
                prob = 1 / (1 + 10 ** (-(3 + strength[home] - strength[away]) / 15))
                if season >= 2025 and is_final:
                    odds.append(
                        {
                            "game_id": f"o{game_id}",
                            "date_et": game_date.date(),
                            "home_team": nba.loc[home, "odds_team_name"],
                            "away_team": nba.loc[away, "odds_team_name"],
                            "home_score": score[home],
                            "away_score": score[away],
                            "bookmakers": 10,
                            "open_home_win_prob": round(0.9 * prob + 0.05, 4),
                            "close_home_win_prob": round(prob, 4),
                            "close_fair_home_odds": round(1 / prob, 3),
                            "close_fair_away_odds": round(1 / (1 - prob), 3),
                            "open_spread_home": -3.5,
                            "close_spread_home": -3.5,
                            "open_total": 220.5,
                            "close_total": 220.5,
                        }
                    )
                if season >= 2025:
                    bid = float(np.clip(round(prob, 2), 0.02, 0.97))
                    kalshi.append(
                        {
                            "ticker": f"T{game_id}",
                            "game_date": game_date.date(),
                            "home_abbr": nba.loc[home, "abbreviation"],
                            "away_abbr": nba.loc[away, "abbreviation"],
                            "quoted_at": (tipoff - pd.Timedelta(minutes=1)).isoformat(),
                            "is_final_quote": is_final,
                            "bid": bid,
                            "ask": round(bid + 0.01, 2),
                        }
                    )
        ids = [
            {
                "season": season,
                "espn_team_id": int(team),
                "espn_athlete_id": str(team * 10),
                "nba_player_id": str(9000 + team * 10),
            }
            for team in TEAMS["espn_team_id"]
        ]
        save(raw, "schedule", season, games)
        save(raw, "team_box", season, teams)
        save(raw, "player_box", season, players)
        save(raw, "injury_report", season, injuries)
        save(raw, "player_crosswalk", season, ids)
        save(raw, "odds", season, odds)
        save(raw, "kalshi", season, kalshi)
        save(raw, "injury_live", season, live)


def save(raw: Path, table: str, season: int, rows: list[dict]) -> None:
    if not rows:
        return
    folder = raw / table
    folder.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    if table in ("odds", "kalshi", "injury_live"):
        frame.to_csv(folder / f"{season}.csv", index=False)
    else:
        write_parquet(frame, folder / f"{season}.parquet")


def write_parquet(frame: pd.DataFrame, path: Path) -> None:
    con = duckdb.connect()
    con.register("frame", frame)
    con.execute(f"copy frame to '{path}' (format parquet)")


SPREAD = {"home_available": 500.0, "away_available": 500.0, "spread": 0.01}


def quote(home: float, away: float, **changes) -> dict:
    middle = (home + 1 - away) / 2
    return SPREAD | {"home_price": home, "away_price": away, "home_prob": middle} | changes
