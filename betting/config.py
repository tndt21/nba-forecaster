from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
WAREHOUSE = ROOT / "data" / "betting.duckdb"
REPORTS = ROOT / "reports"
TRUST = REPORTS / "betting.json"
MODELS = ROOT / "models"
PRIVATE = ROOT / "private"  # open bets, never committed

# Saved forecasts live on their own git branch, called record, written by a scheduled job on GitHub.
RECORD = ROOT / "record"
RECORD_URL = "https://raw.githubusercontent.com/tndt21/nba-forecaster/record/live.json"

# A season is named by the year it ends in: 2027 is 2026-27.
FIRST_SEASON = 2003
CURRENT_SEASON = 2027
FIRST_INJURY_SEASON = 2019

DBT = ROOT / "dbt"
TEAM_IDS = DBT / "seeds" / "team_ids.csv"

# Settings are chosen on these seasons only. Each one is predicted using just the seasons before it.
VALIDATION_SEASONS = tuple(range(2019, 2025))
LAST_TRAINING_SEASON = 2024
TEST_SEASONS = (2025, 2026)
