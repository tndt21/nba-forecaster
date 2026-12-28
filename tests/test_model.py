import joblib

from betting import model, warehouse


def test_saved_model_can_predict_games_not_played_yet(built, tmp_path):
    features = warehouse.query("select * from features.game_features", built)
    old = features[features["season"] <= 2024]
    columns = model.FEATURE_SETS["all"]
    for name, unfitted in {
        "logistic": model.logistic(100),
        "boosting": model.boosting(0.05, 4, 50, 40),
    }.items():
        fitted = unfitted.fit(model.prepare(old)[columns].to_numpy(), old["home_won"].astype(int))
        joblib.dump({"model": fitted, "columns": columns}, tmp_path / name)
        upcoming = features[features["status"] == "scheduled"]
        prob = model.home_win_prob(joblib.load(tmp_path / name), upcoming)
        assert len(prob) == 8 and ((prob > 0) & (prob < 1)).all()


def test_the_answer_is_not_an_input(built):
    features = warehouse.query("select * from features.game_features limit 5", built)
    assert "home_won" not in model.prepare(features).columns
    assert model.prepare(features).equals(model.prepare(features.assign(home_won=True)))
