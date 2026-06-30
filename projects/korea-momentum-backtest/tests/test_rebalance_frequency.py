import pandas as pd

from src.strategies.momentum_strategy import rebalance_dates


def test_monthly_weekly_daily_rebalance_counts_ordered():
    dates = pd.bdate_range("2024-01-02", periods=45).strftime("%Y-%m-%d")
    data = pd.DataFrame({"date": dates, "tic": "000001"})
    monthly = rebalance_dates(data, dates[0], dates[-1], "monthly")
    weekly = rebalance_dates(data, dates[0], dates[-1], "weekly")
    daily = rebalance_dates(data, dates[0], dates[-1], "daily")
    assert len(monthly) < len(weekly) < len(daily)
