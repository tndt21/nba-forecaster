"""Scores for win probabilities, and how sure we can be that one forecaster beats another."""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

EPS = 1e-6


def clip(prob) -> np.ndarray:
    return np.clip(np.asarray(prob, dtype=float), EPS, 1 - EPS)


def logit(prob) -> np.ndarray:
    p = clip(prob)
    return np.log(p / (1 - p))


def per_game(prob, won) -> pd.DataFrame:
    """Each game's own score. Lower is better, except `accuracy`."""
    p, y = clip(prob), np.asarray(won, dtype=float)
    # A 50/50 forecast picks nobody, so it earns half a point.
    right = np.where(p == 0.5, 0.5, (p > 0.5) == (y == 1))
    return pd.DataFrame(
        {
            "accuracy": right.astype(float),
            "brier": (p - y) ** 2,
            "log_loss": -np.log(np.where(y == 1, p, 1 - p)),
        }
    )


def calibration_table(prob, won, bins: int = 10) -> pd.DataFrame:
    p, y = clip(prob), np.asarray(won, dtype=float)
    bucket = np.minimum((p * bins).astype(int), bins - 1)
    table = (
        pd.DataFrame({"bucket": bucket, "predicted": p, "actual": y})
        .groupby("bucket")
        .agg(games=("actual", "size"), predicted=("predicted", "mean"), actual=("actual", "mean"))
        .reset_index()
    )
    table["from"], table["to"] = table["bucket"] / bins, (table["bucket"] + 1) / bins
    return table[["from", "to", "games", "predicted", "actual"]]


def calibration(prob, won) -> dict:
    """`gap` is the average distance between promised and actual win rates across the buckets.

    A slope under 1 means the forecasts are too bold. Over 1 means they are too timid.
    """
    table = calibration_table(prob, won)
    gap = np.average((table["predicted"] - table["actual"]).abs(), weights=table["games"])
    y = np.asarray(won, dtype=int)
    fit = LogisticRegression(alpha=0).fit(logit(prob).reshape(-1, 1), y)
    return {"calibration_gap": float(gap), "calibration_slope": float(fit.coef_[0, 0])}


def score(prob, won) -> dict:
    return {
        "games": int(len(np.asarray(won))),
        **{k: float(v) for k, v in per_game(prob, won).mean().items()},
        **calibration(prob, won),
    }


def difference(prob_a, prob_b, won, dates, draws: int = 10_000, seed: int = 0) -> dict:
    """A minus B with a 95% range, from redrawing whole days of games with replacement."""
    gap = per_game(prob_a, won) - per_game(prob_b, won)
    days = gap.groupby(np.asarray(dates)).sum()
    sizes = gap.groupby(np.asarray(dates)).size().to_numpy()
    rng = np.random.default_rng(seed)
    counts = rng.multinomial(len(days), np.full(len(days), 1 / len(days)), size=draws)
    samples = (counts @ days.to_numpy()) / (counts @ sizes)[:, None]
    low, high = np.percentile(samples, [2.5, 97.5], axis=0)
    return {
        name: {"difference": float(gap[name].mean()), "low": float(lo), "high": float(hi)}
        for name, lo, hi in zip(gap.columns, low, high, strict=True)
    }
