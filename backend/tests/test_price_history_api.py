"""Tests for price history API endpoint."""
import json
from datetime import date, timedelta
from unittest.mock import Mock, patch, MagicMock

import pandas as pd
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from backend.main import app
    return TestClient(app)


@pytest.fixture
def mock_fdr_data():
    """Create mock FDR DataFrame with 365 days of data."""
    dates = pd.date_range(end=date.today(), periods=365, freq='D')
    data = {
        'Open': [100000 + i * 100 for i in range(365)],
        'High': [101000 + i * 100 for i in range(365)],
        'Low': [99000 + i * 100 for i in range(365)],
        'Close': [100500 + i * 100 for i in range(365)],
        'Volume': [1000000 + i * 1000 for i in range(365)],
    }
    df = pd.DataFrame(data, index=dates)
    return df


def test_price_history_missing_code(client):
    """Test that missing code returns 400."""
    response = client.get("/prices/history")
    assert response.status_code == 400
    assert "code parameter is required" in response.json()["detail"]


def test_price_history_code_normalization(client, mock_fdr_data):
    """Test that code is normalized to 6 digits."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=3030")
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == "003030"


def test_price_history_default_period(client, mock_fdr_data):
    """Test that period defaults to 1y."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=003030")
        assert response.status_code == 200
        data = response.json()
        assert data["period"] == "1y"


def test_price_history_period_3m(client, mock_fdr_data):
    """Test 3m period calculation."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data) as mock_fdr:
        response = client.get("/prices/history?code=003030&period=3m")
        assert response.status_code == 200
        data = response.json()
        assert data["period"] == "3m"
        
        # Verify FDR was called with correct date range
        call_args = mock_fdr.call_args
        start_date = call_args[1]['start']
        end_date = call_args[1]['end']
        
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        delta = (end - start).days
        
        # 3m should be approximately 90 days
        assert 85 <= delta <= 95


def test_price_history_period_6m(client, mock_fdr_data):
    """Test 6m period calculation."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data) as mock_fdr:
        response = client.get("/prices/history?code=003030&period=6m")
        assert response.status_code == 200
        
        call_args = mock_fdr.call_args
        start_date = call_args[1]['start']
        end_date = call_args[1]['end']
        
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        delta = (end - start).days
        
        # 6m should be approximately 180 days
        assert 175 <= delta <= 185


def test_price_history_period_1y(client, mock_fdr_data):
    """Test 1y period calculation."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data) as mock_fdr:
        response = client.get("/prices/history?code=003030&period=1y")
        assert response.status_code == 200
        
        call_args = mock_fdr.call_args
        start_date = call_args[1]['start']
        end_date = call_args[1]['end']
        
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        delta = (end - start).days
        
        # 1y should be approximately 365 days
        assert 360 <= delta <= 370


def test_price_history_period_3y(client, mock_fdr_data):
    """Test 3y period calculation."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data) as mock_fdr:
        response = client.get("/prices/history?code=003030&period=3y")
        assert response.status_code == 200
        
        call_args = mock_fdr.call_args
        start_date = call_args[1]['start']
        end_date = call_args[1]['end']
        
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        delta = (end - start).days
        
        # 3y should be approximately 1095 days
        assert 1090 <= delta <= 1100


def test_price_history_invalid_period_defaults_to_1y(client, mock_fdr_data):
    """Test that invalid period defaults to 1y."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=003030&period=invalid")
        assert response.status_code == 200
        data = response.json()
        # Period is preserved in response but date calculation uses 1y default
        assert data["period"] == "invalid"


def test_price_history_fdr_success(client, mock_fdr_data):
    """Test successful FDR data fetch."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=003030&period=1y")
        assert response.status_code == 200
        data = response.json()
        
        assert data["code"] == "003030"
        assert data["source"] == "fdr"
        assert data["source_status"]["price_history"] == "ok:fdr"
        assert len(data["prices"]) == 365
        assert len(data["series"]) == 365
        assert data["warnings"] == []


def test_price_history_fdr_empty_data(client):
    """Test FDR returning empty DataFrame."""
    empty_df = pd.DataFrame()
    with patch('FinanceDataReader.DataReader', return_value=empty_df):
        response = client.get("/prices/history?code=003030")
        assert response.status_code == 200
        data = response.json()
        
        assert data["source_status"]["price_history"] == "missing"
        assert len(data["prices"]) == 0
        assert len(data["series"]) == 0
        assert any("No price data available" in w for w in data["warnings"])


def test_price_history_fdr_exception(client):
    """Test FDR raising exception."""
    with patch('FinanceDataReader.DataReader', side_effect=Exception("FDR error")):
        response = client.get("/prices/history?code=003030")
        assert response.status_code == 200
        data = response.json()
        
        assert data["source_status"]["price_history"] == "error"
        assert len(data["prices"]) == 0
        assert len(data["series"]) == 0
        assert any("Price history fetch failed" in w for w in data["warnings"])


def test_price_history_fdr_import_error(client):
    """Test FDR import failure."""
    # Simply test that the endpoint handles import errors gracefully
    # by mocking the DataReader to raise ImportError
    with patch('FinanceDataReader.DataReader', side_effect=ImportError("FDR not installed")):
        response = client.get("/prices/history?code=003030")
        assert response.status_code == 200
        data = response.json()
        
        # When import fails inside the try block, it should be caught as Exception
        assert data["source_status"]["price_history"] == "error"
        assert len(data["warnings"]) > 0


def test_price_history_ma_calculation(client):
    """Test moving average calculation."""
    # Create data with 150 days to test all MAs
    dates = pd.date_range(end=date.today(), periods=150, freq='D')
    data = {
        'Open': [100000] * 150,
        'High': [101000] * 150,
        'Low': [99000] * 150,
        'Close': [100000 + i * 100 for i in range(150)],  # Increasing close prices
        'Volume': [1000000] * 150,
    }
    df = pd.DataFrame(data, index=dates)
    
    with patch('FinanceDataReader.DataReader', return_value=df):
        response = client.get("/prices/history?code=003030&period=1y")
        assert response.status_code == 200
        data = response.json()
        
        # Check that MAs are calculated
        indicators = data["indicators"]
        assert indicators["ma20"] is not None
        assert indicators["ma60"] is not None
        assert indicators["ma120"] is not None
        
        # MA20 should be available from day 20 onwards
        series = data["series"]
        # First 19 days (0-18) should have null MA20
        for i in range(19):
            assert series[i]["ma20"] is None, f"Day {i} should have null MA20"
        # Day 20 onwards (19+) should have MA20
        assert series[19]["ma20"] is not None, "Day 20 should have MA20"
        
        # MA60 should be available from day 60 onwards
        for i in range(59):
            assert series[i]["ma60"] is None, f"Day {i} should have null MA60"
        assert series[59]["ma60"] is not None, "Day 60 should have MA60"
        
        # MA120 should be available from day 120 onwards
        for i in range(119):
            assert series[i]["ma120"] is None, f"Day {i} should have null MA120"
        assert series[119]["ma120"] is not None, "Day 120 should have MA120"


def test_price_history_ma_insufficient_data(client):
    """Test MA calculation with insufficient data."""
    # Create data with only 10 days
    dates = pd.date_range(end=date.today(), periods=10, freq='D')
    data = {
        'Open': [100000] * 10,
        'High': [101000] * 10,
        'Low': [99000] * 10,
        'Close': [100000] * 10,
        'Volume': [1000000] * 10,
    }
    df = pd.DataFrame(data, index=dates)
    
    with patch('FinanceDataReader.DataReader', return_value=df):
        response = client.get("/prices/history?code=003030&period=3m")
        assert response.status_code == 200
        data = response.json()
        
        # All MAs should be None due to insufficient data
        indicators = data["indicators"]
        assert indicators["ma20"] is None
        assert indicators["ma60"] is None
        assert indicators["ma120"] is None
        
        # All series MA values should be None
        for item in data["series"]:
            assert item["ma20"] is None
            assert item["ma60"] is None
            assert item["ma120"] is None


def test_price_history_response_structure(client, mock_fdr_data):
    """Test that response structure matches spec."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=003030&period=1y")
        assert response.status_code == 200
        data = response.json()
        
        # Check top-level keys
        assert "code" in data
        assert "period" in data
        assert "source" in data
        assert "as_of" in data
        assert "prices" in data
        assert "indicators" in data
        assert "series" in data
        assert "source_status" in data
        assert "warnings" in data
        
        # Check prices structure
        if data["prices"]:
            price_item = data["prices"][0]
            assert "date" in price_item
            assert "open" in price_item
            assert "high" in price_item
            assert "low" in price_item
            assert "close" in price_item
            assert "volume" in price_item
        
        # Check series structure
        if data["series"]:
            series_item = data["series"][0]
            assert "date" in series_item
            assert "close" in series_item
            assert "volume" in series_item
            assert "ma20" in series_item
            assert "ma60" in series_item
            assert "ma120" in series_item
        
        # Check indicators structure
        assert "ma20" in data["indicators"]
        assert "ma60" in data["indicators"]
        assert "ma120" in data["indicators"]
        
        # Check source_status structure
        assert "price_history" in data["source_status"]


def test_price_history_date_format(client, mock_fdr_data):
    """Test that dates are formatted as YYYY-MM-DD."""
    with patch('FinanceDataReader.DataReader', return_value=mock_fdr_data):
        response = client.get("/prices/history?code=003030&period=1y")
        assert response.status_code == 200
        data = response.json()
        
        # Check as_of date format
        assert len(data["as_of"]) == 10
        assert data["as_of"].count("-") == 2
        
        # Check prices date format
        if data["prices"]:
            price_date = data["prices"][0]["date"]
            assert len(price_date) == 10
            assert price_date.count("-") == 2
        
        # Check series date format
        if data["series"]:
            series_date = data["series"][0]["date"]
            assert len(series_date) == 10
            assert series_date.count("-") == 2
