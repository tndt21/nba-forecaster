# Results

Made by `betting train` on 2026-12-28. Raw numbers: `results.json`.

**Test:** 2,629 games from 2024-25 and 2025-26. None were used for training or tuning. 14 NBA Cup games are left out because the odds file doesn't have them. **Logistic regression** was picked as the main model on older seasons, before looking at the test.

For Brier, log loss and calibration gap, lower is better. A slope of 1 is ideal: below 1 means the forecasts are too bold, above 1 too timid.

## Test seasons

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.0% | 0.2476 | 0.6884 | 1.1% |  |
| Elo | 67.1% | 0.2091 | 0.6056 | 1.5% | 1.10 |
| Logistic regression | 68.8% | 0.2012 | 0.5864 | 1.2% | 1.01 |
| Gradient boosting | 68.5% | 0.2026 | 0.5903 | 1.2% | 1.05 |
| Opening odds | 67.8% | 0.2034 | 0.5913 | 1.6% | 1.05 |
| Closing odds | 68.8% | 0.1989 | 0.5806 | 1.8% | 1.06 |

### Differences, with 95% ranges

For Brier and log loss, a minus sign means the first one is better. The ranges come from redrawing whole days of games 10,000 times.

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +1.7 pts (+0.4 to +3.1) | -0.0079 (-0.0110 to -0.0048) | -0.0192 (-0.0262 to -0.0120) | better |
| Logistic regression vs Gradient boosting | +0.3 pts (-0.4 to +0.9) | -0.0014 (-0.0022 to -0.0004) | -0.0039 (-0.0062 to -0.0016) | better |
| Logistic regression vs Opening odds | +1.0 pts (-0.1 to +2.2) | -0.0022 (-0.0048 to +0.0004) | -0.0049 (-0.0109 to +0.0011) | can't tell |
| Logistic regression vs Closing odds | -0.0 pts (-1.0 to +0.8) | +0.0023 (+0.0006 to +0.0041) | +0.0058 (+0.0017 to +0.0099) | worse |
| Gradient boosting vs Elo | +1.5 pts (+0.2 to +2.8) | -0.0066 (-0.0096 to -0.0036) | -0.0153 (-0.0220 to -0.0084) | better |
| Gradient boosting vs Opening odds | +0.8 pts (-0.4 to +1.9) | -0.0009 (-0.0035 to +0.0018) | -0.0010 (-0.0070 to +0.0051) | can't tell |
| Gradient boosting vs Closing odds | -0.3 pts (-1.3 to +0.7) | +0.0037 (+0.0018 to +0.0055) | +0.0097 (+0.0054 to +0.0141) | worse |

### 2024-25 only (1,314 games)

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 54.4% | 0.2483 | 0.6898 | 1.6% |  |
| Elo | 65.5% | 0.2120 | 0.6111 | 2.4% | 1.06 |
| Logistic regression | 67.8% | 0.2034 | 0.5908 | 2.8% | 0.98 |
| Gradient boosting | 67.7% | 0.2047 | 0.5948 | 2.5% | 1.01 |
| Opening odds | 67.6% | 0.2056 | 0.5965 | 2.0% | 1.04 |
| Closing odds | 69.0% | 0.2008 | 0.5851 | 3.1% | 1.04 |

### 2025-26 only (1,315 games)

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.6% | 0.2469 | 0.6869 | 0.5% |  |
| Elo | 68.6% | 0.2063 | 0.6001 | 3.1% | 1.13 |
| Logistic regression | 69.8% | 0.1990 | 0.5820 | 2.1% | 1.04 |
| Gradient boosting | 69.4% | 0.2005 | 0.5858 | 2.1% | 1.09 |
| Opening odds | 67.9% | 0.2013 | 0.5861 | 1.7% | 1.06 |
| Closing odds | 68.7% | 0.1970 | 0.5761 | 2.7% | 1.07 |

## Against Kalshi, 2025-26 (1,310 games)

The middle of the last bid and ask before the scheduled tipoff. Kalshi has no earlier full season.

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.6% | 0.2468 | 0.6868 | 0.4% |  |
| Elo | 68.7% | 0.2059 | 0.5993 | 3.3% | 1.14 |
| Logistic regression | 69.9% | 0.1987 | 0.5813 | 2.2% | 1.04 |
| Gradient boosting | 69.5% | 0.2001 | 0.5851 | 2.3% | 1.09 |
| Opening odds | 68.1% | 0.2009 | 0.5853 | 1.9% | 1.06 |
| Closing odds | 68.8% | 0.1968 | 0.5756 | 2.7% | 1.07 |
| Kalshi price before tipoff | 68.9% | 0.1967 | 0.5747 | 3.2% | 1.01 |

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +1.2 pts (-0.7 to +3.1) | -0.0072 (-0.0117 to -0.0029) | -0.0180 (-0.0283 to -0.0076) | better |
| Logistic regression vs Gradient boosting | +0.5 pts (-0.6 to +1.5) | -0.0014 (-0.0027 to -0.0000) | -0.0038 (-0.0074 to -0.0001) | better |
| Logistic regression vs Opening odds | +1.9 pts (+0.3 to +3.4) | -0.0022 (-0.0060 to +0.0016) | -0.0040 (-0.0126 to +0.0047) | can't tell |
| Logistic regression vs Closing odds | +1.1 pts (-0.2 to +2.4) | +0.0019 (-0.0005 to +0.0044) | +0.0057 (-0.0001 to +0.0117) | can't tell |
| Logistic regression vs Kalshi price before tipoff | +1.1 pts (-0.2 to +2.3) | +0.0020 (-0.0005 to +0.0045) | +0.0066 (+0.0007 to +0.0125) | worse |
| Gradient boosting vs Elo | +0.8 pts (-1.1 to +2.7) | -0.0058 (-0.0100 to -0.0017) | -0.0142 (-0.0236 to -0.0048) | better |
| Gradient boosting vs Opening odds | +1.4 pts (-0.2 to +3.0) | -0.0008 (-0.0045 to +0.0028) | -0.0003 (-0.0087 to +0.0081) | can't tell |
| Gradient boosting vs Closing odds | +0.7 pts (-0.7 to +2.1) | +0.0033 (+0.0007 to +0.0059) | +0.0095 (+0.0034 to +0.0157) | worse |
| Gradient boosting vs Kalshi price before tipoff | +0.6 pts (-0.8 to +2.0) | +0.0034 (+0.0008 to +0.0060) | +0.0104 (+0.0040 to +0.0167) | worse |

## This season so far (478 games)

Not part of the test. It is a small sample, and the model has not been retrained.

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 50.4% | 0.2532 | 0.6995 | 5.6% |  |
| Elo | 64.4% | 0.2237 | 0.6379 | 6.5% | 0.92 |
| Logistic regression | 65.3% | 0.2167 | 0.6232 | 5.7% | 0.87 |
| Gradient boosting | 65.9% | 0.2158 | 0.6209 | 4.7% | 0.93 |
| Opening odds | 67.2% | 0.2109 | 0.6092 | 5.2% | 1.11 |
| Closing odds | 66.1% | 0.2104 | 0.6077 | 4.0% | 1.08 |

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +0.8 pts (-2.2 to +4.0) | -0.0070 (-0.0146 to +0.0005) | -0.0147 (-0.0331 to +0.0038) | can't tell |
| Logistic regression vs Gradient boosting | -0.6 pts (-2.4 to +1.2) | +0.0009 (-0.0012 to +0.0032) | +0.0023 (-0.0033 to +0.0086) | can't tell |
| Logistic regression vs Opening odds | -1.9 pts (-4.4 to +0.7) | +0.0058 (+0.0002 to +0.0113) | +0.0140 (+0.0002 to +0.0276) | worse |
| Logistic regression vs Closing odds | -0.8 pts (-3.3 to +1.7) | +0.0064 (+0.0024 to +0.0104) | +0.0155 (+0.0061 to +0.0250) | worse |
| Gradient boosting vs Elo | +1.5 pts (-1.8 to +4.7) | -0.0079 (-0.0152 to -0.0008) | -0.0170 (-0.0338 to -0.0004) | better |
| Gradient boosting vs Opening odds | -1.3 pts (-3.8 to +1.3) | +0.0049 (-0.0008 to +0.0103) | +0.0117 (-0.0016 to +0.0245) | can't tell |
| Gradient boosting vs Closing odds | -0.2 pts (-2.5 to +2.0) | +0.0054 (+0.0010 to +0.0100) | +0.0132 (+0.0027 to +0.0237) | worse |

## Calibration on the test seasons

When a forecast says 70%, the home team should win about 70% of the time.

**Logistic regression**

| Forecast | Games | Average forecast | Home team won |
|---|---:|---:|---:|
| 0% to 10% | 23 | 7.7% | 4.3% |
| 10% to 20% | 138 | 15.7% | 11.6% |
| 20% to 30% | 228 | 25.5% | 26.3% |
| 30% to 40% | 318 | 35.0% | 36.2% |
| 40% to 50% | 382 | 45.2% | 44.8% |
| 50% to 60% | 371 | 55.1% | 55.5% |
| 60% to 70% | 397 | 65.2% | 65.2% |
| 70% to 80% | 398 | 74.8% | 75.9% |
| 80% to 90% | 307 | 84.6% | 81.8% |
| 90% to 100% | 67 | 92.3% | 97.0% |

**Elo**

| Forecast | Games | Average forecast | Home team won |
|---|---:|---:|---:|
| 0% to 10% | 4 | 9.1% | 0.0% |
| 10% to 20% | 50 | 16.4% | 4.0% |
| 20% to 30% | 179 | 25.6% | 22.3% |
| 30% to 40% | 315 | 35.1% | 31.1% |
| 40% to 50% | 411 | 44.9% | 44.0% |
| 50% to 60% | 473 | 55.0% | 55.0% |
| 60% to 70% | 507 | 64.9% | 63.7% |
| 70% to 80% | 430 | 74.7% | 75.1% |
| 80% to 90% | 232 | 84.3% | 84.1% |
| 90% to 100% | 28 | 91.9% | 85.7% |

**Closing odds**

| Forecast | Games | Average forecast | Home team won |
|---|---:|---:|---:|
| 0% to 10% | 17 | 8.7% | 0.0% |
| 10% to 20% | 142 | 15.3% | 7.0% |
| 20% to 30% | 214 | 24.9% | 27.1% |
| 30% to 40% | 340 | 35.1% | 36.2% |
| 40% to 50% | 347 | 44.8% | 45.2% |
| 50% to 60% | 377 | 55.2% | 55.2% |
| 60% to 70% | 411 | 65.0% | 62.8% |
| 70% to 80% | 405 | 74.8% | 76.8% |
| 80% to 90% | 326 | 84.6% | 83.4% |
| 90% to 100% | 50 | 91.6% | 98.0% |

## What each group of inputs is worth

Log loss on 2018-19 to 2023-24, predicting each season from the ones before it. Settings were chosen on these same seasons, so these numbers are slightly flattering.

| | Log loss |
|---|---:|
| logistic, all | 0.6133 |
| boosting, all | 0.6153 |
| logistic, elo_form_rest_injuries | 0.6223 |
| logistic, elo_form_rest | 0.6289 |
| elo alone | 0.6303 |
| logistic, elo_form | 0.6304 |
| logistic, elo | 0.6310 |

## Would betting on it have made money?

Replayed at the real Kalshi price just before tipoff, with fees, betting the same amount on every side with an expected profit of at least 2 cents per $1 of payout. When the model and the market disagree, the best mix on 1314 games in 2024-25 gives the model 4% of the say.

| Season | How the model is used | Games | Bets | Expected return | Actual return | 95% range |
|---|---|---:|---:|---:|---:|---:|
| 2025-26 | 4% trust, as measured | 1,316 | 0 | | | |
| 2025-26 | Fully trusted | 1,316 | 529 | +18.1% | -11.7% | -22.6% to -0.7% |
| 2026-27 | 4% trust, as measured | 478 | 0 | | | |
| 2026-27 | Fully trusted | 478 | 202 | +11.2% | -14.8% | -27.7% to -0.7% |
