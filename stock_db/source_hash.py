"""
source_hash.py
--------------
Factsheet 소스 데이터 해시 생성.
valuation, financials, DART, news, Radar 데이터를 기반으로 hash를 생성하여
AI Enrichment 재실행 필요 여부를 판단하는 데 사용한다.
"""
import hashlib
import json
from typing import Any


def generate_source_hash(data: dict) -> str:
    """
    Factsheet 소스 데이터에서 hash 생성.
    
    Args:
        data: build_one()에서 반환된 결과 dict
        
    Returns:
        SHA256 hash (16자리 hex)
    """
    # 해시 대상 데이터 추출
    hash_input = {
        "info": _extract_info(data.get("info", {})),
        "valuation": _extract_valuation(data.get("valuation", {})),
        "financials": _extract_financials(data.get("financials", {})),
        "market_data": _extract_market_data(data.get("market_data", {})),
        "disclosures": _extract_disclosures(data.get("disclosures", [])),
        "news": _extract_news(data.get("news", [])),
    }
    
    # JSON 직렬화 후 hash 생성
    json_str = json.dumps(hash_input, sort_keys=True, ensure_ascii=False)
    hash_obj = hashlib.sha256(json_str.encode("utf-8"))
    return hash_obj.hexdigest()[:16]


def _extract_info(info: dict) -> dict:
    """stock info에서 해시 대상 필드만 추출."""
    return {
        "code": info.get("code", ""),
        "name": info.get("name", ""),
        "sector": info.get("sector", ""),
        "shares": info.get("shares", 0),
    }


def _extract_valuation(val: dict) -> dict:
    """valuation에서 해시 대상 필드만 추출."""
    return {
        "PER": val.get("PER"),
        "PBR": val.get("PBR"),
        "EV_EBITDA": val.get("EV_EBITDA"),
        "dividend_yield": val.get("dividend_yield"),
        "market_cap": val.get("market_cap"),
    }


def _extract_financials(fin: dict) -> dict:
    """financials에서 해시 대상 필드만 추출."""
    return {
        "ttm_rev": fin.get("ttm_rev"),
        "ttm_op": fin.get("ttm_op"),
        "ttm_ni": fin.get("ttm_ni"),
        "ttm_roe": fin.get("ttm_roe"),
        "debt_ratio": fin.get("debt_ratio"),
    }


def _extract_market_data(market: dict) -> dict:
    """market_data에서 해시 대상 필드만 추출."""
    return {
        "현재가": market.get("현재가"),
        "52주_고가": market.get("52주_고가"),
        "52주_저가": market.get("52주_저가"),
    }


def _extract_disclosures(disclosures: list) -> list:
    """공시 목록에서 해시 대상 필드만 추출 (최근 10개)."""
    result = []
    for d in disclosures[:10]:
        result.append({
            "rcept_dt": d.get("rcept_dt", ""),
            "report_nm": d.get("report_nm", ""),
            "rcept_no": d.get("rcept_no", ""),
        })
    return result


def _extract_news(news: list) -> list:
    """뉴스 목록에서 해시 대상 필드만 추출 (최근 10개)."""
    result = []
    for n in news[:10]:
        result.append({
            "date": n.get("date", ""),
            "title": n.get("title", ""),
        })
    return result
