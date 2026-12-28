import numpy as np
import pytest

from betting import evaluate


def test_scores_match_hand_worked_values():
    s = evaluate.per_game([0.8, 0.4], [1, 1]).mean()
    assert s["accuracy"] == 0.5
    assert s["brier"] == pytest.approx((0.04 + 0.36) / 2)
    assert s["log_loss"] == pytest.approx(-(np.log(0.8) + np.log(0.4)) / 2)


def test_a_coin_flip_gets_half_credit():
    assert evaluate.per_game([0.5], [1])["accuracy"][0] == 0.5


def test_honest_forecasts_look_calibrated_and_bold_ones_do_not():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.1, 0.9, 40_000)
    won = rng.random(p.size) < p
    honest = evaluate.calibration(p, won)
    assert honest["calibration_gap"] < 0.02
    assert honest["calibration_slope"] == pytest.approx(1, abs=0.05)
    bold = 1 / (1 + np.exp(-2 * evaluate.logit(p)))
    assert evaluate.calibration(bold, won)["calibration_slope"] == pytest.approx(0.5, abs=0.05)


def test_difference_finds_a_real_gap_and_not_a_fake_one():
    rng = np.random.default_rng(1)
    p = rng.uniform(0.1, 0.9, 4000)
    won = rng.random(p.size) < p
    days = np.arange(p.size) // 8
    real = evaluate.difference(p, np.full(p.size, 0.5), won, days, draws=1000)["log_loss"]
    assert real["low"] < real["difference"] < real["high"] < 0
    same = evaluate.difference(p, p, won, days, draws=200)["log_loss"]
    assert same == {"difference": 0, "low": 0, "high": 0}
