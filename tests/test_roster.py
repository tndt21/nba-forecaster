import pandas as pd
import pytest

from betting import roster

HOME, AWAY = "h", "a"


def league(*days, seasons=None, players=None, hurt=()):
    """One game a day between two teams. Each day says who played for whom, how long and how well.

    `None` is a game that hasn't been played.
    """
    seasons = seasons or [2026] * len(days)
    games = pd.DataFrame(
        {
            "game_key": [f"g{i}" for i in range(len(days))],
            "season": seasons,
            "game_date": pd.date_range("2026-01-01", periods=len(days)),
            "tipoff_at": pd.date_range("2026-01-01", periods=len(days)),
            "home_team_key": HOME,
            "away_team_key": AWAY,
            "is_neutral_site": True,
            "status": ["final" if day else "scheduled" for day in days],
        }
    )
    rows = [(f"g{i}", *row) for i, day in enumerate(days) for row in day or []]
    columns = ["game_key", "team_key", "player_key", "minutes", "game_score", "plus_minus"]
    reports = pd.DataFrame(hurt, columns=["game_key", "team_key", "player_key", "miss_chance"])
    return roster.run(games, pd.DataFrame(rows, columns=columns), reports)


def five(team, score=14.0, plus_minus=0, **changes):
    """Five players for the whole game. `changes` gives a player their own (minutes, score, +/-)."""
    usual = {f"{team}{n}": (48.0, score, plus_minus) for n in range(5)}
    return [(team, key, *line) for key, line in (usual | changes).items()]


EVEN = five(HOME) + five(AWAY)


def test_better_play_means_a_better_rating():
    good = five(HOME, score=30, plus_minus=20) + five(AWAY, score=8, plus_minus=-20)
    last = league(good, good, good, None).iloc[-1]
    assert last.home_roster_rating > 1 > -1 > last.away_roster_rating


def test_a_player_takes_their_rating_to_a_new_team():
    star = (48.0, 50.0, 25)
    before = [five(HOME, h0=star) + five(AWAY)] * 10
    moved = [row for row in EVEN if row[1] not in ("h0", "a0")]
    moved += [(AWAY, "h0", *star), (HOME, "a0", 48.0, 14.0, 0)]
    out = league(*before, moved, None)
    stayed = league(*before, before[0], None)
    assert out.iloc[-1].away_roster_rating > stayed.iloc[-1].away_roster_rating + 1
    assert out.iloc[-1].home_roster_rating < stayed.iloc[-1].home_roster_rating - 1


def test_missing_a_star_hurts_and_getting_them_back_helps():
    days = [five(HOME, h0=(48.0, 50.0, 25)) + five(AWAY)] * 10
    without = [row for row in EVEN if row[1] != "h0"] + [(HOME, "h9", 48.0, 5.0, 0)]
    hurt = [(f"g{i}", HOME, "h0", 1.0) for i in range(10, 17)]
    out = league(*days, *[without] * 7, None, hurt=hurt)["home_roster_rating"]
    assert out[10] < out[9] - 1, "listed as out"
    # Out for longer than the games we look back on, then off the report: expected to play.
    assert out[17] > out[16] + 1


def test_a_questionable_star_counts_partly():
    days = [five(HOME, h0=(48.0, 50.0, 25)) + five(AWAY)] * 10
    healthy, doubt, ruled_out = (
        league(*days, None, hurt=[("g10", HOME, "h0", chance)]).iloc[-1].home_roster_rating
        for chance in (0.0, 0.5, 1.0)
    )
    assert healthy > doubt > ruled_out


def test_last_seasons_players_only_count_until_the_first_game():
    old = [five(HOME, h0=(48.0, 50.0, 25)) + five(AWAY)] * 10
    new = [row for row in EVEN if row[1] != "h0"] + [(HOME, "h9", 48.0, 5.0, 0)]
    out = league(*old, new, None, seasons=[2025] * 10 + [2026] * 2)["home_roster_rating"]
    assert out[10] == pytest.approx(out[9], abs=0.7)
    assert out[11] < out[10] - 1


def test_a_game_never_changes_its_own_rating_or_one_on_the_same_day():
    calm = league(EVEN, EVEN, EVEN)
    wild = league(EVEN, EVEN, five(HOME, score=60, plus_minus=50) + five(AWAY, plus_minus=-50))
    pd.testing.assert_frame_equal(calm, wild)


def test_plus_minus_is_optional():
    out = league(five(HOME, score=25, plus_minus=None) + five(AWAY, plus_minus=None), None)
    assert out.iloc[-1].home_roster_rating > out.iloc[-1].away_roster_rating
    assert pd.isna(out.iloc[0].home_roster_rating)
