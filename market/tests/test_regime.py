"""Tests for market/regime.py — K-Market Risk Meter."""

import pytest
from market.regime import calculate_k_market_risk_meter, _COMPONENTS

_ALL_KEYS = {"risk_meter", "market_regime", "risk_label", "components", "warnings"}


def _uniform(score):
    return {k: score for k in _COMPONENTS}


# ── 1. inputs=None ─────────────────────────────────────────────────────────

def test_none_inputs_returns_unknown_neutral():
    result = calculate_k_market_risk_meter(None)
    assert result["market_regime"] == "neutral"
    assert result["risk_label"] == "Unknown"
    assert any("No valid market risk components" in w for w in result["warnings"])


# ── 2. 빈 dict ─────────────────────────────────────────────────────────────

def test_empty_dict_returns_unknown_neutral():
    result = calculate_k_market_risk_meter({})
    assert result["market_regime"] == "neutral"
    assert result["risk_label"] == "Unknown"
    assert any("No valid market risk components" in w for w in result["warnings"])


# ── 3. 모두 30 → risk_off ──────────────────────────────────────────────────

def test_all_30_risk_off():
    result = calculate_k_market_risk_meter(_uniform(30))
    assert result["risk_meter"] == 30
    assert result["market_regime"] == "risk_off"
    assert result["risk_label"] == "Risk-Off"


# ── 4. 모두 50 → neutral ───────────────────────────────────────────────────

def test_all_50_neutral():
    result = calculate_k_market_risk_meter(_uniform(50))
    assert result["risk_meter"] == 50
    assert result["market_regime"] == "neutral"
    assert result["risk_label"] == "Neutral"


# ── 5. 모두 70 → risk_on ──────────────────────────────────────────────────

def test_all_70_risk_on():
    result = calculate_k_market_risk_meter(_uniform(70))
    assert result["risk_meter"] == 70
    assert result["market_regime"] == "risk_on"
    assert result["risk_label"] == "Risk-On"


# ── 6. 모두 85 → risk_on + Overheated + warning ───────────────────────────

def test_all_85_overheated():
    result = calculate_k_market_risk_meter(_uniform(85))
    assert result["risk_meter"] == 85
    assert result["market_regime"] == "risk_on"
    assert result["risk_label"] == "Overheated"
    assert any("overheating" in w.lower() for w in result["warnings"])


# ── 7. 일부 None/string/out-of-range → null 처리, 나머지 평균 ─────────────

def test_invalid_components_skipped():
    inputs = {
        "kospi_trend": 60,
        "kosdaq_trend": None,
        "breadth": "high",
        "flows": -5,
        "fx": 50,
        "rates": 110,
        "theme_concentration": 40,
    }
    result = calculate_k_market_risk_meter(inputs)

    # null 처리된 component들
    assert result["components"]["kosdaq_trend"]["score"] is None
    assert result["components"]["breadth"]["score"] is None
    assert result["components"]["flows"]["score"] is None
    assert result["components"]["rates"]["score"] is None

    # 유효한 component들: kospi_trend=60, fx=50, theme_concentration=40 → 평균 50
    assert result["components"]["kospi_trend"]["score"] == 60
    assert result["components"]["fx"]["score"] == 50
    assert result["components"]["theme_concentration"]["score"] == 40
    assert result["risk_meter"] == 50
    assert result["market_regime"] == "neutral"


# ── 8. 반환 dict 필수 키 존재 ─────────────────────────────────────────────

def test_required_keys_present():
    result = calculate_k_market_risk_meter(_uniform(50))
    assert _ALL_KEYS.issubset(result.keys())


# ── 9. components에 7개 키 모두 존재 ─────────────────────────────────────

def test_components_has_all_seven_keys():
    result = calculate_k_market_risk_meter(_uniform(50))
    assert set(result["components"].keys()) == set(_COMPONENTS)
    assert len(result["components"]) == 7


# ── 경계값 ────────────────────────────────────────────────────────────────

def test_boundary_35_is_neutral():
    result = calculate_k_market_risk_meter(_uniform(35))
    assert result["market_regime"] == "neutral"


def test_boundary_60_is_risk_on():
    result = calculate_k_market_risk_meter(_uniform(60))
    assert result["market_regime"] == "risk_on"
    assert result["risk_label"] == "Risk-On"


def test_boundary_80_is_overheated():
    result = calculate_k_market_risk_meter(_uniform(80))
    assert result["market_regime"] == "risk_on"
    assert result["risk_label"] == "Overheated"


def test_boundary_34_is_risk_off():
    result = calculate_k_market_risk_meter(_uniform(34))
    assert result["market_regime"] == "risk_off"


# ── 예외 안전성 ───────────────────────────────────────────────────────────

def test_non_dict_input_does_not_raise():
    result = calculate_k_market_risk_meter("invalid")  # type: ignore
    assert "risk_meter" in result
    assert "market_regime" in result
