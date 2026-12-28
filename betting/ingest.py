"""Download the raw files. Finished seasons are fetched once; the current one is refreshed."""

import os
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from betting.config import CURRENT_SEASON, FIRST_INJURY_SEASON, FIRST_SEASON, RAW

SDV = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download"
ODDS = "https://raw.githubusercontent.com/minmaxxxer/nba-nfl-historical-odds"
# Pinned to one commit, so the benchmark can't change without us noticing.
ODDS_COMMIT = "4be31600583cb717ce25f996690e37a0d51777c8"
ODDS_LIVE = "https://huggingface.co/datasets/minmaxxxer/nba-odds-2026-27/resolve/main"


@dataclass(frozen=True)
class Source:
    url: str
    path: Path
    refresh: bool


def sources(raw: Path = RAW) -> list[Source]:
    tables = [
        ("espn_nba_schedules", "nba_schedule", "schedule", FIRST_SEASON),
        ("espn_nba_team_boxscores", "team_box", "team_box", FIRST_SEASON),
        ("espn_nba_player_boxscores", "player_box", "player_box", FIRST_SEASON),
        ("nba_stats_injury_report", "injury_report", "injury_report", FIRST_INJURY_SEASON),
        ("nba_crosswalk", "nba_player_crosswalk", "player_crosswalk", FIRST_INJURY_SEASON),
    ]
    out = [
        Source(
            f"{SDV}/{release}/{prefix}_{season}.parquet",
            raw / folder / f"{season}.parquet",
            season == CURRENT_SEASON,
        )
        for release, prefix, folder, first in tables
        for season in range(first, CURRENT_SEASON + 1)
    ]
    out += [
        Source(
            f"{ODDS}/{ODDS_COMMIT}/data/nba_{label}_closing_lines_ats.csv",
            raw / "odds" / f"{season}.csv",
            False,
        )
        for season, label in ((2025, "2024_25"), (2026, "2025_26"))
    ]
    out.append(Source(f"{ODDS_LIVE}/nba_2026_27_odds.csv", raw / "odds" / "2027.csv", True))
    return out


def looks_complete(path: Path) -> bool:
    if path.stat().st_size == 0:
        return False
    if path.suffix != ".parquet":
        return path.read_bytes()[:8] == b"game_id,"
    with path.open("rb") as f:
        head = f.read(4)
        f.seek(-4, os.SEEK_END)
        return head == b"PAR1" == f.read(4)


def fetch(source: Source, attempts: int = 4) -> str:
    """Write to a side file first, so a dropped connection never replaces good data."""
    if source.path.exists() and not source.refresh:
        return "kept"
    source.path.parent.mkdir(parents=True, exist_ok=True)
    part = source.path.with_name(source.path.stem + ".part" + source.path.suffix)
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(source.url, headers={"User-Agent": "betting"})
            with urllib.request.urlopen(request, timeout=60) as response:
                part.write_bytes(response.read())
            if not looks_complete(part):
                raise OSError("incomplete file")
            part.replace(source.path)
            return "downloaded"
        except (OSError, urllib.error.URLError) as error:
            part.unlink(missing_ok=True)
            missing = isinstance(error, urllib.error.HTTPError) and error.code == 404
            if missing or attempt == attempts - 1:
                raise RuntimeError(f"{source.url}: {error}") from error
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def main(refresh_all: bool = False) -> None:
    todo = [replace(s, refresh=s.refresh or refresh_all) for s in sources()]
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(fetch, todo))
    print(f"{results.count('downloaded')} downloaded, {results.count('kept')} already here")
