# Live Review Inputs

This folder is for paper trading and manual review inputs only.

No broker API, order routing, or automated trading is implemented.

Edit `current_holdings_template.csv` with current quantities and average prices, then run:

```bash
python scripts/generate_monthly_order_plan.py --holdings live/current_holdings_template.csv --cash 10000000 --config configs/korea_rally_2020_2021.yaml --asof latest --outdir live
```

Outputs:

- `live/order_plan.csv`
- `live/order_plan.md`

The generated files are review aids, not order instructions.
