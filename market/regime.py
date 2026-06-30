"""
market/regime.py
----------------
K-Market Risk Meter 계산 모듈.
LLM·외부 API 호출 없음. 입력값 검증 후 rule-based 판정.
"""

from __future__ import annotations

_COMPONENTS = [
    "kospi_trend",
    "kosdaq_trend",
    "breadth",
    "flows",
    "fx",
    "rates",
    "theme_concentration",
]

try:
    from config import MARKET_RISK_METER_DEFAULT as _DEFAULT
except Exception:
    _DEFAULT = 50


def _normalize_component_score(value) -> tuple[int | None, str]:
    """값을 0~100 int로 정규화. 유효하지 않으면 (None, reason)을 반환."""
    if value is None:
        return None, "value is None"
    if not isinstance(value, (int, float)):
        return None, f"value is not numeric: {value!r}"
    if isinstance(value, float) and (value != value):  # NaN
        return None, "value is NaN"
    score = int(round(value))
    if score < 0 or score > 100:
        return None, f"value out of range [0, 100]: {value}"
    return score, "ok"


def _build_component_result(inputs: dict) -> dict:
    results = {}
    for key in _COMPONENTS:
        raw = inputs.get(key) if inputs else None
        score, reason = _normalize_component_score(raw)
        results[key] = {"score": score, "reason": reason}
    return results


def _classify_risk_meter(risk_meter: int, valid_count: int) -> tuple[str, str, list[str]]:
    """(market_regime, risk_label, extra_warnings) 반환."""
    warnings: list[str] = []

    if valid_count == 0:
        return "neutral", "Unknown", ["No valid market risk components; defaulting to neutral."]

    if risk_meter < 35:
        return "risk_off", "Risk-Off", warnings
    if risk_meter < 60:
        return "neutral", "Neutral", warnings
    if risk_meter < 80:
        return "risk_on", "Risk-On", warnings

    warnings.append("Market risk meter indicates possible overheating.")
    return "risk_on", "Overheated", warnings


def calculate_k_market_risk_meter(inputs: dict | None = None) -> dict:
    """
    K-Market Risk Meter 계산.

    Parameters
    ----------
    inputs : dict | None
        7개 component 점수 (0~100). None 또는 빈 dict이면 Unknown/neutral.

    Returns
    -------
    dict with keys: risk_meter, market_regime, risk_label, components, warnings
    """
    try:
        components = _build_component_result(inputs or {})

        valid_scores = [
            c["score"] for c in components.values() if c["score"] is not None
        ]

        warnings: list[str] = []
        if valid_scores:
            risk_meter = int(round(sum(valid_scores) / len(valid_scores)))
        else:
            risk_meter = _DEFAULT

        market_regime, risk_label, extra = _classify_risk_meter(risk_meter, len(valid_scores))
        warnings.extend(extra)

        # component별 null 이유를 warnings에 추가
        for key, val in components.items():
            if val["score"] is None:
                warnings.append(f"Component '{key}' ignored: {val['reason']}")

        return {
            "risk_meter": risk_meter,
            "market_regime": market_regime,
            "risk_label": risk_label,
            "components": components,
            "warnings": warnings,
        }
    except Exception as exc:
        return {
            "risk_meter": _DEFAULT,
            "market_regime": "neutral",
            "risk_label": "Unknown",
            "components": {k: {"score": None, "reason": "internal error"} for k in _COMPONENTS},
            "warnings": [f"Unexpected error: {exc}"],
        }
