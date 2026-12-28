"""Turn the feature table into model inputs, and build the two kinds of model."""

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from betting.evaluate import logit

FORM = [
    "net_rating_10", "net_rating_30", "pace_30", "shooting_edge_30", "turnover_edge_30",
    "rebound_edge_30", "free_throw_edge_30", "season_record",
]  # fmt: skip
REST = ["rest_days", "games_last_6_days"]
INJURIES = ["missing_game_score", "newly_missing_game_score", "newly_missing_minutes"]
ROSTER = ["roster_rating"]
SETTING = ["league_home_win_pct", "is_neutral_site", "is_postseason"]

# Added one at a time, to see what each group is worth.
FEATURE_SETS = {
    "elo": ["elo_logit"],
    "elo_form": ["elo_logit", *SETTING, *FORM],
    "elo_form_rest": ["elo_logit", *SETTING, *FORM, *REST],
    "elo_form_rest_injuries": [
        "elo_logit", *SETTING, *FORM, *REST, *INJURIES, "has_injury_report",
    ],
    "all": ["elo_logit", *SETTING, *FORM, *REST, *INJURIES, "has_injury_report", *ROSTER],
}  # fmt: skip
PRIOR_GAMES = 10


def prepare(features: pd.DataFrame) -> pd.DataFrame:
    """One column per idea, as home minus away. Missing values stay missing."""
    f = features
    out = pd.DataFrame(index=f.index)
    out["elo_logit"] = logit(f["elo_home_win_prob"])
    for name in ["league_home_win_pct", "is_neutral_site", "is_postseason", "has_injury_report"]:
        out[name] = f[name].astype(float)
    for side in ("home", "away"):
        # Pull early-season records toward 50%, so 2-0 doesn't read as a perfect team.
        games = f[f"{side}_season_games"].astype(float)
        wins = games * f[f"{side}_season_win_pct"].astype(float).fillna(0)
        out[f"{side}_season_record"] = (wins + PRIOR_GAMES / 2) / (games + PRIOR_GAMES)
    out["season_record"] = out.pop("home_season_record") - out.pop("away_season_record")
    for name in [*FORM[:-1], *REST, *INJURIES, *ROSTER]:
        out[name] = f[f"home_{name}"].astype(float) - f[f"away_{name}"].astype(float)
    return out


def logistic(alpha: float):
    # Seasons before 2018-19 have no injury report. Zero means "no difference between the teams".
    return make_pipeline(
        SimpleImputer(strategy="constant", fill_value=0.0, keep_empty_features=True),
        StandardScaler(),
        LogisticRegression(alpha=alpha, max_iter=2000),
    )


def boosting(learning_rate: float, leaves: int, min_leaf: int, trees: int):
    return HistGradientBoostingClassifier(
        learning_rate=learning_rate,
        max_leaf_nodes=leaves,
        min_samples_leaf=min_leaf,
        max_iter=trees,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=0,
    )


def reasons(saved: dict, features: pd.DataFrame) -> pd.DataFrame:
    """Points of win probability each group of inputs moves the home team away from 50%.

    Only for logistic regression. The groups add up to the forecast.
    """
    imputer, scaler, fitted = saved["model"].named_steps.values()
    columns = saved["columns"]
    x = imputer.transform(prepare(features)[columns].to_numpy())
    # Zero means "no difference between the teams", so measure from zero, not from the average.
    pull = pd.DataFrame(x / scaler.scale_ * fitted.coef_[0], columns=columns)
    base = fitted.intercept_[0] - (scaler.mean_ / scaler.scale_ * fitted.coef_[0]).sum()
    groups = {"strength_and_home_court": ["elo_logit"], "form": FORM, "rest": REST}
    groups |= {"injuries": INJURIES, "available_players": ROSTER}
    out = pd.DataFrame({name: pull[members].sum(axis=1) for name, members in groups.items()})
    total = base + pull.sum(axis=1)
    out["everything_else"] = total - out.sum(axis=1)
    gap = home_win_prob(saved, features) - 0.5
    per_unit = np.where(total.abs() < 1e-6, 0.25, gap / total.where(total.abs() >= 1e-6, 1))
    return out.mul(100 * per_unit, axis=0).round(1)


def home_win_prob(saved: dict, features: pd.DataFrame) -> np.ndarray:
    """Predict with a saved model. Works for games that haven't been played."""
    return saved["model"].predict_proba(prepare(features)[saved["columns"]].to_numpy())[:, 1]
