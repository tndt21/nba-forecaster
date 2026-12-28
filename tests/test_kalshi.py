from betting import kalshi


def candle(end, bid, ask, old=False):
    key = "close" if old else "close_dollars"
    return {"end_period_ts": end, "yes_bid": {key: bid}, "yes_ask": {key: ask}}


def test_ticker_gives_date_teams_and_side():
    assert kalshi.parse_ticker("KXNBAGAME-26DEC27MINGSW-MIN") == ("2026-12-27", "MIN", "GSW", "MIN")
    assert kalshi.parse_ticker("KXNBAGAME-26DEC27-X") is None


def test_quotes_after_tipoff_are_ignored():
    candles = [
        candle(100, "0.50", "0.51"),
        candle(160, "0.60", "0.61"),
        candle(220, "0.99", "1.00"),
    ]
    assert kalshi.last_quote(candles, 200) == {"quoted_at": 160, "bid": 0.6, "ask": 0.61}


def test_archived_and_empty_quotes():
    assert kalshi.last_quote([candle(100, "0.50", "0.51", old=True)], 200)["bid"] == 0.5
    assert kalshi.last_quote([candle(100, "0.00", "1.00")], 200) is None
    assert kalshi.last_quote([], 200) is None


def market(bid, ask, bid_size=100, ask_size=200):
    return {
        "yes_bid_dollars": str(bid),
        "yes_ask_dollars": str(ask),
        "yes_bid_size_fp": str(bid_size),
        "yes_ask_size_fp": str(ask_size),
    }


def test_the_cheaper_of_two_ways_to_buy_a_team_is_used():
    # Betting against the away team at 1 - 0.63 beats paying 0.38 for the home team.
    quote = kalshi.combine(market(0.26, 0.38, ask_size=90), market(0.63, 0.70, bid_size=70))
    assert quote["home_price"] == 0.37 and quote["home_available"] == 70
    assert quote["away_price"] == 0.70 and quote["away_available"] == 200
    assert quote["home_prob"] == 0.335 and quote["spread"] == 0.07


def test_an_empty_market_has_no_quote():
    assert kalshi.combine(market(0, 1), market(0.4, 0.5)) is None


def test_leftover_fractions_of_a_contract_do_not_set_the_price():
    # As seen on December 28, 2026: a fifth of a contract at 77 cents, and 83,248 at 78.
    boston = market(0.76, 0.77, bid_size=45862, ask_size=0.2)
    cleveland = market(0.22, 0.23, bid_size=83248, ask_size=33)
    quote = kalshi.combine(boston, cleveland)
    assert quote["home_price"] == 0.78 and quote["home_available"] == 83248
    assert quote["away_price"] == 0.24 and quote["away_available"] == 45862


def test_equal_prices_add_up():
    assert kalshi.best_offer((0.23, "33"), (1 - 0.77, "45000")) == (0.23, 45033)
    assert kalshi.best_offer((0.40, "2"), (0.41, "3")) == (0.40, 2)
