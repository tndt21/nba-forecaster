import pytest

from betting import bets


def test_kalshi_fee_is_highest_at_even_odds():
    assert bets.kalshi_fee(0.5) == pytest.approx(0.0175)
    assert bets.cost(0.4) == pytest.approx(0.4168)
    assert bets.cost(0.4, "sportsbook") == 0.4


@pytest.mark.parametrize(("odds", "price"), [(150, 0.4), (-150, 0.6), (100, 0.5), (-100, 0.5)])
def test_american_odds(odds, price):
    assert bets.price_from_american(odds) == pytest.approx(price)


def test_blend_runs_from_the_market_to_the_model():
    assert bets.blend(0.7, 0.5, 0) == pytest.approx(0.5)
    assert bets.blend(0.7, 0.5, 1) == pytest.approx(0.7)
    assert 0.5 < bets.blend(0.7, 0.5, 0.1) < 0.53


def test_no_bet_below_the_minimum_edge():
    small = bets.size(0.469, 0.45)
    assert not small.is_bet and small.units == 0 and small.why.startswith("No bet")
    assert bets.size(0.47, 0.45).is_bet
    assert not bets.size(0.3, 0.45).is_bet
    assert not bets.size(1.0, 1.0).is_bet


def test_size_is_quarter_kelly_with_a_cap():
    # Kelly is (0.53 - 0.50) / (1 - 0.50) = 6%. A quarter of that is 1.5% of the bankroll.
    assert bets.size(0.53, 0.50).units == pytest.approx(1.5)
    assert bets.size(0.90, 0.50).units == bets.MAX_UNITS


@pytest.mark.parametrize("bad", [-0.1, 1.1])
def test_impossible_probabilities_are_refused(bad):
    with pytest.raises(ValueError):
        bets.size(bad, 0.5)
    with pytest.raises(ValueError):
        bets.hedge(10, 20, bad, 0.5)


def test_hedges_by_hand():
    # $40 to get back $100, now 70% to win. The other side costs 32 cents per $1.
    keep, half, cover, full, sell = bets.hedge(40, 100, 0.7, 0.32, sell_value=66)
    assert (keep["worst"], keep["best"], keep["expected_profit"]) == (-40, 60, 30)
    assert (half["profit_if_original_wins"], half["profit_if_original_loses"]) == (44, -6)
    assert cover["profit_if_original_loses"] == 0
    assert full["worst"] == full["best"] == full["expected_profit"] == 28
    assert full["expected_cost_of_hedging"] == 2
    assert sell["expected_profit"] == 26 and sell["expected_cost_of_hedging"] == 4


def test_hedging_at_a_fair_price_costs_nothing():
    assert {o["expected_cost_of_hedging"] for o in bets.hedge(40, 100, 0.7, 0.3)} == {0}


def test_covering_the_stake_never_buys_more_than_a_full_hedge():
    *_, cover, full = bets.hedge(90, 100, 0.5, 0.6)
    assert cover["bet_on_other_side"] == full["bet_on_other_side"] == 60


def test_payout_must_include_the_stake():
    with pytest.raises(ValueError, match="includes the stake"):
        bets.hedge(50, 50, 0.5, 0.5)
