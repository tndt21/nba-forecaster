"""Download NBA game-winner prices from Kalshi's public API. No key needed.

These are prices people could really trade at: `bid` is what you could sell a home win for and
`ask` is what you could buy it for. For games that have started we keep the last quote before the
scheduled tipoff. For games still to come we keep the current quote.
"""

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from betting.config import RAW, TEAM_IDS

API = "https://api.elections.kalshi.com/trade-api/v2"
SERIES = "KXNBAGAME"
LOOKBACK = timedelta(hours=3)
FIRST_SEASON = 2025
# Measured in December 2026: 5 requests a second pass, 10 get half of them refused.
REQUESTS_PER_SECOND = 4.5
SAVE_EVERY = 200
MIN_CONTRACTS = 50
COLUMNS = [
    "ticker", "season", "game_date", "home_abbr", "away_abbr", "tipoff_at",
    "quoted_at", "is_final_quote", "bid", "ask", "result",
]  # fmt: skip


_lock = threading.Lock()
_next_start = 0.0


def wait_turn() -> None:
    """Space requests out across all threads."""
    global _next_start
    with _lock:
        now = time.monotonic()
        start = max(now, _next_start)
        _next_start = start + 1 / REQUESTS_PER_SECOND
    time.sleep(start - now)


def get(path: str, attempts: int = 7, **params) -> dict:
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(attempts):
        wait_turn()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "betting"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except (OSError, urllib.error.URLError) as error:
            code = getattr(error, "code", None)
            retryable = code is None or code == 429 or code >= 500
            if not retryable or attempt == attempts - 1:
                raise RuntimeError(f"{url}: {error}") from error
            time.sleep(2**attempt / 2)
    raise AssertionError("unreachable")


def markets() -> dict[str, dict]:
    """Every NBA game market by ticker. Old ones live behind a separate address."""
    found = {}
    for path in ("historical/markets", "markets"):
        cursor = ""
        while True:
            page = get(path, series_ticker=SERIES, limit=1000, cursor=cursor)
            for market in page["markets"]:
                found[market["ticker"]] = market | {"is_archived": path.startswith("historical")}
            cursor = page.get("cursor")
            if not cursor or not page["markets"]:
                break
    return found


def live_quotes() -> dict[tuple[str, str, str], dict]:
    """Prices right now by (date, away, home), from the best offers on either team's market."""
    sides: dict[tuple, dict] = {}
    for market in get("markets", series_ticker=SERIES, limit=1000, status="open")["markets"]:
        if parsed := parse_ticker(market["ticker"]):
            *game, side = parsed
            sides.setdefault(tuple(game), {})[side] = market
    quotes = {}
    for (day, away, home), market in sides.items():
        if home in market and away in market:
            quote = combine(market[home], market[away])
            if quote:
                quotes[day, away, home] = quote
    return quotes


def best_offer(*offers: tuple[float, str]) -> tuple[float, float]:
    """The lowest price with a real amount for sale, and how many contracts that is."""
    amounts: dict[float, float] = {}
    for price, contracts in offers:
        price = round(price, 4)
        amounts[price] = amounts.get(price, 0) + float(contracts)
    # A leftover fraction of a contract is not a price anyone can bet at.
    usable = [price for price, contracts in amounts.items() if contracts >= MIN_CONTRACTS]
    price = min(usable or amounts)
    return price, amounts[price]


def combine(home: dict, away: dict) -> dict | None:
    """Each team has its own market, and betting against one is the same as betting on the other.

    So the price of the home team is the cheaper of the two ways to buy it.
    """
    home_bid, home_ask = float(home["yes_bid_dollars"]), float(home["yes_ask_dollars"])
    away_bid, away_ask = float(away["yes_bid_dollars"]), float(away["yes_ask_dollars"])
    if not (0 < home_bid < home_ask < 1 and 0 < away_bid < away_ask < 1):
        return None
    buy_home = best_offer(
        (home_ask, home["yes_ask_size_fp"]), (1 - away_bid, away["yes_bid_size_fp"])
    )
    buy_away = best_offer(
        (away_ask, away["yes_ask_size_fp"]), (1 - home_bid, home["yes_bid_size_fp"])
    )
    return {
        "home_price": round(buy_home[0], 4),
        "away_price": round(buy_away[0], 4),
        "home_available": buy_home[1],
        "away_available": buy_away[1],
        "home_prob": round((buy_home[0] + 1 - buy_away[0]) / 2, 4),
        "spread": round(buy_home[0] + buy_away[0] - 1, 4),
    }


def parse_ticker(ticker: str) -> tuple[str, str, str, str] | None:
    """KXNBAGAME-26DEC27MINGSW-MIN -> date, away, home, and the team this market pays out on."""
    match = re.fullmatch(
        rf"{SERIES}-(\d\d[A-Z]{{3}}\d\d)([A-Z]{{3}})([A-Z]{{3}})-([A-Z]{{3}})", ticker
    )
    if not match:
        return None
    day, away, home, side = match.groups()
    return datetime.strptime(day, "%y%b%d").date().isoformat(), away, home, side


def last_quote(candles: list[dict], tipoff_ts: int) -> dict | None:
    """The newest bid and ask from a minute that ended by tipoff."""

    def price(candle: dict, side: str) -> float | None:
        # The archive says "close", the live endpoint says "close_dollars".
        quote = candle.get(side) or {}
        value = quote.get("close_dollars", quote.get("close"))
        return None if value is None else float(value)

    for candle in sorted(candles, key=lambda c: c["end_period_ts"], reverse=True):
        bid, ask = price(candle, "yes_bid"), price(candle, "yes_ask")
        if candle["end_period_ts"] <= tipoff_ts and bid and ask and bid < ask < 1:
            return {"quoted_at": candle["end_period_ts"], "bid": bid, "ask": ask}
    return None


def quote_before_tipoff(market: dict, tipoff: datetime) -> dict | None:
    ticker = market["ticker"]
    path = "historical/markets" if market["is_archived"] else f"series/{SERIES}/markets"
    end = int(tipoff.timestamp())
    page = get(
        f"{path}/{ticker}/candlesticks",
        start_ts=end - int(LOOKBACK.total_seconds()),
        end_ts=end,
        period_interval=1,
    )
    return last_quote(page.get("candlesticks", []), end)


def schedule(raw: Path) -> pd.DataFrame:
    return duckdb.connect().execute(
        """
        select s.season, cast(s.game_date as varchar) as game_date,
               epoch(s.game_date_time) as tipoff,
               h.abbreviation as home_abbr, a.abbreviation as away_abbr
        from read_parquet($files, union_by_name = true) s
        join read_csv($teams) h on h.espn_team_id = s.home_id
        join read_csv($teams) a on a.espn_team_id = s.away_id
        where s.season >= $first and s.status_type_name <> 'STATUS_POSTPONED'
        """,
        {
            "files": str(raw / "schedule" / "????.parquet"),
            "teams": str(TEAM_IDS),
            "first": FIRST_SEASON,
        },
    ).df()  # fmt: skip


def save(folder: Path, rows: list[dict]) -> None:
    """Written as it goes, so a dropped connection never costs the whole download."""
    table = pd.DataFrame(rows, columns=COLUMNS).sort_values(["tipoff_at", "ticker"])
    for season, part in table.groupby("season"):
        path = folder / f"{season}.csv"
        side_file = path.with_suffix(".tmp")
        part.to_csv(side_file, index=False)
        side_file.replace(path)


def main(raw: Path = RAW) -> None:
    folder = raw / "kalshi"
    folder.mkdir(parents=True, exist_ok=True)
    kept = [pd.read_csv(path) for path in sorted(folder.glob("????.csv"))]
    done = {r["ticker"]: r for f in kept for r in f.to_dict("records") if r["is_final_quote"]}

    games = {
        (g.game_date, g.away_abbr, g.home_abbr): g for g in schedule(raw).itertuples(index=False)
    }
    now = datetime.now(UTC)
    rows, todo, unknown = list(done.values()), [], []
    for ticker, market in markets().items():
        parsed = parse_ticker(ticker)
        if parsed is None or parsed[:3] not in games:
            unknown.append(ticker)
            continue
        game_date, away, home, side = parsed
        if side != home or ticker in done:
            continue
        game = games[parsed[:3]]
        tipoff = datetime.fromtimestamp(game.tipoff, UTC)
        row = {
            "ticker": ticker, "season": game.season, "game_date": game_date,
            "home_abbr": home, "away_abbr": away, "tipoff_at": tipoff.isoformat(),
            "is_final_quote": tipoff <= now, "result": market.get("result") or None,
        }  # fmt: skip
        if tipoff <= now:
            todo.append((market, tipoff, row))
            continue
        bid, ask = float(market["yes_bid_dollars"]), float(market["yes_ask_dollars"])
        if 0 < bid < ask < 1:
            rows.append(row | {"quoted_at": now.isoformat(), "bid": bid, "ask": ask})

    no_quote = 0
    save(folder, rows)
    with ThreadPoolExecutor(4) as pool:
        quotes = pool.map(lambda t: quote_before_tipoff(t[0], t[1]), todo)
        for number, ((_, _, row), quote) in enumerate(zip(todo, quotes, strict=True), 1):
            if quote is None:
                no_quote += 1
            else:
                quoted_at = datetime.fromtimestamp(quote["quoted_at"], UTC).isoformat()
                rows.append(row | quote | {"quoted_at": quoted_at})
            if number % SAVE_EVERY == 0:
                save(folder, rows)
    save(folder, rows)
    print(
        f"Kalshi: {len(todo) - no_quote} new pre-tipoff prices, {len(done)} already here, "
        f"{no_quote} without a usable quote, {len(unknown)} markets not in the schedule"
    )
    if unknown:
        print("  not in the schedule:", ", ".join(sorted(unknown)[:12]))
