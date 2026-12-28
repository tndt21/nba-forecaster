import csv
from datetime import datetime

import pytest

from betting import injuries

X = dict(zip(injuries.HEADERS, (20, 100, 180, 260, 400, 560, 660), strict=True))
HEADER = {
    "GameDate": "Game Date", "GameTime": "Game Time", "Matchup": "Matchup", "Team": "Team",
    "PlayerName": "Player Name", "CurrentStatus": "Current Status", "Reason": "Reason",
}  # fmt: skip
REPORTED = datetime(2026, 12, 28, 17, 0)


class FakePage:
    def __init__(self, rows):
        self.rows = rows

    def extract_words(self, **_):
        words = []
        for number, row in enumerate(self.rows):
            for column, text in row.items():
                for place, word in enumerate(text.split()):
                    words.append(
                        {"text": word, "x0": X[column] + 8 * place, "top": 30 + 12 * number}
                    )
        return words


def read(monkeypatch, *pages):
    class FakePdf:
        def __enter__(self):
            self.pages = [FakePage(rows) for rows in pages]
            return self

        def __exit__(self, *_):
            pass

    monkeypatch.setattr(injuries.pdfplumber, "open", lambda _: FakePdf())
    return injuries.parse(b"", REPORTED)


FIRST = {
    "GameDate": "12/28/2026", "GameTime": "08:00 (ET)", "Matchup": "CLE@BOS",
    "Team": "Cleveland Cavaliers", "PlayerName": "Tyson, Jaylon", "CurrentStatus": "Out",
    "Reason": "Injury/Illness - Left Toe;",
}  # fmt: skip


def test_rows_carry_the_game_and_team_down_and_across_pages(monkeypatch):
    rows = read(
        monkeypatch,
        [
            HEADER,
            FIRST,
            {"Reason": "Sprain"},
            {"PlayerName": "Omier, Norchad", "CurrentStatus": "Questionable", "Reason": "G League"},
        ],
        [
            {"Team": "Boston Celtics", "Reason": "NOT YET SUBMITTED"},
        ],
    )
    assert [r["report_player_name"] for r in rows] == ["Tyson, Jaylon", "Omier, Norchad", None]
    assert [r["current_status"] for r in rows] == ["Out", "Questionable", None]
    assert {r["game_date"] for r in rows} == {"2026-12-28"}
    assert {(r["away_team_abbr"], r["home_team_abbr"]) for r in rows} == {("CLE", "BOS")}
    assert [r["team_id"] for r in rows] == ["1610612739", "1610612739", "1610612738"]
    assert rows[2]["reason"] == "NOT YET SUBMITTED"


def test_an_unknown_status_stops_instead_of_guessing(monkeypatch):
    with pytest.raises(ValueError, match="unexpected injury status"):
        read(monkeypatch, [HEADER, FIRST | {"CurrentStatus": "Maybe"}])


def test_newest_report_is_chosen_by_time_not_by_order():
    link = 'href="https://x.com/injury/Injury-Report_{}.pdf"'
    page = " ".join(
        link.format(t) for t in ("2026-12-28_12_00AM", "2026-12-28_05_00PM", "2026-12-28_09_45AM")
    )
    assert injuries.newest_link(page)[0] == REPORTED


def test_a_failed_download_keeps_the_last_report(monkeypatch, tmp_path, capsys):
    def fail(_):
        raise OSError("offline")

    monkeypatch.setattr(injuries, "get", fail)
    injuries.main(tmp_path)
    path = tmp_path / "injury_live" / f"{injuries.CURRENT_SEASON}.csv"
    assert list(csv.reader(path.open())) == [injuries.COLUMNS]
    injuries.save([dict.fromkeys(injuries.COLUMNS, "x")], tmp_path)
    injuries.main(tmp_path)
    assert len(path.read_text().splitlines()) == 2
    assert "not available" in capsys.readouterr().out
