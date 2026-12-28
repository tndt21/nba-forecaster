import json
from datetime import timedelta

import pandas as pd
import pytest
from synthetic import quote

from betting import forecasts, tools

TIPOFF = pd.Timestamp("2026-12-29 00:30", tz="UTC")


def row(hours_before=1.0, game="g1", tipoff=TIPOFF, **changes):
    return {
        "saved_at": tipoff - pd.Timedelta(hours=hours_before),
        "season": 2027,
        "game_key": game,
        "game_date": "2026-12-28",
        "tipoff_at": tipoff,
        "home": "BOS",
        "away": "CLE",
        "model_home": 0.8,
        "elo_home": 0.7,
        "kalshi_home": 0.6,
        "home_price": 0.61,
        "away_price": 0.41,
        "bet": "",
        "bet_units": 0.0,
        "model": "a",
    } | changes


def results(*games):
    return pd.DataFrame(games, columns=["game_key", "tipoff_at", "home_won"])


def test_the_last_forecast_before_tipoff_is_the_one_that_counts():
    rows = pd.DataFrame(
        [row(30, model_home=0.1), row(1, model_home=0.2), row(5, model_home=0.3)]
        + [row(-0.1, model_home=0.9), row(40, game="g2")]
    )
    games = results(("g1", TIPOFF, True), ("g2", TIPOFF, True), ("g3", TIPOFF, False))
    counted = forecasts.official(rows, games)
    assert counted[["game_key", "model_home"]].values.tolist() == [["g1", 0.2]]
    graded = forecasts.grade(rows, games)
    # g2 was saved too early and g3 never, so both are owned up to.
    assert graded["finished_games_since_then"] == 3 and graded["missed_games"] == 2


def test_a_moved_tipoff_cannot_let_a_late_forecast_in():
    earlier = TIPOFF - pd.Timedelta(hours=2)
    rows = pd.DataFrame([row(1)])
    assert forecasts.official(rows, results(("g1", earlier, True))).empty
    # Listed late by mistake after the fact: the time it was saved with still applies.
    late = pd.DataFrame([row(-1)])
    assert forecasts.official(late, results(("g1", TIPOFF + pd.Timedelta(hours=3), True))).empty


def test_unfinished_games_are_not_graded():
    graded = forecasts.grade(pd.DataFrame([row()]), results(("g1", TIPOFF, None)))
    assert graded["official_forecasts"] == graded["missed_games"] == 0
    assert "scores" not in graded


def test_scores_and_bets_by_hand():
    rows = pd.DataFrame(
        [row(bet="home", bet_units=2.0), row(game="g2", bet="away", bet_units=1.0)]
        + [row(game="g3", kalshi_home=None, bet_units=None)]
    )
    games = results(("g1", TIPOFF, True), ("g2", TIPOFF, True), ("g3", TIPOFF, True))
    graded = forecasts.grade(rows, games)
    assert graded["official_forecasts"] == 3 and graded["games_with_a_kalshi_price"] == 2
    assert graded["scores"]["our_model"]["brier"] == pytest.approx(0.04)
    assert graded["scores"]["kalshi"]["brier"] == pytest.approx(0.16)
    all_in = 0.61 + 0.07 * 0.61 * 0.39
    assert graded["bets"] == {
        "count": 2,
        "won": 1,
        "units_bet": 3.0,
        "units_won_or_lost": round(2 * (1 / all_in - 1) - 1, 2),
    }
    assert "too_early" in graded and "our_model_minus_kalshi" not in graded


def test_a_range_appears_after_enough_days():
    days = range(forecasts.DAYS_FOR_A_RANGE)
    rows = pd.DataFrame([row(game=f"g{d}", game_date=f"day {d}") for d in days])
    games = results(*[(f"g{d}", TIPOFF, d % 2 == 0) for d in days])
    gap = forecasts.grade(rows, games)["our_model_minus_kalshi"]
    assert gap["low"] < gap["difference"] < gap["high"]


def test_saving_only_adds_lines_and_only_before_tipoff(ready, built, tmp_path):
    ready["quotes"][ready["key"]] = quote(0.51, 0.50)
    first = forecasts.main(built, tmp_path)
    path = tmp_path / "forecasts" / "2027.csv"
    before = path.read_text()
    saved = forecasts.load(path.parent)
    assert first["official_forecasts"] == 0 and len(saved) == 4
    assert (saved["saved_at"] < saved["tipoff_at"]).all()
    assert saved["kalshi_home"].notna().sum() == 1

    ready["clock"]["now"] += timedelta(minutes=10)
    forecasts.main(built, tmp_path)
    after = path.read_text()
    assert after.startswith(before) and len(forecasts.load(path.parent)) == 8

    ready["clock"]["now"] += timedelta(hours=1)
    forecasts.main(built, tmp_path)
    assert path.read_text() == after
    assert "0 games graded" in (tmp_path / "README.md").read_text()
    assert json.loads((tmp_path / "live.json").read_text())["missed_games"] == 0


def test_a_game_that_starts_while_saving_is_left_out(ready, tmp_path):
    rows = forecasts.upcoming()
    assert len(rows) == 4
    ready["clock"]["now"] += timedelta(hours=1)
    assert forecasts.save(rows, tmp_path / "f") == 0


def test_a_file_with_other_columns_is_not_touched(ready, tmp_path):
    (tmp_path / "2027.csv").write_text("something,else\n")
    with pytest.raises(SystemExit, match="different columns"):
        forecasts.save(forecasts.upcoming(), tmp_path)
    assert (tmp_path / "2027.csv").read_text() == "something,else\n"


def test_forecasts_match_what_the_agent_says(ready):
    ready["quotes"][ready["key"]] = quote(0.51, 0.50)
    said = {g["game"]: g for g in tools.slate(ready["day"])["games"]}
    wrote = next(r for r in forecasts.upcoming() if r["home"] == ready["key"][2])
    shown = next(g for name, g in said.items() if name.endswith(ready["game"]["home"]))
    assert round(100 * wrote["best_home"], 1) == shown["best_estimate_home_win_pct"]
    assert wrote["bet_units"] == max(shown["better_side"]["units"], 0)
