# NBA Forecaster

This project predicts who will win NBA games and checks the predictions against betting odds. It
covers every season since 2002-03 and updates with the current one. It also gives Claude a set of
tools, so you can ask "any good picks tonight?" and get an answer worked out by tested code.

## How good is it?

Tested on 2,629 games from 2024-25 and 2025-26. The model never saw either season while it was
being trained or tuned.

| | Right pick | Brier | Log loss |
|---|---:|---:|---:|
| Always pick home | 55.0% | 0.2476 | 0.6884 |
| Elo ratings | 67.1% | 0.2091 | 0.6056 |
| Gradient boosting | 68.5% | 0.2026 | 0.5903 |
| **Logistic regression (main model)** | **68.8%** | **0.2012** | **0.5864** |
| Opening odds | 67.8% | 0.2034 | 0.5913 |
| Closing odds | 68.8% | 0.1989 | 0.5806 |

Brier and log loss measure how good the percentages are, not just the picks. Lower is better.

- **It beats Elo.** The log loss gap is 0.019, with a 95% range of 0.012 to 0.026.
- **It's about level with the opening odds.** The gap is too small to call. The model also uses
  injury news from right before tipoff, which the opening odds didn't have.
- **It loses to the closing odds.** The gap is 0.006, with a 95% range of 0.002 to 0.010. So these
  results are not evidence that betting with this model makes money.
- **Betting on it would have lost.** See [Would it make money?](#would-it-make-money)

**Version 2 rates players, not just teams.** Version 1 judged teams by past games, so it couldn't
see summer trades and started seasons slowly. Version 2 gives every player a rating that follows them
from team to team. It was designed on 2018-19 to 2023-24, where it was better in all six seasons.

| Log loss | Version 1 | Version 2 | Closing odds |
|---|---:|---:|---:|
| 2024-25 and 2025-26 (2,629 games) | 0.5886 | 0.5864 | 0.5806 |
| 2026-27 so far (478 games) | 0.6353 | 0.6232 | 0.6077 |
| October 2026 only (88 games) | 0.6384 | 0.5867 | 0.5647 |

The start of this season improved a lot. The gain over the two test seasons is too small to be sure
of: 0.002, with a 95% range from 0.007 better to 0.002 worse.

Full tables, including calibration and Kalshi prices, are in [reports/results.md](reports/results.md).

## Run it

You need [uv](https://docs.astral.sh/uv/). No accounts or API keys.

```
uv sync
uv run betting
```

That downloads the data, builds the database, runs its tests, trains the models and writes the
results. The first run takes about 8 minutes, because Kalshi limits how fast you can ask for prices.
Later runs take about a minute. You can also run one step: `uv run betting download`, `build` or
`train`. `uv run betting update` gets today's data without retraining, in about 15 seconds.

To run the tests: `uv run pytest`. They use small made-up data, so they need no download.

## Ask it questions

Open the project folder in [Claude Code](https://claude.com/claude-code) and approve the `betting`
server when it asks. It uses your own Claude plan, so there's no API key. Then ask things like:

- "Any good picks tonight?"
- "Why do you like Boston?"
- "I think the Pelicans have a 45% chance. How much should I bet with $500?"
- "I have $50 on the Celtics that pays $66. Should I hedge?"

Claude picks the tool and explains the answer. The numbers come from Python functions with tests:

| Tool | What it does |
|---|---|
| `games` | Every game on a date: forecast, current Kalshi price, and bet or no bet |
| `game_details` | Why the forecast leans that way, plus who may miss the game |
| `size_bet` | Units for a chance of winning and a price |
| `compare_hedges` | Keep, hedge or sell: worst case, best case and expected profit |
| `track_record` | The results on this page and the live record |
| `save_bet`, `open_bets`, `remove_bet` | Bets you placed yourself, watched for a chance to hedge |
| `run_sql` | Read-only questions to the database, with no access to files or the internet |
| `refresh_data` | Newest results, injuries and prices |

**When it says bet.** It starts from Kalshi's price and moves a little toward the model. It only
suggests a bet if the expected profit is at least 2 cents per $1 of payout after Kalshi's fee. Bets
are a quarter of the Kelly size, at most 2 units, and a unit is 1% of your bankroll. It can't place
bets.

## Phone alerts

A [second job](.github/workflows/alerts.yml) checks Kalshi's prices during games and sends two kinds
of alert through the free [ntfy](https://ntfy.sh) app:

- **Possible bet:** a price that clears the rules above, within 6 hours of tipoff, once both teams
  have sent their injury lists.
- **Time to hedge?** An open bet where at least half of the full win can be locked in, after fees.

Open bets are kept on your own computer and in an encrypted GitHub secret. They are never printed in
the job's public logs. To use it in your own copy, set the `NTFY_TOPIC` secret to a long random name
and change `REPO` in [betting/my_bets.py](betting/my_bets.py).

## Would it make money?

No, so far. This replays each game at the real Kalshi price just before tipoff, with fees:

| | Bets | Expected return | Actual return | 95% range |
|---|---:|---:|---:|---:|
| 2025-26, trusting the model fully | 529 | +18.1% | -11.7% | -22.6% to -0.7% |
| 2026-27 so far, trusting the model fully | 202 | +11.2% | -14.8% | -27.7% to -0.7% |
| Both seasons, with the trust it has earned | 0 | | | |

When the model disagrees with the market, the market is usually right. On 2024-25 games the best mix
gave the model about 4% of the say, and at that level no bet cleared the bar in 1,794 games. So "no
bet" is the normal answer for now. If a better model earns more trust, the tools pick that up when
it's retrained.

## Live record

Past seasons can only say so much, so since December 28, 2026 forecasts are also saved before games
start. A [scheduled job](.github/workflows/record.yml) on GitHub does it several times a day and
commits them to the [`record` branch](https://github.com/tndt21/nba-forecaster/tree/record), so each
one has a public time stamp. It only adds lines. Every line has our forecast, Kalshi's price at that
moment and a fingerprint of the model.

A game counts once, using the last forecast saved before tipoff. Games nobody saved in time are
counted as missed. **[See the record](https://github.com/tndt21/nba-forecaster/tree/record#readme).**

## How it works

1. **Download.** Python saves the raw files and never changes them.
2. **Build.** dbt turns them into tables in a DuckDB file:
   - `dim_team` and `dim_player`
   - `fct_game`, `fct_team_game`, `fct_player_game`, `fct_injury_report` and `fct_odds`
   - `game_features`: one row per game, including games not played yet, with only what was known
     before tipoff
3. **Train.** Settings are chosen on 2018-19 to 2023-24, predicting each season from earlier ones.
   Then the models are scored on the two test seasons, and the betting rules are replayed.

The model looks at Elo ratings, the players each team should have, recent form, season record, rest,
home advantage and who is injured. The player ratings matter most.

**Player ratings.** Each rating starts from the player's box scores. Plus-minus then moves it, after
allowing for how good their teammates and opponents were. A team's rating adds up its available
players by the minutes they usually play. The code is in [betting/roster.py](betting/roster.py).

**No peeking.** The easiest way to fool yourself here is to let a game's result leak into its own
inputs. One test changes a game's score and box score, rebuilds everything, and checks that the
game's own inputs stay the same while later games change.

**Matching injured players.** The official injury report and ESPN use different player ids. 99.5%
of the listed player-days are matched. As a check, players matched as "Out" appeared in the box
score only 0.1% of the time.

**Two kinds of odds.** The closing odds are the middle value across many bookmakers, with their
profit margin removed, so nobody could bet at those prices. Kalshi prices are real ones, before
fees. The `is_tradable_price` column keeps the two apart.

## Data

Raw data is downloaded when you run the project. It isn't included here.

- Schedules, box scores, injury reports and player ids:
  [SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data), CC BY 4.0. They
  collected it from ESPN and the NBA.
- Today's injury report: the PDF on [the NBA's site](https://official.nba.com), read with
  pdfplumber. The daily dataset can be most of a day behind.
- Opening and closing odds: minmaxxxer,
  [2024-25 and 2025-26](https://github.com/minmaxxxer/nba-nfl-historical-odds) (pinned to commit
  `4be3160`) and [2026-27](https://huggingface.co/datasets/minmaxxxer/nba-odds-2026-27), CC BY 4.0.
  The accuracy scores shown here are worked out from that data.
- Game prices since April 2025: [Kalshi's public API](https://docs.kalshi.com).

Built with [Claude Code](https://claude.com/claude-code). This is a forecasting project, not betting
advice. Kalshi's fee is taken as 0.07 x price x (1 - price) per contract.
