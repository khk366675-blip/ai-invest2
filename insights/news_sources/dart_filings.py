"""DART filing source for the local News/Filing source layer.

This source is deliberately narrow: it only checks candidate/watch/portfolio/Radar
codes, fetches recent filing titles, and stores normalized schema items. It does
not fetch filing bodies, attachments, or use stock_database.db as a filter.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from config import (
    CANDIDATE_REGISTRY_CSV,
    DART_API_KEY,
    NEWS_IMPACTS_JSON_PATH,
    NEWS_SOURCE_CACHE_DIR,
    NEWS_SOURCE_CACHE_TTL_DAYS,
    PORTFOLIO_POSITIONS_PATH,
    RADAR_PATH,
)
from insights.news_sources.schema import normalize_news_source_item, validate_news_source_item

DART_CACHE_PATH = NEWS_SOURCE_CACHE_DIR / "dart_filings.json"
DART_SOURCE = "dart_filings"


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _normalize_code(value: object) -> str:
    text = "".join(ch for ch in str(value or "").strip() if ch.isdigit())
    return text.zfill(6) if len(text) <= 6 and text else ""


def _is_valid_code(code: str) -> bool:
    return len(code) == 6 and code.isdigit()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _first_text(row: dict, *keys: str) -> str:
    for key in keys:
        value = str(row.get(key) or "").strip()
        if value:
            return value
    return ""


def _add_code(
    codes: list[str],
    metadata: dict[str, dict],
    raw_code: object,
    name: str,
    source: str,
    warnings: list[str],
    max_codes: int,
) -> None:
    code = _normalize_code(raw_code)
    if not _is_valid_code(code):
        if str(raw_code or "").strip():
            warnings.append(f"invalid DART target code skipped from {source}: {raw_code}")
        return
    if code not in metadata and code not in codes and len(codes) >= max_codes:
        return
    if code not in metadata:
        metadata[code] = {"name": name or "", "sources": []}
    if name and not metadata[code].get("name"):
        metadata[code]["name"] = name
    if source not in metadata[code]["sources"]:
        metadata[code]["sources"].append(source)
    if code not in codes and len(codes) < max_codes:
        codes.append(code)


def _collect_from_csv(path: Path, code_keys: list[str], name_keys: list[str], source: str, codes: list[str], metadata: dict, warnings: list[str], max_codes: int) -> None:
    if not path.exists():
        return
    try:
        rows = _read_csv(path)
    except Exception as exc:
        warnings.append(f"{source} read failed: {exc}")
        return
    for row in rows:
        if source == "portfolio_positions" and str(row.get("asset_type") or "").strip().lower() == "cash":
            continue
        _add_code(
            codes,
            metadata,
            _first_text(row, *code_keys),
            _first_text(row, *name_keys),
            source,
            warnings,
            max_codes,
        )


def _radar_files() -> list[Path]:
    root = Path(RADAR_PATH)
    if not root.exists():
        return []
    files = list(root.glob("오늘의후보_*.csv"))
    if not files:
        files = list(root.glob("*.csv"))
    return sorted(files)


def collect_dart_target_codes(max_codes: int = 50, codes: list[str] | None = None) -> dict:
    warnings: list[str] = []
    ordered_codes: list[str] = []
    metadata: dict[str, dict] = {}
    limit = max(0, int(max_codes or 0))

    if codes is not None:
        for raw_code in codes:
            _add_code(ordered_codes, metadata, raw_code, "", "manual", warnings, limit)
        return {"codes": ordered_codes, "metadata": metadata, "warnings": warnings}

    _collect_from_csv(
        Path(PORTFOLIO_POSITIONS_PATH),
        ["ticker", "code", "종목코드", "Code"],
        ["name", "종목명", "Name"],
        "portfolio_positions",
        ordered_codes,
        metadata,
        warnings,
        limit,
    )
    _collect_from_csv(
        Path(CANDIDATE_REGISTRY_CSV),
        ["code", "ticker", "종목코드", "Code"],
        ["name", "종목명", "Name"],
        "candidate_registry",
        ordered_codes,
        metadata,
        warnings,
        limit,
    )

    if Path(NEWS_IMPACTS_JSON_PATH).exists():
        try:
            data = _read_json(Path(NEWS_IMPACTS_JSON_PATH))
            for item in data.get("what_to_watch") or []:
                if not isinstance(item, dict):
                    continue
                _add_code(
                    ordered_codes,
                    metadata,
                    item.get("code"),
                    str(item.get("name") or ""),
                    "news_impacts",
                    warnings,
                    limit,
                )
        except Exception as exc:
            warnings.append(f"news_impacts read failed: {exc}")

    for path in _radar_files():
        try:
            rows = _read_csv(path)
        except Exception as exc:
            warnings.append(f"radar output read failed: {path.name}: {exc}")
            continue
        for row in rows:
            _add_code(
                ordered_codes,
                metadata,
                _first_text(row, "code", "ticker", "종목코드", "Code"),
                _first_text(row, "name", "종목명", "Name"),
                "radar_outputs",
                warnings,
                limit,
            )

    return {"codes": ordered_codes, "metadata": metadata, "warnings": warnings}


def classify_dart_filing_title(title: str) -> dict[str, str]:
    text = str(title or "").strip().lower()
    if any(keyword in text for keyword in ["단일판매", "공급계약"]):
        return {"importance_hint": "positive_contract", "direction_hint": "bullish", "action_hint": "review"}
    if "신규시설투자" in text:
        return {"importance_hint": "capex", "direction_hint": "mixed", "action_hint": "review"}
    if any(keyword.lower() in text for keyword in ["유상증자", "전환사채", "신주인수권부사채", "cb", "bw"]):
        return {"importance_hint": "dilution_risk", "direction_hint": "bearish", "action_hint": "risk_check"}
    if "최대주주" in text and "변경" in text:
        return {"importance_hint": "governance", "direction_hint": "mixed", "action_hint": "risk_check"}
    if "자기주식" in text and any(keyword in text for keyword in ["취득", "소각"]):
        return {"importance_hint": "buyback", "direction_hint": "bullish", "action_hint": "review"}
    if "자기주식" in text and "처분" in text:
        return {"importance_hint": "buyback", "direction_hint": "mixed", "action_hint": "review"}
    if any(keyword in text for keyword in ["잠정실적", "영업실적", "매출액또는손익구조", "매출액 또는 손익구조"]):
        return {"importance_hint": "earnings", "direction_hint": "mixed", "action_hint": "review"}
    if any(keyword in text for keyword in ["소송", "횡령", "배임"]):
        return {"importance_hint": "legal_risk", "direction_hint": "bearish", "action_hint": "risk_check"}
    if "거래정지" in text:
        return {"importance_hint": "trading_halt", "direction_hint": "bearish", "action_hint": "risk_check"}
    if "불성실공시" in text:
        return {"importance_hint": "disclosure_risk", "direction_hint": "bearish", "action_hint": "risk_check"}
    return {"importance_hint": "unknown", "direction_hint": "unknown", "action_hint": "review"}


def _codes_hash(codes: list[str], days_back: int) -> str:
    raw = "|".join(sorted(codes)) + f"|{int(days_back or 0)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _load_cache() -> dict | None:
    try:
        if not DART_CACHE_PATH.exists():
            return None
        data = json.loads(DART_CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(cache: dict) -> None:
    try:
        DART_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        DART_CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _is_cache_fresh(cache: dict) -> bool:
    try:
        generated_at = datetime.fromisoformat(str(cache.get("generated_at") or ""))
        ttl_days = int(NEWS_SOURCE_CACHE_TTL_DAYS or 1)
        return datetime.now() - generated_at <= timedelta(days=ttl_days)
    except Exception:
        return False


def _cache_matches(cache: dict, codes_hash: str, days_back: int) -> bool:
    return str(cache.get("codes_hash") or "") == codes_hash and int(cache.get("days_back") or 0) == int(days_back or 0)


def _cache_response(cache: dict, status: str, warnings: list[str] | None = None) -> dict:
    merged_warnings = list(cache.get("warnings") or [])
    for warning in warnings or []:
        if warning not in merged_warnings:
            merged_warnings.append(warning)
    items = cache.get("items") if isinstance(cache.get("items"), list) else []
    return {
        "source": DART_SOURCE,
        "items": items,
        "status": status,
        "warnings": merged_warnings,
        "generated_at": _now_iso(),
        "metadata": {
            "days_back": cache.get("days_back"),
            "code_count": len(cache.get("codes") or []),
            "item_count": len(items),
            "cache_used": True,
            "target_sources": cache.get("target_sources") or {},
        },
    }


def _make_dart_client(api_key: str):
    import OpenDartReader

    return OpenDartReader(api_key)


def _corp_code_for_stock(dart: Any, code: str, name: str = "") -> str:
    corp_code = ""
    try:
        corp_code = str(dart.find_corp_code(code) or "")
    except Exception:
        corp_code = ""
    if not corp_code and name:
        try:
            corp_code = str(dart.find_corp_code(name) or "")
        except Exception:
            corp_code = ""
    return corp_code.strip()


def _iter_dart_rows(df: Any) -> list[dict]:
    if df is None:
        return []
    try:
        if getattr(df, "empty", False):
            return []
        return [dict(row) for _, row in df.iterrows()]
    except Exception:
        if isinstance(df, list):
            return [row for row in df if isinstance(row, dict)]
        return []


def _fetch_dart_rows_for_code(dart: Any, code: str, name: str, days_back: int) -> tuple[str, list[dict]]:
    corp_code = _corp_code_for_stock(dart, code, name)
    if not corp_code:
        return "", []
    end = date.today()
    start = end - timedelta(days=max(0, int(days_back or 0)))
    df = dart.list(corp_code, start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d"))
    return corp_code, _iter_dart_rows(df)


def _date_from_rcept_dt(value: object) -> str:
    text = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(text) == 8:
        return f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return ""


def _item_from_filing(code: str, name: str, corp_code: str, row: dict) -> dict:
    title = str(row.get("report_nm") or row.get("title") or "").strip()
    rcept_no = str(row.get("rcept_no") or "").strip()
    hints = classify_dart_filing_title(title)
    raw = {
        "source": DART_SOURCE,
        "source_type": "filing",
        "date": _date_from_rcept_dt(row.get("rcept_dt") or row.get("date")),
        "title": title,
        "code": code,
        "name": name,
        "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}" if rcept_no else "",
        "summary": "",
        "category": "filing",
        "themes": [],
        "raw_text": "",
        "verified": True,
        "metadata": {
            "corp_code": corp_code,
            "report_nm": title,
            "rcept_no": rcept_no,
            **hints,
        },
    }
    return normalize_news_source_item(raw)


def fetch_dart_filing_items(
    codes: list[str] | None = None,
    days_back: int = 30,
    max_codes: int = 50,
    force_refresh: bool = False,
    **kwargs,
) -> dict:
    warnings: list[str] = []
    days = max(1, int(days_back or 30))
    targets = collect_dart_target_codes(max_codes=max_codes, codes=codes)
    target_codes = targets["codes"]
    target_metadata = targets["metadata"]
    warnings.extend(targets["warnings"])
    code_hash = _codes_hash(target_codes, days)

    cache = _load_cache()
    if cache and _cache_matches(cache, code_hash, days) and not force_refresh and _is_cache_fresh(cache):
        return _cache_response(cache, "cached", warnings)

    if not target_codes:
        return {
            "source": DART_SOURCE,
            "items": [],
            "status": "empty",
            "warnings": warnings,
            "generated_at": _now_iso(),
            "metadata": {
                "days_back": days,
                "code_count": 0,
                "item_count": 0,
                "cache_used": False,
                "target_sources": {},
            },
        }

    if not DART_API_KEY:
        warning = "DART_API_KEY is missing; dart_filings source skipped."
        if cache and _cache_matches(cache, code_hash, days):
            return _cache_response(cache, "cached", warnings + [warning, "Using stale DART filing cache."])
        warnings.append(warning)
        return {
            "source": DART_SOURCE,
            "items": [],
            "status": "error",
            "warnings": warnings,
            "generated_at": _now_iso(),
            "metadata": {
                "days_back": days,
                "code_count": len(target_codes),
                "item_count": 0,
                "cache_used": False,
                "target_sources": target_metadata,
            },
        }

    try:
        dart = _make_dart_client(DART_API_KEY)
    except Exception as exc:
        warning = f"DART client unavailable: {exc}"
        if cache and _cache_matches(cache, code_hash, days):
            return _cache_response(cache, "cached", warnings + [warning, "Using stale DART filing cache."])
        warnings.append(warning)
        return {
            "source": DART_SOURCE,
            "items": [],
            "status": "error",
            "warnings": warnings,
            "generated_at": _now_iso(),
            "metadata": {
                "days_back": days,
                "code_count": len(target_codes),
                "item_count": 0,
                "cache_used": False,
                "target_sources": target_metadata,
            },
        }

    items: list[dict] = []
    error_count = 0
    for code in target_codes:
        name = str(target_metadata.get(code, {}).get("name") or "")
        try:
            corp_code, rows = _fetch_dart_rows_for_code(dart, code, name, days)
            if not corp_code:
                warnings.append(f"corp_code mapping unavailable for {code} {name}".strip())
                error_count += 1
                continue
            for row in rows:
                item = _item_from_filing(code, name, corp_code, row)
                ok, errors = validate_news_source_item(item)
                if ok:
                    items.append(item)
                else:
                    warnings.append(f"DART filing item skipped for {code}: {'; '.join(errors)}")
        except Exception as exc:
            error_count += 1
            warnings.append(f"DART filing fetch failed for {code}: {exc}")

    cache_data = {
        "generated_at": _now_iso(),
        "source": DART_SOURCE,
        "days_back": days,
        "codes_hash": code_hash,
        "codes": target_codes,
        "target_sources": target_metadata,
        "items": items,
        "warnings": warnings,
    }
    _write_cache(cache_data)

    if items and error_count:
        status = "partial"
    elif items:
        status = "ok"
    elif error_count:
        status = "error"
    else:
        status = "empty"

    return {
        "source": DART_SOURCE,
        "items": items,
        "status": status,
        "warnings": warnings,
        "generated_at": _now_iso(),
        "metadata": {
            "days_back": days,
            "code_count": len(target_codes),
            "item_count": len(items),
            "cache_used": False,
            "target_sources": target_metadata,
        },
    }
