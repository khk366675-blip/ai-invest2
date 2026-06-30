from pathlib import Path

import pandas as pd

from src.analysis.order_plan import build_monthly_order_plan
from src.strategies.variants import VARIANT_A


def make_price_data(tics=("005930", "000660", "006800", "009150", "006400"), periods=150):
    dates = pd.bdate_range("2025-01-02", periods=periods).strftime("%Y-%m-%d")
    rows = []
    for n, tic in enumerate(tics):
        base = 10000 + n * 1000
        for i, date in enumerate(dates):
            close = base + i * (20 + n)
            rows.append({
                "date": date,
                "tic": tic,
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "volume": 1000,
                "amount": close * 1000 * (n + 1),
            })
    return pd.DataFrame(rows)


def make_holdings(rows=None):
    rows = rows or [
        {"tic": "005930", "name": "삼성전자", "quantity": 0, "avg_price": 0},
        {"tic": "000660", "name": "SK하이닉스", "quantity": 0, "avg_price": 0},
    ]
    return pd.DataFrame(rows)


def test_target_weights_respect_total_and_max_position():
    data = make_price_data()
    result = build_monthly_order_plan(data, make_holdings(), 100_000_000, VARIANT_A, "2025-07-31")

    assert result.target_stock_weight <= 1.0
    assert result.plan["target_weight"].max() <= 0.25


def test_cash_shortage_scales_buy_quantity_down():
    data = make_price_data()
    rich = build_monthly_order_plan(data, make_holdings(), 100_000_000, VARIANT_A, "2025-07-31")
    poor = build_monthly_order_plan(data, make_holdings(), 10_000, VARIANT_A, "2025-07-31")

    assert poor.plan["order_quantity"].sum() < rich.plan["order_quantity"].sum()
    assert poor.projected_cash >= 0


def test_sell_quantity_never_exceeds_current_holding():
    data = make_price_data()
    holdings = make_holdings([
        {"tic": "005930", "name": "삼성전자", "quantity": 3, "avg_price": 10000},
        {"tic": "123456", "name": "Unknown", "quantity": 7, "avg_price": 10000},
    ])
    result = build_monthly_order_plan(data, holdings, 0, VARIANT_A, "2025-07-31")
    merged = result.plan.set_index("tic")

    for tic, row in merged.iterrows():
        if row["action"] == "SELL":
            current_qty = int(holdings.loc[holdings["tic"].astype(str).str.zfill(6).eq(tic), "quantity"].iloc[0])
            assert int(row["order_quantity"]) <= current_qty


def test_missing_price_data_is_excluded_from_orders():
    data = make_price_data(tics=("005930", "000660"))
    holdings = make_holdings([{"tic": "999999", "name": "Missing", "quantity": 10, "avg_price": 1000}])
    result = build_monthly_order_plan(data, holdings, 1_000_000, VARIANT_A, "2025-07-31")
    row = result.plan.loc[result.plan["tic"].eq("999999")].iloc[0]

    assert row["action"] == "HOLD"
    assert row["order_quantity"] == 0
    assert row["reason"] == "price_data_missing_order_excluded"


def test_no_broker_or_order_api_calls_in_script():
    script = Path("scripts/generate_monthly_order_plan.py").read_text(encoding="utf-8").lower()
    forbidden = ["requests.", "kis", "kiwoom", "send_order", "place_order", "create_order"]

    assert not any(token in script for token in forbidden)
