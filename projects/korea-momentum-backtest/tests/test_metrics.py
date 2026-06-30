import pandas as pd

from src.backtest.metrics import benchmark_curve, summary


def test_benchmark_curve_aligns_to_equity_dates():
    equity = pd.DataFrame({"date": ["2024-01-02", "2024-01-03"], "portfolio_value": [100, 101]})
    kospi = pd.DataFrame({"date": ["2024-01-02", "2024-01-03"], "close": [100, 110]})
    bench = benchmark_curve(kospi, equity)
    assert list(bench["date"]) == ["2024-01-02", "2024-01-03"]
    assert bench["benchmark_value"].iloc[-1] > bench["benchmark_value"].iloc[0]


def test_summary_contains_core_metrics():
    equity = pd.DataFrame({
        "date": ["2024-01-02", "2024-01-03"],
        "portfolio_value": [100_000_000, 101_000_000],
        "daily_return": [0.0, 0.01],
    })
    benchmark = pd.DataFrame({"date": ["2024-01-02", "2024-01-03"], "benchmark_value": [100_000_000, 100_500_000]})
    trades = pd.DataFrame(columns=["gross_amount", "total_cost"])
    result = summary(equity, benchmark, trades)
    assert abs(result["strategy_return"] - 0.01) < 1e-12
    assert "max_drawdown" in result
