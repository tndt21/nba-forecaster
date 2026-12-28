"""Write the results as a short Markdown file."""

NAMES = {
    "always_home": "Always pick home",
    "elo": "Elo",
    "logistic": "Logistic regression",
    "boosting": "Gradient boosting",
    "opening_odds": "Opening odds",
    "closing_odds": "Closing odds",
    "kalshi": "Kalshi price before tipoff",
}


def scores_table(block: dict) -> str:
    lines = [
        "| | Accuracy | Brier | Log loss | Calibration gap | Slope |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, s in block["scores"].items():
        # Always-home gives every game the same chance, so it has no slope.
        slope = "" if name == "always_home" else f"{s['calibration_slope']:.2f}"
        lines.append(
            f"| {NAMES[name]} | {s['accuracy']:.1%} | {s['brier']:.4f} | {s['log_loss']:.4f} "
            f"| {s['calibration_gap']:.1%} | {slope} |"
        )
    return "\n".join(lines)


def verdict(row: dict) -> str:
    if row["high"] < 0:
        return "better"
    return "worse" if row["low"] > 0 else "can't tell"


def differences_table(block: dict) -> str:
    lines = [
        "| | Accuracy | Brier | Log loss | On log loss |",
        "|---|---:|---:|---:|---|",
    ]
    for pair, d in block["differences"].items():
        a, b = pair.split(" minus ")
        acc = d["accuracy"]
        cells = [
            f"{100 * acc['difference']:+.1f} pts "
            f"({100 * acc['low']:+.1f} to {100 * acc['high']:+.1f})"
        ]
        for name in ("brier", "log_loss"):
            row = d[name]
            cells.append(f"{row['difference']:+.4f} ({row['low']:+.4f} to {row['high']:+.4f})")
        lines.append(
            f"| {NAMES[a]} vs {NAMES[b]} | {' | '.join(cells)} | {verdict(d['log_loss'])} |"
        )
    return "\n".join(lines)


def games(block: dict) -> int:
    return next(iter(block["scores"].values()))["games"]


def write(r: dict) -> str:
    chosen = NAMES[r["chosen_model"]]
    parts = [
        "# Results",
        f"Made by `betting train` on {r['made_on']}. Raw numbers: `results.json`.",
        f"**Test:** {games(r['test']):,} games from 2024-25 and 2025-26. None were used for "
        f"training or tuning. {r['test_games_without_odds']} NBA Cup games are left out because "
        f"the odds file doesn't have them. **{chosen}** was picked as the main model "
        "on older seasons, before looking at the test.",
        "For Brier, log loss and calibration gap, lower is better. A slope of 1 is ideal: below 1 "
        "means the forecasts are too bold, above 1 too timid.",
        "## Test seasons",
        scores_table(r["test"]),
        "### Differences, with 95% ranges",
        "For Brier and log loss, a minus sign means the first one is better. The ranges come from "
        "redrawing whole days of games 10,000 times.",
        differences_table(r["test"]),
    ]
    for year, block in r["test_by_season"].items():
        parts += [
            f"### {int(year) - 1}-{year[2:]} only ({games(block):,} games)",
            scores_table(block),
        ]
    parts += [
        f"## Against Kalshi, 2025-26 ({games(r['kalshi_2025_26']):,} games)",
        "The middle of the last bid and ask before the scheduled tipoff. Kalshi has "
        "no earlier full season.",
        scores_table(r["kalshi_2025_26"]),
        differences_table(r["kalshi_2025_26"]),
        f"## This season so far ({games(r['live_2026_27']):,} games)",
        "Not part of the test. It is a small sample, and the model has not been retrained.",
        scores_table(r["live_2026_27"]),
        differences_table(r["live_2026_27"]),
        "## Calibration on the test seasons",
        "When a forecast says 70%, the home team should win about 70% of the time.",
    ]
    for name, rows in r["calibration"].items():
        parts += [
            f"**{NAMES[name]}**",
            "| Forecast | Games | Average forecast | Home team won |\n|---|---:|---:|---:|\n"
            + "\n".join(
                f"| {b['from']:.0%} to {b['to']:.0%} | {b['games']} | {b['predicted']:.1%} "
                f"| {b['actual']:.1%} |"
                for b in rows
            ),
        ]
    validation = sorted(r["validation_log_loss"].items(), key=lambda item: item[1])
    parts += [
        "## What each group of inputs is worth",
        "Log loss on 2018-19 to 2023-24, predicting each season from the ones before it. Settings "
        "were chosen on these same seasons, so these numbers are slightly flattering.",
        "| | Log loss |\n|---|---:|\n" + "\n".join(f"| {n} | {v:.4f} |" for n, v in validation),
    ]
    return "\n\n".join(parts) + "\n"


def write_betting(b: dict) -> str:
    lines = [
        "| Season | How the model is used | Games | Bets | Expected return | Actual return "
        "| 95% range |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    names = {
        "with_measured_trust": f"{b['trust']:.0%} trust, as measured",
        "if_the_model_were_fully_trusted": "Fully trusted",
    }
    for season, block in b["replay"].items():
        for key, r in block.items():
            row = f"| {int(season) - 1}-{season[2:]} | {names[key]} | {r['games']:,} | {r['bets']} "
            if r["bets"]:
                row += (
                    f"| {r['expected_return']:+.1%} | {r['actual_return']:+.1%} "
                    f"| {r['low']:+.1%} to {r['high']:+.1%} |"
                )
            else:
                row += "| | | |"
            lines.append(row)
    return "\n".join(
        [
            "\n## Would betting on it have made money?",
            "",
            "Replayed at the real Kalshi price just before tipoff, with fees, betting the same "
            f"amount on every side with an expected profit of at least {100 * b['min_edge']:.0f} "
            f"cents per $1 of payout. When the model and the market disagree, the best mix on "
            f"{b['trust_measured_on']} gives the model {b['trust']:.0%} of the say.",
            "",
            *lines,
            "",
        ]
    )
