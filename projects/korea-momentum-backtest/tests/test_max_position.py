import pandas as pd

from src.strategies.momentum_strategy import select_targets


def test_target_weights_do_not_exceed_max_position():
    dates = pd.bdate_range("2023-01-02", periods=130).strftime("%Y-%m-%d")
    rows = []
    for tic in ["000001", "000002", "000003", "000004"]:
        for i, date in enumerate(dates):
            close = 100 + i
            rows.append({"date": date, "tic": tic, "close": close, "amount": close * 1000})
    data = pd.DataFrame(rows)
    variant = {"name": "T", "top_n": 3, "momentum_window": 20, "trend_window": 10, "max_position": 0.25}
    targets, _signals = select_targets(data, dates[-1], variant)
    assert all(weight <= 0.25 for weight in targets.values())

