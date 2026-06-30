from __future__ import annotations

import numpy as np
import pandas as pd

from src.backtest.engine import INITIAL_CAPITAL


def benchmark_curve(kospi: pd.DataFrame, equity: pd.DataFrame) -> pd.DataFrame:
    frame = equity[["date"]].merge(kospi[["date", "close"]], on="date", how="inner")
    if frame.empty:
        raise RuntimeError("Benchmark dates do not overlap with strategy dates.")
    frame["benchmark_value"] = INITIAL_CAPITAL * frame["close"] / float(frame.iloc[0]["close"])
    frame = frame[["date", "benchmark_value"]]
    frame["benchmark_return"] = frame["benchmark_value"].pct_change().fillna(0.0)
    return frame


def monthly_returns(equity: pd.DataFrame) -> pd.DataFrame:
    frame = equity.copy()
    frame["date_dt"] = pd.to_datetime(frame["date"])
    month_end = frame.groupby(frame["date_dt"].dt.to_period("M")).tail(1).copy()
    month_end["monthly_return"] = month_end["portfolio_value"].pct_change()
    if not month_end.empty:
        first = month_end.index[0]
        month_end.loc[first, "monthly_return"] = month_end.loc[first, "portfolio_value"] / INITIAL_CAPITAL - 1.0
    month_end["month"] = month_end["date_dt"].dt.strftime("%Y-%m")
    return month_end[["month", "monthly_return"]].reset_index(drop=True)


def cash_exposure(equity: pd.DataFrame, positions: pd.DataFrame) -> pd.DataFrame:
    counts = positions.groupby("date")["tic"].nunique() if not positions.empty else pd.Series(dtype=float)
    out = equity[["date", "portfolio_value", "positions_value", "cash", "cash_weight"]].copy()
    out = out.rename(columns={"positions_value": "stock_value"})
    out["stock_exposure"] = out["stock_value"] / out["portfolio_value"]
    out["number_of_holdings"] = out["date"].map(counts).fillna(0).astype(int)
    return out[["date", "portfolio_value", "stock_value", "cash", "stock_exposure", "cash_weight", "number_of_holdings"]]


def summary(equity: pd.DataFrame, benchmark: pd.DataFrame, trades: pd.DataFrame) -> dict:
    total_return = float(equity["portfolio_value"].iloc[-1] / INITIAL_CAPITAL - 1.0)
    benchmark_return = float(benchmark["benchmark_value"].iloc[-1] / INITIAL_CAPITAL - 1.0)
    daily = equity["daily_return"].fillna(0.0)
    days = max((pd.Timestamp(equity["date"].iloc[-1]) - pd.Timestamp(equity["date"].iloc[0])).days, 1)
    years = days / 365.25
    cagr = float((1.0 + total_return) ** (1.0 / years) - 1.0) if total_return > -1.0 else -1.0
    vol = float(daily.std(ddof=0) * np.sqrt(252)) if len(daily) else 0.0
    sharpe = float(daily.mean() / daily.std(ddof=0) * np.sqrt(252)) if daily.std(ddof=0) else 0.0
    dd = equity["portfolio_value"] / equity["portfolio_value"].cummax() - 1.0
    mdd = float(dd.min())
    gross = float(trades["gross_amount"].sum()) if not trades.empty else 0.0
    cost = float(trades["total_cost"].sum()) if not trades.empty else 0.0
    return {
        "strategy_return": total_return,
        "kospi_return": benchmark_return,
        "excess_return": total_return - benchmark_return,
        "cagr": cagr,
        "annualized_volatility": vol,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "calmar": float(cagr / abs(mdd)) if mdd < 0 else 0.0,
        "number_of_trades": int(len(trades)),
        "turnover": gross / float(equity["portfolio_value"].mean()) if not equity.empty else 0.0,
        "total_trade_cost": cost,
    }
