"""Read the newest official NBA injury report straight from the NBA's website.

The daily dataset can be most of a day old by tipoff, and injury news is what moves prices. The NBA
publishes the same report as a PDF every 15 minutes.
"""

import csv
import io
import re
import urllib.request
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pdfplumber

from betting.config import CURRENT_SEASON, RAW, TEAM_IDS

SEASON = f"{CURRENT_SEASON - 1}-{CURRENT_SEASON % 100}"
PAGE = f"https://official.nba.com/nba-injury-report-{SEASON}-season/"
LINK = re.compile(r"https://[^\"']*/Injury-Report_(\d{4}-\d\d-\d\d_\d\d_\d\d[AP]M)\.pdf")
HEADERS = ["GameDate", "GameTime", "Matchup", "Team", "PlayerName", "CurrentStatus", "Reason"]
STATUSES = {"Out", "Doubtful", "Questionable", "Probable", "Available"}
COLUMNS = [
    "season", "report_datetime", "game_date", "home_team_abbr", "away_team_abbr", "team_id",
    "report_player_name", "current_status", "reason",
]  # fmt: skip


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "betting"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def newest_link(page: str) -> tuple[datetime, str]:
    """The report time is New York time, like the rest of the report."""
    found = [
        (datetime.strptime(match[1], "%Y-%m-%d_%I_%M%p"), match[0]) for match in LINK.finditer(page)
    ]
    if not found:
        raise ValueError("no injury reports linked on the NBA page")
    return max(found)


def squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def team_ids() -> dict[str, str]:
    with TEAM_IDS.open() as file:
        return {
            squash(row[name]): row["nba_team_id"]
            for row in csv.DictReader(file)
            for name in ("team_name", "odds_team_name")
        }


def lines(pdf: bytes) -> list[dict[str, str]]:
    """Each printed line as {column: text}, using where the words sit under the headers."""
    out, starts = [], None
    with pdfplumber.open(io.BytesIO(pdf)) as report:
        for page in report.pages:
            rows = defaultdict(list)
            for word in page.extract_words(x_tolerance=1):
                rows[round(word["top"])].append(word)
            for top in sorted(rows):
                words = sorted(rows[top], key=lambda w: w["x0"])
                text = squash("".join(w["text"] for w in words))
                if text == "".join(HEADERS):
                    starts = column_starts(words)
                    continue
                if starts is None or text.startswith(("InjuryReport:", "Page")):
                    continue
                line = defaultdict(list)
                for word in words:
                    column = [name for name in HEADERS if starts[name] <= word["x0"] + 3][-1]
                    line[column].append(word["text"])
                out.append({name: " ".join(parts) for name, parts in line.items()})
    if starts is None:
        raise ValueError("the injury report has no header row")
    return out


def column_starts(words: list[dict]) -> dict[str, float]:
    starts, names, built = {}, iter(HEADERS), ""
    name = next(names)
    for word in words:
        if not built:
            starts[name] = word["x0"]
        built += squash(word["text"])
        if built == name:
            built, name = "", next(names, "")
    return starts


def parse(pdf: bytes, reported: datetime) -> list[dict]:
    """One row per player, or one per team that hasn't sent its list. Stops on anything odd."""
    teams, rows = team_ids(), []
    date = away = home = team = None
    for line in lines(pdf):
        if "GameDate" in line:
            date = datetime.strptime(line["GameDate"], "%m/%d/%Y").date().isoformat()
        if "Matchup" in line:
            away, home = squash(line["Matchup"]).split("@")
        if "Team" in line:
            team = teams[squash(line["Team"])]
        reason = line.get("Reason", "")
        waiting = squash(reason) == "NOTYETSUBMITTED"
        if not waiting and "PlayerName" not in line:
            continue  # a wrapped line of an earlier reason
        status = line.get("CurrentStatus")
        if not waiting and status not in STATUSES:
            raise ValueError(f"unexpected injury status: {line}")
        rows.append(
            {
                "season": CURRENT_SEASON,
                "report_datetime": reported.isoformat(sep=" "),
                "game_date": date,
                "home_team_abbr": home,
                "away_team_abbr": away,
                "team_id": team,
                "report_player_name": None if waiting else line["PlayerName"],
                "current_status": None if waiting else status,
                "reason": "NOT YET SUBMITTED" if waiting else reason,
            }
        )
    return rows


def save(rows: list[dict], raw: Path) -> None:
    folder = raw / "injury_live"
    folder.mkdir(parents=True, exist_ok=True)
    side_file = folder / "live.tmp"
    with side_file.open("w", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    side_file.replace(folder / f"{CURRENT_SEASON}.csv")


def main(raw: Path = RAW) -> None:
    """Never stops the pipeline: without this, the daily dataset still works, just older."""
    try:
        reported, url = newest_link(get(PAGE).decode("utf-8", "replace"))
        rows = parse(get(url), reported)
    except Exception as error:
        print(f"Live injury report: not available ({error})")
        if not (raw / "injury_live" / f"{CURRENT_SEASON}.csv").exists():
            save([], raw)
        return
    save(rows, raw)
    print(f"Live injury report: {len(rows)} rows from {reported:%b %-d, %-I:%M %p} New York time")
