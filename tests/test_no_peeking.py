"""A game's own result must never reach its own features."""

import shutil

import pandas as pd
import pytest
from synthetic import write_parquet

from betting import warehouse

GAME = 2025 * 10_000 + 200  # day 20 of 40, so there are games before and after it
FEATURES = "select * exclude (home_won) from features.game_features order by game_key"


@pytest.fixture(scope="module")
def before_and_after(raw, built, tmp_path_factory):
    """Rebuild after turning one game into a blowout for the other side, box scores and all."""
    changed = tmp_path_factory.mktemp("changed") / "raw"
    shutil.copytree(raw, changed)
    path = changed / "schedule" / "2025.parquet"
    games = pd.read_parquet(path)
    row = games["game_id"] == GAME
    home_won = (games.loc[row, "home_score"] > games.loc[row, "away_score"]).item()
    games.loc[row, ["home_score", "away_score"]] = [80, 150] if home_won else [150, 80]
    scores = games.loc[row, ["home_id", "home_score", "away_id", "away_score"]].iloc[0]
    write_parquet(games, path)

    path = changed / "team_box" / "2025.parquet"
    box = pd.read_parquet(path)
    row = box["game_id"] == GAME
    points = {scores.home_id: scores.home_score, scores.away_id: scores.away_score}
    box.loc[row, "team_score"] = box.loc[row, "team_id"].map(points)
    box.loc[row, ["field_goals_made", "turnovers", "offensive_rebounds"]] = [60, 1, 30]
    write_parquet(box, path)

    path = changed / "player_box" / "2025.parquet"
    players = pd.read_parquet(path)
    row = players["game_id"] == GAME
    players.loc[row, ["points", "minutes"]] = [70, 48.0]
    write_parquet(players, path)

    path = changed / "odds" / "2025.csv"
    odds = pd.read_csv(path)
    row = odds["game_id"] == f"o{GAME}"
    odds.loc[row, ["home_score", "away_score"]] = [scores.home_score, scores.away_score]
    odds.to_csv(path, index=False)

    # Whatever the report says after tipoff must not matter either.
    path = changed / "injury_report" / "2025.parquet"
    report = pd.read_parquet(path)
    late = (report["game_id"] == f"002{GAME}") & (
        report["report_datetime"]
        > report["game_date"].astype("datetime64[ns]") + pd.Timedelta(hours=19)
    )
    assert late.any()
    report.loc[late, "current_status"] = "Available"
    write_parquet(report, path)

    rebuilt = tmp_path_factory.mktemp("rebuilt") / "betting.duckdb"
    warehouse.dbt("build", "--exclude", "test_type:data", raw=changed, warehouse=rebuilt)
    old = warehouse.query(FEATURES, built).set_index("game_key")
    new = warehouse.query(FEATURES, rebuilt).set_index("game_key")
    return old, new


def test_the_result_really_changed(raw, before_and_after):
    old, new = before_and_after
    later = old["game_date"] > old.loc[f"nba-{GAME}", "game_date"]
    assert not old[later].equals(new[later]), "later games should feel the new result"


def test_own_features_do_not_change(before_and_after):
    old, new = before_and_after
    pd.testing.assert_series_equal(old.loc[f"nba-{GAME}"], new.loc[f"nba-{GAME}"])


def test_nothing_on_or_before_that_day_changes(before_and_after):
    old, new = before_and_after
    earlier = old["game_date"] <= old.loc[f"nba-{GAME}", "game_date"]
    pd.testing.assert_frame_equal(old[earlier], new[earlier])


def test_only_the_last_report_before_tipoff_counts(built):
    used = warehouse.query(
        """
        select distinct i.status, date_diff('minute', i.used_report_at, g.tipoff_at) as minutes
        from features.int_injury_pregame i join marts.fct_game g using (game_key)
        where g.game_date < (select max(game_date) from marts.fct_game)
        """,
        built,
    )
    assert used.to_dict("records") == [{"status": "Questionable", "minutes": 120}]


def test_a_newer_live_report_takes_over_and_missing_lists_fall_back(built):
    used = warehouse.query(
        """
        select distinct
            i.status, t.is_home, date_diff('minute', i.used_report_at, g.tipoff_at) as minutes
        from features.int_injury_pregame i
        join marts.fct_game g using (game_key)
        join marts.fct_team_game t using (game_key, team_key)
        where g.game_date = (select max(game_date) from marts.fct_game)
        order by minutes
        """,
        built,
    )
    # The home team sent a list an hour before. The away team hasn't, so its older one is used.
    assert used.to_dict("records") == [
        {"status": "Out", "is_home": True, "minutes": 60},
        {"status": "Questionable", "is_home": False, "minutes": 1440},
    ]
