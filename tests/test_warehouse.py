from betting import warehouse


def test_every_game_gets_one_feature_row_even_before_it_is_played(built):
    counts = warehouse.query(
        "select status, count(*) as games, count(home_won) as answers, "
        "count(home_net_rating_30) as form from features.game_features group by 1 order by 1",
        built,
    )
    final, scheduled = counts.to_dict("records")
    assert final["games"] == final["answers"] == 10 * 40 * 4 - 8
    assert scheduled == {"status": "scheduled", "games": 8, "answers": 0, "form": 8}


def test_consensus_odds_are_never_called_tradable(built):
    odds = warehouse.query(
        "select venue, bool_or(is_tradable_price) as tradable, count(bid) as bids "
        "from marts.fct_odds group by 1 order by 1",
        built,
    ).to_dict("records")
    assert odds[0] == {"venue": "consensus", "tradable": False, "bids": 0}
    assert odds[1]["venue"] == "kalshi" and odds[1]["tradable"] and odds[1]["bids"] > 0


def test_players_are_matched_by_nba_id_or_by_name_and_team(built):
    """The daily report has ids. The live one only has names."""
    methods = warehouse.query(
        "select match_method, count(distinct player_key) as players "
        "from marts.bridge_injury_player group by 1 order by 1",
        built,
    )
    assert methods.to_dict("records") == [
        {"match_method": "name_and_team", "players": 4},
        {"match_method": "nba_id", "players": 8},
    ]


def test_name_key_ignores_order_accents_and_suffixes(built, tmp_path):
    import duckdb

    macro = (warehouse.DBT / "macros" / "keys.sql").read_text()
    body = macro.split("macro name_key(name) -%}")[1].split("{%- endmacro")[0]
    names = {
        "Dončić, Luka": "lukadoncic",
        "Luka Doncic": "lukadoncic",
        "Porter Jr., Michael": "michaelporter",
        "Udeh, Jr., Ernest": "ernestudeh",
        "Robert Williams III": "robertwilliams",
        "Gilgeous-Alexander, Shai": "shaigilgeousalexander",
        "Ivey, Jaden": "jadenivey",
    }
    con = duckdb.connect()
    for name, key in names.items():
        sql = body.replace("{{ name }}", "$name")
        assert con.execute(f"select {sql}", {"name": name}).fetchall()[0][0] == key
