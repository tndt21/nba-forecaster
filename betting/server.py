"""Hands the betting tools to Claude Code over MCP. Claude Code starts it through .mcp.json."""

from functools import wraps
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError as ReportedError
from mcp.types import ToolAnnotations
from pydantic import Field

from betting import tools

INSTRUCTIONS = """\
NBA win forecasts, injuries, Kalshi prices, bet sizing and hedging for the person you're talking to.

- Take every number from these tools. Don't do betting math yourself or fill gaps from memory.
- Start with `games` for questions like "any good picks tonight?". If a warning says data is old or
  results are missing, call `refresh_data` once, then ask again.
- Give the decision the tool returns. "No bet" is the usual answer and a good one. Never turn a
  likely winner into a bet: a favorite can be the likely winner and still cost too much.
- "likely winner" is a forecast. "Bet" means the price is also good enough. Keep the two apart.
- Repeat any warnings that affect the answer, such as a missing injury list.
- The model has not beaten the betting market. If asked how good it is, call `track_record`.
- When they say they placed a bet, use `save_bet` so it gets watched. Ask for the stake or payout if
  either is missing. When they sell or hedge it, use `remove_bet`.
- This is analysis only. You can't place bets. Never promise profit or suggest chasing losses.
  Betting is only for people of legal age where it is allowed.
- Use plain words and keep it short.
"""

server = MCPServer(name="betting", instructions=INSTRUCTIONS, log_level="WARNING")

Day = Annotated[
    str | None, Field(description="Game date in New York as YYYY-MM-DD. Leave out for today.")
]
Team = Annotated[str, Field(description="Team name or code, like Lakers or LAL.")]
Chance = Annotated[float, Field(ge=0, le=1, description="Chance of winning from 0 to 1.")]
Price = Annotated[
    float | None, Field(gt=0, lt=1, description="Kalshi price in dollars, like 0.42.")
]
American = Annotated[
    float | None, Field(description="Sportsbook odds in American form, like 150 or -120.")
]


def tool(description: str, reads_only: bool = True, uses_internet: bool = False):
    """Register a function as a tool, turning problems the person can fix into plain messages."""

    def register(function):
        @wraps(function)
        def safe(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except (tools.ToolError, ValueError) as error:
                raise ReportedError(str(error)) from error

        hints = ToolAnnotations(
            read_only_hint=reads_only, destructive_hint=False, open_world_hint=uses_internet
        )
        return server.tool(description=description, annotations=hints)(safe)

    return register


@tool(
    "Every NBA game on a date: forecast, Kalshi price, and a bet or no-bet decision with units. "
    "Use this for picks.",
    uses_internet=True,
)
def games(day: Day = None) -> dict:
    return tools.slate(day)


@tool(
    "One game in depth: why the forecast leans the way it does, form, rest and who may miss it.",
    uses_internet=True,
)
def game_details(team: Team, day: Day = None) -> dict:
    return tools.game_details(team, day)


@tool(
    "How many units to bet for a chance of winning and a price. Give a Kalshi price or American "
    "odds. The chance can be the person's own opinion, but say so if it is."
)
def size_bet(
    win_probability: Chance,
    price: Price = None,
    american_odds: American = None,
    bankroll: Annotated[
        float | None, Field(gt=0, description="Money set aside for betting, to get dollars.")
    ] = None,
) -> dict:
    return tools.size_bet(win_probability, price, american_odds, bankroll)


@tool(
    "Compare keeping, hedging or selling an open bet: result if it wins, if it loses, worst, best "
    "and expected profit. Uses Kalshi's current price unless another is given.",
    uses_internet=True,
)
def compare_hedges(
    team: Annotated[str, Field(description="The team the open bet is on.")],
    stake: Annotated[float, Field(gt=0, description="Dollars paid for the bet, fees included.")],
    payout: Annotated[
        float, Field(gt=0, description="Dollars that come back if it wins, stake included.")
    ],
    day: Day = None,
    venue: Annotated[
        str, Field(description="Where the bet was made: kalshi (can be sold) or sportsbook.")
    ] = "kalshi",
    win_probability: Annotated[
        float | None, Field(ge=0, le=1, description="Leave out to use the current estimate.")
    ] = None,
    other_side_price: Price = None,
    other_side_american_odds: American = None,
) -> dict:
    return tools.compare_hedges(
        team, stake, payout, day, venue, win_probability, other_side_price, other_side_american_odds
    )


@tool(
    "Remember a bet the person says they already placed, and send a phone alert when they could "
    "lock in at least half of its full profit. This does not place a bet.",
    reads_only=False,
    uses_internet=True,
)
def save_bet(
    team: Annotated[str, Field(description="The team the bet is on.")],
    stake: Annotated[float, Field(gt=0, description="Dollars paid for the bet, fees included.")],
    payout: Annotated[
        float, Field(gt=0, description="Dollars that come back if it wins, stake included.")
    ],
    day: Day = None,
    venue: Annotated[
        str, Field(description="Where it was placed: kalshi or sportsbook.")
    ] = "kalshi",
) -> dict:
    return tools.save_bet(team, stake, payout, day, venue)


@tool("The bets being watched for a chance to hedge.")
def open_bets() -> dict:
    return tools.open_bets()


@tool(
    "Stop watching a bet, for example once it's sold or hedged. Get the id from `open_bets`.",
    reads_only=False,
    uses_internet=True,
)
def remove_bet(bet_id: str) -> dict:
    return tools.remove_bet(bet_id)


@tool(
    "How good the forecasts are: seasons the model never trained on, whether betting on them paid, "
    "and the live record of forecasts saved before tipoff.",
    uses_internet=True,
)
def track_record() -> dict:
    return tools.track_record()


@tool(
    "Read-only DuckDB SQL for questions the other tools don't cover. Main tables: marts.fct_game, "
    "marts.fct_team_game, marts.fct_player_game, marts.dim_team, marts.dim_player, marts.fct_odds, "
    "marts.fct_injury_report, features.game_features. Look up columns in "
    "information_schema.columns first. Seasons are named by the year they end."
)
def run_sql(sql: str) -> dict:
    return tools.run_sql(sql)


@tool(
    "Download the newest results, injury report and prices, and rebuild. Takes under a minute.",
    reads_only=False,
    uses_internet=True,
)
def refresh_data() -> dict:
    return tools.refresh_data()


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
