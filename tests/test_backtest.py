import numpy as np
import pandas as pd
import pytest

from betting import backtest


def test_trust_goes_to_whoever_is_right():
    rng = np.random.default_rng(0)
    truth = rng.uniform(0.2, 0.8, 20_000)
    won = (rng.random(20_000) < truth).astype(int)
    noise = np.clip(truth + rng.normal(0, 0.15, 20_000), 0.05, 0.95)
    assert backtest.best_trust(truth, noise, won) > 0.9
    assert backtest.best_trust(noise, truth, won) < 0.1


def test_replay_pays_the_real_price_and_fee_on_either_side():
    games = pd.DataFrame(
        {
            "game_date": pd.to_datetime(["2025-11-01", "2025-11-02", "2025-11-03"]),
            "model": [0.70, 0.30, 0.50],
            "bid": [0.49, 0.49, 0.49],
            "ask": [0.51, 0.51, 0.51],
            "home_won": [True, True, True],
        }
    )
    result = backtest.replay(games, 1.0)
    # Home at 51 cents wins, away at 51 cents loses, and the third game is a pass.
    all_in = 0.51 + 0.07 * 0.51 * 0.49
    assert result["bets"] == 2 and result["won"] == 1
    assert result["actual_return"] == pytest.approx((1 / all_in - 2) / 2)
    assert backtest.replay(games, 0.0) == {"games": 3, "bets": 0}
