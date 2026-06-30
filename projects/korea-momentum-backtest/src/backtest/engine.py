from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from src.strategies.momentum_strategy import rebalance_dates, select_targets, trading_dates

INITIAL_CAPITAL = 100_000_000.0
BUY_FEE = 0.00015
SELL_FEE = 0.00015
SELL_TAX = 0.0023
BUY_SLIPPAGE = 0.0005
SELL_SLIPPAGE = 0.0005


@dataclass
class Trade:
    date: str
    tic: str
    side: str
    shares: int
    price: float
    gross_amount: float
    fee: float
    tax: float
    slippage: float
    total_cost: float
    cash_after: float


def buy_cost_rate() -> float:
    return BUY_FEE + BUY_SLIPPAGE


def sell_cost_rate() -> float:
    return SELL_FEE + SELL_TAX + SELL_SLIPPAGE


def current_portfolio_value(cash: float, shares: dict[str, int], prices: dict[str, float], last_prices: dict[str, float]) -> float:
    value = cash
    for tic, qty in shares.items():
        price = prices.get(tic, last_prices.get(tic))
        if price is not None:
            value += qty * price
    return float(value)


def should_threshold_rebalance(
    shares: dict[str, int],
    prices: dict[str, float],
    last_prices: dict[str, float],
    pv: float,
    targets: dict[str, float],
    signals: pd.DataFrame,
    threshold: dict,
) -> bool:
    if not shares and targets:
        return True
    weight_diff = float(threshold.get("weight_diff_pct", 0.05))
    exposure_diff = float(threshold.get("exposure_diff_pct", 0.10))
    rank_improvement = int(threshold.get("rank_improvement", 2))
    signal_by_tic = signals.set_index("tic") if not signals.empty else pd.DataFrame()
    for tic in shares:
        if tic not in signal_by_tic.index or not bool(signal_by_tic.loc[tic, "eligible"]):
            return True
    rank_map = signals.dropna(subset=["momentum_rank"]).set_index("tic")["momentum_rank"].to_dict()
    held_ranks = [float(rank_map[tic]) for tic in shares if tic in rank_map]
    if held_ranks:
        worst_held = max(held_ranks)
        for tic in targets:
            if tic not in shares and tic in rank_map and float(rank_map[tic]) <= worst_held - rank_improvement:
                return True
    weights = {}
    for tic, qty in shares.items():
        price = prices.get(tic, last_prices.get(tic))
        if price is not None and pv:
            weights[tic] = qty * price / pv
    if any(abs(targets.get(tic, 0.0) - weights.get(tic, 0.0)) >= weight_diff for tic in set(weights) | set(targets)):
        return True
    return abs(sum(targets.values()) - sum(weights.values())) >= exposure_diff


def run_backtest(
    data: pd.DataFrame,
    variant: dict,
    start_date: str,
    end_date: str,
    rebalance_frequency: str = "monthly",
    threshold: dict | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cash = INITIAL_CAPITAL
    shares: dict[str, int] = {}
    last_prices: dict[str, float] = {}
    trades: list[Trade] = []
    equity_rows = []
    position_rows = []
    signal_rows = []
    rebal_dates = set(rebalance_dates(data, start_date, end_date, rebalance_frequency))
    threshold = threshold or {}

    for date in trading_dates(data, start_date, end_date):
        day = data.loc[data["date"] == date]
        prices = {str(row.tic).zfill(6): float(row.close) for row in day.itertuples()}
        last_prices.update(prices)

        if date in rebal_dates:
            targets, signals = select_targets(data, date, variant)
            execute = rebalance_frequency != "daily_threshold"
            pv = current_portfolio_value(cash, shares, prices, last_prices)
            if rebalance_frequency == "daily_threshold":
                execute = should_threshold_rebalance(shares, prices, last_prices, pv, targets, signals, threshold)
            if not signals.empty:
                log = signals.copy()
                log["orders_executed"] = execute
                log["rebalance_frequency"] = rebalance_frequency
                signal_rows.append(log)
            if execute:
                all_tics = sorted(set(shares) | set(targets))
                sell_orders = []
                buy_orders = []
                for tic in all_tics:
                    if tic not in prices:
                        continue
                    price = prices[tic]
                    target_value = pv * targets.get(tic, 0.0)
                    current_value = shares.get(tic, 0) * price
                    diff = target_value - current_value
                    if diff < -price:
                        qty = min(shares.get(tic, 0), int(abs(diff) // price))
                        if qty > 0:
                            sell_orders.append((tic, qty, price))
                    elif diff > price:
                        qty = int(diff // (price * (1.0 + buy_cost_rate())))
                        if qty > 0:
                            buy_orders.append((tic, qty, price))
                for tic, qty, price in sell_orders:
                    gross = qty * price
                    fee = gross * SELL_FEE
                    tax = gross * SELL_TAX
                    slip = gross * SELL_SLIPPAGE
                    cost = fee + tax + slip
                    cash += gross - cost
                    remain = shares.get(tic, 0) - qty
                    if remain > 0:
                        shares[tic] = remain
                    else:
                        shares.pop(tic, None)
                    trades.append(Trade(date, tic, "sell", qty, price, gross, fee, tax, slip, cost, cash))
                required = sum(qty * price * (1.0 + buy_cost_rate()) for tic, qty, price in buy_orders)
                if required > cash and required > 0:
                    scale = cash / required
                    buy_orders = [(tic, int(qty * scale), price) for tic, qty, price in buy_orders]
                for tic, qty, price in buy_orders:
                    if qty <= 0:
                        continue
                    gross = qty * price
                    fee = gross * BUY_FEE
                    slip = gross * BUY_SLIPPAGE
                    cost = fee + slip
                    cash_needed = gross + cost
                    if cash_needed > cash:
                        qty = int(cash // (price * (1.0 + buy_cost_rate())))
                        gross = qty * price
                        fee = gross * BUY_FEE
                        slip = gross * BUY_SLIPPAGE
                        cost = fee + slip
                        cash_needed = gross + cost
                    if qty <= 0:
                        continue
                    cash -= cash_needed
                    shares[tic] = shares.get(tic, 0) + qty
                    trades.append(Trade(date, tic, "buy", qty, price, gross, fee, 0.0, slip, cost, cash))

        position_value = 0.0
        values = {}
        for tic, qty in sorted(shares.items()):
            price = prices.get(tic, last_prices.get(tic))
            if price is None:
                continue
            values[tic] = qty * price
            position_value += values[tic]
        portfolio_value = cash + position_value
        prev = equity_rows[-1]["portfolio_value"] if equity_rows else INITIAL_CAPITAL
        equity_rows.append({"date": date, "portfolio_value": portfolio_value, "cash": cash, "positions_value": position_value, "cash_weight": cash / portfolio_value if portfolio_value else 0.0, "daily_return": portfolio_value / prev - 1.0 if prev else 0.0})
        for tic, value in values.items():
            position_rows.append({"date": date, "tic": tic, "shares": shares[tic], "price": prices.get(tic, last_prices.get(tic)), "market_value": value, "weight": value / portfolio_value if portfolio_value else 0.0})

    return (
        pd.DataFrame(equity_rows),
        pd.DataFrame(position_rows),
        pd.DataFrame([t.__dict__ for t in trades]),
        pd.concat(signal_rows, ignore_index=True) if signal_rows else pd.DataFrame(),
    )
