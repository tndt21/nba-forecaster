"""What the agent can do. Every number it reports comes from here, never from its own arithmetic.

betting/server.py hands these to Claude Code. They read the warehouse, the saved model and Kalshi's
current prices, and return plain dictionaries.
"""

import json
import os
import re
import subprocess
import sys
import threading
import urllib.request
from dataclasses import asdict
from datetime import date, datetime
from functools import cache
from zoneinfo import ZoneInfo

import duckdb
import joblib
import pandas as pd

from betting import alerts, bets, kalshi, my_bets
from betting.config import CURRENT_SEASON, MODELS, RAW, RECORD_URL, REPORTS, ROOT, TRUST, WAREHOUSE
from betting.model import home_win_prob, reasons
from betting.warehouse import query

NEW_YORK = ZoneInfo("America/New_York")
OLD_REPORT_HOURS = 3
WIDE_SPREAD = 0.04
MAX_ROWS = 200
SQL_SECONDS = 20


class ToolError(Exception):
    """Something the person asking can fix."""


def now() -> datetime:
    return datetime.now(NEW_YORK)


def warehouse_query(sql: str) -> pd.DataFrame:
    if not WAREHOUSE.exists():
        raise ToolError(
            "There is no database yet. Run `uv run betting` once in the project folder."
        )
    try:
        return query(sql, WAREHOUSE)
    except duckdb.IOException as error:
        raise ToolError("The database is being rebuilt. Try again in a minute.") from error


@cache
def load_model(changed_at: float) -> dict:
    """`changed_at` is the file time, so a retrained model is picked up without a restart."""
    for path in MODELS.glob("*.joblib"):
        saved = joblib.load(path)
        if saved["is_chosen"]:
            return saved
    raise ToolError("There is no trained model yet. Run `uv run betting train`.")


def current_model() -> dict:
    return load_model(max((p.stat().st_mtime for p in MODELS.glob("*.joblib")), default=0.0))


def trust() -> float:
    return json.loads(TRUST.read_text())["trust"] if TRUST.exists() else 0.0


def parse_date(text: str | None) -> date:
    if not text:
        return now().date()
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise ToolError("Write the date as YYYY-MM-DD.") from error


@cache
def teams(changed_at: float) -> pd.DataFrame:
    return warehouse_query(
        "select team_key, team_name, abbreviation from marts.dim_team "
        f"where last_season >= {CURRENT_SEASON - 1}"
    )


def find_team(text: str) -> str:
    """Team key from "LAL", "Lakers", "los angeles lakers"."""
    found = teams(WAREHOUSE.stat().st_mtime if WAREHOUSE.exists() else 0.0)
    wanted = text.strip().lower()
    names = found["team_name"].str.lower().str.replace(r"^la ", "los angeles ", regex=True)
    wanted = "los angeles" if wanted == "la" else re.sub(r"^la ", "los angeles ", wanted)
    for match in (found["abbreviation"].str.lower() == wanted, names == wanted):
        if match.any():
            return found.loc[match, "team_key"].iloc[0]
    match = names.str.contains(wanted, regex=False) if wanted else names == ""
    if match.sum() == 1:
        return found.loc[match, "team_key"].iloc[0]
    options = ", ".join(found.loc[match, "team_name"]) or "no team"
    raise ToolError(f"'{text}' matches {options}. Use a full name or a code like LAL.")


def load_games(day: date) -> pd.DataFrame:
    games = warehouse_query(
        f"""
        select
            f.*, h.team_name as home, a.team_name as away,
            h.abbreviation as home_abbr, a.abbreviation as away_abbr
        from features.game_features f
        join marts.dim_team h on h.team_key = f.home_team_key
        join marts.dim_team a on a.team_key = f.away_team_key
        where f.game_date = date '{day}'
        order by f.tipoff_at, f.game_key
        """
    )
    if len(games):
        games["model_home"] = home_win_prob(current_model(), games)
    return games


def waiting_for_list(day: date) -> dict[str, list[str]]:
    rows = warehouse_query(
        f"""
        select distinct i.game_key, t.team_name
        from features.int_injury_pregame i
        join marts.fct_game g using (game_key)
        join marts.dim_team t using (team_key)
        where g.game_date = date '{day}' and i.is_waiting_for_list
        order by 2
        """
    )
    return rows.groupby("game_key")["team_name"].apply(list).to_dict()


def live_quotes() -> tuple[dict, str | None]:
    """Kalshi being down should not stop the forecasts."""
    try:
        return kalshi.live_quotes(), None
    except (Exception, SystemExit) as error:
        return {}, f"Couldn't get prices from Kalshi just now ({type(error).__name__})."


def percent(value: float) -> float:
    return round(100 * float(value), 1)


def weigh(game: pd.Series, quote: dict) -> tuple[float, dict[str, bets.Size]]:
    """The best estimate of a home win, and what each side is worth betting at its price."""
    estimate = bets.blend(game["model_home"], quote["home_prob"], trust())
    chances = {"home": estimate, "away": 1 - estimate}
    return estimate, {
        side: bets.size(chance, bets.cost(quote[f"{side}_price"]))
        for side, chance in chances.items()
    }


def describe(game: pd.Series, quote: dict | None, waiting: list[str]) -> dict:
    """The forecast, the price and the decision for one game."""
    tipoff = game["tipoff_at"].tz_convert(NEW_YORK)
    is_started = game["status"] == "final" or tipoff <= now()
    out = {
        "game": f"{game['away']} at {game['home']}",
        "tipoff": tipoff.strftime("%a %b %-d, %-I:%M %p ET"),
        "status": "final" if game["status"] == "final" else "started" if is_started else "upcoming",
        "model_home_win_pct": percent(game["model_home"]),
        "warnings": [],
    }
    if is_started:
        if pd.notna(game["home_won"]):
            out["winner"] = game["home"] if game["home_won"] else game["away"]
        out["decision"] = (
            "No bet: this game has started, and the forecast is only for before tipoff."
        )
        return out

    warnings = out["warnings"]
    if pd.isna(game["injury_report_at"]):
        warnings.append("No injury report for this game yet, so injuries aren't counted.")
    else:
        age = (now() - game["injury_report_at"].tz_convert(NEW_YORK)).total_seconds() / 3600
        if age > OLD_REPORT_HOURS:
            warnings.append(f"The injury report used is {age:.0f} hours old. Refresh the data.")
    if waiting:
        warnings.append(f"No injury list sent yet by: {', '.join(waiting)}.")

    if quote is None:
        out["likely_winner"] = game["home"] if game["model_home"] >= 0.5 else game["away"]
        out["decision"] = "No bet: there's no Kalshi price to compare with."
        return out

    estimate, sizes = weigh(game, quote)
    out["market_home_win_pct"] = percent(quote["home_prob"])
    out["best_estimate_home_win_pct"] = percent(estimate)
    out["likely_winner"] = game["home"] if estimate >= 0.5 else game["away"]
    if quote["spread"] > WIDE_SPREAD:
        warnings.append("Few people are trading this game yet, so its price is a rough guide.")
    options = []
    for side, sized in sizes.items():
        chance = estimate if side == "home" else 1 - estimate
        options.append(
            {
                "team": game[side],
                "kalshi_price": quote[f"{side}_price"],
                "price_with_fee": sized.break_even,
                "our_chance_pct": percent(chance),
                "expected_profit_cents_per_dollar_of_payout": round(100 * sized.edge, 1),
                "units": sized.units,
                "contracts_at_this_price": quote[f"{side}_available"],
            }
        )
    best = max(options, key=lambda o: o["expected_profit_cents_per_dollar_of_payout"])
    out["better_side"] = best
    if best["units"] > 0 and best["contracts_at_this_price"] < kalshi.MIN_CONTRACTS:
        warnings.append("Only a handful of contracts are for sale at this price.")
    out["other_side"] = next(o for o in options if o is not best)
    if best["units"] > 0:
        out["decision"] = f"Bet {best['units']:g} units on {best['team']}"
        if warnings:
            out["decision"] += ", but only after clearing the warnings"
    else:
        out["decision"] = (
            f"No bet: the better side ({best['team']}) has an expected profit of "
            f"{best['expected_profit_cents_per_dollar_of_payout']:+.1f} cents per $1 of payout, "
            f"and the minimum is {100 * bets.MIN_EDGE:+.1f}."
        )
    return out


def downloaded_at() -> str | None:
    """Kalshi's file is written on every download, so its time is the download's time."""
    path = RAW / "kalshi" / f"{CURRENT_SEASON}.csv"
    if not path.exists():
        return None
    changed = datetime.fromtimestamp(path.stat().st_mtime, NEW_YORK)
    return changed.strftime("%a %b %-d, %-I:%M %p ET")


def missing_results() -> list[str]:
    late = warehouse_query(
        """
        select count(*) as games from marts.fct_game
        where status = 'scheduled' and tipoff_at < now() - interval 5 hours
            and tipoff_at > now() - interval 3 days
        """
    )["games"].iloc[0]
    if late:
        return [f"{late} recent games have no result yet, so team form is slightly out of date."]
    return []


def slate(day: str | None = None) -> dict:
    """Every game on a date with its forecast, price and bet decision."""
    wanted = parse_date(day)
    games = load_games(wanted)
    out = {
        "date": wanted.isoformat(),
        "checked_at": now().strftime("%a %b %-d, %-I:%M %p ET"),
        "data_downloaded_at": downloaded_at(),
        "say_the_model_gets_vs_market_pct": percent(trust()),
        "warnings": missing_results(),
        "games": [],
    }
    if games.empty:
        out["warnings"].append("No NBA games are listed for this date.")
        return out
    quotes, problem = live_quotes()
    if problem:
        out["warnings"].append(problem)
    waiting = waiting_for_list(wanted)
    for _, game in games.iterrows():
        quote = quotes.get((wanted.isoformat(), game["away_abbr"], game["home_abbr"]))
        described = describe(game, quote, waiting.get(game["game_key"], []))
        described.pop("other_side", None)  # game_details has it
        out["games"].append(described)
    out["bets_suggested"] = sum(game["decision"].startswith("Bet") for game in out["games"])
    return out


def pick_game(team: str, day: str | None) -> tuple[pd.Series, str, dict | None, str | None]:
    """The game, which side `team` is on, and Kalshi's current price."""
    wanted, key = parse_date(day), find_team(team)
    games = load_games(wanted)
    if len(games):
        games = games[(games["home_team_key"] == key) | (games["away_team_key"] == key)]
    if games.empty:
        raise ToolError(f"{team} has no game on {wanted}.")
    game = games.iloc[0]
    quotes, problem = live_quotes()
    quote = quotes.get((wanted.isoformat(), game["away_abbr"], game["home_abbr"]))
    return game, "home" if game["home_team_key"] == key else "away", quote, problem


def game_details(team: str, day: str | None = None) -> dict:
    """Why the forecast is what it is: strength, players, form, rest and injuries."""
    game, _, quote, problem = pick_game(team, day)
    waiting = waiting_for_list(game["game_date"].date()).get(game["game_key"], [])
    out = describe(game, quote, waiting)
    if problem:
        out["warnings"].append(problem)
    saved = current_model()
    if hasattr(saved["model"], "steps"):
        why = reasons(saved, pd.DataFrame([game]).infer_objects()).iloc[0]
        out["why_points_toward_home"] = why.astype(float).to_dict()
    injured = warehouse_query(
        f"""
        select t.team_name, i.player_name as player, i.status, i.reason,
            round(f.minutes_20, 1) as usual_minutes, round(f.game_score_20, 1) as usual_game_score
        from features.int_injury_pregame i
        join marts.fct_game g using (game_key)
        join marts.dim_team t using (team_key)
        asof left join features.int_player_form f
            on f.player_key = i.player_key and f.game_date < g.game_date
        where i.game_key = '{game["game_key"]}' and i.miss_chance > 0
        order by usual_game_score desc nulls last
        """
    )
    for side in ("home", "away"):
        listed = injured[injured["team_name"] == game[side]].drop(columns="team_name")
        out[side] = {
            "team": game[side],
            "elo": round(float(game[f"{side}_elo"])),
            "available_players_points_vs_average_team": clean(game[f"{side}_roster_rating"], 1),
            "season_win_pct": clean(game[f"{side}_season_win_pct"], 3),
            "points_better_per_100_possessions_last_10": clean(game[f"{side}_net_rating_10"], 1),
            "points_better_per_100_possessions_last_30": clean(game[f"{side}_net_rating_30"], 1),
            "days_since_last_game": clean(game[f"{side}_rest_days"], 0),
            "may_miss_the_game": json.loads(listed.to_json(orient="records")),
        }
    if pd.notna(game["injury_report_at"]):
        reported = game["injury_report_at"].tz_convert(NEW_YORK)
        out["injury_report_from"] = reported.strftime("%a %b %-d, %-I:%M %p ET")
    return out


def clean(value, digits: int) -> float | None:
    return None if pd.isna(value) else round(float(value), digits)


def read_price(price: float | None, american_odds: float | None) -> tuple[float, str]:
    """A price in dollars is Kalshi's. American odds are a sportsbook's."""
    if (price is None) == (american_odds is None):
        raise ToolError("Give either a Kalshi price (like 0.42) or American odds (like +150).")
    if american_odds is not None:
        return bets.price_from_american(american_odds), "sportsbook"
    return price, "kalshi"


def size_bet(
    win_probability: float,
    price: float | None = None,
    american_odds: float | None = None,
    bankroll: float | None = None,
) -> dict:
    """How much to bet for a given chance of winning and price."""
    paid, venue = read_price(price, american_odds)
    sized = bets.size(win_probability, bets.cost(paid, venue))
    out = asdict(sized) | {"venue": venue, "one_unit_is": f"{bets.UNIT:.0%} of the bankroll"}
    if bankroll is not None:
        if bankroll <= 0:
            raise ToolError("The bankroll must be above 0.")
        out["dollars"] = round(sized.units * bets.UNIT * bankroll, 2)
    return out


def compare_hedges(
    team: str,
    stake: float,
    payout: float,
    day: str | None = None,
    venue: str = "kalshi",
    win_probability: float | None = None,
    other_side_price: float | None = None,
    other_side_american_odds: float | None = None,
) -> dict:
    """Keep, hedge or sell an open bet on `team`, using the current price if none is given."""
    if venue not in ("kalshi", "sportsbook"):
        raise ToolError("venue must be 'kalshi' or 'sportsbook'.")
    game, side, quote, problem = pick_game(team, day)
    if game["status"] == "final":
        raise ToolError("That game is over, so there's nothing left to hedge.")
    other = "away" if side == "home" else "home"
    is_started = game["tipoff_at"] <= now()
    is_price_given = other_side_price is not None or other_side_american_odds is not None
    if not is_price_given and quote is None:
        raise ToolError(
            problem or "Kalshi has no price for this game. Give the other side's price."
        )
    paid, other_venue = (
        read_price(other_side_price, other_side_american_odds)
        if is_price_given
        else (quote[f"{other}_price"], "kalshi")
    )
    if win_probability is not None:
        chance, source = win_probability, "the chance you gave"
    elif quote is not None and is_started:
        home = quote["home_prob"]
        chance = home if side == "home" else 1 - home
        source = "Kalshi's current price, because the game has started"
    elif quote is not None:
        home = bets.blend(game["model_home"], quote["home_prob"], trust())
        chance = home if side == "home" else 1 - home
        source = "our best estimate before tipoff"
    else:
        raise ToolError(
            "There's no current price to judge the chance from. Give a win probability."
        )

    sell_value, warnings = None, []
    if quote is not None and quote[f"{other}_available"] < payout:
        warnings.append(
            f"Kalshi only has {quote[f'{other}_available']:,.1f} contracts at this price, "
            f"fewer than the {payout:,.0f} a full hedge or sale needs. The rest would cost more."
        )
    if venue == "kalshi" and quote is not None:
        # Selling a contract is the same trade as buying the other side at 1 minus the price.
        bid = 1 - quote[f"{other}_price"]
        sell_value = payout * (bid - bets.kalshi_fee(bid))
    return {
        "bet": f"${stake:,.2f} on {game[side]} to get back ${payout:,.2f}",
        "game_has_started": bool(is_started),
        "chance_it_wins_pct": percent(chance),
        "chance_comes_from": source,
        "other_side": game[other],
        "other_side_price": round(paid, 4),
        "other_side_price_with_fee": round(bets.cost(paid, other_venue), 4),
        "options": bets.hedge(stake, payout, chance, bets.cost(paid, other_venue), sell_value),
        "warnings": warnings,
        "note": "Hedging narrows the range of results. A positive expected cost is its price.",
    }


def show_bet(bet: dict) -> dict:
    shown = ("id", "team", "other_team", "game_date", "venue", "stake", "payout")
    return {name: bet[name] for name in shown}


def save_bet(
    team: str, stake: float, payout: float, day: str | None = None, venue: str = "kalshi"
) -> dict:
    """Remember a bet the person already placed, and watch it for a chance to hedge."""
    if venue not in ("kalshi", "sportsbook"):
        raise ToolError("venue must be 'kalshi' or 'sportsbook'.")
    if stake <= 0 or payout <= stake:
        raise ToolError("The payout includes the stake, so it must be bigger than the stake.")
    wanted, key = parse_date(day), find_team(team)
    games = load_games(wanted)
    if len(games):
        games = games[(games["home_team_key"] == key) | (games["away_team_key"] == key)]
    if games.empty:
        raise ToolError(f"{team} has no game on {wanted}.")
    game = games.iloc[0]
    if game["status"] == "final":
        raise ToolError("That game is over, so there's nothing left to watch.")
    side = "home" if game["home_team_key"] == key else "away"
    bet = my_bets.add(
        {
            "team": game[side],
            "other_team": game["away" if side == "home" else "home"],
            "side": side,
            "home": game["home_abbr"],
            "away": game["away_abbr"],
            "game_date": wanted.isoformat(),
            "tipoff_at": game["tipoff_at"].isoformat(),
            "venue": venue,
            "stake": stake,
            "payout": payout,
        }
    )
    problem = my_bets.sync()
    return {
        "saved": show_bet(bet),
        "alert_when_you_can_lock_in": round(alerts.LOCK_IN_SHARE * (payout - stake), 2),
        "warnings": [problem] if problem else [],
        "note": "A phone message should confirm it in a few minutes. If not, it isn't watched.",
    }


def open_bets() -> dict:
    return {"open_bets": [show_bet(bet) for bet in my_bets.load()]}


def remove_bet(bet_id: str) -> dict:
    """Stop watching a bet, for example after selling or hedging it."""
    removed = my_bets.remove(bet_id)
    problem = my_bets.sync()
    return {"stopped_watching": show_bet(removed), "warnings": [problem] if problem else []}


def live_record() -> dict | str:
    """The graded forecasts, from GitHub, where the scheduled job keeps them up to date."""
    try:
        request = urllib.request.Request(RECORD_URL, headers={"User-Agent": "betting"})
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)
    except (OSError, ValueError) as error:
        return f"Couldn't get the live record from GitHub just now ({type(error).__name__})."


def track_record() -> dict:
    """How the forecasts and a pretend bettor did on games the model never trained on."""
    path = REPORTS / "results.json"
    if not path.exists() or not TRUST.exists():
        raise ToolError("There are no results yet. Run `uv run betting train`.")
    results = json.loads(path.read_text())
    scores = results["test"]["scores"]
    ours = scores[results["chosen_model"]]["log_loss"]
    return {
        "saved_before_tipoff": live_record(),
        "our_model": results["chosen_model"],
        "beats_elo": ours < scores["elo"]["log_loss"],
        "beats_closing_odds": ours < scores["closing_odds"]["log_loss"],
        "forecasts_on_test_games": scores,
        "betting_replay": json.loads(TRUST.read_text()),
        "note": "Lower log loss and Brier scores are better. Returns are per dollar bet, after "
        "fees. A 95% range that includes 0 means the result could be luck.",
    }


def run_sql(sql: str) -> dict:
    """A read-only query with no way to reach files or the internet."""
    if not WAREHOUSE.exists():
        raise ToolError(
            "There is no database yet. Run `uv run betting` once in the project folder."
        )
    config = {"enable_external_access": "false", "lock_configuration": "true"}
    try:
        con = duckdb.connect(str(WAREHOUSE), read_only=True, config=config)
    except duckdb.IOException as error:
        raise ToolError("The database is being rebuilt. Try again in a minute.") from error
    timer = threading.Timer(SQL_SECONDS, con.interrupt)
    timer.start()
    try:
        found = con.execute(sql)
        rows = found.fetchmany(MAX_ROWS + 1)
        columns = [column[0] for column in found.description or []]
    except duckdb.InterruptException as error:
        raise ToolError(f"That query took longer than {SQL_SECONDS} seconds.") from error
    except duckdb.Error as error:
        raise ToolError(str(error)) from error
    finally:
        timer.cancel()
        con.close()
    return {
        "columns": columns,
        "rows": [[v if isinstance(v, int | float | None) else str(v) for v in r] for r in rows][
            :MAX_ROWS
        ],
        "is_cut_off": len(rows) > MAX_ROWS,
    }


def refresh_data() -> dict:
    """Download new results, injuries and prices, then rebuild. The model is not retrained."""
    started = now()
    done = subprocess.run(
        [sys.executable, "-m", "betting.cli", "update"],
        cwd=ROOT,
        env=os.environ | {"PYTHONUNBUFFERED": "1"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    log = (done.stdout + done.stderr).strip().splitlines()
    if done.returncode:
        raise ToolError("The refresh failed:\n" + "\n".join(log[-15:]))
    problems = [line for line in log if "not available" in line]
    return {
        "seconds": round((now() - started).total_seconds()),
        "warnings": problems[:10] + missing_results(),
    }
