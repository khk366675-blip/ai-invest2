"""
Free-data macro asset snapshot helpers.

No paid APIs, no API-key-required sources, no LLM calls.
Each asset is fetched independently and can fall back to stale cache.
"""

from __future__ import annotations

import copy
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    from config import (
        MARKET_MACRO_ASSET_CACHE_PATH,
        MARKET_MACRO_ASSET_CACHE_TTL_HOURS,
        MARKET_MACRO_ASSET_MAX_STALE_DAYS,
        MARKET_MACRO_ASSET_SYMBOLS,
    )
except Exception:  # pragma: no cover - import fallback for ad-hoc execution
    _ROOT = Path(__file__).resolve().parent.parent
    MARKET_MACRO_ASSET_CACHE_PATH = _ROOT / "data" / ".cache" / "market_data" / "macro_assets.json"
    MARKET_MACRO_ASSET_CACHE_TTL_HOURS = 6
    MARKET_MACRO_ASSET_MAX_STALE_DAYS = 7
    MARKET_MACRO_ASSET_SYMBOLS = {
        "global": {
            "sp500": {"label": "S&P 500", "symbols": ["US500", "^GSPC", "SPY"]},
            "nasdaq100": {"label": "Nasdaq 100", "symbols": ["^NDX", "NDX", "QQQ"]},
            "vix": {"label": "VIX", "symbols": ["VIX", "^VIX"]},
            "usdkrw": {"label": "USD/KRW", "symbols": ["USD/KRW", "KRW=X"]},
            "dxy": {"label": "DXY", "symbols": ["DXY", "DX-Y.NYB"]},
            "us10y": {"label": "US 10Y", "symbols": ["US10Y", "^TNX"]},
            "gold": {"label": "Gold", "symbols": ["GC=F", "ZG"]},
            "silver": {"label": "Silver", "symbols": ["SI=F", "ZI"]},
            "wti": {"label": "WTI Oil", "symbols": ["CL=F", "WTI"]},
        },
        "korea": {
            "kospi": {"label": "KOSPI", "symbols": ["KS11"]},
            "kosdaq": {"label": "KOSDAQ", "symbols": ["KQ11"]},
        },
    }


_CHANGE_WINDOWS = {
    "change_1d_pct": 1,
    "change_5d_pct": 5,
    "change_20d_pct": 20,
    "change_60d_pct": 60,
}


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def _parse_dt(value: object) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc).astimezone()
        return parsed
    except Exception:
        return None


def _cache_age_hours(cache: dict | None) -> float | None:
    generated = _parse_dt(cache.get("generated_at") if isinstance(cache, dict) else None)
    if generated is None:
        return None
    return max(0.0, (_now() - generated).total_seconds() / 3600)


def _cache_status(cache: dict | None) -> str:
    if not cache:
        return "missing"
    age = _cache_age_hours(cache)
    if age is None:
        return "missing"
    if age <= float(MARKET_MACRO_ASSET_CACHE_TTL_HOURS):
        return "fresh"
    if age <= float(MARKET_MACRO_ASSET_MAX_STALE_DAYS) * 24:
        return "stale"
    return "expired"


def _load_cache() -> dict | None:
    try:
        path = Path(MARKET_MACRO_ASSET_CACHE_PATH)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return _sanitize_result_payload(data) if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(data: dict) -> None:
    path = Path(MARKET_MACRO_ASSET_CACHE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_data = _sanitize_result_payload(data)
    path.write_text(json.dumps(safe_data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


def _blank_asset(label: str, *, freshness: str, source: str = "", warning: str | None = None) -> dict:
    return {
        "label": label,
        "value": None,
        "change_1d_pct": None,
        "change_5d_pct": None,
        "change_20d_pct": None,
        "change_60d_pct": None,
        "position_120d_pct": None,
        "as_of": "",
        "source": source,
        "freshness": freshness,
        "warning": warning,
    }


def _round_pct(value: float | None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        return None
    return round(value, 2)


def _clean_number(value: object) -> float | None:
    try:
        number = float(value)
    except Exception:
        return None
    if not math.isfinite(number):
        return None
    return number


def _sanitize_metric(metric: dict) -> dict:
    cleaned = copy.deepcopy(metric)
    invalid_fields: list[str] = []
    for field in (
        "value",
        "change_1d_pct",
        "change_5d_pct",
        "change_20d_pct",
        "change_60d_pct",
        "position_120d_pct",
    ):
        if field in cleaned:
            raw_value = cleaned.get(field)
            clean_value = _clean_number(raw_value)
            if raw_value is not None and clean_value is None:
                invalid_fields.append(field)
            cleaned[field] = clean_value
    if "value" in invalid_fields:
        cleaned["freshness"] = "missing"
        warning = cleaned.get("warning")
        suffix = "Non-finite market value was normalized to null."
        cleaned["warning"] = f"{warning} {suffix}".strip() if warning else suffix
    elif invalid_fields:
        warning = cleaned.get("warning")
        suffix = f"Non-finite metric fields normalized to null: {', '.join(invalid_fields)}."
        cleaned["warning"] = f"{warning} {suffix}".strip() if warning else suffix
    return cleaned


def _sanitize_asset_map(assets: dict) -> dict:
    if not isinstance(assets, dict):
        return {}
    return {
        key: _sanitize_metric(metric) if isinstance(metric, dict) else metric
        for key, metric in assets.items()
    }


def _sanitize_result_payload(payload: dict) -> dict:
    cleaned = copy.deepcopy(payload)
    cleaned["global_assets"] = _sanitize_asset_map(cleaned.get("global_assets", {}))
    cleaned["korea_assets"] = _sanitize_asset_map(cleaned.get("korea_assets", {}))
    source_status = cleaned.setdefault("source_status", {})
    if isinstance(source_status, dict):
        for key, metric in cleaned["global_assets"].items():
            if isinstance(metric, dict):
                source_status[f"global_assets_{key}"] = _source_status_for(metric)
        for key, metric in cleaned["korea_assets"].items():
            if isinstance(metric, dict):
                source_status[f"korea_market_{key}"] = _source_status_for(metric)
    return cleaned


def _extract_close_values(df: Any) -> list[tuple[str, float]]:
    if df is None or getattr(df, "empty", True):
        return []

    columns = list(getattr(df, "columns", []))
    close_col = None
    for candidate in ("Close", "close", "Adj Close", "종가", "Last", "Price"):
        if candidate in columns:
            close_col = candidate
            break
    if close_col is None and columns:
        close_col = columns[-1]

    values: list[tuple[str, float]] = []
    try:
        for idx, row in df.iterrows():
            raw_value = row.get(close_col)
            try:
                value = float(str(raw_value).replace(",", ""))
            except Exception:
                continue
            if not math.isfinite(value) or value <= 0:
                continue
            as_of = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)
            values.append((as_of, value))
    except Exception:
        return []
    return values


def build_asset_snapshot(
    key: str,
    label: str,
    values: list[tuple[str, float]],
    *,
    source: str,
    symbol: str,
) -> dict:
    if not values:
        return _blank_asset(label, freshness="missing", source=source, warning=f"{label} has no usable price series.")

    latest_as_of, latest_value = values[-1]
    if not math.isfinite(latest_value) or latest_value <= 0:
        return _blank_asset(label, freshness="missing", source=source, warning=f"{label} latest value is not finite.")
    closes = [value for _, value in values]
    metric = {
        "label": label,
        "value": round(latest_value, 4),
        "change_1d_pct": None,
        "change_5d_pct": None,
        "change_20d_pct": None,
        "change_60d_pct": None,
        "position_120d_pct": None,
        "as_of": latest_as_of,
        "source": source,
        "symbol": symbol,
        "freshness": "live",
        "warning": None,
    }

    for field, days in _CHANGE_WINDOWS.items():
        if len(closes) > days and math.isfinite(closes[-1 - days]) and closes[-1 - days] > 0:
            metric[field] = _round_pct((latest_value / closes[-1 - days] - 1.0) * 100)

    if len(closes) >= 120:
        window = [value for value in closes[-120:] if math.isfinite(value)]
        low = min(window)
        high = max(window)
        if high > low:
            metric["position_120d_pct"] = _round_pct((latest_value - low) / (high - low) * 100)
    else:
        metric["warning"] = "120거래일 미만 데이터라 120일 위치를 계산하지 않았습니다."

    return _sanitize_metric(metric)


def _date_range(days: int = 260) -> tuple[str, str]:
    end = _now().date()
    start = end - timedelta(days=days)
    return start.isoformat(), end.isoformat()


def _load_fdr() -> Any | None:
    try:
        import FinanceDataReader as fdr  # type: ignore

        return fdr
    except Exception:
        return None


def _fetch_asset_with_fdr(fdr: Any, key: str, spec: dict, *, lookback_days: int) -> dict:
    label = str(spec.get("label") or key)
    symbols = spec.get("symbols") or []
    if isinstance(symbols, str):
        symbols = [symbols]
    start, end = _date_range(lookback_days)
    errors: list[str] = []

    for symbol in symbols:
        symbol_text = str(symbol)
        try:
            df = fdr.DataReader(symbol_text, start, end)
            values = _extract_close_values(df)
            if values:
                return build_asset_snapshot(
                    key,
                    label,
                    values,
                    source="FinanceDataReader",
                    symbol=symbol_text,
                )
            errors.append(f"{symbol_text}: empty")
        except Exception as exc:
            errors.append(f"{symbol_text}: {type(exc).__name__}")

    warning = f"{label} fetch failed for all symbols: {'; '.join(errors[:4])}" if errors else f"{label} has no symbols."
    return _blank_asset(label, freshness="error" if errors else "missing", source="FinanceDataReader", warning=warning)


def _source_status_for(metric: dict) -> str:
    freshness = str(metric.get("freshness") or "missing")
    if freshness == "live":
        return "ok"
    return freshness


def _cached_asset(cache: dict | None, group: str, key: str) -> dict | None:
    if not isinstance(cache, dict):
        return None
    assets = cache.get("global_assets" if group == "global" else "korea_assets")
    if not isinstance(assets, dict):
        return None
    metric = assets.get(key)
    return _sanitize_metric(metric) if isinstance(metric, dict) else None


def _mark_stale(metric: dict, cache: dict, warning: str | None = None) -> dict:
    metric = _sanitize_metric(metric)
    metric["freshness"] = "stale"
    metric["cache_generated_at"] = cache.get("generated_at", "")
    stale_warning = f"Using stale cached {metric.get('label', 'asset')} data from {cache.get('generated_at', '')}."
    if warning:
        stale_warning += f" Live fetch issue: {warning}"
    metric["warning"] = stale_warning
    return metric


def _build_from_live_or_cache(
    *,
    fdr: Any | None,
    cache: dict | None,
    cache_status: str,
    lookback_days: int,
) -> tuple[dict, dict, dict, list[str]]:
    global_assets: dict[str, dict] = {}
    korea_assets: dict[str, dict] = {}
    source_status: dict[str, str] = {"market_macro_assets_cache": cache_status}
    warnings: list[str] = []

    stale_cache_allowed = cache_status == "stale"

    for group in ("global", "korea"):
        specs = MARKET_MACRO_ASSET_SYMBOLS.get(group, {}) if isinstance(MARKET_MACRO_ASSET_SYMBOLS, dict) else {}
        for key, spec in specs.items():
            label = str((spec or {}).get("label") or key) if isinstance(spec, dict) else str(key)
            if fdr is None:
                metric = _blank_asset(label, freshness="missing", source="FinanceDataReader", warning="FinanceDataReader unavailable.")
            else:
                metric = _fetch_asset_with_fdr(fdr, key, spec if isinstance(spec, dict) else {}, lookback_days=lookback_days)

            if metric.get("freshness") == "live":
                pass
            elif stale_cache_allowed:
                cached = _cached_asset(cache, group, key)
                if cached and cached.get("value") is not None:
                    metric = _mark_stale(cached, cache or {}, metric.get("warning"))
                    warnings.append(metric["warning"])
            else:
                if metric.get("warning"):
                    warnings.append(metric["warning"])

            status_key = f"{'global_assets' if group == 'global' else 'korea_market'}_{key}"
            source_status[status_key] = _source_status_for(metric)

            if group == "global":
                global_assets[key] = _sanitize_metric(metric)
            else:
                korea_assets[key] = _sanitize_metric(metric)

    return global_assets, korea_assets, source_status, warnings


def collect_macro_asset_snapshots(
    *,
    force_refresh: bool = False,
    lookback_days: int = 260,
    allow_stale_cache: bool = True,
) -> dict:
    cache = _load_cache()
    status = _cache_status(cache)

    if cache is not None and status == "fresh" and not force_refresh:
        result = _sanitize_result_payload(cache)
        result.setdefault("source_status", {})["market_macro_assets_cache"] = "fresh"
        result["cache"] = {
            "used": True,
            "status": "fresh",
            "generated_at": cache.get("generated_at", ""),
            "age_hours": _cache_age_hours(cache),
        }
        return result

    fdr = _load_fdr()
    global_assets, korea_assets, source_status, warnings = _build_from_live_or_cache(
        fdr=fdr,
        cache=cache,
        cache_status=status,
        lookback_days=lookback_days,
    )

    live_count = sum(
        1
        for metric in [*global_assets.values(), *korea_assets.values()]
        if metric.get("freshness") == "live"
    )
    stale_count = sum(
        1
        for metric in [*global_assets.values(), *korea_assets.values()]
        if metric.get("freshness") == "stale"
    )

    if fdr is None:
        warnings.append("FinanceDataReader unavailable; macro asset metrics could not be fetched.")

    generated_at = _now_iso()
    result = {
        "generated_at": generated_at,
        "global_assets": global_assets,
        "korea_assets": korea_assets,
        "source_status": source_status,
        "warnings": warnings,
        "cache": {
            "used": stale_count > 0,
            "status": "stale" if stale_count > 0 else ("missing" if cache is None else status),
            "generated_at": cache.get("generated_at", "") if isinstance(cache, dict) else "",
            "age_hours": _cache_age_hours(cache),
        },
    }

    if live_count > 0:
        cache_payload = _sanitize_result_payload({
            "generated_at": generated_at,
            "global_assets": global_assets,
            "korea_assets": korea_assets,
            "source_status": {**source_status, "market_macro_assets_cache": "updated"},
            "warnings": warnings,
        })
        try:
            _write_cache(cache_payload)
            result["source_status"]["market_macro_assets_cache"] = "updated"
            result["cache"]["status"] = "updated" if stale_count == 0 else result["cache"]["status"]
        except Exception as exc:
            result["source_status"]["market_macro_assets_cache"] = "error"
            result["warnings"].append(f"Macro asset cache write failed: {exc}")
    elif cache is not None and status == "expired" and allow_stale_cache:
        result["warnings"].append(f"Macro asset cache expired from {cache.get('generated_at', '')}; not using it as live data.")

    return result


def _metric_change(metric: dict | None, field: str) -> float | None:
    if not isinstance(metric, dict):
        return None
    return _clean_number(metric.get(field))


def _metric_value(metric: dict | None) -> float | None:
    if not isinstance(metric, dict):
        return None
    return _clean_number(metric.get("value"))


def _is_missing(metric: dict | None) -> bool:
    return not isinstance(metric, dict) or metric.get("value") is None or metric.get("freshness") in {"missing", "error"}


def _score_global_risk(global_assets: dict) -> str:
    sp500 = global_assets.get("sp500", {})
    nasdaq = global_assets.get("nasdaq100", {})
    vix = global_assets.get("vix", {})
    if all(_is_missing(metric) for metric in (sp500, nasdaq, vix)):
        return "unknown"

    score = 0
    sp5 = _metric_change(sp500, "change_5d_pct")
    ndx5 = _metric_change(nasdaq, "change_5d_pct")
    vix_value = _metric_value(vix)
    vix5 = _metric_change(vix, "change_5d_pct")

    if sp5 is not None:
        score += 1 if sp5 > 0 else -1
    if ndx5 is not None:
        score += 1 if ndx5 > 0 else -1
    if vix_value is not None:
        score += 1 if vix_value <= 15 else (-1 if vix_value >= 20 else 0)
    if vix5 is not None:
        score += 1 if vix5 < 0 else (-1 if vix5 > 10 else 0)

    if score >= 2:
        return "risk_on"
    if score <= -2:
        return "risk_off"
    return "neutral"


def _score_korea_health(korea_market: dict, market_regime: str) -> str:
    kospi = korea_market.get("kospi", {})
    kosdaq = korea_market.get("kosdaq", {})
    if _is_missing(kospi) and _is_missing(kosdaq):
        if market_regime == "risk_on":
            return "strong"
        if market_regime == "risk_off":
            return "weak"
        return "unknown"

    score = 0
    for metric in (kospi, kosdaq):
        change = _metric_change(metric, "change_5d_pct")
        if change is not None:
            score += 1 if change > 0 else -1
    if market_regime == "risk_on":
        score += 1
    elif market_regime == "risk_off":
        score -= 1

    if score >= 2:
        return "strong"
    if score <= -2:
        return "weak"
    return "neutral"


def _score_fx_pressure(global_assets: dict) -> str:
    usdkrw = global_assets.get("usdkrw", {})
    dxy = global_assets.get("dxy", {})
    us10y = global_assets.get("us10y", {})
    if all(_is_missing(metric) for metric in (usdkrw, dxy, us10y)):
        return "unknown"

    pressure = 0
    for metric, threshold in ((usdkrw, 1.0), (dxy, 0.8), (us10y, 3.0)):
        change = _metric_change(metric, "change_20d_pct")
        if change is not None and change > threshold:
            pressure += 1
    if pressure >= 2:
        return "high"
    if pressure == 1:
        return "medium"
    return "low"


def _score_commodity_pressure(global_assets: dict) -> str:
    gold = global_assets.get("gold", {})
    silver = global_assets.get("silver", {})
    wti = global_assets.get("wti", {})
    if all(_is_missing(metric) for metric in (gold, silver, wti)):
        return "unknown"

    pressure = 0
    for metric, threshold in ((wti, 5.0), (gold, 4.0), (silver, 6.0)):
        change = _metric_change(metric, "change_20d_pct")
        if change is not None and change > threshold:
            pressure += 1
    if pressure >= 2:
        return "high"
    if pressure == 1:
        return "medium"
    return "low"


def build_macro_summary(global_assets: dict, korea_market: dict, *, market_regime: str) -> dict:
    global_risk = _score_global_risk(global_assets)
    korea_health = _score_korea_health(korea_market, market_regime)
    fx_pressure = _score_fx_pressure(global_assets)
    commodity_pressure = _score_commodity_pressure(global_assets)

    missing_count = sum(1 for metric in global_assets.values() if _is_missing(metric))
    if not global_assets or missing_count >= max(4, len(global_assets) // 2):
        one_line = "주요 글로벌 지표 일부가 누락되어 시장 국면 판단 신뢰도가 낮습니다."
    elif global_risk == "risk_off":
        one_line = "미국 주식 약세 또는 VIX 상승이 확인되어 단기 위험 회피 환경을 점검할 필요가 있습니다."
    elif global_risk == "risk_on" and fx_pressure in {"low", "medium"}:
        one_line = "미국 주식 흐름과 변동성 지표는 비교적 우호적이며, 환율·금리 압력은 추가 확인이 필요합니다."
    elif fx_pressure == "high":
        one_line = "글로벌 위험 선호가 크게 나쁘지 않더라도 USD/KRW·DXY·금리 압력은 한국 주식 수급 부담 요인으로 확인이 필요합니다."
    elif korea_health == "weak":
        one_line = "한국 지수 흐름이 약해 Radar 후보 검토 시 시장 내부 체력 확인이 필요합니다."
    else:
        one_line = "주요 지표가 혼재되어 있어 Risk-On/Risk-Off를 단정하기보다 각 후보의 근거와 시장 압력을 함께 확인해야 합니다."

    return {
        "global_risk": global_risk,
        "korea_health": korea_health,
        "fx_pressure": fx_pressure,
        "commodity_pressure": commodity_pressure,
        "one_line": one_line,
    }
