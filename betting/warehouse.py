"""Build the DuckDB warehouse from the raw files with dbt."""

import os
import subprocess
import sys
from pathlib import Path

import duckdb

from betting.config import DBT, RAW, WAREHOUSE


def dbt(*command: str, raw: Path = RAW, warehouse: Path = WAREHOUSE) -> None:
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    target = warehouse.parent / "dbt_target"
    # A separate process, because dbt holds the database open until its process ends.
    done = subprocess.run(
        [
            str(Path(sys.executable).with_name("dbt")),
            *command,
            "--project-dir", str(DBT),
            "--profiles-dir", str(DBT),
            "--target-path", str(target),
            "--log-path", str(target / "logs"),
        ],
        env=os.environ | {"BETTING_RAW": str(raw), "BETTING_WAREHOUSE": str(warehouse)},
    )  # fmt: skip
    if done.returncode:
        raise SystemExit(f"dbt {command[0]} failed")


def build(raw: Path = RAW, warehouse: Path = WAREHOUSE) -> None:
    """Every table, then every data test."""
    dbt("build", raw=raw, warehouse=warehouse)


def query(sql: str, warehouse: Path = WAREHOUSE):
    with duckdb.connect(str(warehouse), read_only=True) as con:
        con.execute("set TimeZone = 'UTC'")
        return con.execute(sql).df()
