"""Team ratings built from the players expected to play. It runs game by game in order, like Elo."""

from betting import roster


def model(dbt, session):
    dbt.config(materialized="table")
    return roster.run(
        dbt.ref("fct_game").df(),
        dbt.ref("fct_player_game").df(),
        dbt.ref("int_injury_pregame").df(),
    )
