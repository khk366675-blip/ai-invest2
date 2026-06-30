from __future__ import annotations

import pandas as pd

from src.analysis.current_signal import build_current_signal


def build_daily_monitoring_status(data: pd.DataFrame, benchmark: pd.DataFrame, variant: dict) -> pd.DataFrame:
    signal = build_current_signal(data, variant)
    rows = []
    selected = signal.loc[signal["selected"]].copy()
    bm = benchmark.copy()
    bm["date_dt"] = pd.to_datetime(bm["date"])
    latest = bm["date_dt"].max()
    month = bm.loc[bm["date_dt"].dt.to_period("M") == latest.to_period("M")]
    drawdown = float(month["close"].iloc[-1] / month["close"].max() - 1.0) if not month.empty else 0.0
    rows.append({"date": latest.strftime("%Y-%m-%d"), "check": "kospi_month_high_drawdown", "ticker": "", "status": "alert" if drawdown <= -0.10 else "ok", "value": drawdown, "message": "alert only; wait for monthly rebalance"})
    for row in selected.itertuples(index=False):
        rows.append({"date": row.signal_date, "check": "selected_below_60ma", "ticker": row.tic, "status": "alert" if row.close_signal < row.trend_ma_signal else "ok", "value": row.close_signal - row.trend_ma_signal, "message": "alert only; no intramonth order"})
        rows.append({"date": row.signal_date, "check": "selected_120d_momentum_negative", "ticker": row.tic, "status": "alert" if row.momentum_return < 0 else "ok", "value": row.momentum_return, "message": "alert only; no intramonth order"})
    rows.append({"date": signal["signal_date"].iloc[0] if not signal.empty else "", "check": "selected_candidate_count", "ticker": "", "status": "alert" if int(signal["selected"].sum()) < 3 else "ok", "value": int(signal["selected"].sum()), "message": "alert only; wait for monthly rebalance"})
    return pd.DataFrame(rows)
