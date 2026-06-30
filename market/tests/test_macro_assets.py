from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd

from market import macro_assets


def _frame(days: int = 130, start_price: float = 100.0) -> pd.DataFrame:
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(days)]
    closes = [start_price + i for i in range(days)]
    return pd.DataFrame({"Close": closes}, index=pd.to_datetime(dates))


def test_build_asset_snapshot_calculates_common_metrics():
    values = [(f"2026-01-{(i % 28) + 1:02d}", 100.0 + i) for i in range(130)]

    metric = macro_assets.build_asset_snapshot(
        "sp500",
        "S&P 500",
        values,
        source="test",
        symbol="TEST",
    )

    assert metric["value"] == 229.0
    assert metric["change_1d_pct"] is not None
    assert metric["change_20d_pct"] is not None
    assert metric["change_60d_pct"] is not None
    assert metric["position_120d_pct"] == 100.0
    assert metric["freshness"] == "live"


def test_collect_macro_assets_keeps_asset_failures_independent(monkeypatch, tmp_path):
    class FakeFdr:
        def DataReader(self, symbol, start, end):
            if symbol == "BAD":
                raise RuntimeError("boom")
            return _frame()

    monkeypatch.setattr(macro_assets, "_load_fdr", lambda: FakeFdr())
    monkeypatch.setattr(macro_assets, "MARKET_MACRO_ASSET_CACHE_PATH", tmp_path / "macro_assets.json")
    monkeypatch.setattr(
        macro_assets,
        "MARKET_MACRO_ASSET_SYMBOLS",
        {
            "global": {
                "sp500": {"label": "S&P 500", "symbols": ["OK"]},
                "vix": {"label": "VIX", "symbols": ["BAD"]},
            },
            "korea": {"kospi": {"label": "KOSPI", "symbols": ["KOSPI"]}},
        },
    )

    result = macro_assets.collect_macro_asset_snapshots(force_refresh=True)

    assert result["global_assets"]["sp500"]["freshness"] == "live"
    assert result["global_assets"]["vix"]["freshness"] == "error"
    assert result["korea_assets"]["kospi"]["freshness"] == "live"
    assert result["source_status"]["global_assets_sp500"] == "ok"
    assert result["source_status"]["global_assets_vix"] == "error"
    assert result["source_status"]["korea_market_kospi"] == "ok"


def test_macro_summary_is_unknown_when_core_global_assets_missing():
    summary = macro_assets.build_macro_summary({}, {}, market_regime="neutral")

    assert summary["global_risk"] == "unknown"
    assert summary["korea_health"] == "unknown"
    assert summary["fx_pressure"] == "unknown"
    assert summary["commodity_pressure"] == "unknown"


def test_collect_macro_assets_sanitizes_cached_non_finite_numbers(monkeypatch, tmp_path):
    cache_path = tmp_path / "macro_assets.json"
    payload = {
        "generated_at": macro_assets._now_iso(),
        "global_assets": {
            "nasdaq100": {
                "label": "Nasdaq 100",
                "value": float("nan"),
                "change_1d_pct": float("inf"),
                "freshness": "live",
            }
        },
        "korea_assets": {},
        "source_status": {},
        "warnings": [],
    }
    cache_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setattr(macro_assets, "MARKET_MACRO_ASSET_CACHE_PATH", cache_path)
    result = macro_assets.collect_macro_asset_snapshots(force_refresh=False)

    assert result["global_assets"]["nasdaq100"]["value"] is None
    assert result["global_assets"]["nasdaq100"]["change_1d_pct"] is None
    assert result["global_assets"]["nasdaq100"]["freshness"] == "missing"
    assert result["source_status"]["global_assets_nasdaq100"] == "missing"
    json.dumps(result, allow_nan=False)
    summary = macro_assets.build_macro_summary({}, {}, market_regime="neutral")
    assert "누락" in summary["one_line"]
