"""Save forecasts before tipoff, then grade them once the games are over.

`betting record` adds rows to forecasts/{season}.csv and never changes the ones already there. A
scheduled job on GitHub runs it several times a day and commits the result to the `record` branch,
so every forecast has a public time stamp. These rules were set on December 28, 2026, before the
first game was graded:

- A game's official forecast is the last one saved before tipoff, at most 36 hours ahead.
- Finished games with no saved forecast are counted and reported, never filled in later.
- Our model is compared with Kalshi's price from the same moment, on the same games.
"""

import csv
import hashlib
import json
from datetime import UTC, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from betting import bets, tools
from betting.config import MODELS, RECORD
from betting.evaluate import difference, per_game
from betting.warehouse import WAREHOUSE, query

HOURS_AHEAD = 36
DAYS_FOR_A_RANGE = 20  # fewer days than this and a 95% range would look surer than it is
COLUMNS = [
    "saved_at", "season", "game_key", "game_date", "tipoff_at", "away", "home",
    "model_home", "elo_home", "kalshi_home", "best_home", "home_price", "away_price",
    "bet", "bet_units", "trust", "injury_report_at", "waiting_for_list", "results_through", "model",
]  # fmt: skip
TIMES = ["saved_at", "tipoff_at"]


def utc(moment) -> str:
    return "" if pd.isna(moment) else pd.Timestamp(moment).tz_convert(UTC).isoformat()


def model_id() -> str:
    """Changes whenever the model does, so old forecasts can't be mistaken for the new model's."""
    tools.current_model()
    files = sorted(MODELS.glob("*.joblib"))
    return hashlib.sha256(b"".join(path.read_bytes() for path in files)).hexdigest()[:10]


def upcoming() -> list[dict]:
    """A row for each game that starts within the next 36 hours."""
    quotes, problem = tools.live_quotes()
    if problem:
        print(problem, "Saving forecasts without prices.")
    through = tools.warehouse_query(
        "select max(game_date) as day from marts.fct_game where status = 'final'"
    )["day"].iloc[0]
    shared = {"trust": tools.trust(), "results_through": str(through.date()), "model": model_id()}
    today, rows = tools.now().date(), []
    for day in (today + timedelta(days=n) for n in range(3)):
        games, waiting = tools.load_games(day), tools.waiting_for_list(day)
        for _, game in games.iterrows():
            ahead = game["tipoff_at"] - tools.now()
            if game["status"] != "scheduled" or not (
                timedelta(0) < ahead <= timedelta(hours=HOURS_AHEAD)
            ):
                continue
            row = shared | {
                "season": int(game["season"]),
                "game_key": game["game_key"],
                "game_date": day.isoformat(),
                "tipoff_at": utc(game["tipoff_at"]),
                "away": game["away_abbr"],
                "home": game["home_abbr"],
                "model_home": round(float(game["model_home"]), 5),
                "elo_home": round(float(game["elo_home_win_prob"]), 5),
                "injury_report_at": utc(game["injury_report_at"]),
                "waiting_for_list": " and ".join(waiting.get(game["game_key"], [])),
            }
            quote = quotes.get((day.isoformat(), game["away_abbr"], game["home_abbr"]))
            if quote:
                estimate, sizes = tools.weigh(game, quote)
                side = max(sizes, key=lambda name: sizes[name].edge)
                row |= {
                    "kalshi_home": quote["home_prob"],
                    "best_home": round(estimate, 5),
                    "home_price": quote["home_price"],
                    "away_price": quote["away_price"],
                    "bet": side if sizes[side].is_bet else "",
                    "bet_units": sizes[side].units,
                }
            rows.append(row)
    return rows


def save(rows: list[dict], folder: Path) -> int:
    """Add rows to the end of each season's file. Existing lines are never rewritten."""
    folder.mkdir(parents=True, exist_ok=True)
    saved = 0
    for season in sorted({row["season"] for row in rows}):
        path = folder / f"{season}.csv"
        is_new = not path.exists()
        if not is_new:
            with path.open(newline="") as file:
                if next(csv.reader(file), None) != COLUMNS:
                    raise SystemExit(f"{path} has different columns, so nothing was added to it.")
        # The clock is read here, after every price and input, and checked against tipoff again.
        moment = tools.now()
        fresh = [
            row | {"saved_at": utc(moment)}
            for row in rows
            if row["season"] == season and pd.Timestamp(row["tipoff_at"]) > moment
        ]
        with path.open("a", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS)
            if is_new:
                writer.writeheader()
            writer.writerows(fresh)
        saved += len(fresh)
    return saved


def load(folder: Path) -> pd.DataFrame:
    files = sorted(folder.glob("????.csv"))
    if not files:
        return pd.DataFrame(columns=COLUMNS)
    rows = pd.concat([pd.read_csv(path, dtype={"model": str}) for path in files])
    for name in TIMES:
        rows[name] = pd.to_datetime(rows[name], utc=True, format="ISO8601")
    return rows


def official(rows: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """The last forecast saved before tipoff, for each finished game.

    Tipoffs move. A forecast has to beat both the time it was saved with and the final one.
    """
    done = games[games["home_won"].notna()][["game_key", "tipoff_at", "home_won"]]
    merged = rows.merge(done, on="game_key", suffixes=("", "_final"))
    start = merged[["tipoff_at", "tipoff_at_final"]].min(axis=1)
    ahead = start - merged["saved_at"]
    merged["hours_ahead"] = ahead.dt.total_seconds() / 3600
    merged = merged[(ahead > timedelta(0)) & (ahead <= timedelta(hours=HOURS_AHEAD))]
    return merged.sort_values("saved_at").drop_duplicates("game_key", keep="last")


def grade(rows: pd.DataFrame, games: pd.DataFrame) -> dict:
    counted = official(rows, games)
    out = {"official_forecasts": len(counted)}
    if rows.empty:
        return out
    first = rows["saved_at"].min()
    finished = games["home_won"].notna() & (games["tipoff_at"] > first)
    out |= {
        "recording_since": first.tz_convert(tools.NEW_YORK).date().isoformat(),
        "finished_games_since_then": int(finished.sum()),
        "missed_games": int(finished.sum()) - len(counted),
    }
    if counted.empty:
        return out
    out["typical_hours_before_tipoff"] = round(float(counted["hours_ahead"].median()), 1)
    out["models_used"] = int(counted["model"].nunique())

    priced = counted.dropna(subset=["kalshi_home"])
    out["games_with_a_kalshi_price"] = len(priced)
    if len(priced):
        won = priced["home_won"].astype(int)
        names = {"our_model": "model_home", "elo": "elo_home", "kalshi": "kalshi_home"}
        out["scores"] = {
            name: {k: float(v) for k, v in per_game(priced[column], won).mean().items()}
            for name, column in names.items()
        }
        days = priced["game_date"].nunique()
        if days >= DAYS_FOR_A_RANGE:
            out["our_model_minus_kalshi"] = difference(
                priced["model_home"], priced["kalshi_home"], won, priced["game_date"]
            )["log_loss"]
        else:
            out["too_early"] = f"{days} days of games so far. Judge it after {DAYS_FOR_A_RANGE}."

    placed = priced[priced["bet_units"] > 0]
    out["bets"] = {"count": len(placed)}
    if len(placed):
        is_home = placed["bet"] == "home"
        price = np.where(is_home, placed["home_price"], placed["away_price"])
        all_in = np.array([bets.cost(p) for p in price])
        hit = is_home == placed["home_won"].astype(bool)
        profit = placed["bet_units"] * (hit / all_in - 1)
        out["bets"] |= {
            "won": int(hit.sum()),
            "units_bet": round(float(placed["bet_units"].sum()), 2),
            "units_won_or_lost": round(float(profit.sum()), 2),
        }
    return out


def write(result: dict, counted: pd.DataFrame, folder: Path) -> None:
    (folder / "live.json").write_text(json.dumps(result, indent=2) + "\n")
    lines = [
        "# Live record",
        "",
        "Forecasts saved before tipoff and graded afterward. Each game counts once, using the last "
        f"forecast saved before it started, at most {HOURS_AHEAD} hours ahead. Every saved "
        "forecast is in [forecasts/](forecasts), and this branch's commits show when each one was "
        "made. The code is on the [main branch](../../tree/main).",
        "",
    ]
    if "recording_since" in result:
        lines += [
            f"**{result['official_forecasts']} games graded since {result['recording_since']}.** "
            f"{result['missed_games']} finished games were missed because nothing was saved in "
            "time.",
            "",
        ]
    if "too_early" in result:
        lines += [result["too_early"], ""]
    if "scores" in result:
        lines += ["| | Right pick | Brier | Log loss |", "|---|---:|---:|---:|"]
        names = {"our_model": "Our model", "elo": "Elo", "kalshi": "Kalshi at the same moment"}
        for key, s in result["scores"].items():
            lines.append(
                f"| {names[key]} | {s['accuracy']:.1%} | {s['brier']:.4f} | {s['log_loss']:.4f} |"
            )
        lines += ["", "Lower Brier and log loss are better.", ""]
    if gap := result.get("our_model_minus_kalshi"):
        lines += [
            f"Our log loss minus Kalshi's: {gap['difference']:+.4f} "
            f"(95% range {gap['low']:+.4f} to {gap['high']:+.4f}).",
            "",
        ]
    if "bets" in result:
        b = result["bets"]
        lines += [
            f"Bets suggested: {b['count']}."
            + (
                f" {b['won']} won, {b['units_won_or_lost']:+.2f} units on {b['units_bet']:.2f} bet."
                if b["count"]
                else ""
            ),
            "",
        ]
    if len(counted):
        lines += [
            "## Latest games",
            "",
            "| Date | Game | Our home win chance | Kalshi's | Winner |",
            "|---|---|---:|---:|---|",
        ]
        for _, g in counted.sort_values("tipoff_at", ascending=False).head(20).iterrows():
            market = "" if pd.isna(g["kalshi_home"]) else f"{g['kalshi_home']:.0%}"
            lines.append(
                f"| {g['game_date']} | {g['away']} at {g['home']} | {g['model_home']:.0%} "
                f"| {market} | {g['home'] if g['home_won'] else g['away']} |"
            )
        lines.append("")
    (folder / "README.md").write_text("\n".join(lines))


def main(warehouse: Path = WAREHOUSE, folder: Path = RECORD) -> dict:
    """Save the next games, then grade the finished ones."""
    saved = save(upcoming(), folder / "forecasts")
    rows = load(folder / "forecasts")
    games = query("select game_key, tipoff_at, home_won from marts.fct_game", warehouse)
    result = grade(rows, games)
    write(result, official(rows, games), folder)
    print(f"Forecasts: {saved} saved, {result['official_forecasts']} games graded so far")
    return result
