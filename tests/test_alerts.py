import json
from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from betting import alerts, bets

TIPOFF = datetime(2026, 12, 29, 1, 0, tzinfo=UTC)
KEY = ("2026-12-28", "CLE", "BOS")


def bet(**changes) -> dict:
    return {
        "team": "Boston Celtics", "other_team": "Cleveland Cavaliers", "side": "home",
        "home": "BOS", "away": "CLE", "game_date": KEY[0], "tipoff_at": TIPOFF.isoformat(),
        "venue": "kalshi", "stake": 50.0, "payout": 100.0,
        "saved_at": (TIPOFF - timedelta(days=1)).isoformat(),
    } | changes  # fmt: skip


def quote(home: float, away: float, available: float = 5000) -> dict:
    return {
        "home_price": home, "away_price": away, "home_prob": (home + 1 - away) / 2,
        "home_available": available, "away_available": available, "spread": home + away - 1,
    }  # fmt: skip


@pytest.fixture
def phone(monkeypatch):
    """A pretend ntfy, Kalshi and clock."""
    state = {"now": TIPOFF + timedelta(hours=1), "quotes": {}, "sent": [], "slept": 0}

    def call(url, body=None):
        if body is None:
            return [json.dumps({"event": "message"} | m) for m in state["sent"]]
        state["sent"].append(body)
        return []

    def sleep(seconds):
        state["slept"] += 1
        state["now"] += timedelta(seconds=seconds)

    monkeypatch.setattr(alerts, "call", call)
    monkeypatch.setattr(alerts, "now", lambda: state["now"])
    monkeypatch.setattr(alerts.time, "sleep", sleep)
    monkeypatch.setattr(alerts.kalshi, "live_quotes", lambda: state["quotes"])
    return state


def test_locked_in_profit_by_hand_matches_the_hedge_table():
    # The other side at 20 cents costs 20 + 1.12 cents in fees, so $100 of it costs $21.12.
    worth = alerts.locked_in(bet(), quote(0.81, 0.20))
    assert worth["profit"] == pytest.approx(100 - 50 - 21.12)
    full = bets.hedge(50, 100, 0.8, bets.cost(0.20))[-1]
    assert worth["profit"] == pytest.approx(full["worst"]) == pytest.approx(full["best"])


def test_the_alert_waits_for_half_the_win():
    # Half of the $50 win is $25, so the other side has to cost 25 cents or less with its fee.
    assert alerts.hedge_alert(bet(), quote(0.76, 0.25)) is None
    title, message = alerts.hedge_alert(bet(), quote(0.78, 0.23))
    assert "Boston Celtics" in title and "$25.76" in message and "77¢" in message
    _, message = alerts.hedge_alert(bet(venue="sportsbook"), quote(0.78, 0.23, available=60))
    assert "$24.24 on the Cleveland Cavaliers" in message and "Not enough" in message


def test_an_away_bet_uses_the_other_price():
    away = bet(side="away", team="Cleveland Cavaliers", other_team="Boston Celtics")
    assert alerts.hedge_alert(away, quote(0.78, 0.23)) is None
    assert alerts.hedge_alert(away, quote(0.10, 0.91))


def test_each_alert_is_sent_once(phone, tmp_path):
    phone["quotes"] = {KEY: quote(0.90, 0.11)}
    assert alerts.check("t", [bet()], tmp_path) == 1
    assert alerts.check("t", [bet()], tmp_path) == 0
    assert len(phone["sent"]) == 1


def test_two_bets_on_one_team_are_one_alert(phone, tmp_path):
    phone["quotes"] = {KEY: quote(0.90, 0.11)}
    assert alerts.check("t", [bet(), bet(stake=20.0, payout=50.0)], tmp_path) == 1
    assert "win $80.00 or lose $70.00" in phone["sent"][0]["message"]


def test_a_new_bet_is_confirmed_even_the_day_before(phone, tmp_path):
    phone["now"] = TIPOFF - timedelta(days=1)
    assert alerts.check("t", [bet()], tmp_path) == 1
    assert phone["sent"][0]["title"].startswith("Watching your bet")


def test_it_keeps_checking_only_while_a_bets_game_is_on(phone, tmp_path):
    phone["quotes"] = {KEY: quote(0.60, 0.41)}
    alerts.watch("t", [], tmp_path, 110)
    assert phone["slept"] == 0
    alerts.watch("t", [bet()], tmp_path, 110)
    assert phone["slept"] == 181, "to the end of a four-hour game that is one hour in"
    phone["now"] = TIPOFF - timedelta(hours=5)
    alerts.watch("t", [bet()], tmp_path, 110)
    assert phone["slept"] == 181


def test_one_failed_minute_does_not_stop_the_watch(phone, tmp_path, monkeypatch):
    tries = iter([OSError("busy")])

    def flaky():
        for error in tries:
            raise error
        return {KEY: quote(0.90, 0.11)}

    monkeypatch.setattr(alerts.kalshi, "live_quotes", flaky)
    alerts.watch("t", [bet()], tmp_path, 110)
    assert len(phone["sent"]) == 1

    def down():
        raise OSError("down")

    monkeypatch.setattr(alerts.kalshi, "live_quotes", down)
    phone["now"] = TIPOFF
    with pytest.raises(OSError):
        alerts.watch("t", [bet()], tmp_path, 110)


def forecast(folder, **changes):
    row = {
        "saved_at": (TIPOFF - timedelta(hours=2)).isoformat(), "game_key": "g",
        "game_date": KEY[0], "tipoff_at": TIPOFF.isoformat(), "away": "CLE", "home": "BOS",
        "model_home": 0.8, "trust": 1.0, "waiting_for_list": None,
        "injury_report_at": TIPOFF.isoformat(),
    } | changes  # fmt: skip
    pd.DataFrame([row]).to_csv(folder / "2027.csv", index=False)


def test_a_good_price_is_an_alert_only_with_fresh_complete_news(phone, tmp_path):
    phone["now"] = TIPOFF - timedelta(hours=1)
    phone["quotes"] = {KEY: quote(0.60, 0.41)}
    for stale in (
        {"waiting_for_list": "Boston Celtics"},
        {"injury_report_at": None},
        {"saved_at": (TIPOFF - timedelta(hours=9)).isoformat()},
        {"trust": 0.0},
        {"tipoff_at": (TIPOFF - timedelta(hours=2)).isoformat()},
    ):
        forecast(tmp_path, **stale)
        assert alerts.check("t", [], tmp_path) == 0, stale
    forecast(tmp_path)
    assert alerts.check("t", [], tmp_path) == 1
    sent = phone["sent"][0]
    assert (
        sent["title"] == "Possible bet: BOS, Dec 28" and "2 units on BOS at 60¢" in sent["message"]
    )


def test_errors_never_print_a_bet(monkeypatch, capsys, tmp_path):
    def leak(*_):
        raise ValueError("stake 1234.56 on Boston")

    monkeypatch.setenv("NTFY_TOPIC", "secret-topic")
    monkeypatch.setenv("OPEN_BETS", json.dumps([bet(stake=1234.56, payout=2000)]))
    monkeypatch.setattr(alerts, "check", leak)
    with pytest.raises(SystemExit):
        alerts.main(forecasts=tmp_path)
    shown = "".join(capsys.readouterr())
    assert shown == "Alerts stopped: ValueError\n"
