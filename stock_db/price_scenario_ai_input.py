"""
stock_db/price_scenario_ai_input.py
------------------------------------
Price Scenario AI Input Pack builder.

Assembles all necessary context for AI-powered price scenario generation:
- Current price context
- Technical candidates (from price history)
- Saved price scenario (if exists)
- Stock context (Factsheet/Report/Debate summaries)
- Market context (market_snapshot.json)
- Investors Risk context (Risk Radar)
- Constraints for AI

No paid API calls. No automatic saving. Preview/debug purpose only.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from config import (
        FACTSHEETS_PATH,
        REPORTS_PATH,
        PORTFOLIO_NOTES_PATH,
        PRICE_SCENARIOS_JSON_PATH,
        MARKET_SNAPSHOT_JSON_PATH,
        ACTION_QUEUE_JSON_PATH,
        FOCUSED_STOCKS_JSON_PATH,
    )
except Exception:
    _ROOT = Path(__file__).resolve().parent.parent
    _DATA = _ROOT / "data"
    FACTSHEETS_PATH = _DATA / "factsheets"
    REPORTS_PATH = _DATA / "reports"
    PORTFOLIO_NOTES_PATH = _DATA / "portfolio" / "notes"
    PRICE_SCENARIOS_JSON_PATH = _DATA / "price_scenarios.json"
    MARKET_SNAPSHOT_JSON_PATH = _DATA / "market_snapshot.json"
    ACTION_QUEUE_JSON_PATH = _DATA / "action_queue.json"
    FOCUSED_STOCKS_JSON_PATH = _DATA / "focused_stocks.json"


def _normalize_code(code: str) -> str:
    """Normalize stock code to 6 digits with leading zeros."""
    return code.strip().zfill(6)


def _safe_read_json(path: Path) -> Any:
    """Read JSON file safely. Returns None if file doesn't exist or parse fails."""
    try:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_current_price_context(code: str, name: str) -> dict:
    """
    Load current price context from /prices endpoint pattern.
    Reuses FDR → pykrx fallback logic from backend/main.py.
    
    Returns:
        {
            "current_price": int | None,
            "price_source": str | None,
            "as_of": str | None,
            "price_error": str | None,
        }
    """
    from datetime import date, timedelta
    
    today = date.today()
    fdr_end = today.strftime("%Y-%m-%d")
    fdr_start = (today - timedelta(days=14)).strftime("%Y-%m-%d")
    krx_end = today.strftime("%Y%m%d")
    krx_start = (today - timedelta(days=14)).strftime("%Y%m%d")
    
    # Try FDR first
    try:
        import FinanceDataReader as fdr  # type: ignore
        df = fdr.DataReader(code, start=fdr_start, end=fdr_end)
        if not df.empty and "Close" in df.columns:
            price = int(df["Close"].iloc[-1])
            if price > 0:
                return {
                    "current_price": price,
                    "price_source": "fdr",
                    "as_of": today.strftime("%Y-%m-%d"),
                    "price_error": None,
                }
    except Exception as exc:
        fdr_error = f"FDR fetch failed: {type(exc).__name__}"
    else:
        fdr_error = "FDR returned empty data"
    
    # Fallback to pykrx
    try:
        from pykrx import stock as krx_stock  # type: ignore
        df = krx_stock.get_market_ohlcv_by_date(krx_start, krx_end, code)
        if not df.empty and "종가" in df.columns:
            price = int(df["종가"].iloc[-1])
            if price > 0:
                return {
                    "current_price": price,
                    "price_source": "pykrx_fallback",
                    "as_of": today.strftime("%Y-%m-%d"),
                    "price_error": fdr_error,  # Include FDR failure reason
                }
    except Exception as exc:
        pykrx_error = f"pykrx fetch failed: {type(exc).__name__}"
    else:
        pykrx_error = "pykrx returned empty data"
    
    # Both failed
    return {
        "current_price": None,
        "price_source": None,
        "as_of": None,
        "price_error": f"{fdr_error}; {pykrx_error}",
    }


def _round_korean_price(price: float | None) -> int | None:
    """Round price to Korean market tick size."""
    if price is None or price <= 0:
        return None
    
    if price < 1000:
        unit = 5
    elif price < 5000:
        unit = 10
    elif price < 10000:
        unit = 10
    elif price < 50000:
        unit = 50
    elif price < 100000:
        unit = 100
    elif price < 500000:
        unit = 500
    else:
        unit = 1000
    
    return max(unit, round(price / unit) * unit)


def _calculate_moving_average(closes: list[float], window: int) -> float | None:
    """Calculate simple moving average."""
    if len(closes) < window:
        return None
    return sum(closes[-window:]) / window


def _calculate_atr14(prices: list[dict]) -> float | None:
    """Calculate 14-period ATR from OHLC data."""
    if len(prices) < 15:
        return None
    
    true_ranges = []
    for idx in range(1, len(prices)):
        current = prices[idx]
        previous = prices[idx - 1]
        
        high = current.get("high")
        low = current.get("low")
        prev_close = previous.get("close")
        
        if high is None or low is None or prev_close is None:
            continue
        
        tr = max(
            high - low,
            abs(high - prev_close),
            abs(low - prev_close),
        )
        true_ranges.append(tr)
    
    if len(true_ranges) < 14:
        return None
    
    return sum(true_ranges[-14:]) / 14


def _classify_market_phase(
    close: float,
    ma20: float | None,
    ma60: float | None,
    ma120: float | None,
    return20: float | None,
    return60: float | None,
    drawdown_from_high: float | None,
    range_ratio: float | None,
) -> str:
    """Classify market phase based on technical indicators."""
    
    # 과열/급등 구간
    if (return20 is not None and return20 >= 40) or \
       (ma20 is not None and close >= ma20 * 1.2) or \
       (ma60 is not None and close >= ma60 * 1.35):
        return "과열/급등 구간"
    
    # 추세 진행 중 눌림목
    if ma60 is not None and close > ma60 and \
       drawdown_from_high is not None and -20 <= drawdown_from_high <= -5 and \
       ((ma20 is not None and abs(close / ma20 - 1) <= 0.08) or abs(close / ma60 - 1) <= 0.1):
        return "추세 진행 중 눌림목"
    
    # 추세 초입
    if ma60 is not None and close > ma60 and \
       ((ma20 is not None and ma20 > ma60) or (return20 is not None and return20 > 0)) and \
       return60 is not None and return60 > 0:
        return "추세 초입"
    
    # 장기 박스권
    if range_ratio is not None and range_ratio <= 0.35:
        return "장기 박스권"
    
    # 하락 추세 또는 회복 전
    if ma60 is not None and close < ma60 and \
       ma20 is not None and ma20 < ma60 and \
       return60 is not None and return60 < 0:
        return "하락 추세 또는 회복 전"
    
    return "판단 보류"


def _build_technical_candidates(code: str, name: str, current_price: int | None = None) -> dict:
    """
    Build technical candidates summary from price history.

    Fetches 1-year price history from FDR and calculates:
    - Moving averages (MA20/60/120)
    - Entry/target/stop candidates
    - Fibonacci levels
    - ATR14
    - Market phase classification

    Entry normalization:
    - Candidates above current_price are reclassified as breakout/confirmation levels.
    - Only candidates at or below current_price are eligible as general entry prices.
    - If no eligible entry exists, current_price is added as the primary entry.

    Returns dict with these added keys:
    - normalized_entry_candidates: entries <= current_price
    - breakout_or_confirmation_levels: candidates > current_price (reclassified)
    - removed_or_reclassified_entry_candidates: original entries removed by normalization
    - entry_normalization_note: human-readable note about normalization
    """
    from datetime import date, timedelta
    
    warnings: list[str] = []
    source_status: dict[str, str] = {}
    
    # Fetch 1-year price history from FDR
    today = date.today()
    start = (today - timedelta(days=365)).strftime("%Y-%m-%d")
    end = today.strftime("%Y-%m-%d")
    
    try:
        import FinanceDataReader as fdr  # type: ignore
        df = fdr.DataReader(code, start=start, end=end)
        
        if df.empty:
            source_status["price_history"] = "missing"
            warnings.append("가격 히스토리 데이터가 없습니다.")
            return {
                "latest_close": None,
                "current_price_ref": current_price if current_price and current_price > 0 else None,
                "entry_price_candidates": None,
                "normalized_entry_candidates": None,
                "breakout_or_confirmation_levels": None,
                "removed_or_reclassified_entry_candidates": None,
                "entry_normalization_note": "가격 히스토리 부재로 진입가 정규화 미실행.",
                "target_price_candidates": None,
                "stop_loss_candidate": None,
                "ma20": None,
                "ma60": None,
                "ma120": None,
                "atr14": None,
                "fib_382": None,
                "fib_500": None,
                "fib_618": None,
                "recent_return_20d": None,
                "recent_return_60d": None,
                "high_120d": None,
                "low_120d": None,
                "high_52w": None,
                "low_52w": None,
                "drawdown_from_120d_high": None,
                "drawdown_from_52w_high": None,
                "volume_summary": None,
                "market_phase": None,
                "auto_draft_basis": "가격 히스토리 데이터가 없어 기술적 후보를 계산할 수 없습니다.",
                "risk_management_note": None,
                "source_status": source_status,
                "warnings": warnings,
            }
        
        source_status["price_history"] = "ok:fdr"
        
        # Extract price data
        closes = df["Close"].tolist()
        if len(closes) < 60:
            warnings.append(f"가격 데이터가 {len(closes)}거래일로 부족합니다. 최소 60거래일 이상 권장.")
            source_status["price_history"] = "partial"
        
        latest_close = closes[-1]
        
        # Calculate moving averages
        ma20 = _calculate_moving_average(closes, 20)
        ma60 = _calculate_moving_average(closes, 60)
        ma120 = _calculate_moving_average(closes, 120)
        
        if ma20 is None:
            warnings.append("MA20 계산 불가 (데이터 부족)")
        if ma60 is None:
            warnings.append("MA60 계산 불가 (데이터 부족)")
        if ma120 is None:
            warnings.append("MA120 계산 불가 (데이터 부족)")
        
        # Calculate returns
        return20 = None
        return60 = None
        if len(closes) > 20:
            return20 = ((latest_close - closes[-21]) / closes[-21]) * 100
        if len(closes) > 60:
            return60 = ((latest_close - closes[-61]) / closes[-61]) * 100
        
        # Calculate high/low
        recent120 = closes[-120:] if len(closes) >= 120 else closes
        recent252 = closes[-252:] if len(closes) >= 252 else closes
        
        high_120d = max(recent120) if recent120 else None
        low_120d = min(recent120) if recent120 else None
        high_52w = max(recent252) if recent252 else None
        low_52w = min(recent252) if recent252 else None
        
        # Calculate drawdowns
        drawdown_from_120d_high = None
        drawdown_from_52w_high = None
        if high_120d:
            drawdown_from_120d_high = ((latest_close - high_120d) / high_120d) * 100
        if high_52w:
            drawdown_from_52w_high = ((latest_close - high_52w) / high_52w) * 100
        
        # Calculate Fibonacci levels
        fib_382 = None
        fib_500 = None
        fib_618 = None
        if high_120d and low_120d:
            range_120 = high_120d - low_120d
            fib_382 = high_120d - range_120 * 0.382
            fib_500 = high_120d - range_120 * 0.5
            fib_618 = high_120d - range_120 * 0.618
        
        # Calculate ATR14
        prices_ohlc = []
        for idx, row in df.iterrows():
            prices_ohlc.append({
                "high": row.get("High"),
                "low": row.get("Low"),
                "close": row.get("Close"),
            })
        atr14 = _calculate_atr14(prices_ohlc)
        
        if atr14 is None:
            warnings.append("ATR14 계산 불가 (데이터 부족)")
        
        # Volume summary
        volumes = df["Volume"].tolist() if "Volume" in df.columns else []
        volume_summary = None
        if len(volumes) >= 20:
            recent5_vol = sum(volumes[-5:]) / 5
            recent20_vol = sum(volumes[-20:]) / 20
            if recent5_vol >= recent20_vol * 1.5:
                volume_summary = "최근 5일 거래량이 20일 평균 대비 증가"
            elif recent5_vol <= recent20_vol * 0.7:
                volume_summary = "최근 5일 거래량이 20일 평균 대비 감소"
            else:
                volume_summary = "최근 거래량은 20일 평균 부근"
        
        # Classify market phase
        range_ratio = None
        if high_120d and low_120d:
            range_ratio = (high_120d - low_120d) / ((high_120d + low_120d) / 2)
        
        market_phase = _classify_market_phase(
            latest_close, ma20, ma60, ma120,
            return20, return60, drawdown_from_120d_high, range_ratio
        )
        
        # Generate entry candidates
        entry_candidates = []
        if ma20:
            entry_candidates.append({"price": _round_korean_price(ma20), "basis": "MA20", "note": "20일 이동평균"})
        if ma60:
            entry_candidates.append({"price": _round_korean_price(ma60), "basis": "MA60", "note": "60일 이동평균"})
        if fib_500:
            entry_candidates.append({"price": _round_korean_price(fib_500), "basis": "Fib 0.5", "note": "피보나치 50% 되돌림"})
        if fib_618:
            entry_candidates.append({"price": _round_korean_price(fib_618), "basis": "Fib 0.618", "note": "피보나치 61.8% 되돌림"})
        if ma120:
            entry_candidates.append({"price": _round_korean_price(ma120), "basis": "MA120", "note": "120일 이동평균"})

        # Remove duplicates and sort
        seen_prices = set()
        unique_entries = []
        for candidate in sorted(entry_candidates, key=lambda x: x["price"] or 0, reverse=True):
            if candidate["price"] and candidate["price"] not in seen_prices:
                seen_prices.add(candidate["price"])
                unique_entries.append(candidate)

        # Entry normalization vs current_price (PRICE-SCENARIO-FIX-001)
        # Rule: general entry prices must be <= current_price.
        # Candidates above current_price are reclassified as breakout/confirmation levels.
        normalized_entries: list[dict] = []
        breakout_levels: list[dict] = []
        reclassified_entries: list[dict] = []
        entry_normalization_note = ""

        ref_price = current_price if current_price and current_price > 0 else int(latest_close)

        for candidate in unique_entries:
            price = candidate.get("price")
            if not price:
                continue
            if price > ref_price:
                # Reclassify as breakout/confirmation level
                breakout = {
                    "price": price,
                    "basis": candidate.get("basis"),
                    "note": f"{candidate.get('basis')} {price:,}원은 현재가({ref_price:,}원)보다 높아 일반 매수 진입가가 아니라 돌파/반등 확인선으로 분류.",
                    "original_basis_role": "entry_candidate_reclassified",
                }
                breakout_levels.append(breakout)
                reclassified_entries.append(candidate)
            else:
                normalized_entries.append(candidate)

        # If no eligible entry exists after normalization, add current_price as fallback
        if not normalized_entries and ref_price > 0:
            normalized_entries.append({
                "price": _round_korean_price(ref_price),
                "basis": "current_price_adjusted",
                "note": "현재가가 산출 진입가보다 낮아 일반 매수 진입가를 현재가 기준으로 보정함.",
            })
            entry_normalization_note = (
                f"모든 산출 진입가({', '.join(str(c.get('basis')) for c in reclassified_entries)})가 "
                f"현재가({ref_price:,}원) 위에 있어 진입가는 현재가 기준으로 보정했습니다. "
                "원래 산출 가격들은 돌파/반등 확인선으로 재분류되었습니다."
            )
        elif reclassified_entries:
            entry_normalization_note = (
                f"일부 산출 진입가({', '.join(str(c.get('basis')) for c in reclassified_entries)})가 "
                f"현재가({ref_price:,}원)보다 높아 돌파/반등 확인선으로 재분류되었습니다. "
                "일반 매수 진입가는 현재가 이하 후보만 사용합니다."
            )
        else:
            entry_normalization_note = "모든 산출 진입가가 현재가 이하 — 보정 없음."

        # Keep `unique_entries` as the legacy field, but populate from normalized_entries
        # so downstream code (which reads entry_price_candidates) automatically sees the
        # normalized values.
        unique_entries = normalized_entries
        
        # Generate target candidates
        target_candidates = []
        if high_120d:
            target_candidates.append({"price": _round_korean_price(high_120d), "basis": "120d high", "note": "120일 고점"})
        if high_52w:
            target_candidates.append({"price": _round_korean_price(high_52w), "basis": "52w high", "note": "52주 고점"})
        if high_52w:
            target_candidates.append({"price": _round_korean_price(high_52w * 1.1), "basis": "52w high +10%", "note": "52주 고점 +10%"})
        
        # Remove duplicates and sort
        seen_prices = set()
        unique_targets = []
        for candidate in sorted(target_candidates, key=lambda x: x["price"] or 0):
            if candidate["price"] and candidate["price"] not in seen_prices:
                seen_prices.add(candidate["price"])
                unique_targets.append(candidate)
        
        # Generate stop loss candidate
        stop_loss_candidate = None
        if low_120d:
            stop_price = _round_korean_price(low_120d * 0.96)
            if atr14 and unique_entries:
                entry3_price = unique_entries[2]["price"] if len(unique_entries) > 2 else unique_entries[-1]["price"]
                if entry3_price:
                    atr_stop = _round_korean_price(entry3_price - atr14 * 2)
                    if atr_stop and atr_stop < stop_price:
                        stop_price = atr_stop
            
            stop_loss_candidate = {
                "price": stop_price,
                "basis": "120d low -4% or entry3 -2ATR",
                "note": "120일 저점 -4% 또는 3차 진입가 -2ATR 중 보수적 선택"
            }
        
        # Build auto draft basis
        basis_lines = [
            f"종목: {name} ({code})",
            f"현재 국면: {market_phase}",
            f"데이터 출처: FDR, 기간: 1년, 기준일: {today.strftime('%Y-%m-%d')}",
            f"현재가(참조): {ref_price:,}원" if ref_price else "현재가(참조): 미확인",
            f"최신 종가: {int(latest_close):,}원",
            f"MA20: {int(ma20):,}원" if ma20 else "MA20: 계산 불가",
            f"MA60: {int(ma60):,}원" if ma60 else "MA60: 계산 불가",
            f"MA120: {int(ma120):,}원" if ma120 else "MA120: 계산 불가",
            f"최근 20일 수익률: {return20:+.1f}%" if return20 is not None else "최근 20일 수익률: 계산 불가",
            f"최근 60일 수익률: {return60:+.1f}%" if return60 is not None else "최근 60일 수익률: 계산 불가",
            f"120일 고점/저점: {int(high_120d):,}원 / {int(low_120d):,}원" if high_120d and low_120d else "120일 고점/저점: 계산 불가",
            f"고점 대비 낙폭: {drawdown_from_120d_high:+.1f}%" if drawdown_from_120d_high is not None else "고점 대비 낙폭: 계산 불가",
            f"52주 고점/저점: {int(high_52w):,}원 / {int(low_52w):,}원" if high_52w and low_52w else "52주 고점/저점: 계산 불가",
            f"피보나치: 0.382={int(fib_382):,}원, 0.5={int(fib_500):,}원, 0.618={int(fib_618):,}원" if fib_382 and fib_500 and fib_618 else "피보나치: 계산 불가",
            f"ATR14: {int(atr14):,}원" if atr14 else "ATR14: 계산 불가",
            f"거래량: {volume_summary}" if volume_summary else "거래량: 데이터 부족",
            f"진입가 정규화: {entry_normalization_note}",
            (
                "돌파/반등 확인선: "
                + ", ".join(f"{b['basis']} {b['price']:,}원" for b in breakout_levels)
            ) if breakout_levels else "돌파/반등 확인선: 없음",
        ]
        
        if warnings:
            basis_lines.extend([f"주의: {w}" for w in warnings])
        
        risk_note = "손절가는 120일 저점 -4% 또는 3차 진입가 -2ATR 중 보수적 선택. 변동성 확대 시 재검토 필요."
        
        return {
            "latest_close": int(latest_close),
            "current_price_ref": int(ref_price) if ref_price else None,
            "entry_price_candidates": unique_entries[:3] if unique_entries else None,
            "normalized_entry_candidates": unique_entries[:3] if unique_entries else None,
            "breakout_or_confirmation_levels": breakout_levels if breakout_levels else None,
            "removed_or_reclassified_entry_candidates": reclassified_entries if reclassified_entries else None,
            "entry_normalization_note": entry_normalization_note,
            "target_price_candidates": unique_targets[:3] if unique_targets else None,
            "stop_loss_candidate": stop_loss_candidate,
            "ma20": int(ma20) if ma20 else None,
            "ma60": int(ma60) if ma60 else None,
            "ma120": int(ma120) if ma120 else None,
            "atr14": int(atr14) if atr14 else None,
            "fib_382": int(fib_382) if fib_382 else None,
            "fib_500": int(fib_500) if fib_500 else None,
            "fib_618": int(fib_618) if fib_618 else None,
            "recent_return_20d": round(return20, 1) if return20 is not None else None,
            "recent_return_60d": round(return60, 1) if return60 is not None else None,
            "high_120d": int(high_120d) if high_120d else None,
            "low_120d": int(low_120d) if low_120d else None,
            "high_52w": int(high_52w) if high_52w else None,
            "low_52w": int(low_52w) if low_52w else None,
            "drawdown_from_120d_high": round(drawdown_from_120d_high, 1) if drawdown_from_120d_high is not None else None,
            "drawdown_from_52w_high": round(drawdown_from_52w_high, 1) if drawdown_from_52w_high is not None else None,
            "volume_summary": volume_summary,
            "market_phase": market_phase,
            "auto_draft_basis": "\n".join(basis_lines),
            "risk_management_note": risk_note,
            "source_status": source_status,
            "warnings": warnings,
        }
        
    except ImportError:
        source_status["price_history"] = "error"
        warnings.append("FinanceDataReader not available")
        return {
            "latest_close": None,
            "current_price_ref": current_price if current_price and current_price > 0 else None,
            "entry_price_candidates": None,
            "normalized_entry_candidates": None,
            "breakout_or_confirmation_levels": None,
            "removed_or_reclassified_entry_candidates": None,
            "entry_normalization_note": "FinanceDataReader 없음 — 진입가 정규화 미실행.",
            "target_price_candidates": None,
            "stop_loss_candidate": None,
            "ma20": None,
            "ma60": None,
            "ma120": None,
            "atr14": None,
            "fib_382": None,
            "fib_500": None,
            "fib_618": None,
            "recent_return_20d": None,
            "recent_return_60d": None,
            "high_120d": None,
            "low_120d": None,
            "high_52w": None,
            "low_52w": None,
            "drawdown_from_120d_high": None,
            "drawdown_from_52w_high": None,
            "volume_summary": None,
            "market_phase": None,
            "auto_draft_basis": "FinanceDataReader를 사용할 수 없어 기술적 후보를 계산할 수 없습니다.",
            "risk_management_note": None,
            "source_status": source_status,
            "warnings": warnings,
        }
    except Exception as exc:
        source_status["price_history"] = "error"
        warnings.append(f"가격 히스토리 조회 실패: {type(exc).__name__} - {str(exc)}")
        return {
            "latest_close": None,
            "current_price_ref": current_price if current_price and current_price > 0 else None,
            "entry_price_candidates": None,
            "normalized_entry_candidates": None,
            "breakout_or_confirmation_levels": None,
            "removed_or_reclassified_entry_candidates": None,
            "entry_normalization_note": "가격 히스토리 조회 실패 — 진입가 정규화 미실행.",
            "target_price_candidates": None,
            "stop_loss_candidate": None,
            "ma20": None,
            "ma60": None,
            "ma120": None,
            "atr14": None,
            "fib_382": None,
            "fib_500": None,
            "fib_618": None,
            "recent_return_20d": None,
            "recent_return_60d": None,
            "high_120d": None,
            "low_120d": None,
            "high_52w": None,
            "low_52w": None,
            "drawdown_from_120d_high": None,
            "drawdown_from_52w_high": None,
            "volume_summary": None,
            "market_phase": None,
            "auto_draft_basis": f"기술적 후보 계산 실패: {str(exc)}",
            "risk_management_note": None,
            "source_status": source_status,
            "warnings": warnings,
        }


def _load_saved_price_scenario(code: str) -> dict | None:
    """
    Load saved price scenario from price_scenarios.json.
    
    Returns scenario dict if exists, None otherwise.
    """
    data = _safe_read_json(PRICE_SCENARIOS_JSON_PATH)
    if data is None or not isinstance(data, dict):
        return None
    
    items = data.get("items", [])
    if not isinstance(items, list):
        return None
    
    code = _normalize_code(code)
    for item in items:
        if not isinstance(item, dict):
            continue
        item_code = _normalize_code(str(item.get("code", "")))
        if item_code == code:
            return item
    
    return None


def _build_stock_context(code: str, name: str) -> dict:
    """
    Build stock context from Factsheet/Report/Debate.
    
    Returns:
        {
            "factsheet_status": str,
            "factsheet_type": str | None,
            "factsheet_summary": str | None,
            "report_available": bool,
            "report_summary": str | None,
            "debate_available": bool,
            "debate_summary": str | None,
            "focused": bool,
            "focused_reason": str | None,
            "action_queue_items": list[str],
        }
    """
    warnings: list[str] = []
    
    # Factsheet
    factsheet_status = "missing"
    factsheet_type = None
    factsheet_summary = None
    
    if FACTSHEETS_PATH.exists():
        for md_path in FACTSHEETS_PATH.glob("*.md"):
            if md_path.stem.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                # Simple frontmatter check
                if f'종목코드: "{code}"' in content or f"종목코드: {code}" in content:
                    factsheet_status = "ok"
                    # Extract factsheet_type from frontmatter
                    if "factsheet_type: enriched" in content:
                        factsheet_type = "enriched"
                    elif "factsheet_type: basic" in content:
                        factsheet_type = "basic"
                    # Extract first 3 non-empty lines after frontmatter as summary
                    lines = content.splitlines()
                    past_fm = False
                    summary_lines = []
                    for line in lines:
                        if past_fm and line.strip() and not line.startswith("#"):
                            summary_lines.append(line.strip())
                            if len(summary_lines) >= 3:
                                break
                        if line.strip() == "---" and not past_fm:
                            past_fm = True
                    factsheet_summary = " ".join(summary_lines)[:300] if summary_lines else None
                    break
            except Exception:
                pass
    
    # Report
    report_available = False
    report_summary = None
    
    if REPORTS_PATH.exists():
        for md_path in REPORTS_PATH.rglob("*.md"):
            if md_path.name.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                if code in content or (name and name in md_path.stem):
                    report_available = True
                    # Extract first 3 non-empty lines as summary
                    lines = [l.strip() for l in content.splitlines() if l.strip() and not l.startswith("#")]
                    report_summary = " ".join(lines[:3])[:300] if lines else None
                    break
            except Exception:
                pass
    
    # Debate
    debate_available = False
    debate_summary = None
    
    if PORTFOLIO_NOTES_PATH.exists():
        for md_path in PORTFOLIO_NOTES_PATH.glob("*.md"):
            if md_path.stem.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                if code in content or (name and name in md_path.stem):
                    debate_available = True
                    # Extract debate version and summary
                    if "version: debate_v2" in content:
                        debate_summary = "Debate v2 결과 있음 (Bull/Bear/Skeptical 분석 완료)"
                    else:
                        debate_summary = "Legacy Debate 결과 있음"
                    break
            except Exception:
                pass
    
    # Focused status
    focused = False
    focused_reason = None
    
    focused_data = _safe_read_json(FOCUSED_STOCKS_JSON_PATH)
    if focused_data and isinstance(focused_data, dict):
        items = focused_data.get("items", [])
        if isinstance(items, list):
            code_normalized = _normalize_code(code)
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_code = _normalize_code(str(item.get("code", "")))
                if item_code == code_normalized:
                    focused = True
                    focused_reason = item.get("reason")
                    break
    
    # Action Queue items
    action_queue_items: list[str] = []
    
    aq_data = _safe_read_json(ACTION_QUEUE_JSON_PATH)
    if aq_data and isinstance(aq_data, dict):
        items = aq_data.get("items", [])
        if isinstance(items, list):
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_code = str(item.get("code", "")).strip()
                item_name = str(item.get("name", "")).strip()
                if item_code == code or item_name == name:
                    item_type = item.get("type", "")
                    item_title = item.get("title", "")
                    action_queue_items.append(f"{item_type}: {item_title}")
    
    return {
        "factsheet_status": factsheet_status,
        "factsheet_type": factsheet_type,
        "factsheet_summary": factsheet_summary,
        "report_available": report_available,
        "report_summary": report_summary,
        "debate_available": debate_available,
        "debate_summary": debate_summary,
        "focused": focused,
        "focused_reason": focused_reason,
        "action_queue_items": action_queue_items,
    }


def _load_market_context() -> dict:
    """
    Load market context from market_snapshot.json.
    
    Returns:
        {
            "market_regime": str,
            "risk_meter": int | None,
            "risk_label": str,
            "korea_meter": int | None,
            "breadth": dict | None,
            "macro_summary": dict | None,
            "global_risk": str | None,
            "korea_health": str | None,
            "fx_pressure": str | None,
            "commodity_pressure": str | None,
            "key_assets": dict,
        }
    """
    snapshot = _safe_read_json(MARKET_SNAPSHOT_JSON_PATH)
    if snapshot is None or not isinstance(snapshot, dict):
        return {
            "market_regime": "neutral",
            "risk_meter": None,
            "risk_label": "Unknown",
            "korea_meter": None,
            "breadth": None,
            "macro_summary": None,
            "global_risk": None,
            "korea_health": None,
            "fx_pressure": None,
            "commodity_pressure": None,
            "key_assets": {},
        }
    
    macro_summary = snapshot.get("macro_summary", {})
    if not isinstance(macro_summary, dict):
        macro_summary = {}
    
    korea_market = snapshot.get("korea_market", {})
    if not isinstance(korea_market, dict):
        korea_market = {}
    
    korea_meter_data = korea_market.get("korea_meter", {})
    if not isinstance(korea_meter_data, dict):
        korea_meter_data = {}
    
    breadth_data = korea_market.get("breadth", {})
    if not isinstance(breadth_data, dict):
        breadth_data = None
    
    global_assets = snapshot.get("global_assets", {})
    if not isinstance(global_assets, dict):
        global_assets = {}
    
    # Extract key asset changes
    key_assets = {}
    for asset_key in ["sp500", "nasdaq100", "vix", "kospi", "kosdaq", "usdkrw", "dxy", "us10y", "gold", "wti"]:
        asset_data = global_assets.get(asset_key) or korea_market.get(asset_key)
        if isinstance(asset_data, dict):
            key_assets[asset_key] = {
                "label": asset_data.get("label"),
                "value": asset_data.get("value"),
                "change_1d_pct": asset_data.get("change_1d_pct"),
                "change_20d_pct": asset_data.get("change_20d_pct"),
            }
    
    return {
        "market_regime": snapshot.get("market_regime", "neutral"),
        "risk_meter": snapshot.get("risk_meter"),
        "risk_label": snapshot.get("risk_label", "Unknown"),
        "korea_meter": korea_meter_data.get("value"),
        "breadth": breadth_data,
        "macro_summary": macro_summary,
        "global_risk": macro_summary.get("global_risk"),
        "korea_health": macro_summary.get("korea_health"),
        "fx_pressure": macro_summary.get("fx_pressure"),
        "commodity_pressure": macro_summary.get("commodity_pressure"),
        "key_assets": key_assets,
    }


def _load_investors_risk_context() -> dict:
    """
    Load Investors Risk context from market_snapshot.json.
    
    Returns:
        {
            "score": int | None,
            "max_score": int,
            "label": str | None,
            "direction": str,
            "summary": str | None,
            "generated_at_kst": str | None,
            "top_risk_views": list[str],
            "key_macro_signals": list[str],
        }
    """
    snapshot = _safe_read_json(MARKET_SNAPSHOT_JSON_PATH)
    if snapshot is None or not isinstance(snapshot, dict):
        return {
            "score": None,
            "max_score": 100,
            "label": None,
            "direction": "higher_is_riskier",
            "summary": None,
            "generated_at_kst": None,
            "top_risk_views": [],
            "key_macro_signals": [],
        }
    
    investors_risk = snapshot.get("investors_risk", {})
    if not isinstance(investors_risk, dict):
        return {
            "score": None,
            "max_score": 100,
            "label": None,
            "direction": "higher_is_riskier",
            "summary": None,
            "generated_at_kst": None,
            "top_risk_views": [],
            "key_macro_signals": [],
        }
    
    # Extract top 3 investor scores
    investor_scores = investors_risk.get("investor_scores", [])
    if not isinstance(investor_scores, list):
        investor_scores = []
    
    top_risk_views = []
    for inv in investor_scores[:3]:
        if isinstance(inv, dict):
            investor = inv.get("investor", "")
            score = inv.get("score")
            level = inv.get("level", "")
            if investor and score is not None:
                top_risk_views.append(f"{investor}: {score}/100 {level}")
    
    # Extract key macro signals (top 5-8)
    key_indicators = investors_risk.get("key_indicators", [])
    if not isinstance(key_indicators, list):
        key_indicators = []
    
    key_macro_signals = []
    for ind in key_indicators[:8]:
        if isinstance(ind, dict):
            indicator = ind.get("indicator", "")
            value = ind.get("value", "")
            if indicator and value:
                key_macro_signals.append(f"{indicator} {value}")
    
    return {
        "score": investors_risk.get("score"),
        "max_score": investors_risk.get("max_score", 100),
        "label": investors_risk.get("label"),
        "direction": investors_risk.get("direction", "higher_is_riskier"),
        "summary": investors_risk.get("summary"),
        "generated_at_kst": investors_risk.get("generated_at_kst"),
        "top_risk_views": top_risk_views,
        "key_macro_signals": key_macro_signals,
    }


def _build_constraints() -> dict:
    """
    Build AI constraints for price scenario generation.
    
    Returns:
        {
            "rules": list[str],
        }
    """
    return {
        "rules": [
            "AI must not invent completely new prices without reference to technical candidates.",
            "AI should reorder, select, or slightly adjust existing technical candidates based on thesis/risk/market context.",
            "AI output must not be automatically saved.",
            "User must review/edit/apply manually.",
            "This is not an order/trading automation.",
            "Higher investors_risk score means higher market risk.",
            "In higher risk regimes, prefer more conservative entry, tighter invalidation logic, and clearer stop conditions.",
            "Event impact scenarios are reference data, not confirmed forecasts. Do not blindly follow or over-rely on expected move percentages.",
            "Event impact must be considered and balanced together with technical anchors, Report, Debate, Macro, and Investors Risk. It must not completely overwrite or dominate other core reference data.",
        ]
    }



def _prune_event_impact_context(ctx: dict) -> dict:
    """Prune event impact context to limit size for the AI input pack."""
    if ctx.get("status") != "ok":
        return ctx
        
    pruned = ctx.copy()
    events = ctx.get("events", [])
    pruned_events = []
    
    for ev in events[:10]:  # Max 10 events
        ev_copy = ev.copy()
        scenarios = ev.get("scenarios", [])
        pruned_scenarios = []
        for sc in scenarios[:3]:  # Max 3 scenarios per event
            sc_copy = sc.copy()
            if sc_copy.get("analysis"):
                sc_copy["analysis"] = sc_copy["analysis"][:300]  # Truncate to 300 chars
            pruned_scenarios.append(sc_copy)
        ev_copy["scenarios"] = pruned_scenarios
        pruned_events.append(ev_copy)
        
    pruned["events"] = pruned_events
    return pruned


def _collect_warnings_and_status(
    current_price_context: dict,
    technical_candidates: dict,
    saved_price_scenario: dict | None,
    stock_context: dict,
    market_context: dict,
    investors_risk_context: dict,
    event_impact_context: dict,
) -> tuple[list[str], dict]:
    """
    Collect warnings and source status from all sections.
    
    Returns:
        (warnings, source_status)
    """
    warnings: list[str] = []
    source_status: dict[str, str] = {}
    
    # Current price
    if current_price_context.get("current_price") is None:
        source_status["current_price"] = "missing"
        if current_price_context.get("price_error"):
            warnings.append(f"현재가 조회 실패: {current_price_context['price_error']}")
        else:
            warnings.append("현재가 정보가 없습니다.")
    else:
        source_status["current_price"] = "ok"
    
    # Technical candidates
    tech_source_status = technical_candidates.get("source_status", {})
    tech_warnings = technical_candidates.get("warnings", [])
    
    if tech_source_status.get("price_history") == "ok:fdr":
        source_status["technical_candidates"] = "ok"
    elif tech_source_status.get("price_history") == "partial":
        source_status["technical_candidates"] = "partial"
        warnings.extend(tech_warnings)
    elif tech_source_status.get("price_history") in ("missing", "error"):
        source_status["technical_candidates"] = tech_source_status["price_history"]
        warnings.extend(tech_warnings)
    else:
        source_status["technical_candidates"] = "missing"
        warnings.append("기술적 후보 가격이 계산되지 않았습니다.")
    
    # Saved price scenario
    if saved_price_scenario is None:
        source_status["saved_price_scenario"] = "missing"
        # Not a warning - it's normal to not have a saved scenario
    else:
        source_status["saved_price_scenario"] = "ok"
    
    # Stock context
    if stock_context.get("factsheet_status") == "missing":
        source_status["stock_context"] = "partial"
        warnings.append("Factsheet를 찾지 못했습니다.")
    elif stock_context.get("factsheet_status") == "ok":
        source_status["stock_context"] = "ok"
    else:
        source_status["stock_context"] = "error"
        warnings.append("Stock context 로드 실패.")
    
    # Market context
    if market_context.get("risk_meter") is None:
        source_status["market_context"] = "partial"
        warnings.append("Market Snapshot 데이터가 부족합니다.")
    else:
        source_status["market_context"] = "ok"
    
    # Investors Risk
    if investors_risk_context.get("score") is None:
        source_status["investors_risk"] = "missing"
        # No warning - Risk file is optional and manually generated
    else:
        source_status["investors_risk"] = "ok"
        
    # Event Impact (빅이벤트 상승/하락 여력)
    event_status = event_impact_context.get("status", "missing")
    if event_status == "ok":
        source_status["event_impact"] = "ok"
    elif event_status == "missing":
        source_status["event_impact"] = "missing"
        warnings.append("이벤트 영향 파일을 찾지 못했습니다.")
    else:
        source_status["event_impact"] = "error"
        event_warns = event_impact_context.get("warnings", [])
        if event_warns:
            warnings.extend(event_warns)
        else:
            warnings.append("이벤트 영향 파일 파싱 에러.")
    
    return warnings, source_status


def build_price_scenario_ai_input_pack(code: str, name: str | None = None) -> dict:
    """
    Build AI input pack for price scenario generation.
    
    Args:
        code: Stock code (6-digit)
        name: Stock name (optional)
    
    Returns:
        {
            "code": str,
            "name": str,
            "generated_at": str,
            "purpose": str,
            "current_price_context": dict,
            "technical_candidates": dict,
            "saved_price_scenario": dict | None,
            "stock_context": dict,
            "market_context": dict,
            "investors_risk_context": dict,
            "event_impact_context": dict,
            "constraints": dict,
            "warnings": list[str],
            "source_status": dict,
        }
    """
    code = _normalize_code(code)
    name = name or ""
    
    # Load all sections
    current_price_context = _load_current_price_context(code, name)
    current_price_for_norm = current_price_context.get("current_price") if isinstance(current_price_context, dict) else None
    technical_candidates = _build_technical_candidates(code, name, current_price=current_price_for_norm)
    saved_price_scenario = _load_saved_price_scenario(code)
    stock_context = _build_stock_context(code, name)
    market_context = _load_market_context()
    investors_risk_context = _load_investors_risk_context()
    
    # Load and prune event impact context
    from stock_db.event_impact_context import load_event_impact_context
    raw_event_context = load_event_impact_context(code, name)
    event_impact_context = _prune_event_impact_context(raw_event_context)
    
    constraints = _build_constraints()
    
    # Collect warnings and status
    warnings, source_status = _collect_warnings_and_status(
        current_price_context,
        technical_candidates,
        saved_price_scenario,
        stock_context,
        market_context,
        investors_risk_context,
        event_impact_context,
    )
    
    return {
        "code": code,
        "name": name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "purpose": "AI-powered price scenario generation input pack (preview/debug only, no automatic saving)",
        "current_price_context": current_price_context,
        "technical_candidates": technical_candidates,
        "saved_price_scenario": saved_price_scenario,
        "stock_context": stock_context,
        "market_context": market_context,
        "investors_risk_context": investors_risk_context,
        "event_impact_context": event_impact_context,
        "constraints": constraints,
        "warnings": warnings,
        "source_status": source_status,
    }


if __name__ == "__main__":
    # Test with sample code
    import sys
    
    test_code = sys.argv[1] if len(sys.argv) > 1 else "005930"
    test_name = sys.argv[2] if len(sys.argv) > 2 else "삼성전자"
    
    result = build_price_scenario_ai_input_pack(test_code, test_name)
    print(json.dumps(result, ensure_ascii=False, indent=2))
