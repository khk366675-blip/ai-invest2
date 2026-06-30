# Korea Momentum Backtest Moved

The Korean stock momentum backtest has been separated into:

`projects/korea-momentum-backtest`

The main `ai-invest` project should remain focused on the investment report, debate agent, radar, and portfolio systems.

Run the separated project from its project root:

```bash
cd projects/korea-momentum-backtest
python scripts/run_backtest.py --config configs/korea_rally_2020_2021.yaml
python scripts/run_variant_comparison.py --config configs/korea_rally_2020_2021.yaml
python scripts/run_recent_validation.py --config configs/recent_market_validation.yaml
python scripts/run_rebalance_frequency_comparison.py --config configs/rebalance_frequency_comparison.yaml
python scripts/run_daily_monitoring.py --config configs/korea_rally_2020_2021.yaml
```

No broker API or automated trading functionality has been added.
