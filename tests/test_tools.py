import json
from datetime import timedelta

import anyio
import pandas as pd
import pytest
from mcp import Client
from synthetic import quote

from betting import my_bets, server, tools


def find(result, ready):
    return next(g for g in result["games"] if g["game"].endswith(" at " + ready["game"]["home"]))


def test_a_fair_price_is_no_bet(ready, monkeypatch):
    monkeypatch.setattr(tools, "trust", lambda: 0.0)
    ready["quotes"][ready["key"]] = quote(0.51, 0.50)
    result = find(tools.slate(ready["day"]), ready)
    assert result["decision"].startswith("No bet")
    assert result["better_side"]["units"] == 0
    assert result["best_estimate_home_win_pct"] == 50.5


def test_a_price_far_below_the_estimate_is_a_bet(ready, monkeypatch):
    monkeypatch.setattr(tools, "trust", lambda: 1.0)
    chance = find(tools.slate(ready["day"]), ready)["model_home_win_pct"] / 100
    ready["quotes"][ready["key"]] = quote(round(chance - 0.1, 2), round(1.11 - chance, 2))
    result = tools.slate(ready["day"])
    assert result["bets_suggested"] == 1
    assert find(result, ready)["decision"].startswith("Bet ")
    assert find(result, ready)["better_side"]["team"] == ready["game"]["home"]


def test_no_price_means_no_bet(ready):
    result = tools.slate(ready["day"])
    assert result["bets_suggested"] == 0
    assert all("no Kalshi price" in game["decision"] for game in result["games"])


def test_kalshi_being_down_still_gives_forecasts(ready, monkeypatch):
    def fail():
        raise OSError("offline")

    monkeypatch.setattr(tools.kalshi, "live_quotes", fail)
    result = tools.slate(ready["day"])
    assert any("Kalshi" in warning for warning in result["warnings"])
    assert len(result["games"]) == 4


def test_a_started_game_is_never_a_pick(ready):
    ready["quotes"][ready["key"]] = quote(0.05, 0.96)
    ready["clock"]["now"] += timedelta(hours=1)
    result = find(tools.slate(ready["day"]), ready)
    assert result["status"] == "started" and "better_side" not in result
    assert result["decision"].startswith("No bet: this game has started")


def test_an_old_injury_report_is_flagged(ready, monkeypatch):
    ready["quotes"][ready["key"]] = quote(0.51, 0.50)
    assert not find(tools.slate(ready["day"]), ready)["warnings"]
    monkeypatch.setattr(tools, "OLD_REPORT_HOURS", 0.1)
    warnings = find(tools.slate(ready["day"]), ready)["warnings"]
    assert any("hours old" in warning for warning in warnings)


def test_the_reasons_add_up_to_the_forecast(ready):
    result = tools.game_details(ready["game"]["home"], ready["day"])
    total = sum(result["why_points_toward_home"].values())
    assert total == pytest.approx(result["model_home_win_pct"] - 50, abs=0.4)
    assert [p["status"] for p in result["home"]["may_miss_the_game"]] == ["Out"]


def test_hedge_uses_the_live_price_and_warns_when_few_are_for_sale(ready):
    ready["quotes"][ready["key"]] = quote(0.71, 0.30, away_available=20.0)
    result = tools.compare_hedges(ready["game"]["home"], 40, 100, ready["day"])
    options = {o["option"]: o for o in result["options"]}
    full = options["full hedge, same result either way"]
    assert full["worst"] == full["best"] == pytest.approx(60 - 100 * (0.3 + 0.07 * 0.21), abs=0.01)
    assert options["sell it now"]["worst"] == pytest.approx(full["worst"], abs=0.01)
    assert "only has 20.0 contracts" in result["warnings"][0]
    ready["clock"]["now"] += timedelta(hours=1)
    later = tools.compare_hedges(ready["game"]["home"], 40, 100, ready["day"])
    assert later["game_has_started"] and later["chance_it_wins_pct"] == 70.5


def test_team_names(ready):
    pistons = tools.find_team("DET")
    assert pistons == tools.find_team("pistons") == tools.find_team("Detroit Pistons")
    for unclear in ("a", "nobody", ""):
        with pytest.raises(tools.ToolError):
            tools.find_team(unclear)


def test_sql_can_only_read_the_warehouse(ready, tmp_path, monkeypatch):
    assert tools.run_sql("select 1 as one") == {
        "columns": ["one"],
        "rows": [[1]],
        "is_cut_off": False,
    }
    cut = tools.run_sql("select * from marts.fct_game")
    assert cut["is_cut_off"] and len(cut["rows"]) == tools.MAX_ROWS
    secret = tmp_path / "secret.csv"
    secret.write_text("a\n1\n")
    for sql in (
        f"select * from read_csv('{secret}')",
        f"copy (select 1) to '{tmp_path / 'out.csv'}'",
        "drop table marts.fct_game",
        "set enable_external_access = true",
    ):
        with pytest.raises(tools.ToolError):
            tools.run_sql(sql)
    monkeypatch.setattr(tools, "SQL_SECONDS", 0.3)
    with pytest.raises(tools.ToolError, match="longer than"):
        tools.run_sql("select count(*) from range(100000000) a, range(100000) b")


def test_size_needs_exactly_one_price():
    assert tools.size_bet(0.55, american_odds=100, bankroll=1000)["dollars"] == 20
    for prices in ({}, {"price": 0.5, "american_odds": 100}):
        with pytest.raises(tools.ToolError, match="either"):
            tools.size_bet(0.55, **prices)


def test_the_server_offers_the_tools_and_explains_mistakes(ready):
    async def talk():
        async with Client(server.server) as client:
            listed = (await client.list_tools()).tools
            good = await client.call_tool("games", {"day": ready["day"]})
            bad = await client.call_tool("games", {"day": "tonight"})
            return {t.name for t in listed}, good, bad

    names, good, bad = anyio.run(talk)
    assert names == {
        "games", "game_details", "size_bet", "compare_hedges", "track_record", "run_sql",
        "refresh_data", "save_bet", "open_bets", "remove_bet",
    }  # fmt: skip
    assert len(json.loads(good.content[0].text)["games"]) == 4
    assert bad.is_error and "YYYY-MM-DD" in bad.content[0].text


def test_refresh_reports_failure(ready, monkeypatch):
    def failed(*_, **__):
        return pd.Series({"returncode": 1, "stdout": "line one\n", "stderr": "disk full"})

    monkeypatch.setattr(tools.subprocess, "run", failed)
    with pytest.raises(tools.ToolError, match="disk full"):
        tools.refresh_data()


def test_the_live_record_being_unreachable_is_said_plainly(monkeypatch):
    def fail(*_, **__):
        raise OSError("offline")

    monkeypatch.setattr(tools.urllib.request, "urlopen", fail)
    assert "Couldn't get the live record" in tools.live_record()


def test_saving_a_bet_keeps_it_private_and_starts_the_watcher(ready, monkeypatch):
    calls = []
    monkeypatch.setattr(my_bets, "gh", lambda *command, value=None: calls.append((command, value)))
    saved = tools.save_bet(ready["game"]["home"], 50, 100, ready["day"])
    assert saved["alert_when_you_can_lock_in"] == 25 and not saved["warnings"]
    assert my_bets.path().stat().st_mode & 0o077 == 0, "only the owner can read it"
    (secret, value), (run, _) = calls
    assert secret[:3] == ("secret", "set", "OPEN_BETS") and json.loads(value)[0]["stake"] == 50
    assert not any("50" in part for part in secret), "bets go through stdin, not the command"
    assert run[:3] == ("workflow", "run", "alerts.yml")
    assert len(tools.open_bets()["open_bets"]) == 1
    tools.remove_bet(saved["saved"]["id"])
    assert tools.open_bets()["open_bets"] == [] and calls[-2][1] == "[]"
    with pytest.raises(ValueError, match="no open bet"):
        tools.remove_bet("nope")


def test_a_bet_that_did_not_reach_the_watcher_says_so(ready, monkeypatch):
    def fail(*_, **__):
        raise OSError("offline")

    monkeypatch.setattr(my_bets, "gh", fail)
    saved = tools.save_bet(ready["game"]["home"], 50, 100, ready["day"])
    assert "no alerts for this change yet" in saved["warnings"][0]
    with pytest.raises(tools.ToolError, match="includes the stake"):
        tools.save_bet(ready["game"]["home"], 50, 40, ready["day"])
