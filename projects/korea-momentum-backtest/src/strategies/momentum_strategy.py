from __future__ import annotations

import numpy as np
import pandas as pd

LIQUIDITY_DAYS = 20
LIQUIDITY_BOTTOM_Q = 0.20


def trading_dates(data: pd.DataFrame, start_date: str, end_date: str) -> list[str]:
    mask = (data["date"] >= start_date) & (data["date"] <= end_date)
    return sorted(data.loc[mask, "date"].unique())


def rebalance_dates(data: pd.DataFrame, start_date: str, end_date: str, frequency: str = "monthly") -> list[str]:
    dates = pd.Series(pd.to_datetime(trading_dates(data, start_date, end_date)))
    if dates.empty:
        return []
    if frequency in {"daily", "daily_threshold"}:
        return [d.strftime("%Y-%m-%d") for d in dates.tolist()]
    if frequency == "weekly":
        grouped = dates.groupby(dates.dt.to_period("W-SUN")).min()
        return [d.strftime("%Y-%m-%d") for d in grouped.tolist()]
    if frequency == "monthly":
        grouped = dates.groupby(dates.dt.to_period("M")).min()
        return [d.strftime("%Y-%m-%d") for d in grouped.tolist()]
    raise ValueError(f"Unsupported rebalance frequency: {frequency}")


def previous_trading_date(data: pd.DataFrame, date: str) -> str | None:
    dates = sorted(data.loc[data["date"] < date, "date"].unique())
    return dates[-1] if dates else None


def select_targets(data: pd.DataFrame, rebalance_date: str, variant: dict) -> tuple[dict[str, float], pd.DataFrame]:
    signal_date = previous_trading_date(data, rebalance_date)
    if signal_date is None:
        return {}, pd.DataFrame()

    momentum_window = int(variant["momentum_window"])
    trend_window = int(variant["trend_window"])
    top_n = int(variant["top_n"])
    max_position = float(variant.get("max_position", 0.25))
    executable = set(data.loc[data["date"] == rebalance_date, "tic"].astype(str))
    rows = []
    for tic, tic_df in data.groupby("tic"):
        hist = tic_df.loc[tic_df["date"] <= signal_date].sort_values("date")
        row = {
            "rebalance_date": rebalance_date,
            "signal_date": signal_date,
            "tic": str(tic).zfill(6),
            "eligible": False,
            "selected": False,
            "momentum_rank": np.nan,
            "reason": "",
            "momentum_return": np.nan,
            "close_signal": np.nan,
            "trend_ma_signal": np.nan,
            "avg_amount_20": np.nan,
            "target_weight": 0.0,
        }
        if row["tic"] not in executable:
            row["reason"] = "missing_execution_price"
            rows.append(row)
            continue
        min_history = max(momentum_window + 1, trend_window, LIQUIDITY_DAYS)
        if len(hist) < min_history:
            row["reason"] = "insufficient_history"
            rows.append(row)
            continue
        close_now = float(hist.iloc[-1]["close"])
        close_past = float(hist.iloc[-momentum_window - 1]["close"])
        row["momentum_return"] = close_now / close_past - 1.0 if close_past else np.nan
        row["close_signal"] = close_now
        row["trend_ma_signal"] = float(hist.tail(trend_window)["close"].mean())
        row["avg_amount_20"] = float(hist.tail(LIQUIDITY_DAYS)["amount"].mean())
        rows.append(row)

    signals = pd.DataFrame(rows)
    if signals.empty:
        return {}, signals
    liquid_base = signals.dropna(subset=["avg_amount_20"])
    if liquid_base.empty:
        return {}, signals
    liquidity_threshold = float(liquid_base["avg_amount_20"].quantile(LIQUIDITY_BOTTOM_Q))
    eligible = (
        signals["momentum_return"].gt(0)
        & signals["close_signal"].gt(signals["trend_ma_signal"])
        & signals["avg_amount_20"].gt(liquidity_threshold)
    )
    signals.loc[eligible, "eligible"] = True
    signals.loc[eligible, "reason"] = "selected_pool"
    signals.loc[~eligible & signals["reason"].eq(""), "reason"] = "failed_signal_filter"
    signals.loc[signals["eligible"], "momentum_rank"] = signals.loc[signals["eligible"], "momentum_return"].rank(
        ascending=False, method="first"
    )
    selected = signals.loc[signals["eligible"]].sort_values("momentum_return", ascending=False).head(top_n)
    slot_weight = min(1.0 / top_n, max_position)
    targets = {str(row.tic).zfill(6): slot_weight for row in selected.itertuples(index=False)}
    signals["target_weight"] = signals["tic"].map(targets).fillna(0.0)
    signals["selected"] = signals["target_weight"].gt(0)
    return targets, signals.sort_values("momentum_return", ascending=False).reset_index(drop=True)


def current_signal(data: pd.DataFrame, asof_date: str, variant: dict) -> pd.DataFrame:
    # Reuse selection logic by treating asof_date as the signal date and adding a synthetic next day is avoided here.
    rows = []
    momentum_window = int(variant["momentum_window"])
    trend_window = int(variant["trend_window"])
    top_n = int(variant["top_n"])
    max_position = float(variant.get("max_position", 0.25))
    for tic, tic_df in data.groupby("tic"):
        hist = tic_df.loc[tic_df["date"] <= asof_date].sort_values("date")
        row = {"signal_date": asof_date, "tic": str(tic).zfill(6), "eligible": False, "selected": False, "momentum_rank": np.nan, "target_weight": 0.0}
        if len(hist) < max(momentum_window + 1, trend_window, LIQUIDITY_DAYS):
            row.update({"reason": "insufficient_history", "momentum_return": np.nan, "close_signal": np.nan, "trend_ma_signal": np.nan, "avg_amount_20": np.nan})
            rows.append(row)
            continue
        close_now = float(hist.iloc[-1]["close"])
        close_past = float(hist.iloc[-momentum_window - 1]["close"])
        row.update({
            "reason": "",
            "momentum_return": close_now / close_past - 1.0 if close_past else np.nan,
            "close_signal": close_now,
            "trend_ma_signal": float(hist.tail(trend_window)["close"].mean()),
            "avg_amount_20": float(hist.tail(LIQUIDITY_DAYS)["amount"].mean()),
        })
        rows.append(row)
    signals = pd.DataFrame(rows)
    threshold = float(signals["avg_amount_20"].dropna().quantile(LIQUIDITY_BOTTOM_Q)) if signals["avg_amount_20"].notna().any() else np.nan
    eligible = signals["momentum_return"].gt(0) & signals["close_signal"].gt(signals["trend_ma_signal"]) & signals["avg_amount_20"].gt(threshold)
    signals.loc[eligible, "eligible"] = True
    signals.loc[eligible, "reason"] = "selected_pool"
    signals.loc[~eligible & signals["reason"].eq(""), "reason"] = "failed_signal_filter"
    signals.loc[signals["eligible"], "momentum_rank"] = signals.loc[signals["eligible"], "momentum_return"].rank(ascending=False, method="first")
    selected = signals.loc[signals["eligible"]].sort_values("momentum_return", ascending=False).head(top_n)
    slot_weight = min(1.0 / top_n, max_position)
    selected_tics = set(selected["tic"])
    signals["selected"] = signals["tic"].isin(selected_tics)
    signals["target_weight"] = np.where(signals["selected"], slot_weight, 0.0)
    return signals.sort_values("momentum_return", ascending=False).reset_index(drop=True)
