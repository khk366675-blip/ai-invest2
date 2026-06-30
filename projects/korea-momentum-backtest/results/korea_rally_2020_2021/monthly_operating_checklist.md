# Monthly Operating Checklist

Generated from the standalone Korea large-cap momentum backtest.

## Strategy Roles

- Base strategy: Variant A, top_n=5, momentum_window=120, trend_window=60, max_position=25%.
- Aggressive comparison: B_33, top_n=3, momentum_window=120, trend_window=60, max_position=33.33%.
- Parameters are fixed to avoid overfitting. Do not optimize parameters in the monthly checklist process.

## Current Variant A Signal

| Item | Value |
|---|---:|
| Latest rebalance date in data | 2026-04-01 |
| Signal date used | 2026-03-31 |
| Selected count | 3 |
| Target stock exposure | 60.00% |
| Target cash weight | 40.00% |
| Selected holdings | 006800 20.0%; 009150 20.0%; 006400 20.0% |

## B_33 Aggressive Reference Signal

| Item | Value |
|---|---:|
| Latest rebalance date in data | 2026-04-01 |
| Signal date used | 2026-03-31 |
| Selected count | 3 |
| Target stock exposure | 99.99% |
| Target cash weight | 0.01% |
| Selected holdings | 006800 33.3%; 009150 33.3%; 006400 33.3% |

## Next Rebalance Input Data

- Universe OHLCV through the trading day immediately before the next monthly rebalance.
- KOSPI benchmark close through the same signal date.
- For each ticker: 120-trading-day return, 60-day moving average, 20-day average trading value, rebalance-day close.
- Missing rebalance-day close means the ticker is not tradable that day.
- No forward-fill is allowed for signal generation.

## Monthly Action Rules

- Rebalance only once per month, on the first trading day.
- Do not make discretionary intramonth trades.
- New entries are decided only at the next monthly rebalance.
- Buy only names that pass the Variant A filters.
- If fewer than 3 names pass the filters, keep the unused allocation in cash.
- Target weight per single name must not exceed 25%.
- If an existing holding drops out of the Variant A pass list, sell it at the next rebalance.
- Maintain selected names at their target weights; reduce names whose evaluated weight is above target through the normal monthly rebalance only.

## Entry / Hold / Reduce / Exit Rules

- New entry: ticker passes all filters and is selected by Variant A ranking.
- Hold: ticker remains selected by Variant A and target weight is unchanged.
- Reduce: ticker remains selected but evaluated weight is above target after price movement.
- Exit: ticker is no longer selected by Variant A, lacks valid execution data, or fails the momentum/trend/liquidity filters.

## KOSPI High-Risk Check

| Item | Value |
|---|---:|
| Latest benchmark date | 2026-04-30 |
| Month-to-date drawdown from KOSPI high | -1.38% |
| Status | No intramonth KOSPI -10% risk alert. |

Rule: if KOSPI falls 10% or more from its intramonth high, print a risk review alert only. Do not force intramonth selling from this strategy.

## Variant A vs B_33 Interpretation

Variant A and B_33 select the same names; read B_33 mainly as a higher concentration version of the same signal.

- If both select the same names, B_33 is a concentration stress-test, not the base sizing.
- If B_33 outperforms while Variant A lags, interpret it as concentration benefit with higher drawdown risk.
- If Variant A selects more names than B_33, keep Variant A as the base because it is the practical diversification layer.
- If B_33 selects a name not selected by Variant A, do not buy it in the base account unless it enters Variant A at the next rebalance.

## Required Limitations In Every Review

- Survivorship bias remains because the universe is fixed.
- Dividends are not included.
- Close-price execution is an approximation.
- Trading halt and administrative issue handling is simplified.
