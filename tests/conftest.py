import json
from datetime import timedelta

import joblib
import pytest
import synthetic

from betting import alerts, forecasts, model, my_bets, tools, warehouse


@pytest.fixture(autouse=True)
def nothing_leaves_the_computer(monkeypatch, tmp_path):
    """No test may touch real bets, GitHub secrets or anyone's phone."""

    def refuse(*_, **__):
        raise AssertionError("a test tried to reach a real service")

    monkeypatch.setattr(my_bets, "PRIVATE", tmp_path / "private")
    monkeypatch.setattr(my_bets, "gh", refuse)
    monkeypatch.setattr(alerts, "call", refuse)


@pytest.fixture(scope="session")
def raw(tmp_path_factory):
    folder = tmp_path_factory.mktemp("raw")
    synthetic.write(folder)
    return folder


@pytest.fixture(scope="session")
def built(raw, tmp_path_factory):
    """A warehouse built from the made-up files, with every dbt test run."""
    path = tmp_path_factory.mktemp("warehouse") / "betting.duckdb"
    warehouse.build(raw=raw, warehouse=path)
    return path


@pytest.fixture
def ready(built, tmp_path, monkeypatch):
    """The tools pointed at the made-up warehouse, two hours before its last games."""
    old = warehouse.query("select * from features.game_features where season <= 2024", built)
    columns = model.FEATURE_SETS["all"]
    fitted = model.logistic(100).fit(
        model.prepare(old)[columns].to_numpy(), old["home_won"].astype(int)
    )
    joblib.dump(
        {"model": fitted, "columns": columns, "is_chosen": True}, tmp_path / "logistic.joblib"
    )
    (tmp_path / "betting.json").write_text(json.dumps({"trust": 0.1}))
    games = warehouse.query(
        "select g.*, h.team_name as home, h.abbreviation as home_abbr, a.abbreviation as away_abbr "
        "from marts.fct_game g join marts.dim_team h on h.team_key = g.home_team_key "
        "join marts.dim_team a on a.team_key = g.away_team_key "
        "where game_date = (select max(game_date) from marts.fct_game) order by game_key",
        built,
    )
    clock = {"now": games["tipoff_at"].iloc[0].tz_convert(tools.NEW_YORK) - timedelta(minutes=30)}
    quotes = {}
    monkeypatch.setattr(tools, "WAREHOUSE", built)
    monkeypatch.setattr(tools, "MODELS", tmp_path)
    monkeypatch.setattr(forecasts, "MODELS", tmp_path)
    monkeypatch.setattr(tools, "TRUST", tmp_path / "betting.json")
    monkeypatch.setattr(tools, "now", lambda: clock["now"])
    monkeypatch.setattr(tools.kalshi, "live_quotes", lambda: quotes)
    game = games.iloc[0]
    key = (str(game["game_date"].date()), game["away_abbr"], game["home_abbr"])
    return {"game": game, "day": key[0], "key": key, "quotes": quotes, "clock": clock}
