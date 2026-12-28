"""Pick settings on old seasons, train, then score once on the test seasons."""

import itertools
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from betting import backtest, elo, model, report
from betting.config import (
    LAST_TRAINING_SEASON,
    MODELS,
    REPORTS,
    TEST_SEASONS,
    VALIDATION_SEASONS,
    WAREHOUSE,
)
from betting.evaluate import calibration_table, difference, per_game, score
from betting.warehouse import query

ELO_GRID = [
    elo.EloParams(k, home_edge, carryover)
    for k in (10, 12, 15, 18, 22, 26)
    for home_edge in (30, 40, 50, 60, 70)
    for carryover in (0.4, 0.5, 0.6, 0.7, 0.8)
]
START_SEASONS = (2004, 2010, 2015)
LOGISTIC_GRID = (1, 10, 30, 100, 300, 1000, 3000)
BOOSTING_GRID = list(itertools.product((0.03,), (3, 5, 8, 16), (100, 400)))
TREES = (50, 100, 150, 200, 300, 400)
JOBS = 6


def log_loss(prob, won) -> float:
    return float(per_game(prob, won)["log_loss"].mean())


def tune_elo(games: pd.DataFrame) -> pd.DataFrame:
    games = games[games["season"] <= LAST_TRAINING_SEASON]
    truth = games.set_index("game_key")

    def one(params: elo.EloParams) -> dict:
        rated = elo.run(games, params).set_index("game_key").join(truth[["season", "home_won"]])
        rated = rated[rated["season"].isin(VALIDATION_SEASONS)]
        loss = log_loss(rated["elo_home_win_prob"], rated["home_won"].astype(int))
        return {**params.__dict__, "log_loss": loss}

    rows = Parallel(JOBS)(delayed(one)(params) for params in ELO_GRID)
    return pd.DataFrame(rows).sort_values("log_loss", ignore_index=True)


def folds(season: np.ndarray, start: int):
    for held_out in VALIDATION_SEASONS:
        yield (season >= start) & (season < held_out), season == held_out


def tune_logistic(
    x: pd.DataFrame, y: np.ndarray, season: np.ndarray, columns: list
) -> pd.DataFrame:
    values = x[columns].to_numpy()

    def one(start: int, alpha: float) -> dict:
        prob = np.full(len(y), np.nan)
        for train, held_out in folds(season, start):
            fitted = model.logistic(alpha).fit(values[train], y[train])
            prob[held_out] = fitted.predict_proba(values[held_out])[:, 1]
        seen = ~np.isnan(prob)
        return {"start": start, "alpha": alpha, "log_loss": log_loss(prob[seen], y[seen])}

    rows = Parallel(JOBS)(
        delayed(one)(*settings) for settings in itertools.product(START_SEASONS, LOGISTIC_GRID)
    )
    return pd.DataFrame(rows).sort_values("log_loss", ignore_index=True)


def tune_boosting(
    x: pd.DataFrame, y: np.ndarray, season: np.ndarray, columns: list
) -> pd.DataFrame:
    values = x[columns].to_numpy()

    def one(start: int, rate: float, leaves: int, min_leaf: int) -> list[dict]:
        prob = {trees: np.full(len(y), np.nan) for trees in TREES}
        for train, held_out in folds(season, start):
            fitted = model.boosting(rate, leaves, min_leaf, max(TREES)).fit(values[train], y[train])
            for trees, stage in enumerate(fitted.staged_predict_proba(values[held_out]), 1):
                if trees in prob:
                    prob[trees][held_out] = stage[:, 1]
        seen = np.isin(season, VALIDATION_SEASONS)
        shared = {"start": start, "learning_rate": rate, "leaves": leaves, "min_leaf": min_leaf}
        return [
            {**shared, "trees": trees, "log_loss": log_loss(p[seen], y[seen])}
            for trees, p in prob.items()
        ]

    rows = Parallel(JOBS)(
        delayed(one)(start, *settings)
        for start, settings in itertools.product(START_SEASONS, BOOSTING_GRID)
    )
    return pd.DataFrame(sum(rows, [])).sort_values("log_loss", ignore_index=True)


def compare(games: pd.DataFrame, forecasters: list[str], ours: list[str]) -> dict:
    """Score every forecaster on the same games, then compare ours with the others."""
    won, dates = games["home_won"].to_numpy(dtype=int), games["game_date"]
    return {
        "scores": {name: score(games[name], won) for name in forecasters},
        "differences": {
            f"{a} minus {b}": difference(games[a], games[b], won, dates)
            for a in ours
            for b in forecasters
            if a != b and b != "always_home" and not (b in ours and ours.index(b) < ours.index(a))
        },
    }


def main(warehouse: Path = WAREHOUSE, models: Path = MODELS, reports: Path = REPORTS) -> None:
    features = query("select * from features.game_features order by tipoff_at, game_key", warehouse)
    games = query("select * from marts.fct_game", warehouse)
    odds = query("select * from marts.fct_odds where is_closing", warehouse)

    print("Checking the Elo settings")
    elo_grid = tune_elo(games)
    best = elo.EloParams(*elo_grid.iloc[0][["k", "home_edge", "carryover"]])
    if best != elo.PARAMS:
        raise SystemExit(f"Elo settings are out of date. Set PARAMS in betting/elo.py to {best}")

    played = features[features["status"] == "final"].reset_index(drop=True)
    old = played[played["season"] <= LAST_TRAINING_SEASON]
    x, y = model.prepare(old), old["home_won"].to_numpy(dtype=int)
    season = old["season"].to_numpy(dtype=int)

    print("Choosing model settings on 2018-19 to 2023-24")
    validation, settings = {}, {}
    for name, columns in model.FEATURE_SETS.items():
        grid = tune_logistic(x, y, season, columns)
        validation[f"logistic, {name}"] = float(grid["log_loss"].iloc[0])
        settings["logistic"] = grid.iloc[0].to_dict()
    columns = model.FEATURE_SETS["all"]
    grid = tune_boosting(x, y, season, columns)
    validation["boosting, all"] = float(grid["log_loss"].iloc[0])
    settings["boosting"] = grid.iloc[0].to_dict()
    validation["elo alone"] = float(elo_grid["log_loss"].iloc[0])

    chosen = min(("logistic", "boosting"), key=lambda name: settings[name]["log_loss"])
    built = {
        "logistic": model.logistic(settings["logistic"]["alpha"]),
        "boosting": model.boosting(
            settings["boosting"]["learning_rate"],
            *(int(settings["boosting"][k]) for k in ("leaves", "min_leaf", "trees")),
        ),
    }
    models.mkdir(exist_ok=True)
    reports.mkdir(exist_ok=True)
    later = played[played["season"] > LAST_TRAINING_SEASON].reset_index(drop=True)
    for name, unfitted in built.items():
        use = season >= settings[name]["start"]
        saved = {
            "model": unfitted.fit(x.loc[use, columns].to_numpy(), y[use]),
            "columns": columns,
            "settings": settings[name],
            "last_training_season": LAST_TRAINING_SEASON,
            "is_chosen": name == chosen,
        }
        joblib.dump(saved, models / f"{name}.joblib")
        later[name] = model.home_win_prob(saved, later)

    recent = np.isin(season, VALIDATION_SEASONS)
    later["always_home"] = y[recent].mean()
    later["elo"] = later["elo_home_win_prob"]
    prices = odds.pivot(index="game_key", columns="venue", values="home_win_prob")
    opening = odds.dropna(subset=["open_home_win_prob"]).set_index("game_key")["open_home_win_prob"]
    later = later.join(prices.rename(columns={"consensus": "closing_odds"}), on="game_key")
    later = later.join(opening.rename("opening_odds"), on="game_key")

    ours = [chosen, "boosting" if chosen == "logistic" else "logistic"]
    everyone = ["always_home", "elo", "logistic", "boosting", "opening_odds", "closing_odds"]
    test = later[later["season"].isin(TEST_SEASONS)]
    with_odds = test.dropna(subset=["closing_odds", "opening_odds"])
    with_kalshi = with_odds[with_odds["season"] == 2026].dropna(subset=["kalshi"])
    live = later[later["season"] > max(TEST_SEASONS)].dropna(
        subset=["closing_odds", "opening_odds"]
    )
    results = {
        "made_on": date.today().isoformat(),
        "chosen_model": chosen,
        "elo_settings": elo.PARAMS.__dict__,
        "model_settings": settings,
        "training_games": int((season >= settings[chosen]["start"]).sum()),
        "validation_log_loss": validation,
        "test_games_without_odds": int(len(test) - len(with_odds)),
        "test": compare(with_odds, everyone, ours),
        "test_by_season": {
            str(year): compare(with_odds[with_odds["season"] == year], everyone, ours)
            for year in TEST_SEASONS
        },
        "kalshi_2025_26": compare(with_kalshi, [*everyone, "kalshi"], ours),
        "live_2026_27": compare(live, [*everyone], ours),
        "calibration": {
            name: calibration_table(with_odds[name], with_odds["home_won"].astype(int)).to_dict(
                "records"
            )
            for name in [chosen, "elo", "closing_odds"]
        },
    }
    (reports / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    betting = backtest.main(later.assign(model=later[chosen]), warehouse, reports / "betting.json")
    text = report.write(results) + report.write_betting(betting)
    (reports / "results.md").write_text(text)
    print(text)
