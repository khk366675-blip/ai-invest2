from __future__ import annotations

import pandas as pd

from src.backtest.engine import run_backtest
from src.backtest.metrics import benchmark_curve, summary


def compare_variants(data: pd.DataFrame, kospi: pd.DataFrame, variants: list[dict], start_date: str, end_date: str) -> pd.DataFrame:
    rows = []
    for variant in variants:
        equity, positions, trades, _signals = run_backtest(data, variant, start_date, end_date, variant.get("rebalance_frequency", "monthly"))
        bench = benchmark_curve(kospi, equity)
        row = summary(equity, bench, trades)
        row["variant"] = variant["name"]
        row["top_n"] = variant["top_n"]
        row["momentum_window"] = variant["momentum_window"]
        row["trend_window"] = variant["trend_window"]
        row["max_position"] = variant["max_position"]
        rows.append(row)
    return pd.DataFrame(rows)

