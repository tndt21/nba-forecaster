"""How far to trust the model against the market, and what betting on it would have done.

The trust level is measured on 2024-25 only. 2025-26 and this season are then replayed at the real
Kalshi price just before tipoff, with fees. The rules in betting/bets.py were set before looking.
"""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

from betting import bets
from betting.config import TEST_SEASONS, TRUST
from betting.evaluate import logit, per_game
from betting.warehouse import WAREHOUSE, query


def mix(model, market, trust: float) -> np.ndarray:
    return 1 / (1 + np.exp(-((1 - trust) * logit(market) + trust * logit(model))))


def best_trust(model, market, won) -> float:
    """0 means ignore the model, 1 means ignore the market."""

    def loss(trust: float) -> float:
        return float(per_game(mix(model, market, trust), won)["log_loss"].mean())

    return float(minimize_scalar(loss, bounds=(0, 1), method="bounded").x)


def replay(games: pd.DataFrame, trust: float) -> dict:
    """Bet one unit on every side that clears the minimum edge."""
    mid = (games["bid"] + games["ask"]) / 2
    prob = mix(games["model"], mid, trust)
    won = games["home_won"].astype(int).to_numpy()
    sides = []
    for chance, price, result in (
        (prob, games["ask"].to_numpy(), won),
        (1 - prob, 1 - games["bid"].to_numpy(), 1 - won),
    ):
        all_in = price + bets.kalshi_fee(price)
        take = chance - all_in >= bets.MIN_EDGE
        sides.append(
            pd.DataFrame(
                {
                    "date": games["game_date"].to_numpy()[take],
                    "expected": (chance / all_in - 1)[take],
                    "profit": (result / all_in - 1)[take],
                    "won": result[take],
                }
            )
        )
    placed = pd.concat(sides)
    out = {"games": len(games), "bets": len(placed)}
    if placed.empty:
        return out
    days = placed.groupby("date")["profit"].agg(["sum", "size"]).to_numpy()
    rng = np.random.default_rng(0)
    draws = days[rng.integers(0, len(days), (10_000, len(days)))].sum(axis=1)
    low, high = np.percentile(draws[:, 0] / draws[:, 1], [2.5, 97.5])
    return out | {
        "won": int(placed["won"].sum()),
        "expected_return": float(placed["expected"].mean()),
        "actual_return": float(placed["profit"].mean()),
        "low": float(low),
        "high": float(high),
    }


def main(later: pd.DataFrame, warehouse: Path = WAREHOUSE, path: Path = TRUST) -> dict:
    """`later` is every finished game since training stopped, with our probability as `model`."""
    prices = query(
        "select game_key, bid, ask from marts.fct_odds where venue = 'kalshi' and is_closing",
        warehouse,
    )
    first = later[later["season"] == TEST_SEASONS[0]].dropna(subset=["closing_odds"])
    trust = best_trust(first["model"], first["closing_odds"], first["home_won"].astype(int))
    priced = later[later["season"] > TEST_SEASONS[0]].merge(prices, on="game_key")
    result = {
        "made_on": date.today().isoformat(),
        "trust": round(trust, 3),
        "trust_measured_on": f"{len(first)} games in 2024-25",
        "min_edge": bets.MIN_EDGE,
        "replay": {
            str(season): {
                "with_measured_trust": replay(games, trust),
                "if_the_model_were_fully_trusted": replay(games, 1.0),
            }
            for season, games in priced.groupby("season")
        },
    }
    path.write_text(json.dumps(result, indent=2) + "\n")
    return result
