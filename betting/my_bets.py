"""Open bets the person told us about, so they can be watched for a chance to hedge.

They live in private/, which git ignores. A copy goes to the repo's encrypted secrets, because the
job that watches prices runs on GitHub.
"""

import json
import secrets
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from betting.config import PRIVATE

REPO = "tndt21/nba-forecaster"
KEEP_HOURS = 12


def path() -> Path:
    return PRIVATE / "open_bets.json"


def load() -> list[dict]:
    """Bets whose games could still be going."""
    if not path().exists():
        return []
    oldest = datetime.now(UTC) - timedelta(hours=KEEP_HOURS)
    return [
        bet
        for bet in json.loads(path().read_text())
        if datetime.fromisoformat(bet["tipoff_at"]) > oldest
    ]


def save(open_bets: list[dict]) -> None:
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    side_file = path().with_suffix(".tmp")
    side_file.write_text(json.dumps(open_bets, indent=2) + "\n")
    side_file.chmod(0o600)
    side_file.replace(path())


def add(bet: dict) -> dict:
    bet = {"id": secrets.token_hex(3), "saved_at": datetime.now(UTC).isoformat()} | bet
    save([*load(), bet])
    return bet


def remove(bet_id: str) -> dict:
    open_bets = load()
    found = next((bet for bet in open_bets if bet["id"] == bet_id), None)
    if found is None:
        raise ValueError(f"There's no open bet with the id '{bet_id}'.")
    save([bet for bet in open_bets if bet is not found])
    return found


def gh(*command: str, value: str | None = None) -> None:
    program = shutil.which("gh") or "/opt/homebrew/bin/gh"
    subprocess.run(
        [program, *command, "--repo", REPO],
        input=value, text=True, capture_output=True, check=True, timeout=60,
    )  # fmt: skip


def sync() -> str | None:
    """Hand the open bets to the watcher and start it. Returns what went wrong, if anything."""
    try:
        # Through stdin, so the bets never show up in a list of running programs.
        gh("secret", "set", "OPEN_BETS", value=json.dumps(load()))
        gh("workflow", "run", "alerts.yml", "--ref", "main")
    except (OSError, subprocess.SubprocessError) as error:
        return (
            "Saved on this laptop, but the watcher on GitHub didn't get it "
            f"({type(error).__name__}), so no alerts for this change yet."
        )
    return None
