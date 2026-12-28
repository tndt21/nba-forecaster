import pandas as pd
import pytest

from betting import elo


def games(*scores):
    return pd.DataFrame(
        {
            "game_key": [f"g{i}" for i in range(len(scores))],
            "tipoff_at": pd.date_range("2024-01-01", periods=len(scores)),
            "season": [s[2] if len(s) > 2 else 2024 for s in scores],
            "home_team_key": "a",
            "away_team_key": "b",
            "is_neutral_site": False,
            "home_score": [s[0] for s in scores],
            "away_score": [s[1] for s in scores],
        }
    )


def test_even_teams_differ_only_by_home_edge():
    assert elo.win_prob(1500, 1500, 0) == 0.5
    assert elo.win_prob(1500, 1500, 50) > 0.5
    assert elo.win_prob(1600, 1500, 0) == pytest.approx(1 - elo.win_prob(1500, 1600, 0))


def test_winner_gains_what_the_loser_gives_up():
    second = elo.run(games((110, 100), (100, 90))).iloc[1]
    assert second.home_elo > 1500
    assert second.home_elo + second.away_elo == pytest.approx(3000)


def test_bigger_wins_and_upsets_move_ratings_more():
    assert elo.margin_multiplier(20, 0) > elo.margin_multiplier(5, 0)
    assert elo.margin_multiplier(5, -200) > elo.margin_multiplier(5, 200)


def test_games_without_a_score_do_not_move_ratings():
    out = elo.run(games((110, 100), (None, None), (None, None)))
    assert out.home_elo[1] == out.home_elo[2] != 1500


def test_a_new_season_pulls_ratings_toward_the_middle():
    same = elo.run(games((130, 100), (100, 90))).home_elo[1]
    new = elo.run(games((130, 100), (100, 90, 2025))).home_elo[1]
    assert new - 1500 == pytest.approx(elo.PARAMS.carryover * (same - 1500))
