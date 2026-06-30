import pandas as pd

from src.backtest.engine import run_backtest


def make_data():
    dates = pd.bdate_range("2023-01-02", periods=150).strftime("%Y-%m-%d")
    rows = []
    for tic, base in [("000001", 100), ("000002", 90), ("000003", 80)]:
        for i, date in enumerate(dates):
            close = base + i
            rows.append({"date": date, "tic": tic, "open": close, "high": close, "low": close, "close": close, "volume": 1000, "amount": close * 1000})
    return pd.DataFrame(rows)


def test_run_backtest_returns_outputs():
    variant = {"name": "T", "top_n": 2, "momentum_window": 20, "trend_window": 10, "max_position": 0.25}
    equity, positions, trades, signals = run_backtest(make_data(), variant, "2023-01-02", "2023-07-31", "monthly")
    assert not equity.empty
    assert {"date", "portfolio_value", "cash"}.issubset(equity.columns)
    assert signals is not None

