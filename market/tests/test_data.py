"""Tests for market/data.py K-Market Risk Meter input collector."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture(autouse=True)
def _isolated_market_cache(monkeypatch, tmp_path):
    import market.data as data

    monkeypatch.setattr(data, "MARKET_DATA_CACHE_PATH", tmp_path / "market_risk_inputs.json")
    monkeypatch.setattr(data, "MARKET_DATA_CACHE_TTL_HOURS", 36)
    monkeypatch.setattr(data, "MARKET_DATA_MAX_STALE_DAYS", 7)
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: None)
    import market.manual_snapshot_uploads as uploads

    monkeypatch.setattr(uploads, "collect_manual_market_snapshot_uploads", lambda: {"status": "no_data", "warnings": []})


class FakeFdr:
    def __init__(
        self,
        *,
        kospi_closes: list[float] | None = None,
        kosdaq_closes: list[float] | None = None,
        usd_krw_closes: list[float] | None = None,
        kospi_listing: list[float] | None = None,
        kosdaq_listing: list[float] | None = None,
        fail_datareader: bool = False,
        fail_listing: bool = False,
        empty_kospi: bool = False,
        empty_kosdaq: bool = False,
        empty_listing: bool = False,
        empty_usdkrw: bool = False,
        fail_usdkrw: bool = False,
    ) -> None:
        self.kospi_closes = kospi_closes or [float(i) for i in range(1, 81)]
        self.kosdaq_closes = kosdaq_closes or [float(i) for i in range(1, 81)]
        self.usd_krw_closes = usd_krw_closes or [1300.0 + float(i) for i in range(25)]
        self.kospi_listing = kospi_listing or [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, -1.0, -1.0, -1.0, -1.0]
        self.kosdaq_listing = kosdaq_listing or [1.0, 1.0, 1.0, 1.0, 1.0, -1.0, -1.0, -1.0, -1.0, -1.0]
        self.fail_datareader = fail_datareader
        self.fail_listing = fail_listing
        self.empty_kospi = empty_kospi
        self.empty_kosdaq = empty_kosdaq
        self.empty_listing = empty_listing
        self.empty_usdkrw = empty_usdkrw
        self.fail_usdkrw = fail_usdkrw

    def DataReader(self, symbol, start, end):
        if self.fail_datareader:
            raise RuntimeError("FDR DataReader failed")
        if symbol == "KS11":
            if self.empty_kospi:
                return pd.DataFrame()
            return pd.DataFrame({"Close": self.kospi_closes})
        if symbol == "KQ11":
            if self.empty_kosdaq:
                return pd.DataFrame()
            return pd.DataFrame({"Close": self.kosdaq_closes})
        if symbol == "USD/KRW":
            if self.fail_usdkrw:
                raise RuntimeError("FDR USD/KRW failed")
            if self.empty_usdkrw:
                return pd.DataFrame()
            return pd.DataFrame({"Close": self.usd_krw_closes})
        return pd.DataFrame()

    def StockListing(self, market):
        if self.fail_listing:
            raise RuntimeError("FDR StockListing failed")
        if self.empty_listing:
            return pd.DataFrame()
        if market == "KOSPI":
            return pd.DataFrame({"ChagesRatio": self.kospi_listing})
        if market == "KOSDAQ":
            return pd.DataFrame({"ChagesRatio": self.kosdaq_listing})
        return pd.DataFrame()


class FakeStock:
    def __init__(
        self,
        *,
        kospi_closes: list[float] | None = None,
        kosdaq_closes: list[float] | None = None,
        breadth_values: list[float] | None = None,
        flow_values: list[float] | None = None,
        fail_breadth: bool = False,
        fail_flows: bool = False,
        empty_breadth_calls: int = 0,
        fail_for_end_dates: set | None = None,
        empty_for_end_dates: set | None = None,
    ) -> None:
        self.kospi_closes = kospi_closes or [float(i) for i in range(1, 81)]
        self.kosdaq_closes = kosdaq_closes or [float(i) for i in range(1, 81)]
        self.breadth_values = breadth_values or [1, 1, 1, 1, 1, 1, -1, -1, -1, -1]
        self.flow_values = flow_values or [100.0] * 20
        self.fail_breadth = fail_breadth
        self.fail_flows = fail_flows
        self.empty_breadth_calls = empty_breadth_calls
        self.breadth_call_count = 0
        # fail_for_end_dates: set of YYYYMMDD end-date strings that raise JSONDecodeError
        self.fail_for_end_dates: set = fail_for_end_dates or set()
        # empty_for_end_dates: set of YYYYMMDD end-date strings that return empty DataFrame
        self.empty_for_end_dates: set = empty_for_end_dates or set()

    def get_index_ohlcv_by_date(self, start, end, index_code):
        closes = self.kospi_closes if index_code == "1001" else self.kosdaq_closes
        return pd.DataFrame({"종가": closes})

    def get_market_ohlcv_by_ticker(self, trading_date, market="KOSPI"):
        if self.fail_breadth:
            raise RuntimeError("breadth unavailable")
        self.breadth_call_count += 1
        if self.breadth_call_count <= self.empty_breadth_calls:
            return pd.DataFrame()
        return pd.DataFrame({"등락률": self.breadth_values})

    def get_market_trading_value_by_date(self, start, end, market="KOSPI"):
        if self.fail_flows:
            raise RuntimeError("flow unavailable")
        if end in self.fail_for_end_dates:
            raise json.JSONDecodeError("Expecting value", "", 0)
        if end in self.empty_for_end_dates:
            return pd.DataFrame()
        return pd.DataFrame({"외국인합계": self.flow_values, "기관합계": [0.0] * len(self.flow_values)})


def test_collect_market_risk_inputs_required_keys(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    result = data.collect_market_risk_inputs()

    expected = {"kospi_trend", "kosdaq_trend", "breadth", "flows", "fx", "rates", "theme_concentration"}
    assert expected.issubset(result["inputs"].keys())
    assert expected.issubset(result["components"].keys())
    assert "pykrx" in result["source_status"]


def test_pykrx_missing_does_not_crash(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["kospi_trend"] is None
    assert result["inputs"]["kosdaq_trend"] is None
    assert result["source_status"]["pykrx"] == "missing"
    assert result["warnings"]


def test_uptrend_scores_above_neutral(monkeypatch):
    import market.data as data

    fake = FakeStock(kospi_closes=[float(i) for i in range(1, 81)])
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["kospi_trend"] > 50


def test_downtrend_scores_below_neutral(monkeypatch):
    import market.data as data

    fake = FakeStock(kospi_closes=[float(i) for i in range(120, 40, -1)])
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["kospi_trend"] < 50


def test_breadth_advancing_ratio(monkeypatch):
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    fake = FakeStock(breadth_values=[1, 1, 1, 1, 1, 1, -1, -1, -1, -1])
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["breadth"] == 60.0


def test_positive_flows_score_above_neutral(monkeypatch):
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    fake = FakeStock(flow_values=[100.0] * 20)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["flows"] > 50


def test_fx_missing_when_fdr_unavailable(monkeypatch):
    """FDR not available (autouse patches to None) → fx missing; no BOK key → rates unavailable."""
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.delenv("BOK_API_KEY", raising=False)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["fx"] is None
    assert result["inputs"]["rates"] is None
    assert result["components"]["fx"]["status"] == "missing"
    assert result["components"]["rates"]["status"] == "unavailable"


def test_theme_concentration_high_ratio_scores_low(monkeypatch, tmp_path):
    import market.data as data

    candidate_path = tmp_path / "candidate_registry.csv"
    positions_path = tmp_path / "portfolio_positions.csv"
    news_path = tmp_path / "news_impacts.json"
    candidate_path.write_text("code,name,theme\n000001,A,semiconductor\n000002,B,semiconductor\n", encoding="utf-8")
    positions_path.write_text("ticker,name,theme\n000003,C,semiconductor\n000004,D,battery\n", encoding="utf-8")
    news_path.write_text(json.dumps({"what_to_watch": []}), encoding="utf-8")

    monkeypatch.setattr(data, "CANDIDATE_REGISTRY_CSV", candidate_path)
    monkeypatch.setattr(data, "PORTFOLIO_POSITIONS_PATH", positions_path)
    monkeypatch.setattr(data, "NEWS_IMPACTS_JSON_PATH", news_path)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs()

    assert result["inputs"]["theme_concentration"] == 30.0
    assert result["components"]["theme_concentration"]["status"] == "ok"


def test_partial_success_status(monkeypatch):
    import market.data as data

    fake = FakeStock(fail_breadth=True, fail_flows=True)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs()

    assert result["source_status"]["pykrx"] == "partial"
    assert result["inputs"]["kospi_trend"] is not None
    assert result["inputs"]["breadth"] is None


def test_stock_database_is_not_required(monkeypatch, tmp_path):
    import market.data as data

    monkeypatch.setattr(data, "CANDIDATE_REGISTRY_CSV", tmp_path / "missing_candidate.csv")
    monkeypatch.setattr(data, "PORTFOLIO_POSITIONS_PATH", tmp_path / "missing_positions.csv")
    monkeypatch.setattr(data, "NEWS_IMPACTS_JSON_PATH", tmp_path / "missing_news.json")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())

    result = data.collect_market_risk_inputs()

    assert "stock_database" not in json.dumps(result, ensure_ascii=False)
    assert "inputs" in result


def _cache_payload(generated_at: str | None = None) -> dict:
    return {
        "generated_at": generated_at or datetime.now().isoformat(timespec="seconds"),
        "trading_date": "2026-05-07",
        "inputs": {
            "kospi_trend": 62,
            "kosdaq_trend": 58,
            "breadth": 51,
            "flows": 47,
            "fx": None,
            "rates": None,
            "theme_concentration": 30,
        },
        "components": {
            "kospi_trend": {"score": 62, "reason": "cached kospi", "source": "pykrx", "status": "ok"},
            "kosdaq_trend": {"score": 58, "reason": "cached kosdaq", "source": "pykrx", "status": "ok"},
            "breadth": {"score": 51, "reason": "cached breadth", "source": "pykrx", "status": "ok"},
            "flows": {"score": 47, "reason": "cached flows", "source": "pykrx", "status": "ok"},
            "fx": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "rates": {"score": None, "reason": "not implemented", "source": "fallback", "status": "not_implemented"},
            "theme_concentration": {"score": 30, "reason": "cached theme", "source": "local_files", "status": "ok"},
        },
        "source_status": {"pykrx": "ok", "fx": "not_implemented", "rates": "not_implemented"},
        "warnings": [],
    }


def test_live_success_writes_cache(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert Path(data.MARKET_DATA_CACHE_PATH).exists()
    assert result["cache"]["status"] == "updated"
    cached = json.loads(Path(data.MARKET_DATA_CACHE_PATH).read_text(encoding="utf-8"))
    assert cached["inputs"]["kospi_trend"] is not None


def test_theme_only_result_does_not_write_market_cache(monkeypatch, tmp_path):
    import market.data as data

    positions_path = tmp_path / "positions.csv"
    positions_path.write_text("ticker,name,theme\nKRW,Cash,cash\n", encoding="utf-8")
    monkeypatch.setattr(data, "PORTFOLIO_POSITIONS_PATH", positions_path)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["theme_concentration"] is not None
    assert result["inputs"]["kospi_trend"] is None
    assert not Path(data.MARKET_DATA_CACHE_PATH).exists()
    assert result["cache"]["used"] is False


def test_fresh_cache_skips_live_fetch(monkeypatch):
    import market.data as data

    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload()), encoding="utf-8")

    def fail_if_called():
        raise AssertionError("live fetch should not be called for fresh cache")

    monkeypatch.setattr(data, "_load_pykrx_stock", fail_if_called)
    result = data.collect_market_risk_inputs()

    assert result["status"] == "cached"
    assert result["cache"]["used"] is True
    assert result["cache"]["status"] == "fresh"
    assert result["source_status"]["market_data_cache"] == "fresh"


def test_force_refresh_ignores_fresh_cache(monkeypatch):
    import market.data as data

    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload()), encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["status"] in {"ok", "partial"}
    assert result["cache"]["used"] is False
    assert result["source_status"]["market_data_cache"] == "updated"


def test_live_failure_uses_stale_cache_when_allowed(monkeypatch):
    import market.data as data

    old = (datetime.now() - timedelta(hours=48)).isoformat(timespec="seconds")
    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload(old)), encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs(force_refresh=True, allow_stale_cache=True)

    assert result["status"] == "stale_cache"
    assert result["cache"]["used"] is True
    assert result["cache"]["status"] == "stale"
    assert result["data_freshness"]["uses_stale_market_data"] is True
    assert any("stale market data cache" in warning for warning in result["warnings"])


def test_live_failure_does_not_use_stale_cache_when_disabled(monkeypatch):
    import market.data as data

    old = (datetime.now() - timedelta(hours=48)).isoformat(timespec="seconds")
    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload(old)), encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs(force_refresh=True, allow_stale_cache=False)

    assert result["cache"]["used"] is False
    assert result["cache"]["status"] == "stale"
    assert result["inputs"]["kospi_trend"] is None


def test_expired_cache_is_not_used(monkeypatch):
    import market.data as data

    old = (datetime.now() - timedelta(days=10)).isoformat(timespec="seconds")
    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload(old)), encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["cache"]["used"] is False
    assert result["cache"]["status"] == "expired"
    assert result["inputs"]["kospi_trend"] is None
    assert any("cache expired" in warning for warning in result["warnings"])


def test_cache_metadata_includes_age(monkeypatch):
    import market.data as data

    old = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")
    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload(old)), encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs()

    assert result["cache"]["used"] is True
    assert result["cache"]["generated_at"]
    assert isinstance(result["cache"]["age_hours"], float)


def test_cache_parse_failure_warns_and_attempts_live(monkeypatch):
    import market.data as data

    Path(data.MARKET_DATA_CACHE_PATH).write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())

    result = data.collect_market_risk_inputs()

    assert any("could not be parsed" in warning for warning in result["warnings"])
    assert result["inputs"]["kospi_trend"] is not None


def test_cache_write_failure_does_not_fail_collection(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.setattr(data, "_write_market_data_cache", lambda payload: (_ for _ in ()).throw(OSError("disk full")))

    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["kospi_trend"] is not None
    assert result["source_status"]["market_data_cache"] == "error"
    assert any("cache write failed" in warning for warning in result["warnings"])


def test_recent_trading_date_fallback(monkeypatch):
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    fake = FakeStock(empty_breadth_calls=2)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)

    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] == 60.0
    assert fake.breadth_call_count >= 3


# ---------------------------------------------------------------------------
# FDR-specific tests
# ---------------------------------------------------------------------------


def test_fdr_index_trend_normal_data(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["kospi_trend"] is not None
    assert result["inputs"]["kosdaq_trend"] is not None
    assert result["components"]["kospi_trend"]["source"] == "FinanceDataReader"
    assert result["components"]["kospi_trend"]["status"] == "ok"
    assert result["components"]["kosdaq_trend"]["status"] == "ok"
    assert result["source_status"]["fdr"] in ("ok", "partial")


def test_fdr_empty_dataframe_component_missing(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(empty_kospi=True, empty_kosdaq=True))
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["kospi_trend"] is None
    assert result["inputs"]["kosdaq_trend"] is None
    assert result["components"]["kospi_trend"]["status"] in ("error", "missing")
    assert result["components"]["kosdaq_trend"]["status"] in ("error", "missing")


def test_fdr_stock_listing_changes_ratio_breadth(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] is not None
    assert result["components"]["breadth"]["status"] == "ok"
    assert result["components"]["breadth"]["source"] == "FinanceDataReader"


def test_fdr_stock_listing_no_change_ratio_breadth_error(monkeypatch):
    import market.data as data

    class _FdrNoRatio:
        def DataReader(self, symbol, start, end):
            return pd.DataFrame({"Close": [float(i) for i in range(1, 81)]})

        def StockListing(self, market):
            return pd.DataFrame({"Symbol": ["A", "B", "C"]})

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: _FdrNoRatio())
    # Isolate FDR path: no pykrx fallback for breadth in this test
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] is None
    assert result["components"]["breadth"]["status"] in ("error", "missing")


def test_fdr_path_flows_missing_when_pykrx_unavailable(monkeypatch):
    """FDR path: flows missing when pykrx is not available."""
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["flows"] is None
    assert result["components"]["flows"]["status"] == "missing"
    assert result["source_status"]["flows"] == "missing"


def test_fdr_live_success_writes_cache(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert Path(data.MARKET_DATA_CACHE_PATH).exists()
    assert result["cache"]["status"] == "updated"
    cached = json.loads(Path(data.MARKET_DATA_CACHE_PATH).read_text(encoding="utf-8"))
    assert cached["inputs"]["kospi_trend"] is not None
    assert cached["source_status"]["fdr"] in ("ok", "partial")


def test_fdr_failure_uses_stale_cache(monkeypatch):
    import market.data as data

    old = (datetime.now() - timedelta(hours=48)).isoformat(timespec="seconds")
    Path(data.MARKET_DATA_CACHE_PATH).write_text(json.dumps(_cache_payload(old)), encoding="utf-8")
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(fail_datareader=True, fail_listing=True))
    # Isolate FDR path: no pykrx fallback so all market components fail → stale cache used
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)

    result = data.collect_market_risk_inputs(force_refresh=True, allow_stale_cache=True)

    assert result["status"] == "stale_cache"
    assert result["cache"]["used"] is True
    assert result["data_freshness"]["uses_stale_market_data"] is True
    assert any("stale market data cache" in w for w in result["warnings"])


def test_fdr_import_failure_no_crash(monkeypatch):
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["kospi_trend"] is None
    assert result["source_status"]["fdr"] == "missing"
    assert result["source_status"]["pykrx"] == "missing"
    assert any("FinanceDataReader is unavailable" in w for w in result["warnings"])


# ---------------------------------------------------------------------------
# M-3: FX component tests
# ---------------------------------------------------------------------------


def test_fx_fdr_success(monkeypatch):
    """FDR returns USD/KRW data → fx component ok, source FinanceDataReader."""
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["fx"] is not None
    assert result["components"]["fx"]["status"] == "ok"
    assert result["components"]["fx"]["source"] == "FinanceDataReader"
    assert result["source_status"]["fx"] == "ok"


def test_fx_fdr_empty_is_missing(monkeypatch):
    """FDR returns empty DataFrame for USD/KRW → fx missing."""
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(empty_usdkrw=True))
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["fx"] is None
    assert result["components"]["fx"]["status"] == "missing"


def test_fx_fdr_error_does_not_crash(monkeypatch):
    """FDR USD/KRW raises exception → fx error, no crash."""
    import market.data as data

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(fail_usdkrw=True))
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["fx"] is None
    assert result["components"]["fx"]["status"] == "error"


def test_fx_krw_weakening_scores_below_neutral(monkeypatch):
    """Steadily rising USD/KRW (KRW weakening) → fx score below 50."""
    import market.data as data

    # Prices rise ~8% over 25 days (KRW weakening)
    closes = [1200.0 + i * 4.0 for i in range(25)]
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(usd_krw_closes=closes))
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["fx"] is not None
    assert result["inputs"]["fx"] < 50


def test_fx_krw_strengthening_scores_above_neutral(monkeypatch):
    """Falling USD/KRW (KRW strengthening) → fx score above 50."""
    import market.data as data

    # Prices fall over 25 days (KRW strengthening)
    closes = [1400.0 - i * 5.0 for i in range(25)]
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(usd_krw_closes=closes))
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["fx"] is not None
    assert result["inputs"]["fx"] > 50


# ---------------------------------------------------------------------------
# M-3: Rates component tests
# ---------------------------------------------------------------------------


def test_rates_bok_unavailable_when_no_key(monkeypatch):
    """No BOK_API_KEY → rates unavailable."""
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.delenv("BOK_API_KEY", raising=False)
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["rates"] is None
    assert result["components"]["rates"]["status"] == "unavailable"
    assert result["source_status"]["rates"] == "unavailable"


def test_rates_bok_success(monkeypatch):
    """Mock BOK API returns rate rows → rates component ok:bok."""
    import market.data as data

    def _fake_bok(url, timeout=10):
        rows = [{"DATA_VALUE": str(3.0 + i * 0.01)} for i in range(25)]
        return {"StatisticSearch": {"row": rows}}

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.setattr(data, "_bok_api_request", _fake_bok)
    monkeypatch.setenv("BOK_API_KEY", "test-key")
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["rates"] is not None
    assert result["components"]["rates"]["status"] == "ok:bok"
    assert result["source_status"]["rates"] == "ok:bok"


def test_rates_bok_rising_scores_below_neutral(monkeypatch):
    """Rates rising 50+ bp over 20 days → rates score below 50."""
    import market.data as data

    # 25 rows; latest much higher than base20 (>50bp rise)
    rows_base = [{"DATA_VALUE": str(2.5)} for _ in range(5)]
    rows_rising = [{"DATA_VALUE": str(2.5 + i * 0.04)} for i in range(20)]

    def _fake_bok(url, timeout=10):
        return {"StatisticSearch": {"row": rows_base + rows_rising}}

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.setattr(data, "_bok_api_request", _fake_bok)
    monkeypatch.setenv("BOK_API_KEY", "test-key")
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["rates"] is not None
    assert result["inputs"]["rates"] < 50


def test_rates_bok_error_does_not_crash(monkeypatch):
    """BOK API raises for all sources → rates error, no crash."""
    import market.data as data

    def _fail_bok(url, timeout=10):
        raise RuntimeError("BOK network error")

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: FakeStock())
    monkeypatch.setattr(data, "_bok_api_request", _fail_bok)
    monkeypatch.setenv("BOK_API_KEY", "test-key")
    result = data.collect_market_risk_inputs()

    assert result["inputs"]["rates"] is None
    assert result["components"]["rates"]["status"] == "error"


def test_source_status_fx_rates_in_cache(monkeypatch):
    """Live fetch writes cache with fx and rates source_status."""
    import market.data as data

    def _fake_bok(url, timeout=10):
        rows = [{"DATA_VALUE": "3.0"} for _ in range(25)]
        return {"StatisticSearch": {"row": rows}}

    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr())
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    monkeypatch.setattr(data, "_bok_api_request", _fake_bok)
    monkeypatch.setenv("BOK_API_KEY", "test-key")
    data.collect_market_risk_inputs(force_refresh=True)

    cached = json.loads(Path(data.MARKET_DATA_CACHE_PATH).read_text(encoding="utf-8"))
    assert "fx" in cached["source_status"]
    assert "rates" in cached["source_status"]
    assert cached["source_status"]["fx"] in ("ok", "missing", "error")
    assert cached["source_status"]["rates"] in ("ok:bok", "error", "unavailable")


# ---------------------------------------------------------------------------
# M-3.1: Investor flows recent-trading-day fallback tests
# ---------------------------------------------------------------------------

_FIXED_TODAY = date(2026, 5, 9)
_TODAY_STR = _FIXED_TODAY.strftime("%Y%m%d")          # "20260509"
_YEST_STR  = (_FIXED_TODAY - timedelta(days=1)).strftime("%Y%m%d")  # "20260508"
_D2_STR    = (_FIXED_TODAY - timedelta(days=2)).strftime("%Y%m%d")
_D3_STR    = (_FIXED_TODAY - timedelta(days=3)).strftime("%Y%m%d")


def test_flows_today_success_no_fallback(monkeypatch):
    """Today fetch succeeds → fallback_used=False, status=ok, no warning."""
    import market.data as data

    fake = FakeStock()  # all dates succeed
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "ok"
    assert comp["latest"]["fallback_used"] is False
    assert comp["latest"]["fallback_days"] == 0
    assert comp["latest"]["as_of"] == _FIXED_TODAY.strftime("%Y-%m-%d")
    assert comp["latest"]["requested_end_date"] == _FIXED_TODAY.strftime("%Y-%m-%d")
    assert warn is None


def test_flows_today_json_error_yesterday_success(monkeypatch):
    """Today raises JSONDecodeError → fallback to yesterday, status=ok:pykrx_recent."""
    import market.data as data

    fake = FakeStock(fail_for_end_dates={_TODAY_STR})
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "ok:pykrx_recent"
    assert comp["latest"]["fallback_used"] is True
    assert comp["latest"]["fallback_days"] == 1
    assert comp["latest"]["as_of"] == (_FIXED_TODAY - timedelta(days=1)).strftime("%Y-%m-%d")
    assert comp["latest"]["requested_end_date"] == _FIXED_TODAY.strftime("%Y-%m-%d")
    assert warn is not None
    assert "recent trading day" in warn


def test_flows_weekend_two_days_back_success(monkeypatch):
    """Today and yesterday fail (weekend) → 2 days back succeeds."""
    import market.data as data

    fake = FakeStock(fail_for_end_dates={_TODAY_STR, _YEST_STR})
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "ok:pykrx_recent"
    assert comp["latest"]["fallback_days"] == 2
    assert comp["latest"]["as_of"] == (_FIXED_TODAY - timedelta(days=2)).strftime("%Y-%m-%d")
    assert warn is not None


def test_flows_empty_df_triggers_fallback(monkeypatch):
    """Empty DataFrame (no rows) triggers next fallback candidate."""
    import market.data as data

    fake = FakeStock(empty_for_end_dates={_TODAY_STR, _YEST_STR})
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "ok:pykrx_recent"
    assert comp["latest"]["fallback_days"] == 2


def test_flows_no_investor_columns_triggers_fallback(monkeypatch):
    """DataFrame without 외국인/기관 columns → _sum_flow_values returns [] → next candidate."""
    import market.data as data

    class StockNoInvestorCols:
        _fail_dates: set

        def __init__(self, fail_dates):
            self._fail_dates = fail_dates

        def get_market_trading_value_by_date(self, start, end, market="KOSPI"):
            if end in self._fail_dates:
                return pd.DataFrame({"거래량": [1.0] * 20})
            return pd.DataFrame({"외국인합계": [100.0] * 20, "기관합계": [0.0] * 20})

    fake = StockNoInvestorCols(fail_dates={_TODAY_STR})
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "ok:pykrx_recent"
    assert comp["latest"]["fallback_days"] == 1


def test_flows_all_candidates_fail_returns_error(monkeypatch):
    """All 10 candidates fail → status=error, no crash."""
    import market.data as data

    all_dates = {
        (_FIXED_TODAY - timedelta(days=i)).strftime("%Y%m%d") for i in range(11)
    }
    fake = FakeStock(fail_for_end_dates=all_dates)
    comp, warn = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["status"] == "error"
    assert comp["score"] is None
    assert comp["latest"]["as_of"] is None
    assert warn is None


def test_flows_fallback_warning_in_collect_result(monkeypatch):
    """When fallback used, warning propagated into collect_market_risk_inputs warnings."""
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    fake = FakeStock(fail_for_end_dates={_TODAY_STR})
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)

    # Patch _fetch_flows_with_fallback to inject fixed today
    original = data._fetch_flows_with_fallback

    def patched(stock, lookback, today=None):
        return original(stock, lookback, today=_FIXED_TODAY)

    monkeypatch.setattr(data, "_fetch_flows_with_fallback", patched)
    result = data.collect_market_risk_inputs()

    flow_warnings = [w for w in result.get("warnings", []) if "recent trading day" in w]
    assert len(flow_warnings) == 1
    assert result["components"]["flows"]["status"] == "ok:pykrx_recent"
    assert result["source_status"]["flows"] == "ok:pykrx_recent"


def test_flows_latest_fields_present(monkeypatch):
    """latest dict has all required fields on success."""
    import market.data as data

    fake = FakeStock()
    comp, _ = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    latest = comp["latest"]
    assert "as_of" in latest
    assert "requested_end_date" in latest
    assert "fallback_used" in latest
    assert "fallback_days" in latest
    assert "window_days" in latest
    assert "foreign_institution_net_buy" in latest
    assert latest["window_days"] > 0


def test_flows_requested_end_date_vs_as_of_differ_on_fallback(monkeypatch):
    """requested_end_date stays as today; as_of reflects actual data date."""
    import market.data as data

    fake = FakeStock(fail_for_end_dates={_TODAY_STR, _YEST_STR})
    comp, _ = data._fetch_flows_with_fallback(fake, 60, today=_FIXED_TODAY)

    assert comp["latest"]["requested_end_date"] == _FIXED_TODAY.strftime("%Y-%m-%d")
    assert comp["latest"]["as_of"] != comp["latest"]["requested_end_date"]


# ---------------------------------------------------------------------------
# M-3.4: KRX credential-gated breadth + flows
# ---------------------------------------------------------------------------


def test_no_krx_credentials_breadth_missing(monkeypatch):
    """No KRX_ID/PW → breadth status=missing, no pykrx call attempted."""
    import market.data as data

    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)
    fake = FakeStock()
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] is None
    assert result["components"]["breadth"]["status"] == "missing"
    assert fake.breadth_call_count == 0


def test_no_krx_credentials_flows_missing(monkeypatch):
    """No KRX_ID/PW → flows status=missing, KRX message in reason."""
    import market.data as data

    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)
    fake = FakeStock()
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["flows"] is None
    assert result["components"]["flows"]["status"] == "missing"
    assert "KRX_ID" in result["components"]["flows"]["reason"] or "KRX_PW" in result["components"]["flows"]["reason"]


def test_with_krx_credentials_flows_ok(monkeypatch):
    """KRX_ID + KRX_PW set → flows fetched from FakeStock → status ok."""
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    fake = FakeStock(flow_values=[100.0] * 20)
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["flows"] is not None
    assert result["components"]["flows"]["status"].startswith("ok")


def test_fdr_breadth_falls_back_to_pykrx_when_fdr_listing_fails(monkeypatch):
    """FDR StockListing blocked (fail_listing=True) + KRX creds → pykrx breadth used."""
    import market.data as data

    monkeypatch.setenv("KRX_ID", "test")
    monkeypatch.setenv("KRX_PW", "test")
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(fail_listing=True))
    fake_pykrx = FakeStock(breadth_values=[1, 1, 1, 1, 1, 1, 1, -1, -1, -1])  # 70% advancing
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake_pykrx)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] is not None
    assert result["components"]["breadth"]["status"].startswith("ok")
    assert result["components"]["breadth"]["source"] == "pykrx"


def test_fdr_breadth_no_pykrx_fallback_when_no_credentials(monkeypatch):
    """FDR StockListing blocked + no KRX creds → breadth stays missing (no pykrx fallback)."""
    import market.data as data

    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)
    monkeypatch.setattr(data, "_load_finance_data_reader", lambda: FakeFdr(fail_listing=True))
    fake_pykrx = FakeStock()
    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: fake_pykrx)
    result = data.collect_market_risk_inputs(force_refresh=True)

    assert result["inputs"]["breadth"] is None
    assert fake_pykrx.breadth_call_count == 0


def test_has_krx_credentials_helper(monkeypatch):
    """_has_krx_credentials returns True only when both vars are set."""
    import market.data as data

    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)
    assert data._has_krx_credentials() is False

    monkeypatch.setenv("KRX_ID", "user")
    assert data._has_krx_credentials() is False  # PW still missing

    monkeypatch.setenv("KRX_PW", "pass")
    assert data._has_krx_credentials() is True

    monkeypatch.setenv("KRX_ID", "  ")  # whitespace only
    assert data._has_krx_credentials() is False

def test_theme_concentration_warning_is_compact(monkeypatch, tmp_path):
    """theme_concentration unavailable warning should be concise, not a long English sentence."""
    import market.data as data

    monkeypatch.setattr(data, "_load_pykrx_stock", lambda: None)
    # Ensure no local theme data by returning empty list
    monkeypatch.setattr(data, "_collect_theme_values", lambda: [])

    result = data.collect_market_risk_inputs(force_refresh=True)

    theme_warns = [w for w in result.get("warnings", []) if "theme_concentration" in w.lower()]
    assert len(theme_warns) >= 1
    for w in theme_warns:
        # Should not contain the old long English reason text
        assert "No local theme data available from candidate_registry" not in w
        # Should be concise Korean or short text
        assert len(w) < 120
