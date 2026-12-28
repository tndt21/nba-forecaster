import json

import joblib
import pytest

from betting import elo, train


@pytest.fixture
def small_grids(monkeypatch):
    monkeypatch.setattr(train, "JOBS", 1)
    monkeypatch.setattr(train, "ELO_GRID", [elo.PARAMS])
    monkeypatch.setattr(train, "START_SEASONS", (2018,))
    monkeypatch.setattr(train, "LOGISTIC_GRID", (100,))
    monkeypatch.setattr(train, "BOOSTING_GRID", [(0.05, 3, 50)])
    monkeypatch.setattr(train, "TREES", (20,))


def test_training_saves_models_and_results(built, tmp_path, small_grids):
    train.main(built, tmp_path / "models", tmp_path / "reports")
    results = json.loads((tmp_path / "reports" / "results.json").read_text())
    scores = results["test"]["scores"]
    assert scores["logistic"]["games"] == 2 * 40 * 4
    assert scores["logistic"]["log_loss"] < scores["always_home"]["log_loss"]
    assert "Closing odds" in (tmp_path / "reports" / "results.md").read_text()
    saved = joblib.load(tmp_path / "models" / f"{results['chosen_model']}.joblib")
    assert saved["is_chosen"] and saved["last_training_season"] == 2024


def test_training_and_tuning_never_touch_a_test_season(built, tmp_path, small_grids, monkeypatch):
    seen = []
    for name in ("tune_logistic", "tune_boosting"):
        original = getattr(train, name)

        def spy(x, y, season, columns, original=original):
            seen.append(season.max())
            return original(x, y, season, columns)

        monkeypatch.setattr(train, name, spy)
    train.main(built, tmp_path / "models", tmp_path / "reports")
    assert seen and max(seen) == 2024


def test_out_of_date_elo_settings_stop_the_run(built, tmp_path, small_grids, monkeypatch):
    monkeypatch.setattr(train, "ELO_GRID", [elo.EloParams(99, 0, 1.0)])
    with pytest.raises(SystemExit, match="out of date"):
        train.main(built, tmp_path / "models", tmp_path / "reports")
