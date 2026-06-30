# korea-momentum-backtest

Standalone Korean large-cap momentum backtest project.

This project was separated from `ai-invest` so the investment report and portfolio system stay independent from the price-based Korea momentum backtest workflow.

## Purpose

Test whether a simple price momentum/trend strategy on Korean large-cap equities can beat KOSPI across different market regimes, then turn the selected setup into a practical monthly review workflow.

No broker API, order routing, automatic trading, or live execution is implemented.

## Strategy

Base strategy:

- Variant A
- `top_n=5`
- `momentum_window=120`
- `trend_window=60`
- `max_position=0.25`
- `rebalance_frequency=monthly`
- Benchmark: KOSPI

Signal rules:

- 120-trading-day return > 0
- Previous close > 60-day moving average
- 20-day average trading value above the universe bottom 20%
- Select top momentum names
- Equal slot weight, capped by `max_position`
- Unused allocation remains cash

## Variants

- Variant A: top 5, 120-day momentum, 60-day trend, max 25%
- Variant B: top 3, 120-day momentum, 60-day trend, max 25%
- Variant C: top 5, 60-day momentum, 120-day trend, max 25%
- B_20: top 3, max 20%
- B_25: top 3, max 25%
- B_33: top 3, max 33.33%

## Why Monthly Was Selected

The rebalance frequency comparison showed that monthly rebalancing was better than daily/weekly for the recent market validation period on return, max drawdown, and trading cost. Daily rebalancing created too many trades and excessive cost. Daily threshold rebalancing reduced trade count but did not reduce cost enough to replace monthly.

Final operating structure:

- Monthly rebalance
- Daily monitoring alerts only
- No intramonth discretionary trading
- No automated order placement

## Commands

Run the main backtest:

```bash
python scripts/run_backtest.py --config configs/korea_rally_2020_2021.yaml
```

Run variant comparison:

```bash
python scripts/run_variant_comparison.py --config configs/korea_rally_2020_2021.yaml
```

Run recent market validation:

```bash
python scripts/run_recent_validation.py --config configs/recent_market_validation.yaml
```

Run rebalance frequency comparison:

```bash
python scripts/run_rebalance_frequency_comparison.py --config configs/rebalance_frequency_comparison.yaml
```

Run daily monitoring:

```bash
python scripts/run_daily_monitoring.py --config configs/korea_rally_2020_2021.yaml
```

Generate the monthly paper order plan:

```bash
python scripts/generate_monthly_order_plan.py --holdings live/current_holdings_template.csv --cash 10000000 --config configs/korea_rally_2020_2021.yaml --asof latest --outdir live
```

The order plan is for manual review only. It does not connect to a broker API and does not send orders.

Run the dashboard UI:

```bash
cd ui
npm install
npm run dev
```

Open `http://localhost:3000`.

## Results

Results are written under `results/`.

Typical files:

- `equity_curve.csv`
- `benchmark_curve.csv`
- `positions.csv`
- `trades.csv`
- `monthly_returns.csv`
- `summary.json`
- `report.md`
- `rebalance_frequency_comparison.csv`
- `daily_monitoring_status.csv`
- `daily_monitoring_report.md`
- `live/order_plan.csv`
- `live/order_plan.md`

## Dashboard UI

The `ui/` folder contains a Next.js read-only operating dashboard. It reads existing `results/` and `live/` files, shows empty states when files are missing, and does not implement broker connectivity, order routing, or automated trading.

## Limitations

- Survivorship bias is possible because the universe is fixed.
- Dividends are not included.
- Execution assumes rebalance-day close.
- Trading halt and administrative issue handling is simplified.
- The universe is limited to selected Korean large-cap equities.
- This project does not include broker API integration or automated trading.
