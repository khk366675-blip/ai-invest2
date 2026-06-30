from __future__ import annotations

import pandas as pd

from src.strategies.momentum_strategy import current_signal


def build_current_signal(data: pd.DataFrame, variant: dict, asof_date: str | None = None) -> pd.DataFrame:
    asof = asof_date or max(data["date"])
    signal = current_signal(data, asof, variant)
    selected_count = int(signal["selected"].sum()) if not signal.empty else 0
    target_stock_exposure = float(signal.loc[signal["selected"], "target_weight"].sum()) if not signal.empty else 0.0
    signal["selected_count"] = selected_count
    signal["target_stock_exposure"] = target_stock_exposure
    signal["target_cash_weight"] = max(0.0, 1.0 - target_stock_exposure)
    return signal

