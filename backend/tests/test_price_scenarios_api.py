"""
test_price_scenarios_api.py
----------------------------
Backend API tests for price scenarios endpoints.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Create test client with mocked price_scenarios.json path."""
    test_file = tmp_path / "price_scenarios.json"
    
    # Monkeypatch config
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    # Reload main to pick up new config
    import importlib
    import backend.main
    importlib.reload(backend.main)
    
    from backend.main import app
    return TestClient(app)


def test_get_price_scenarios_empty_when_file_missing(client):
    """GET /price-scenarios returns empty list when file doesn't exist."""
    response = client.get("/price-scenarios")
    assert response.status_code == 200
    data = response.json()
    assert data == {"items": []}


def test_put_price_scenario_creates_new(client, monkeypatch, tmp_path):
    """PUT /price-scenarios/{code} creates new scenario."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    body = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "buy_zone_low": 70000,
        "buy_zone_high": 75000,
        "target_price": 90000,
        "stop_loss": 65000,
        "current_price_note": "20일선 확인",
        "technical_note": "거래량 확인",
        "scenario_note": "HBM 수주 확대"
    }
    
    response = client.put("/price-scenarios/005930", json=body)
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["item"]["code"] == "005930"
    assert data["item"]["name"] == "삼성전자"
    assert data["item"]["buy_zone_low"] == 70000
    assert data["item"]["target_price"] == 90000
    assert "created_at" in data["item"]
    assert "updated_at" in data["item"]


def test_put_price_scenario_accepts_auto_draft_fields(client, monkeypatch, tmp_path):
    """PUT /price-scenarios/{code} preserves optional auto-draft fields."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)

    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)

    body = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "entry_price_1": 75000,
        "entry_price_2": 72000,
        "entry_price_3": 69000,
        "buy_zone_low": 69000,
        "buy_zone_high": 75000,
        "target_price_1": 82000,
        "target_price_2": 90000,
        "target_price_3": 99000,
        "target_price": 90000,
        "stop_loss": 65000,
        "market_phase": "추세 진행 중 눌림목",
        "auto_draft_used": True,
        "auto_draft_generated_at": "2026-05-10T09:00:00+09:00",
        "auto_draft_basis": "MA20/MA60/Fib 기반 자동 초안",
        "risk_management_note": "손절가 이탈 시 시나리오 재검토",
    }

    response = client.put("/price-scenarios/005930", json=body)
    assert response.status_code == 200
    item = response.json()["item"]
    assert item["entry_price_1"] == 75000
    assert item["entry_price_2"] == 72000
    assert item["entry_price_3"] == 69000
    assert item["target_price_1"] == 82000
    assert item["target_price_2"] == 90000
    assert item["target_price_3"] == 99000
    assert item["market_phase"] == "추세 진행 중 눌림목"
    assert item["auto_draft_used"] is True
    assert item["auto_draft_generated_at"] == "2026-05-10T09:00:00+09:00"
    assert item["auto_draft_basis"] == "MA20/MA60/Fib 기반 자동 초안"
    assert item["risk_management_note"] == "손절가 이탈 시 시나리오 재검토"


def test_put_price_scenario_updates_existing(client, monkeypatch, tmp_path):
    """PUT /price-scenarios/{code} updates existing scenario."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    import time
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    # Create initial
    body1 = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "buy_zone_low": 70000,
        "target_price": 90000
    }
    response1 = client.put("/price-scenarios/005930", json=body1)
    assert response1.status_code == 200
    created_at = response1.json()["item"]["created_at"]
    
    # Wait to ensure different timestamp
    time.sleep(1)
    
    # Update
    body2 = {
        "name": "삼성전자",
        "analysis_date": "2026-05-11",
        "buy_zone_low": 72000,
        "target_price": 95000
    }
    response2 = client.put("/price-scenarios/005930", json=body2)
    assert response2.status_code == 200
    data = response2.json()
    assert data["item"]["buy_zone_low"] == 72000
    assert data["item"]["target_price"] == 95000
    assert data["item"]["created_at"] == created_at
    assert data["item"]["updated_at"] != created_at


def test_get_price_scenario_by_code(client, monkeypatch, tmp_path):
    """GET /price-scenarios/{code} returns specific scenario."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    # Create scenario
    body = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "target_price": 90000
    }
    client.put("/price-scenarios/005930", json=body)
    
    # Get by code
    response = client.get("/price-scenarios/005930")
    assert response.status_code == 200
    data = response.json()
    assert data["code"] == "005930"
    assert data["name"] == "삼성전자"
    assert data["target_price"] == 90000


def test_get_price_scenario_not_found(client):
    """GET /price-scenarios/{code} returns 404 when not found."""
    response = client.get("/price-scenarios/999999")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_delete_price_scenario(client, monkeypatch, tmp_path):
    """DELETE /price-scenarios/{code} removes scenario."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    # Create scenario
    body = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "target_price": 90000
    }
    client.put("/price-scenarios/005930", json=body)
    
    # Delete
    response = client.delete("/price-scenarios/005930")
    assert response.status_code == 200
    assert response.json()["ok"] is True
    
    # Verify deleted
    response2 = client.get("/price-scenarios/005930")
    assert response2.status_code == 404


def test_delete_price_scenario_not_found(client):
    """DELETE /price-scenarios/{code} returns 404 when not found."""
    response = client.delete("/price-scenarios/999999")
    assert response.status_code == 404


def test_code_normalize_6_digits(client, monkeypatch, tmp_path):
    """Code is normalized to 6 digits with leading zeros."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    body = {
        "name": "테스트",
        "analysis_date": "2026-05-10",
        "target_price": 10000
    }
    
    # Input: 5930 → normalized to 005930
    response = client.put("/price-scenarios/5930", json=body)
    assert response.status_code == 200
    assert response.json()["item"]["code"] == "005930"


def test_invalid_numeric_values_become_null(client, monkeypatch, tmp_path):
    """Invalid numeric values are converted to null."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    body = {
        "name": "테스트",
        "analysis_date": "2026-05-10",
        "buy_zone_low": -1000,  # negative → null
        "target_price": None  # None → null
    }
    
    response = client.put("/price-scenarios/005930", json=body)
    assert response.status_code == 200
    data = response.json()["item"]
    assert data["buy_zone_low"] is None  # negative becomes null
    assert data["target_price"] is None


def test_missing_required_fields_returns_400(client):
    """PUT without required fields returns 400."""
    # Missing name
    body1 = {
        "analysis_date": "2026-05-10"
    }
    response1 = client.put("/price-scenarios/005930", json=body1)
    assert response1.status_code == 422  # Pydantic validation error
    
    # Missing analysis_date
    body2 = {
        "name": "테스트"
    }
    response2 = client.put("/price-scenarios/005930", json=body2)
    assert response2.status_code == 422


def test_invalid_date_format_returns_400(client):
    """PUT with invalid date format returns 400."""
    body = {
        "name": "테스트",
        "analysis_date": "2026/05/10"  # wrong format
    }
    response = client.put("/price-scenarios/005930", json=body)
    assert response.status_code == 400
    assert "YYYY-MM-DD" in response.json()["detail"]


def test_json_parsing_failure_graceful_fallback(client, monkeypatch, tmp_path):
    """GET returns empty list when JSON parsing fails."""
    test_file = tmp_path / "price_scenarios.json"
    test_file.write_text("invalid json{", encoding="utf-8")
    
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    response = client.get("/price-scenarios")
    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_persistence_after_save(client, monkeypatch, tmp_path):
    """Saved scenario persists in file."""
    test_file = tmp_path / "price_scenarios.json"
    import config
    monkeypatch.setattr(config, "PRICE_SCENARIOS_JSON_PATH", test_file)
    
    import importlib
    import backend.main
    importlib.reload(backend.main)
    from backend.main import app
    client = TestClient(app)
    
    body = {
        "name": "삼성전자",
        "analysis_date": "2026-05-10",
        "target_price": 90000
    }
    client.put("/price-scenarios/005930", json=body)
    
    # Read file directly
    assert test_file.exists()
    data = json.loads(test_file.read_text(encoding="utf-8"))
    assert len(data["items"]) == 1
    assert data["items"][0]["code"] == "005930"
    assert data["items"][0]["target_price"] == 90000
