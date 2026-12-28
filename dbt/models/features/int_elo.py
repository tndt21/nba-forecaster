"""Elo ratings before each game. It runs game by game in order, which SQL does badly."""

from betting import elo


def model(dbt, session):
    dbt.config(materialized="table")
    return elo.run(dbt.ref("fct_game").df())
