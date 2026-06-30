"""
market/data.py
--------------
Local/official market data collector for K-Market Risk Meter inputs.

This module does not use stock_database.db as an inclusion filter. Every
component is best-effort: a failed market data source records warnings and
returns None for that component instead of breaking Market Snapshot.
"""

from __future__ import annotations

import copy
import csv
import json
import math
import os
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    from config import (
        CANDIDATE_REGISTRY_CSV,
        MARKET_DATA_CACHE_PATH,
        MARKET_DATA_CACHE_TTL_HOURS,
        MARKET_DATA_MAX_STALE_DAYS,
        NEWS_IMPACTS_JSON_PATH,
        PORTFOLIO_POSITIONS_PATH,
    )
except Exception:
    _ROOT = Path(__file__).resolve().parent.parent
    _DATA = _ROOT / "data"
    CANDIDATE_REGISTRY_CSV = _DATA / "candidate_registry.csv"
    MARKET_DATA_CACHE_PATH = _DATA / ".cache" / "market_data" / "market_risk_inputs.json"
    MARKET_DATA_CACHE_TTL_HOURS = 36
    MARKET_DATA_MAX_STALE_DAYS = 7
    NEWS_IMPACTS_JSON_PATH = _DATA / "news_impacts.json"
    PORTFOLIO_POSITIONS_PATH = _DATA / "portfolio_positions.csv"


def _has_krx_credentials() -> bool:
    """True when KRX_ID and KRX_PW are both set (pykrx 1.2.8 auth required for market-level calls)."""
    return bool(os.getenv("KRX_ID", "").strip() and os.getenv("KRX_PW", "").strip())


def _flow_score_from_values(foreign: float, institution: float, retail: float | None = None) -> float:
    fi_net = foreign + institution
    score = 50.0
    if fi_net > 0:
        score += 25.0
    elif fi_net < 0:
        score -= 20.0
        if retail is not None and retail > 0 and abs(retail) > abs(fi_net) * 0.3:
            score -= 5.0
    return _clamp_score(score)


def _sum_present(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return float(sum(present))


def _manual_upload_breadth_component(upload: dict) -> dict | None:
    markets = upload.get("markets", {}) if isinstance(upload, dict) else {}
    kospi = markets.get("KOSPI", {}) if isinstance(markets, dict) else {}
    kosdaq = markets.get("KOSDAQ", {}) if isinstance(markets, dict) else {}
    advancers = _sum_present([kospi.get("advancers"), kosdaq.get("advancers")])
    decliners = _sum_present([kospi.get("decliners"), kosdaq.get("decliners")])
    if advancers is None or decliners is None or advancers + decliners <= 0:
        return None
    score = _clamp_score(advancers / (advancers + decliners) * 100)
    as_of = upload.get("as_of")
    comp = _component(
        score,
        f"Excel 업로드 기준: 상승종목 비율 {score:.1f}% ({int(advancers)}/{int(advancers + decliners)})",
        source="manual_market_snapshot_excel",
        status="ok:manual",
    )
    comp["latest"] = {
        "as_of": str(as_of) if as_of else None,
        "advancers": int(advancers),
        "decliners": int(decliners),
        "advance_ratio": score,
        "kospi_advancers": kospi.get("advancers"),
        "kospi_decliners": kospi.get("decliners"),
        "kosdaq_advancers": kosdaq.get("advancers"),
        "kosdaq_decliners": kosdaq.get("decliners"),
        "kospi_breadth_score": kospi.get("breadth_score"),
        "kosdaq_breadth_score": kosdaq.get("breadth_score"),
        "source_files": upload.get("source_files", {}),
    }
    return comp


def _manual_upload_flows_component(upload: dict) -> dict | None:
    markets = upload.get("markets", {}) if isinstance(upload, dict) else {}
    flow_window = upload.get("flow_window", {}) if isinstance(upload, dict) else {}
    foreign = _sum_present([
        (markets.get("KOSPI", {}) or {}).get("foreign_net_buy_5d"),
        (markets.get("KOSDAQ", {}) or {}).get("foreign_net_buy_5d"),
    ])
    institution = _sum_present([
        (markets.get("KOSPI", {}) or {}).get("institution_net_buy_5d"),
        (markets.get("KOSDAQ", {}) or {}).get("institution_net_buy_5d"),
    ])
    retail = _sum_present([
        (markets.get("KOSPI", {}) or {}).get("individual_net_buy_5d"),
        (markets.get("KOSDAQ", {}) or {}).get("individual_net_buy_5d"),
    ])
    if foreign is None or institution is None:
        return None
    score = _flow_score_from_values(foreign, institution, retail)
    fi_net = foreign + institution
    direction = "순매수" if fi_net >= 0 else "순매도"
    window_days = int(flow_window.get("days_found") or flow_window.get("days_requested") or 5)
    comp = _component(
        score,
        f"Excel 업로드 기준: 외국인+기관 최근 {window_days}거래일 누계 {direction} {abs(fi_net) / 1e8:.0f}억원",
        source="manual_market_snapshot_excel",
        status="ok:manual",
    )
    comp["latest"] = {
        "as_of": upload.get("as_of"),
        "window_days": window_days,
        "window_requested": flow_window.get("days_requested", 5),
        "flow_window": flow_window,
        "foreign_net_buy": foreign,
        "institution_net_buy": institution,
        "retail_net_buy": retail,
        "foreign_institution_net_buy": fi_net,
        "markets": {
            "KOSPI": markets.get("KOSPI", {}),
            "KOSDAQ": markets.get("KOSDAQ", {}),
        },
    }
    return comp


def _apply_manual_snapshot_upload(result: dict) -> dict:
    try:
        from market.manual_snapshot_uploads import collect_manual_market_snapshot_uploads

        upload = collect_manual_market_snapshot_uploads()
    except Exception as exc:
        result.setdefault("source_status", {})["manual_market_snapshot"] = "error"
        result.setdefault("warnings", []).append(f"manual market snapshot Excel 처리 실패: {exc}")
        return result

    result["manual_market_snapshot"] = upload
    upload_status = upload.get("status", "no_data") if isinstance(upload, dict) else "error"
    result.setdefault("source_status", {})["manual_market_snapshot"] = upload_status
    if upload_status == "no_data":
        return result

    source_status = result.setdefault("source_status", {})
    source_status["manual_market_snapshot_as_of"] = upload.get("as_of") or ""
    source_status["manual_market_snapshot_files"] = [
        name for name in (upload.get("source_files", {}) or {}).values() if name
    ]
    flow_window = upload.get("flow_window", {}) if isinstance(upload.get("flow_window"), dict) else {}
    source_status["manual_flow_window"] = (
        f"{flow_window.get('days_found', 0)}d"
        if flow_window.get("days_found") is not None
        else "missing"
    )
    source_status["manual_flow_days_found"] = flow_window.get("days_found", 0)
    source_status["manual_flow_dates"] = flow_window.get("dates", [])
    for warning in upload.get("warnings", []) or []:
        result.setdefault("warnings", []).append(warning)

    components = result.setdefault("components", {})
    inputs = result.setdefault("inputs", {})
    filled_by_upload: set[str] = set()

    breadth_comp = _manual_upload_breadth_component(upload)
    if breadth_comp is not None:
        if str(components.get("breadth", {}).get("status", "")).startswith("ok"):
            result.setdefault("warnings", []).append(
                "breadth: Excel 업로드 값이 기존 수집값을 대체했습니다."
            )
        components["breadth"] = breadth_comp
        inputs["breadth"] = breadth_comp["score"]
        source_status["market_data_breadth"] = "ok:manual_file"
        filled_by_upload.add("breadth")

    flows_comp = _manual_upload_flows_component(upload)
    if flows_comp is not None:
        if str(components.get("flows", {}).get("status", "")).startswith("ok"):
            result.setdefault("warnings", []).append(
                "flows: Excel 업로드 최근 5거래일 합계가 기존 수집값을 대체했습니다."
            )
        components["flows"] = flows_comp
        inputs["flows"] = flows_comp["score"]
        source_status["market_data_flows"] = "ok:manual_file"
        filled_by_upload.add("flows")

    if filled_by_upload:
        cleaned: list[str] = []
        for warning in result.get("warnings", []):
            if any(warning.startswith(f"{key} unavailable") for key in filled_by_upload):
                continue
            cleaned.append(warning)
        result["warnings"] = cleaned
        keys_str = ", ".join(sorted(filled_by_upload))
        as_of = upload.get("as_of") or ""
        result["warnings"].append(
            f"Excel 업로드 기준 사용 중: {keys_str} (as_of {as_of}). KRX 자동 수집 대신 고정 폴더 파일을 사용."
        )
        if as_of:
            result["as_of"] = as_of
        data_freshness = result.setdefault("data_freshness", {})
        data_freshness["freshness_note"] = "manual_market_snapshot_excel"
        data_freshness["manual_market_snapshot_excel"] = True
    return result


def _apply_manual_sources(result: dict) -> dict:
    return _apply_manual_snapshot_upload(result)


_INPUT_KEYS = (
    "kospi_trend",
    "kosdaq_trend",
    "breadth",
    "flows",
    "fx",
    "rates",
    "theme_concentration",
)

_MARKET_COMPONENT_KEYS = ("kospi_trend", "kosdaq_trend", "breadth", "flows")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _parse_iso_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except Exception:
        return None


def _cache_age_hours(cache: dict, now: datetime | None = None) -> float | None:
    generated = _parse_iso_datetime(cache.get("generated_at") if isinstance(cache, dict) else None)
    if generated is None:
        return None
    ref = now or datetime.now()
    return round(max(0.0, (ref - generated).total_seconds() / 3600.0), 2)


def _is_cache_fresh(cache: dict, now: datetime | None = None) -> bool:
    age = _cache_age_hours(cache, now)
    return age is not None and age <= float(MARKET_DATA_CACHE_TTL_HOURS)


def _is_cache_usable_stale(cache: dict, now: datetime | None = None) -> bool:
    age = _cache_age_hours(cache, now)
    return age is not None and age <= float(MARKET_DATA_MAX_STALE_DAYS) * 24


def _load_market_data_cache() -> dict | None:
    try:
        path = Path(MARKET_DATA_CACHE_PATH)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _write_market_data_cache(data: dict) -> None:
    path = Path(MARKET_DATA_CACHE_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _market_component_success(inputs: dict | None) -> bool:
    if not isinstance(inputs, dict):
        return False
    return any(inputs.get(key) is not None for key in _MARKET_COMPONENT_KEYS)


def _cache_status(cache: dict | None, now: datetime | None = None) -> str:
    if not cache:
        return "missing"
    if _is_cache_fresh(cache, now):
        return "fresh"
    if _is_cache_usable_stale(cache, now):
        return "stale"
    return "expired"


def _cache_metadata(
    *,
    used: bool,
    status: str,
    cache: dict | None = None,
    error: str = "",
) -> dict:
    metadata = {
        "used": used,
        "status": status,
        "generated_at": "",
        "trading_date": "",
        "age_hours": None,
    }
    if cache:
        metadata["generated_at"] = str(cache.get("generated_at", "") or "")
        metadata["trading_date"] = str(cache.get("trading_date", "") or "")
        metadata["age_hours"] = _cache_age_hours(cache)
    if error:
        metadata["error"] = error
    return metadata


def _data_freshness(
    *,
    live: bool,
    stale: bool,
    note: str,
) -> dict:
    return {
        "market_components_live": live,
        "uses_stale_market_data": stale,
        "freshness_note": note,
    }


def _clamp_score(value: float) -> float:
    if math.isnan(value):
        return 50.0
    return round(max(0.0, min(100.0, value)), 1)


def _component(
    score: float | None,
    reason: str,
    *,
    source: str,
    status: str,
) -> dict:
    return {
        "score": None if score is None else _clamp_score(float(score)),
        "reason": reason,
        "source": source,
        "status": status,
    }


def _date_range(lookback_days: int) -> tuple[str, str]:
    end = datetime.now()
    calendar_days = max(lookback_days * 2 + 14, 45)
    start = end - timedelta(days=calendar_days)
    return start.strftime("%Y%m%d"), end.strftime("%Y%m%d")


def _flows_date_range(end_date: date, lookback_days: int) -> tuple[str, str]:
    calendar_days = max(lookback_days * 2 + 14, 45)
    start = end_date - timedelta(days=calendar_days)
    return start.strftime("%Y%m%d"), end_date.strftime("%Y%m%d")


def _find_recent_trading_date(fetch_fn, start_date: date, max_lookback_days: int = 10) -> str | None:
    for offset in range(max_lookback_days + 1):
        ymd = (start_date - timedelta(days=offset)).strftime("%Y%m%d")
        try:
            df = fetch_fn(ymd)
            if df is not None and not getattr(df, "empty", True):
                return ymd
        except Exception:
            continue
    return None


def _load_pykrx_stock():
    try:
        from pykrx import stock

        return stock
    except Exception:
        return None


def _load_finance_data_reader():
    try:
        import FinanceDataReader as fdr

        return fdr
    except Exception:
        return None


def _column_values(df: Any, candidates: list[str]) -> list[float]:
    if df is None or getattr(df, "empty", True):
        return []

    columns = list(getattr(df, "columns", []))
    selected = None
    for name in candidates:
        if name in columns:
            selected = name
            break
    if selected is None:
        for name in columns:
            lowered = str(name).lower()
            if any(str(c).lower() in lowered for c in candidates):
                selected = name
                break
    if selected is None:
        numeric_columns = []
        for name in columns:
            values = []
            for raw in list(df[name]):
                try:
                    values.append(float(str(raw).replace(",", "")))
                except Exception:
                    pass
            if values:
                numeric_columns.append(name)
        selected = numeric_columns[0] if numeric_columns else None
    if selected is None:
        return []

    values: list[float] = []
    for raw in list(df[selected]):
        try:
            value = float(str(raw).replace(",", ""))
            if not math.isnan(value):
                values.append(value)
        except Exception:
            continue
    return values


def _score_index_trend(df: Any, label: str, source: str = "pykrx") -> dict:
    closes = _column_values(df, ["종가", "close", "Close"])
    if len(closes) < 60:
        return _component(
            None,
            f"{label} trend needs at least 60 rows; got {len(closes)}.",
            source=source,
            status="missing",
        )

    close = closes[-1]
    ma20 = sum(closes[-20:]) / 20
    ma60 = sum(closes[-60:]) / 60
    base20 = closes[-21] if len(closes) >= 21 else closes[0]
    ret20 = (close / base20 - 1.0) * 100 if base20 else 0.0
    high60 = max(closes[-60:])
    drawdown = (close / high60 - 1.0) * 100 if high60 else 0.0

    score = 50.0
    reasons: list[str] = []
    if close > ma20:
        score += 15
        reasons.append("close above MA20")
    else:
        reasons.append("close below MA20")
    if ma20 > ma60:
        score += 15
        reasons.append("MA20 above MA60")
    else:
        reasons.append("MA20 below MA60")
    if ret20 > 0:
        score += 10
        reasons.append("20d return positive")
    if ret20 > 5:
        score += 10
        reasons.append("20d return above 5%")
    if drawdown < -20:
        score -= 20
        reasons.append("drawdown below -20%")
    elif drawdown < -10:
        score -= 10
        reasons.append("drawdown below -10%")

    reason = (
        f"{label} {' and '.join(reasons)}; "
        f"20d return {ret20:.1f}%; drawdown {drawdown:.1f}%"
    )
    return _component(score, reason, source=source, status="ok")


def _fetch_index_component_fdr(fdr: Any, symbol: str, label: str, lookback_days: int) -> dict:
    start_raw, end_raw = _date_range(lookback_days)
    start = datetime.strptime(start_raw, "%Y%m%d").strftime("%Y-%m-%d")
    end = datetime.strptime(end_raw, "%Y%m%d").strftime("%Y-%m-%d")
    try:
        df = fdr.DataReader(symbol, start, end)
        if df is None or getattr(df, "empty", True):
            return _component(
                None,
                f"{label} FDR DataReader({symbol}) returned empty data.",
                source="FinanceDataReader",
                status="missing",
            )
        return _score_index_trend(df, label, source="FinanceDataReader")
    except Exception as exc:
        return _component(
            None,
            f"{label} FDR DataReader({symbol}) failed: {exc}",
            source="FinanceDataReader",
            status="error",
        )


def _fetch_index_component(stock: Any, index_code: str, label: str, lookback_days: int) -> dict:
    start, end = _date_range(lookback_days)
    try:
        df = stock.get_index_ohlcv_by_date(start, end, index_code)
        return _score_index_trend(df, label)
    except Exception as exc:
        return _component(None, f"{label} trend fetch failed: {exc}", source="pykrx", status="error")


def _score_breadth_frame(df: Any) -> tuple[int, int]:
    if df is None or getattr(df, "empty", True):
        return 0, 0
    columns = list(getattr(df, "columns", []))
    selected = None
    for name in ("등락률", "전일대비", "change", "change_rate", "ChagesRatio"):
        if name in columns:
            selected = name
            break
    if selected is None:
        for name in columns:
            if _column_values(df, [str(name)]):
                selected = name
                break
    if selected is None:
        return 0, 0

    valid = 0
    advancing = 0
    for raw in list(df[selected]):
        try:
            value = float(str(raw).replace("%", "").replace(",", ""))
        except Exception:
            continue
        valid += 1
        if value > 0:
            advancing += 1
    return advancing, valid


def _fetch_breadth_component_fdr(fdr: Any) -> dict:
    advancing = 0
    valid = 0
    errors: list[str] = []
    for market in ("KOSPI", "KOSDAQ"):
        try:
            df = fdr.StockListing(market)
            if df is None or getattr(df, "empty", True):
                errors.append(f"{market}: StockListing returned empty data")
                continue
            a_count, v_count = _score_breadth_frame(df)
            advancing += a_count
            valid += v_count
        except Exception as exc:
            errors.append(f"{market}: {exc}")
    if valid < 10:
        reason = "Market breadth needs at least 10 valid rows."
        if errors:
            reason += " Errors: " + "; ".join(errors[:2])
        return _component(
            None,
            reason,
            source="FinanceDataReader",
            status="missing" if not errors else "error",
        )
    ratio = advancing / valid
    return _component(
        ratio * 100,
        (
            f"Advancing stocks ratio {ratio * 100:.1f}% across KOSPI/KOSDAQ ({advancing}/{valid}). "
            "Source: FDR StockListing (latest listing breadth; intraday/prior-close basis may vary)."
        ),
        source="FinanceDataReader",
        status="ok",
    )


def _find_investor_col(columns: list, candidates: list[str]) -> str | None:
    for name in candidates:
        if name in columns:
            return name
    for name in columns:
        lowered = str(name).lower()
        if any(c.lower() in lowered for c in candidates):
            return name
    return None


def _fetch_fx_component_fdr(fdr: Any, lookback_days: int) -> dict:
    start_raw, end_raw = _date_range(lookback_days)
    start = datetime.strptime(start_raw, "%Y%m%d").strftime("%Y-%m-%d")
    end = datetime.strptime(end_raw, "%Y%m%d").strftime("%Y-%m-%d")
    try:
        df = fdr.DataReader("USD/KRW", start, end)
        if df is None or getattr(df, "empty", True):
            return _component(
                None,
                "USD/KRW FDR DataReader returned empty data.",
                source="FinanceDataReader",
                status="missing",
            )
        closes = _column_values(df, ["Close", "close", "종가"])
        if len(closes) < 5:
            return _component(
                None,
                f"USD/KRW needs at least 5 data points; got {len(closes)}.",
                source="FinanceDataReader",
                status="missing",
            )
        latest = closes[-1]
        base5 = closes[-6] if len(closes) >= 6 else closes[0]
        base20 = closes[-21] if len(closes) >= 21 else closes[0]
        change5 = (latest / base5 - 1.0) * 100 if base5 else 0.0
        change20 = (latest / base20 - 1.0) * 100 if base20 else 0.0
        # Rising USD/KRW = KRW weakening = risk increases → lower score
        score = 50.0
        if change20 < -2.0:
            score += 15
        elif change20 < 0.0:
            score += 5
        if change20 > 2.0:
            score -= 15
        if change20 > 5.0:
            score -= 15  # stacks with above
        if change5 > 1.5:
            score -= 5   # recent acceleration penalty
        direction = "strengthening" if change5 < 0 else "weakening"
        return _component(
            score,
            f"USD/KRW {latest:.1f}; 5d {change5:+.2f}% (KRW {direction}); 20d {change20:+.2f}%.",
            source="FinanceDataReader",
            status="ok",
        )
    except Exception as exc:
        return _component(
            None,
            f"USD/KRW FDR fetch failed: {exc}",
            source="FinanceDataReader",
            status="error",
        )


def _bok_api_request(url: str, timeout: int = 10) -> dict:
    import urllib.request
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_rates_component_bok() -> dict:
    bok_key = os.getenv("BOK_API_KEY", "").strip()
    if not bok_key:
        return _component(
            None,
            "BOK_API_KEY not set; rates data unavailable.",
            source="BOK",
            status="unavailable",
        )
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=45)
    start_d = start_dt.strftime("%Y%m%d")
    end_d = end_dt.strftime("%Y%m%d")
    start_m = (end_dt - timedelta(days=120)).strftime("%Y%m")
    end_m = end_dt.strftime("%Y%m")

    daily_sources = [
        ("CD 91일", "817Y002", "010111000", "D", start_d, end_d),
        ("국고채 3년", "817Y002", "010200000", "D", start_d, end_d),
    ]
    monthly_source = ("기준금리", "722Y001", "0101000", "M", start_m, end_m)

    for label, stat, item, period, start, end in daily_sources:
        try:
            url = (
                f"https://ecos.bok.or.kr/api/StatisticSearch/{bok_key}/json/kr"
                f"/1/100/{stat}/{period}/{start}/{end}/{item}"
            )
            data = _bok_api_request(url)
            rows = data.get("StatisticSearch", {}).get("row", [])
            rates: list[float] = []
            for row in rows:
                try:
                    rates.append(float(row["DATA_VALUE"]))
                except Exception:
                    continue
            if len(rates) < 2:
                continue
            latest = rates[-1]
            base20 = rates[-21] if len(rates) >= 21 else rates[0]
            change_bp = (latest - base20) * 100
            score = 50.0
            if change_bp < -20:
                score += 15
            elif change_bp < 0:
                score += 5
            if change_bp > 25:
                score -= 15
            if change_bp > 50:
                score -= 15  # stacks with above
            direction = "rising" if change_bp > 0 else "falling"
            return _component(
                score,
                f"{label} {latest:.2f}%; 20d change {change_bp:+.1f}bp ({direction}).",
                source="BOK",
                status="ok:bok",
            )
        except Exception:
            continue

    # Fallback: monthly base rate
    label, stat, item, period, start, end = monthly_source
    try:
        url = (
            f"https://ecos.bok.or.kr/api/StatisticSearch/{bok_key}/json/kr"
            f"/1/100/{stat}/{period}/{start}/{end}/{item}"
        )
        data = _bok_api_request(url)
        rows = data.get("StatisticSearch", {}).get("row", [])
        rates_m: list[float] = []
        for row in rows:
            try:
                rates_m.append(float(row["DATA_VALUE"]))
            except Exception:
                continue
        if len(rates_m) >= 2:
            latest_m = rates_m[-1]
            prev_m = rates_m[-2]
            change_bp_m = (latest_m - prev_m) * 100
            score = 50.0
            if change_bp_m < 0:
                score += 10
            elif change_bp_m > 0:
                score -= 10
            direction_m = "rising" if change_bp_m > 0 else "falling" if change_bp_m < 0 else "stable"
            return _component(
                score,
                f"{label} {latest_m:.2f}%; MoM change {change_bp_m:+.1f}bp ({direction_m}).",
                source="BOK",
                status="ok:bok",
            )
    except Exception:
        pass

    return _component(
        None,
        "BOK ECOS rates fetch failed for all sources (CD91d/국고채3yr/기준금리).",
        source="BOK",
        status="error",
    )


def _fetch_breadth_component(stock: Any) -> dict:
    trading_date = _find_recent_trading_date(
        lambda ymd: stock.get_market_ohlcv_by_ticker(ymd, market="KOSPI"),
        datetime.now().date(),
        max_lookback_days=10,
    )
    if trading_date is None:
        _, trading_date = _date_range(5)
    advancing = 0
    valid = 0
    errors: list[str] = []
    for market in ("KOSPI", "KOSDAQ"):
        try:
            df = stock.get_market_ohlcv_by_ticker(trading_date, market=market)
            a_count, v_count = _score_breadth_frame(df)
            advancing += a_count
            valid += v_count
        except Exception as exc:
            errors.append(f"{market}: {exc}")

    if valid < 10:
        reason = "Market breadth needs at least 10 valid rows."
        if errors:
            reason += " Errors: " + "; ".join(errors[:2])
        return _component(None, reason, source="pykrx", status="missing" if not errors else "error")

    ratio = advancing / valid
    return _component(
        ratio * 100,
        f"Advancing stocks ratio {ratio * 100:.1f}% across KOSPI/KOSDAQ ({advancing}/{valid}).",
        source="pykrx",
        status="ok",
    )


def _sum_flow_values(df: Any) -> list[float]:
    if df is None or getattr(df, "empty", True):
        return []
    columns = list(getattr(df, "columns", []))
    selected = [
        name
        for name in columns
        if "외국인" in str(name) or "기관" in str(name) or "foreign" in str(name).lower() or "institution" in str(name).lower()
    ]
    if not selected:
        return []

    totals: list[float] = []
    row_count = len(df)
    for idx in range(row_count):
        total = 0.0
        seen = False
        for name in selected:
            try:
                raw = df.iloc[idx][name]
                total += float(str(raw).replace(",", ""))
                seen = True
            except Exception:
                continue
        if seen:
            totals.append(total)
    return totals


def _try_fetch_flows_for_end(
    stock: Any, end_date: date, lookback_days: int
) -> tuple[list[float], list[str]]:
    """Single attempt: fetch investor flows up to end_date. Returns (totals, errors)."""
    start, end = _flows_date_range(end_date, lookback_days)
    totals: list[float] = []
    errors: list[str] = []
    for market in ("KOSPI", "KOSDAQ"):
        try:
            # pykrx 1.2.8: ticker in ["KOSPI","KOSDAQ","KONEX","ALL"] routes to market-level endpoint
            df = stock.get_market_trading_value_by_date(start, end, market)
            values = _sum_flow_values(df)
            if values:
                if not totals:
                    totals = [0.0] * len(values)
                if len(values) > len(totals):
                    totals = [0.0] * (len(values) - len(totals)) + totals
                offset = len(totals) - len(values)
                for idx, value in enumerate(values):
                    totals[offset + idx] += value
        except Exception as exc:
            errors.append(f"{market}: {exc}")
    return totals, errors


def _fetch_flows_with_fallback(
    stock: Any, lookback_days: int, today: date | None = None
) -> tuple[dict, str | None]:
    """Fetch investor flows with recent-trading-day fallback (up to 10 days).

    Returns (component_dict, optional_warning).
    On non-trading days the previous valid trading day is used automatically.
    """
    ref = today if today is not None else datetime.now().date()
    requested_end = ref.strftime("%Y-%m-%d")
    last_errors: list[str] = []

    for offset in range(11):  # today .. today-10
        candidate = ref - timedelta(days=offset)
        totals, errors = _try_fetch_flows_for_end(stock, candidate, lookback_days)
        if len(totals) >= 5:
            as_of = candidate.strftime("%Y-%m-%d")
            fallback_used = offset > 0
            flow5 = sum(totals[-5:])
            flow20 = sum(totals[-20:]) if len(totals) >= 20 else sum(totals)
            score = 50.0
            if flow5 > 0:
                score += 15
            if flow20 > 0:
                score += 15
            if flow5 < 0 and flow20 < 0:
                score -= 20
            if flow5 < 0 and abs(flow5) > abs(flow20) * 0.5:
                score -= 10
            direction5 = "positive" if flow5 > 0 else "negative" if flow5 < 0 else "flat"
            direction20 = "positive" if flow20 > 0 else "negative" if flow20 < 0 else "flat"
            status = "ok:pykrx_recent" if fallback_used else "ok"
            reason = f"Foreign+institution net flow {direction5} over 5d and {direction20} over 20d."
            if fallback_used:
                reason += f" (as of {as_of}; today fetch unavailable)"
            comp = _component(score, reason, source="pykrx", status=status)
            comp["latest"] = {
                "as_of": as_of,
                "requested_end_date": requested_end,
                "fallback_used": fallback_used,
                "fallback_days": offset,
                "window_days": len(totals),
                "foreign_institution_net_buy": round(flow5, 0),
            }
            warn = (
                f"Investor flows used recent trading day {as_of} after today fetch failed "
                f"(offset {offset}d)."
                if fallback_used
                else None
            )
            return comp, warn
        if errors:
            last_errors = errors

    # All candidates failed
    reason = "Investor flow data unavailable for the recent 10 trading days."
    if last_errors:
        reason += " Last errors: " + "; ".join(last_errors[:2])
    status = "error" if last_errors else "missing"
    comp = _component(None, reason, source="pykrx", status=status)
    comp["latest"] = {
        "as_of": None,
        "requested_end_date": requested_end,
        "fallback_used": True,
        "fallback_days": 10,
        "window_days": 0,
        "foreign_institution_net_buy": None,
    }
    return comp, None


def _read_csv_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    for encoding in ("utf-8-sig", "utf-8"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                return list(csv.DictReader(handle))
        except Exception:
            continue
    return []


def _split_themes(value: Any) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    parts = re.split(r"[;,|/]", text)
    return [part.strip() for part in parts if part.strip()]


def _collect_theme_values() -> list[str]:
    themes: list[str] = []

    for path in (CANDIDATE_REGISTRY_CSV, PORTFOLIO_POSITIONS_PATH):
        for row in _read_csv_rows(Path(path)):
            themes.extend(_split_themes(row.get("theme")))

    try:
        if Path(NEWS_IMPACTS_JSON_PATH).exists():
            data = json.loads(Path(NEWS_IMPACTS_JSON_PATH).read_text(encoding="utf-8"))
            for item in data.get("what_to_watch", []) or []:
                themes.extend(_split_themes(item.get("theme")))
    except Exception:
        pass

    return themes


def _fetch_theme_concentration_component() -> dict:
    themes = _collect_theme_values()
    if not themes:
        return _component(
            None,
            "로컬 테마 데이터 없음 (CSV/공시/뉴스 소스 미확인)",
            source="local_files",
            status="missing",
        )

    counts = Counter(themes)
    top_theme, top_count = counts.most_common(1)[0]
    ratio = top_count / len(themes)
    if ratio < 0.25:
        score = 60
    elif ratio <= 0.40:
        score = 50
    elif ratio <= 0.60:
        score = 40
    else:
        score = 30
    return _component(
        score,
        f"Top theme {top_theme} accounts for {ratio * 100:.1f}% of local watch themes.",
        source="local_files",
        status="ok",
    )


def _fdr_status(components: dict[str, dict], fdr_available: bool) -> str:
    if not fdr_available:
        return "missing"
    statuses = [components[key]["status"] for key in ("kospi_trend", "kosdaq_trend", "breadth")]
    ok_count = statuses.count("ok")
    if ok_count == len(statuses):
        return "ok"
    if ok_count > 0:
        return "partial"
    return "error" if "error" in statuses else "missing"


def _pykrx_status(components: dict[str, dict], pykrx_available: bool) -> str:
    if not pykrx_available:
        return "missing"
    statuses = [components[key]["status"] for key in ("kospi_trend", "kosdaq_trend", "breadth", "flows")]
    ok_count = statuses.count("ok")
    if ok_count == len(statuses):
        return "ok"
    if ok_count > 0:
        return "partial"
    return "error" if "error" in statuses else "missing"


def _mark_cache_components(result: dict, cache_status: str) -> None:
    for key, comp in (result.get("components", {}) or {}).items():
        if not isinstance(comp, dict):
            continue
        if key in _MARKET_COMPONENT_KEYS and comp.get("score") is not None:
            comp["cache_status"] = cache_status
            comp["reason"] = f"{cache_status} cache: {comp.get('reason', '')}"


def _result_from_cache(cache: dict, *, status: str, stale: bool, warnings: list[str] | None = None) -> dict:
    result = copy.deepcopy(cache)
    cache_status = "stale" if stale else "fresh"
    _mark_cache_components(result, cache_status)
    result["status"] = "stale_cache" if stale else "cached"
    result["cache"] = _cache_metadata(used=True, status=cache_status, cache=cache)
    result["data_freshness"] = _data_freshness(
        live=False,
        stale=stale,
        note=(
            f"Using stale market data cache from {cache.get('generated_at', '')}."
            if stale
            else f"Using fresh market data cache from {cache.get('generated_at', '')}."
        ),
    )
    result.setdefault("source_status", {})
    result["source_status"]["market_data_cache"] = cache_status
    merged_warnings = list(result.get("warnings", []) or [])
    if warnings:
        merged_warnings.extend(warnings)
    result["warnings"] = merged_warnings
    return result


def _build_live_result(
    *,
    components: dict[str, dict],
    warnings: list[str],
    stock_available: bool,
    fdr_available: bool = False,
    cache: dict | None,
    cache_status: str,
    cache_write_error: str = "",
) -> dict:
    inputs = {key: components[key]["score"] for key in _INPUT_KEYS}
    fdr_st = _fdr_status(components, fdr_available)
    pykrx_st = _pykrx_status(components, stock_available)
    source_status = {
        "fdr": fdr_st,
        "pykrx": pykrx_st,
        "flows": components.get("flows", {}).get("status", "missing"),
        "fx": components.get("fx", {}).get("status", "missing"),
        "rates": components.get("rates", {}).get("status", "missing"),
        "market_data_cache": cache_status,
    }
    if cache_write_error:
        warnings.append(f"Market data cache write failed: {cache_write_error}")
        source_status["market_data_cache"] = "error"

    live_success = _market_component_success(inputs)
    if fdr_available and fdr_st in ("ok", "partial"):
        status = fdr_st
    elif fdr_available and not live_success:
        status = "error" if fdr_st == "error" else "missing"
    else:
        status = pykrx_st if live_success else ("missing" if not stock_available else "error")
    return {
        "generated_at": _now_iso(),
        "trading_date": datetime.now().date().isoformat(),
        "status": status,
        "inputs": inputs,
        "components": components,
        "warnings": warnings,
        "source_status": source_status,
        "cache": _cache_metadata(used=False, status=source_status["market_data_cache"], cache=cache),
        "data_freshness": _data_freshness(
            live=live_success,
            stale=False,
            note=(
                "Live market components collected."
                if live_success
                else "No live market components available; risk meter must use fallback behavior."
            ),
        ),
    }


def collect_market_risk_inputs(
    lookback_days: int = 60,
    force_refresh: bool = False,
    allow_stale_cache: bool = True,
) -> dict:
    """
    Collect best-effort K-Market Risk Meter component inputs.

    Returns a stable dict structure even when pykrx or local files are missing.
    """
    warnings: list[str] = []
    components: dict[str, dict] = {}
    cache = _load_market_data_cache()
    cache_status = _cache_status(cache)
    if cache is None and Path(MARKET_DATA_CACHE_PATH).exists():
        warnings.append("Market data cache exists but could not be parsed; attempting live fetch.")

    if cache is not None and not _market_component_success(cache.get("inputs")):
        warnings.append("Market data cache has no live market components; ignoring cache.")
        cache = None
        cache_status = "missing"

    if cache is not None and cache_status == "fresh" and not force_refresh:
        return _apply_manual_sources(
            _result_from_cache(cache, status="cached", stale=False, warnings=warnings)
        )

    fdr = _load_finance_data_reader()
    fdr_available = fdr is not None
    stock: Any = None
    stock_available = False
    has_krx = _has_krx_credentials()
    if not fdr_available:
        warnings.append("FinanceDataReader is unavailable; trying pykrx fallback.")

    if fdr_available:
        components["kospi_trend"] = _fetch_index_component_fdr(fdr, "KS11", "KOSPI", lookback_days)
        components["kosdaq_trend"] = _fetch_index_component_fdr(fdr, "KQ11", "KOSDAQ", lookback_days)
        # Breadth: FDR primary; fall back to pykrx when FDR StockListing is blocked by KRX auth
        _fdr_breadth = _fetch_breadth_component_fdr(fdr)
        _pykrx_for_market = _load_pykrx_stock()
        if _fdr_breadth["status"].startswith("ok"):
            components["breadth"] = _fdr_breadth
        elif has_krx and _pykrx_for_market is not None:
            components["breadth"] = _fetch_breadth_component(_pykrx_for_market)
        else:
            components["breadth"] = _fdr_breadth
        # Flows: pykrx with KRX credentials (KRX auth required since ~2026)
        if _pykrx_for_market is not None and has_krx:
            _flows_comp, _flows_warn = _fetch_flows_with_fallback(_pykrx_for_market, lookback_days)
            components["flows"] = _flows_comp
            if _flows_warn:
                warnings.append(_flows_warn)
        elif _pykrx_for_market is not None:
            components["flows"] = _component(
                None,
                "KRX credentials (KRX_ID/KRX_PW) required for investor flows.",
                source="pykrx",
                status="missing",
            )
        else:
            components["flows"] = _component(
                None,
                "Investor flows require pykrx; pykrx unavailable on FDR path.",
                source="pykrx",
                status="missing",
            )
        # FX via FDR
        components["fx"] = _fetch_fx_component_fdr(fdr, lookback_days)
        for key in ("kospi_trend", "kosdaq_trend", "breadth", "flows"):
            if not components[key]["status"].startswith("ok"):
                warnings.append(f"{key} unavailable: {components[key]['reason']}")
    else:
        stock = _load_pykrx_stock()
        stock_available = stock is not None
        if stock is None:
            warnings.append("pykrx is unavailable; market trend, breadth, and flow components are missing.")
            for key in ("kospi_trend", "kosdaq_trend", "breadth", "flows"):
                components[key] = _component(None, "pykrx unavailable.", source="fallback", status="missing")
        else:
            components["kospi_trend"] = _fetch_index_component(stock, "1001", "KOSPI", lookback_days)
            components["kosdaq_trend"] = _fetch_index_component(stock, "2001", "KOSDAQ", lookback_days)
            # Breadth + flows require KRX authentication (pykrx 1.2.8)
            if has_krx:
                components["breadth"] = _fetch_breadth_component(stock)
                _flows_comp, _flows_warn = _fetch_flows_with_fallback(stock, lookback_days)
                components["flows"] = _flows_comp
                if _flows_warn:
                    warnings.append(_flows_warn)
            else:
                components["breadth"] = _component(
                    None,
                    "KRX credentials (KRX_ID/KRX_PW) required for market breadth.",
                    source="pykrx",
                    status="missing",
                )
                components["flows"] = _component(
                    None,
                    "KRX credentials (KRX_ID/KRX_PW) required for investor flows.",
                    source="pykrx",
                    status="missing",
                )
            for key in ("kospi_trend", "kosdaq_trend", "breadth", "flows"):
                if not components[key]["status"].startswith("ok"):
                    warnings.append(f"{key} unavailable: {components[key]['reason']}")
        # FX: try FDR even in pykrx path
        _fdr_for_fx = _load_finance_data_reader()
        if _fdr_for_fx is not None:
            components["fx"] = _fetch_fx_component_fdr(_fdr_for_fx, lookback_days)
        else:
            components["fx"] = _component(
                None,
                "USD/KRW requires FinanceDataReader; unavailable.",
                source="FinanceDataReader",
                status="missing",
            )

    # Rates: always try BOK ECOS API
    components["rates"] = _fetch_rates_component_bok()
    components["theme_concentration"] = _fetch_theme_concentration_component()
    if components["theme_concentration"]["status"] != "ok":
        warnings.append(f"theme_concentration unavailable: {components['theme_concentration']['reason']}")

    inputs = {key: components[key]["score"] for key in _INPUT_KEYS}
    live_success = _market_component_success(inputs)

    if live_success:
        cache_payload = {
            "generated_at": _now_iso(),
            "trading_date": datetime.now().date().isoformat(),
            "inputs": inputs,
            "components": components,
            "source_status": {
                "fdr": _fdr_status(components, fdr_available),
                "pykrx": _pykrx_status(components, stock_available),
                "flows": components.get("flows", {}).get("status", "missing"),
                "fx": components.get("fx", {}).get("status", "missing"),
                "rates": components.get("rates", {}).get("status", "missing"),
            },
            "warnings": warnings,
        }
        cache_write_error = ""
        try:
            _write_market_data_cache(cache_payload)
        except Exception as exc:
            cache_write_error = str(exc)
        return _apply_manual_sources(
            _build_live_result(
                components=components,
                warnings=warnings,
                stock_available=stock_available,
                fdr_available=fdr_available,
                cache=cache_payload,
                cache_status="updated",
                cache_write_error=cache_write_error,
            )
        )

    if cache is not None and cache_status == "stale" and allow_stale_cache:
        source_label = "FinanceDataReader" if fdr_available else "pykrx"
        stale_warning = f"Using stale market data cache from {cache.get('generated_at', '')}; live {source_label} fetch failed."
        return _apply_manual_sources(
            _result_from_cache(cache, status="stale_cache", stale=True, warnings=warnings + [stale_warning])
        )

    expired_warning = ""
    result_cache_status = cache_status
    if cache is not None and cache_status == "expired":
        expired_warning = f"Market data cache expired from {cache.get('generated_at', '')}; not using it for risk inputs."
        warnings.append(expired_warning)
    elif cache is None:
        result_cache_status = "missing"
    elif not allow_stale_cache and cache_status == "stale":
        warnings.append("Usable stale market data cache exists but allow_stale_cache=False; not using it.")

    return _apply_manual_sources(
        _build_live_result(
            components=components,
            warnings=warnings,
            stock_available=stock_available,
            fdr_available=fdr_available,
            cache=cache,
            cache_status=result_cache_status,
        )
    )
