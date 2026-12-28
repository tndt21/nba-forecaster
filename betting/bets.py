"""The betting math. Plain functions with no data or AI in them, so they can be checked by hand.

Prices are what $1 of payout costs. A 40-cent Kalshi contract and +150 at a sportsbook are both a
price of 0.40: you win if the team wins more than 40% of the time.
"""

from dataclasses import dataclass
from math import exp

from betting.evaluate import logit

UNIT = 0.01  # one unit is 1% of the money set aside for betting
KELLY_SHARE = 0.25  # full Kelly assumes the probability is exactly right, and it never is
MAX_UNITS = 2.0
MIN_EDGE = 0.02  # cents of expected profit per $1 of payout, after fees

KALSHI_FEE = 0.07


def kalshi_fee(price: float) -> float:
    """Fee per $1 contract for taking a price that's on offer."""
    return KALSHI_FEE * price * (1 - price)


def cost(price: float, venue: str = "kalshi") -> float:
    """Price plus fee. A sportsbook's cut is already inside its price."""
    if not 0 < price < 1:
        raise ValueError("a price must be between 0 and 1")
    if venue not in ("kalshi", "sportsbook"):
        raise ValueError("venue must be 'kalshi' or 'sportsbook'")
    return price + (kalshi_fee(price) if venue == "kalshi" else 0)


def price_from_american(odds: float) -> float:
    if abs(odds) < 100:
        raise ValueError("American odds are +100 or higher, or -100 or lower")
    return 100 / (odds + 100) if odds > 0 else -odds / (-odds + 100)


def blend(model: float, market: float, trust: float) -> float:
    """Start from the market's probability and move `trust` of the way toward the model's."""
    z = (1 - trust) * float(logit(market)) + trust * float(logit(model))
    return 1 / (1 + exp(-z))


@dataclass(frozen=True)
class Size:
    is_bet: bool
    units: float
    edge: float
    profit_per_dollar: float
    break_even: float
    why: str


def size(prob: float, all_in: float) -> Size:
    """How many units to bet, given the chance of winning and the full cost of $1 of payout."""
    if not 0 <= prob <= 1:
        raise ValueError("a probability must be between 0 and 1")
    if all_in <= 0:
        raise ValueError("the cost must be above 0")
    edge = round(prob - all_in, 6)  # so 0.47 - 0.45 is exactly the 0.02 it looks like
    units = 0.0
    if edge < MIN_EDGE or all_in >= 1:
        why = (
            f"No bet: expected profit is {100 * edge:+.1f} cents per $1 of payout, "
            f"and the minimum is {100 * MIN_EDGE:+.1f}."
        )
    else:
        kelly = edge / (1 - all_in)
        units = min(MAX_UNITS, round(KELLY_SHARE * kelly / UNIT, 2))
        why = f"Quarter Kelly, capped at {MAX_UNITS:g} units."
    return Size(units > 0, units, round(edge, 4), round(edge / all_in, 4), round(all_in, 4), why)


def hedge(
    stake: float, payout: float, prob: float, other_side: float, sell_value: float | None = None
) -> list[dict]:
    """Ways to handle an open bet, side by side.

    stake: what was paid. payout: what comes back if it wins, stake included. prob: the chance it
    wins. other_side: full cost of $1 of payout on the opponent. sell_value: dollars from selling
    the bet now, after fees, if the venue allows it.
    """
    if stake <= 0 or payout <= stake:
        raise ValueError("payout includes the stake, so it must be bigger than the stake")
    if not 0 < other_side < 1:
        raise ValueError("the other side's cost must be between 0 and 1")
    if not 0 <= prob <= 1:
        raise ValueError("a probability must be between 0 and 1")

    def option(name: str, contracts: float) -> dict:
        spend = contracts * other_side
        wins, loses = payout - stake - spend, contracts - stake - spend
        return {
            "option": name,
            "bet_on_other_side": round(spend, 2),
            "profit_if_original_wins": round(wins, 2),
            "profit_if_original_loses": round(loses, 2),
            "worst": round(min(wins, loses), 2),
            "best": round(max(wins, loses), 2),
            "expected_profit": round(prob * wins + (1 - prob) * loses, 2),
        }

    # Enough on the other side to get the stake back if the bet loses. Never more than a full hedge.
    cover = min(stake / (1 - other_side), payout)
    options = [
        option("keep it, no hedge", 0),
        option("half hedge", payout / 2),
        option("cover the stake", cover),
        option("full hedge, same result either way", payout),
    ]
    if sell_value is not None:
        result = round(sell_value - stake, 2)
        options.append(
            {
                "option": "sell it now",
                "bet_on_other_side": 0.0,
                "profit_if_original_wins": result,
                "profit_if_original_loses": result,
                "worst": result,
                "best": result,
                "expected_profit": result,
            }
        )
    keep = options[0]["expected_profit"]
    for row in options:
        row.update({k: v + 0.0 for k, v in row.items() if k != "option"})  # turns -0.0 into 0.0
        row["expected_cost_of_hedging"] = round(keep - row["expected_profit"], 2)
    return options
