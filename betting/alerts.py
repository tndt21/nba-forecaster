"""Phone alerts: a price worth betting at, or an open bet that can be locked in at a good profit.

A job on GitHub runs this during games, so it works with the laptop closed. The repo is public, so
nothing about anyone's bets is ever printed. Open bets reach the job as an encrypted secret.

Alerts go through ntfy.sh to a topic with a random name. ntfy keeps messages for 12 hours, and
that history is how we know what was already sent.
"""

import json
import os
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

from betting import bets, kalshi
from betting.config import RECORD

NTFY = "https://ntfy.sh"
LOCK_IN_SHARE = 0.5  # alert once this much of the full win can be locked in
PICK_HOURS = 6  # injury lists are mostly in by then
OLD_FORECAST_HOURS = 4
GAME_HOURS = 4  # a long overtime game still fits
SOON = timedelta(minutes=70)  # the hourly runs start before tipoff, even when GitHub is late
SECONDS_BETWEEN_CHECKS = 60


def now() -> datetime:
    return datetime.now(UTC)


def call(url: str, body: dict | None = None) -> list[str]:
    """GitHub's machines share addresses, so ntfy may be busy with someone else's messages."""
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(url, data=data, headers={"User-Agent": "betting"})
    for wait in (5, 15, None):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode().splitlines()
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)
    return []


def history(topic: str) -> set[str]:
    """Titles of the alerts sent in the last 12 hours."""
    messages = [json.loads(line) for line in call(f"{NTFY}/{topic}/json?poll=1&since=12h") if line]
    return {m.get("title", "") for m in messages if m.get("event") == "message"}


def send(topic: str, title: str, message: str, urgent: bool = True) -> None:
    priority = 4 if urgent else 3
    call(NTFY, {"topic": topic, "title": title, "message": message, "priority": priority})


def day_label(game_date: str) -> str:
    return datetime.fromisoformat(game_date).strftime("%b %-d")


def dollars(amount: float) -> str:
    return f"-${-amount:,.2f}" if amount < 0 else f"${amount:,.2f}"


def combine(open_bets: list[dict]) -> list[dict]:
    """Two bets on the same team at the same place are one bet to hedge."""
    groups = defaultdict(list)
    for bet in open_bets:
        groups[bet["game_date"], bet["away"], bet["home"], bet["side"], bet["venue"]].append(bet)
    return [
        same[0]
        | {
            "stake": sum(b["stake"] for b in same),
            "payout": sum(b["payout"] for b in same),
            "saved_at": max(b["saved_at"] for b in same),
        }
        for same in groups.values()
    ]


def is_live(bet: dict) -> bool:
    """Starting soon or being played."""
    tipoff = datetime.fromisoformat(bet["tipoff_at"])
    return tipoff - SOON <= now() <= tipoff + timedelta(hours=GAME_HOURS)


def locked_in(bet: dict, quote: dict) -> dict:
    """What a full hedge pays right now, whoever wins. On Kalshi, selling the bet pays the same."""
    other = "away" if bet["side"] == "home" else "home"
    price = quote[f"{other}_price"]
    profit = bet["payout"] * (1 - bets.cost(price)) - bet["stake"]
    chance = quote["home_prob"] if bet["side"] == "home" else 1 - quote["home_prob"]
    return {
        "profit": profit,
        "other_price": price,
        "hedge_cost": bet["payout"] * bets.cost(price),
        "given_up": chance * bet["payout"] - bet["stake"] - profit,
        "is_enough_for_sale": quote[f"{other}_available"] >= bet["payout"],
    }


def hedge_alert(bet: dict, quote: dict) -> tuple[str, str] | None:
    win = bet["payout"] - bet["stake"]
    now_worth = locked_in(bet, quote)
    if now_worth["profit"] < LOCK_IN_SHARE * win:
        return None
    if bet["venue"] == "kalshi":
        how = f"Sell your {bet['team']} contracts at about {100 * (1 - now_worth['other_price']):.0f}¢."  # noqa: E501
    else:
        how = (
            f"Put {dollars(now_worth['hedge_cost'])} on the {bet['other_team']} on Kalshi "
            f"at {100 * now_worth['other_price']:.0f}¢."
        )
    message = (
        f"You can lock in {dollars(now_worth['profit'])}, whoever wins. {how}\n"
        f"Keep it and you win {dollars(win)} or lose {dollars(bet['stake'])}. Locking in costs "
        f"about {dollars(max(now_worth['given_up'], 0))} on average. Check the price first."
    )
    if not now_worth["is_enough_for_sale"]:
        message += " Not enough is for sale at this price to cover all of it."
    return f"Time to hedge? {bet['team']}, {day_label(bet['game_date'])}", message


def latest_forecasts(folder: Path) -> pd.DataFrame:
    """The newest saved forecast for each game that starts within a few hours."""
    files = sorted(folder.glob("????.csv"))
    if not files:
        return pd.DataFrame()
    rows = pd.read_csv(files[-1], dtype={"waiting_for_list": str})
    for name in ("saved_at", "tipoff_at"):
        rows[name] = pd.to_datetime(rows[name], utc=True, format="ISO8601")
    rows = rows.sort_values("saved_at").drop_duplicates("game_key", keep="last")
    ahead = rows["tipoff_at"] - now()
    age = now() - rows["saved_at"]
    return rows[
        (ahead > timedelta(0))
        & (ahead <= timedelta(hours=PICK_HOURS))
        & (age <= timedelta(hours=OLD_FORECAST_HOURS))
        & rows["waiting_for_list"].isna()
        & rows["injury_report_at"].notna()
    ]


def pick_alert(row: pd.Series, quote: dict) -> tuple[str, str] | None:
    """Uses the price right now, so a pick that is no longer a good price is not sent."""
    estimate = bets.blend(row["model_home"], quote["home_prob"], row["trust"])
    chances = {"home": estimate, "away": 1 - estimate}
    sizes = {
        side: bets.size(chance, bets.cost(quote[f"{side}_price"]))
        for side, chance in chances.items()
    }
    side = max(sizes, key=lambda name: sizes[name].edge)
    best = sizes[side]
    if not best.is_bet or quote[f"{side}_available"] < kalshi.MIN_CONTRACTS:
        return None
    team = row[side]
    return (
        f"Possible bet: {team}, {day_label(row['game_date'])}",
        f"{row['away']} at {row['home']}: {best.units:g} units on {team} at "
        f"{100 * quote[f'{side}_price']:.0f}¢ or less. We give them {chances[side]:.0%}, and they "
        f"need {best.break_even:.0%} to break even. Check for late injury news first. "
        "The model has not beaten the market in testing.",
    )


def check(topic: str, open_bets: list[dict], forecasts: Path) -> int:
    """One look at the prices. Returns how many alerts were sent."""
    quotes, alerts = kalshi.live_quotes(), []
    for bet in combine(open_bets):
        if now() - datetime.fromisoformat(bet["saved_at"]) < timedelta(hours=11):
            alerts.append(
                (
                    f"Watching your bet: {bet['team']}, {day_label(bet['game_date'])}",
                    f"You'll hear from me if you can lock in "
                    f"{dollars(LOCK_IN_SHARE * (bet['payout'] - bet['stake']))} or more.",
                    False,
                )
            )
        quote = quotes.get((bet["game_date"], bet["away"], bet["home"]))
        if quote and is_live(bet) and (alert := hedge_alert(bet, quote)):
            alerts.append((*alert, True))
    for _, row in latest_forecasts(forecasts).iterrows():
        quote = quotes.get((row["game_date"], row["away"], row["home"]))
        if quote and (alert := pick_alert(row, quote)):
            alerts.append((*alert, True))
    if not alerts:
        return 0
    sent = history(topic)
    new = [alert for alert in alerts if alert[0] not in sent]
    for title, message, urgent in new:
        send(topic, title, message, urgent)
    return len(new)


def watch(topic: str, open_bets: list[dict], forecasts: Path, minutes: float) -> None:
    """Check once. If a bet's game is on or about to start, keep checking every minute."""
    end = time.monotonic() + 60 * minutes
    problems = 0
    while True:
        try:
            check(topic, open_bets, forecasts)
            problems = 0
        except (OSError, ValueError, SystemExit):
            problems += 1  # one bad minute is fine, but a long outage should fail the job
            if problems >= 5 or not any(map(is_live, open_bets)):
                raise
        if time.monotonic() >= end or not any(map(is_live, open_bets)):
            return
        time.sleep(SECONDS_BETWEEN_CHECKS)


def main(minutes: float = 110, forecasts: Path = RECORD / "forecasts") -> None:
    try:
        topic = os.environ.get("NTFY_TOPIC")
        if not topic:
            raise ValueError("no topic")
        watch(topic, json.loads(os.environ.get("OPEN_BETS") or "[]"), forecasts, minutes)
    except BaseException as error:
        # Only the kind of error. A full message could show a bet in a public log.
        print(f"Alerts stopped: {type(error).__name__}")
        sys.exit(1)
    print("Alerts: done")
