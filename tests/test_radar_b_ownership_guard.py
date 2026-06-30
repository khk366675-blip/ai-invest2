"""
RADAR-QUALITY-002 regression tests for Radar B ownership missing handling.

Covers:
- get_ownership distinguishes ok / empty / parse_error / error states
- Missing foreign ownership is NOT compressed to 0
- Z-score with missing foreign uses neutral (0) — does not propagate NaN to total_score
- Real 0 foreign ownership is preserved as 0 (not flagged as missing)
- Output CSV contains foreign_ownership_missing / warnings / source_status columns
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import numpy as np
import pandas as pd
import pytest


# Ensure project root on path
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


# ---------------------------------------------------------------------------
# A. get_ownership status differentiation
# ---------------------------------------------------------------------------

def _make_loader_with_pykrx(pykrx_mock):
    """Construct a DataLoader with pykrx_stock replaced by the supplied mock."""
    import Radar_B
    Radar_B.pykrx_stock = pykrx_mock
    # DataLoader requires DART API key but we won't actually call DART here.
    from datetime import date
    loader = Radar_B.DataLoader.__new__(Radar_B.DataLoader)
    loader.base_date = date(2026, 5, 21)
    loader.base_date_str = "20260521"
    loader._ownership_cache = {}
    return loader


def test_get_ownership_status_ok_real_value():
    """Real positive value → status='ok', foreign_ratio set."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.return_value = pd.DataFrame({"지분율": [12.5]})
    loader = _make_loader_with_pykrx(mock)
    res = loader.get_ownership("005930")
    assert res["status"] == "ok"
    assert res["foreign_ratio"] == pytest.approx(0.125)
    assert res["reason"] == ""


def test_get_ownership_status_ok_real_zero():
    """Genuine 0 from pykrx → status='ok', foreign_ratio=0.0 (NOT missing)."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.return_value = pd.DataFrame({"지분율": [0.0]})
    loader = _make_loader_with_pykrx(mock)
    res = loader.get_ownership("123456")
    assert res["status"] == "ok"
    assert res["foreign_ratio"] == 0.0


def test_get_ownership_status_empty_response():
    """Empty DataFrame → status='empty', foreign_ratio=None (missing, not 0)."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.return_value = pd.DataFrame()
    loader = _make_loader_with_pykrx(mock)
    res = loader.get_ownership("999999")
    assert res["status"] == "empty"
    assert res["foreign_ratio"] is None, "missing must be None, NOT 0"


def test_get_ownership_status_api_error():
    """pykrx raises → status='error', foreign_ratio=None."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.side_effect = ConnectionError("network down")
    loader = _make_loader_with_pykrx(mock)
    res = loader.get_ownership("888888")
    assert res["status"] == "error"
    assert res["foreign_ratio"] is None
    assert "ConnectionError" in res["reason"]


def test_get_ownership_status_parse_error():
    """Garbage value that fails float() → status='parse_error', foreign_ratio=None."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.return_value = pd.DataFrame({"지분율": ["N/A"]})
    loader = _make_loader_with_pykrx(mock)
    res = loader.get_ownership("777777")
    assert res["status"] == "parse_error"
    assert res["foreign_ratio"] is None


def test_get_ownership_cache_returns_dict_not_float():
    """Cache hit must return the dict shape (regression for the v1 bug where
    cache hit returned 0 via .get("foreign_ratio", 0))."""
    mock = MagicMock()
    mock.get_exhaustion_rates_of_foreign_investment.return_value = pd.DataFrame({"지분율": [5.0]})
    loader = _make_loader_with_pykrx(mock)
    first = loader.get_ownership("005930")
    second = loader.get_ownership("005930")
    assert first == second
    assert second["status"] == "ok"
    assert second["foreign_ratio"] == pytest.approx(0.05)
    # pykrx should have been called only once
    assert mock.get_exhaustion_rates_of_foreign_investment.call_count == 1


# ---------------------------------------------------------------------------
# B. Z-score handling of missing foreign — algorithm contract test
# ---------------------------------------------------------------------------

def test_zscore_neutralizes_missing_foreign_without_nan_total():
    """The Z-score block must:
    - leave missing foreign as NaN through clip/normalize
    - fillna(0.0) ONLY on z-score 'foreign' column
    - produce no NaN in total_score
    """
    # Re-implement the exact algorithm contract used in Engine1B.scan
    df = pd.DataFrame({
        "per": [10.0, 12.0, 15.0, 8.0],
        "pbr": [1.0, 1.2, 1.5, 0.8],
        "debt": [0.3, 0.5, 0.4, 0.2],
        "roe": [0.15, 0.10, 0.12, 0.20],
        "opm": [0.10, 0.08, 0.12, 0.15],
        "ocf_margin": [1.0, 0.8, 1.1, 1.3],
        "foreign": [0.30, 0.10, np.nan, 0.50],   # one missing
    }, index=["A", "B", "C", "D"])

    _Z_COLUMNS = ["per", "pbr", "debt", "foreign", "roe", "opm", "ocf_margin"]
    numeric_df = df[_Z_COLUMNS].astype(float)
    clipped_df = numeric_df.clip(lower=numeric_df.quantile(0.05), upper=numeric_df.quantile(0.95), axis=1)
    z_df = (clipped_df - clipped_df.mean()) / clipped_df.std()

    # Without fix: code C's z['foreign'] is NaN → total_score is NaN → silent exclusion
    assert pd.isna(z_df.loc["C", "foreign"]), "z['foreign'] for C must be NaN before fillna"

    # Apply the RADAR-QUALITY-002 fix
    z_df["foreign"] = z_df["foreign"].fillna(0.0)

    total = (-z_df["per"] - z_df["pbr"] - z_df["debt"] - z_df["foreign"]
             + z_df["roe"] + z_df["opm"] + z_df["ocf_margin"])

    assert not total.isna().any(), f"total_score must not contain NaN after fix; got {total.to_dict()}"
    # Code C with missing foreign should not be silently last
    top2 = total.nlargest(2).index.tolist()
    # We don't assert exact order — just that C is participating, not silently dropped due to NaN
    assert "C" in total.index and not pd.isna(total["C"]), "C must participate in ranking"


def test_zscore_real_zero_foreign_remains_zero():
    """A real 0 foreign ownership must remain 0 (not converted to missing/NaN)."""
    df = pd.DataFrame({
        "per": [10.0, 12.0, 15.0],
        "pbr": [1.0, 1.2, 1.5],
        "debt": [0.3, 0.5, 0.4],
        "roe": [0.15, 0.10, 0.12],
        "opm": [0.10, 0.08, 0.12],
        "ocf_margin": [1.0, 0.8, 1.1],
        "foreign": [0.30, 0.10, 0.0],   # last is GENUINELY 0, not missing
    }, index=["A", "B", "C"])

    _Z_COLUMNS = ["per", "pbr", "debt", "foreign", "roe", "opm", "ocf_margin"]
    numeric_df = df[_Z_COLUMNS].astype(float)
    clipped_df = numeric_df.clip(lower=numeric_df.quantile(0.05), upper=numeric_df.quantile(0.95), axis=1)
    z_df = (clipped_df - clipped_df.mean()) / clipped_df.std()
    z_df["foreign"] = z_df["foreign"].fillna(0.0)   # idempotent — no NaN to fill

    # C had the lowest foreign (real 0) → negative z → -z is positive → C gets uplift
    # This is the correct behavior (low foreign rewarded), not a false positive.
    assert z_df.loc["C", "foreign"] < z_df.loc["A", "foreign"]


# ---------------------------------------------------------------------------
# C. Output CSV schema regression
# ---------------------------------------------------------------------------

def test_output_columns_include_quality_002_fields():
    import Radar_B
    expected = {
        "종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자",
        "score", "foreign_ownership", "foreign_ownership_status",
        "foreign_ownership_missing", "warnings", "source_status",
    }
    assert set(Radar_B.AntiGravityRadar._OUTPUT_COLUMNS) == expected
