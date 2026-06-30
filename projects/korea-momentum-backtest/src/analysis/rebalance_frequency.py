from __future__ import annotations

import pandas as pd

from src.backtest.engine import run_backtest
from src.backtest.metrics import benchmark_curve, summary


def compare_rebalance_frequency(data: pd.DataFrame, kospi: pd.DataFrame, variant: dict, start_date: str, end_date: str, threshold: dict | None = None) -> pd.DataFrame:
    rows = []
    for frequency in ["monthly", "weekly", "daily", "daily_threshold"]:
        equity, _positions, trades, _signals = run_backtest(data, variant, start_date, end_date, frequency, threshold)
        bench = benchmark_curve(kospi, equity)
        row = summary(equity, bench, trades)
        row["rebalance_frequency"] = frequency
        rows.append(row)
    return pd.DataFrame(rows)

