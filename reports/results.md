# Results

Made by `betting train` on 2026-12-28. Raw numbers: `results.json`.

**Test:** 2,629 games from 2024-25 and 2025-26. None were used for training or tuning. 14 NBA Cup games are left out because the odds file doesn't have them. **Logistic regression** was picked as the main model on older seasons, before looking at the test.

For Brier, log loss and calibration gap, lower is better. A slope of 1 is ideal: below 1 means the forecasts are too bold, above 1 too timid.

## Test seasons

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.0% | 0.2476 | 0.6884 | 1.1% |  |
| Elo | 67.1% | 0.2091 | 0.6056 | 1.5% | 1.10 |
| Logistic regression | 68.3% | 0.2022 | 0.5886 | 1.5% | 1.02 |
| Gradient boosting | 67.9% | 0.2036 | 0.5927 | 2.5% | 1.05 |
| Opening odds | 67.8% | 0.2034 | 0.5913 | 1.6% | 1.05 |
| Closing odds | 68.8% | 0.1989 | 0.5806 | 1.8% | 1.06 |

### Differences, with 95% ranges

For Brier and log loss, a minus sign means the first one is better. The ranges come from redrawing whole days of games 10,000 times.

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +1.3 pts (+0.1 to +2.5) | -0.0070 (-0.0094 to -0.0045) | -0.0170 (-0.0225 to -0.0113) | better |
| Logistic regression vs Gradient boosting | +0.4 pts (-0.4 to +1.2) | -0.0014 (-0.0026 to -0.0003) | -0.0040 (-0.0069 to -0.0011) | better |
| Logistic regression vs Opening odds | +0.6 pts (-0.6 to +1.8) | -0.0012 (-0.0042 to +0.0017) | -0.0027 (-0.0094 to +0.0039) | can't tell |
| Logistic regression vs Closing odds | -0.5 pts (-1.6 to +0.5) | +0.0033 (+0.0008 to +0.0058) | +0.0080 (+0.0023 to +0.0136) | worse |
| Gradient boosting vs Elo | +0.9 pts (-0.2 to +2.0) | -0.0055 (-0.0077 to -0.0033) | -0.0129 (-0.0179 to -0.0079) | better |
| Gradient boosting vs Opening odds | +0.2 pts (-1.0 to +1.4) | +0.0002 (-0.0027 to +0.0030) | +0.0014 (-0.0052 to +0.0079) | can't tell |
| Gradient boosting vs Closing odds | -0.9 pts (-2.1 to +0.2) | +0.0047 (+0.0022 to +0.0072) | +0.0121 (+0.0063 to +0.0177) | worse |

### 2024-25 only (1,314 games)

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 54.4% | 0.2483 | 0.6898 | 1.6% |  |
| Elo | 65.5% | 0.2120 | 0.6111 | 2.4% | 1.06 |
| Logistic regression | 67.8% | 0.2049 | 0.5944 | 3.0% | 0.99 |
| Gradient boosting | 66.7% | 0.2064 | 0.5985 | 3.1% | 1.01 |
| Opening odds | 67.6% | 0.2056 | 0.5965 | 2.0% | 1.04 |
| Closing odds | 69.0% | 0.2008 | 0.5851 | 3.1% | 1.04 |

### 2025-26 only (1,315 games)

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.6% | 0.2469 | 0.6869 | 0.5% |  |
| Elo | 68.6% | 0.2063 | 0.6001 | 3.1% | 1.13 |
| Logistic regression | 68.8% | 0.1995 | 0.5829 | 3.1% | 1.04 |
| Gradient boosting | 69.2% | 0.2008 | 0.5868 | 3.0% | 1.08 |
| Opening odds | 67.9% | 0.2013 | 0.5861 | 1.7% | 1.06 |
| Closing odds | 68.7% | 0.1970 | 0.5761 | 2.7% | 1.07 |

## Against Kalshi, 2025-26 (1,310 games)

The middle of the last bid and ask before the scheduled tipoff. Kalshi has no earlier full season.

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 55.6% | 0.2468 | 0.6868 | 0.4% |  |
| Elo | 68.7% | 0.2059 | 0.5993 | 3.3% | 1.14 |
| Logistic regression | 68.9% | 0.1991 | 0.5819 | 3.3% | 1.05 |
| Gradient boosting | 69.3% | 0.2003 | 0.5858 | 3.1% | 1.08 |
| Opening odds | 68.1% | 0.2009 | 0.5853 | 1.9% | 1.06 |
| Closing odds | 68.8% | 0.1968 | 0.5756 | 2.7% | 1.07 |
| Kalshi price before tipoff | 68.9% | 0.1967 | 0.5747 | 3.2% | 1.01 |

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +0.2 pts (-1.5 to +2.0) | -0.0069 (-0.0104 to -0.0034) | -0.0174 (-0.0254 to -0.0092) | better |
| Logistic regression vs Gradient boosting | -0.4 pts (-1.6 to +0.8) | -0.0013 (-0.0030 to +0.0004) | -0.0039 (-0.0079 to +0.0002) | can't tell |
| Logistic regression vs Opening odds | +0.9 pts (-0.9 to +2.6) | -0.0019 (-0.0059 to +0.0023) | -0.0034 (-0.0124 to +0.0059) | can't tell |
| Logistic regression vs Closing odds | +0.2 pts (-1.4 to +1.7) | +0.0023 (-0.0012 to +0.0058) | +0.0063 (-0.0015 to +0.0144) | can't tell |
| Logistic regression vs Kalshi price before tipoff | +0.1 pts (-1.5 to +1.6) | +0.0023 (-0.0012 to +0.0060) | +0.0072 (-0.0008 to +0.0154) | can't tell |
| Gradient boosting vs Elo | +0.6 pts (-1.0 to +2.2) | -0.0056 (-0.0086 to -0.0026) | -0.0135 (-0.0205 to -0.0067) | better |
| Gradient boosting vs Opening odds | +1.3 pts (-0.5 to +3.0) | -0.0006 (-0.0044 to +0.0033) | +0.0004 (-0.0083 to +0.0095) | can't tell |
| Gradient boosting vs Closing odds | +0.5 pts (-1.0 to +2.1) | +0.0035 (+0.0002 to +0.0070) | +0.0102 (+0.0026 to +0.0182) | worse |
| Gradient boosting vs Kalshi price before tipoff | +0.5 pts (-1.1 to +2.0) | +0.0036 (+0.0002 to +0.0072) | +0.0111 (+0.0031 to +0.0194) | worse |

## This season so far (478 games)

Not part of the test. It is a small sample, and the model has not been retrained.

| | Accuracy | Brier | Log loss | Calibration gap | Slope |
|---|---:|---:|---:|---:|---:|
| Always pick home | 50.4% | 0.2532 | 0.6995 | 5.6% |  |
| Elo | 64.4% | 0.2237 | 0.6379 | 6.5% | 0.92 |
| Logistic regression | 64.6% | 0.2222 | 0.6353 | 5.9% | 0.83 |
| Gradient boosting | 65.3% | 0.2226 | 0.6357 | 6.3% | 0.87 |
| Opening odds | 67.2% | 0.2109 | 0.6092 | 5.2% | 1.11 |
| Closing odds | 66.1% | 0.2104 | 0.6077 | 4.0% | 1.08 |

| | Accuracy | Brier | Log loss | On log loss |
|---|---:|---:|---:|---|
| Logistic regression vs Elo | +0.2 pts (-2.2 to +2.7) | -0.0015 (-0.0066 to +0.0036) | -0.0026 (-0.0148 to +0.0100) | can't tell |
| Logistic regression vs Gradient boosting | -0.6 pts (-2.3 to +1.2) | -0.0003 (-0.0029 to +0.0023) | -0.0004 (-0.0065 to +0.0059) | can't tell |
| Logistic regression vs Opening odds | -2.5 pts (-5.2 to +0.4) | +0.0113 (+0.0055 to +0.0171) | +0.0261 (+0.0127 to +0.0394) | worse |
| Logistic regression vs Closing odds | -1.5 pts (-4.1 to +1.3) | +0.0119 (+0.0065 to +0.0172) | +0.0276 (+0.0156 to +0.0395) | worse |
| Gradient boosting vs Elo | +0.8 pts (-1.6 to +3.3) | -0.0012 (-0.0055 to +0.0032) | -0.0022 (-0.0124 to +0.0085) | can't tell |
| Gradient boosting vs Opening odds | -1.9 pts (-4.8 to +1.1) | +0.0116 (+0.0058 to +0.0174) | +0.0265 (+0.0131 to +0.0396) | worse |
| Gradient boosting vs Closing odds | -0.8 pts (-3.8 to +2.0) | +0.0122 (+0.0064 to +0.0179) | +0.0280 (+0.0147 to +0.0409) | worse |

## Calibration on the test seasons

When a forecast says 70%, the home team should win about 70% of the time.

**Logistic regression**

| Forecast | Games | Average forecast | Home team won |
|---|---:|---:|---:|
| 0% to 10% | 22 | 8.2% | 4.5% |
| 10% to 20% | 134 | 16.1% | 12.7% |
| 20% to 30% | 207 | 25.3% | 23.7% |
| 30% to 40% | 341 | 34.9% | 36.1% |
| 40% to 50% | 356 | 45.4% | 46.3% |
| 50% to 60% | 390 | 55.0% | 53.6% |
| 60% to 70% | 429 | 65.0% | 65.3% |
| 70% to 80% | 400 | 75.0% | 76.5% |
| 80% to 90% | 278 | 84.6% | 81.7% |
| 90% to 100% | 72 | 92.5% | 95.8% |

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
| logistic, all | 0.6223 |
| boosting, all | 0.6253 |
| logistic, elo_form_rest | 0.6289 |
| elo alone | 0.6303 |
| logistic, elo_form | 0.6304 |
| logistic, elo | 0.6310 |

## Would betting on it have made money?

Replayed at the real Kalshi price just before tipoff, with fees, betting the same amount on every side with an expected profit of at least 2 cents per $1 of payout. When the model and the market disagree, the best mix on 1314 games in 2024-25 gives the model 10% of the say.

| Season | How the model is used | Games | Bets | Expected return | Actual return | 95% range |
|---|---|---:|---:|---:|---:|---:|
| 2025-26 | 10% trust, as measured | 1,316 | 0 | | | |
| 2025-26 | Fully trusted | 1,316 | 712 | +21.8% | -3.0% | -12.8% to +6.9% |
| 2026-27 | 10% trust, as measured | 478 | 0 | | | |
| 2026-27 | Fully trusted | 478 | 279 | +15.5% | -26.9% | -37.0% to -16.2% |
