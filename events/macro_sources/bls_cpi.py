"""BLS CPI official release schedule source.

This source reads the official BLS Consumer Price Index news release schedule
page. It remains isolated from events/calendar.py until the later merge step.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from html import unescape
from urllib.request import Request, urlopen

try:
    from config import MACRO_EVENTS_CACHE_DIR, MACRO_EVENTS_CACHE_TTL_DAYS
except Exception:  # pragma: no cover - defensive fallback for standalone use
    from pathlib import Path

    MACRO_EVENTS_CACHE_DIR = Path("data/.cache/macro_events")
    MACRO_EVENTS_CACHE_TTL_DAYS = 7

from events.macro_sources.schema import normalize_macro_event, validate_macro_event

BLS_CPI_URL = "https://www.bls.gov/schedule/news_release/cpi.htm"
BLS_CPI_CACHE_PATH = MACRO_EVENTS_CACHE_DIR / "bls_cpi.json"
BLS_RELATED_THEMES = ["물가", "금리", "환율", "성장주"]

MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

MONTH_PATTERN = "|".join(sorted(MONTHS, key=len, reverse=True))


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _fetch_bls_page(url: str) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 ai-invest/1.0 macro-event-source",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(request, timeout=20) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="ignore")


def _load_cache() -> dict | None:
    try:
        if not BLS_CPI_CACHE_PATH.exists():
            return None
        data = json.loads(BLS_CPI_CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(data: dict) -> None:
    try:
        BLS_CPI_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        BLS_CPI_CACHE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _is_cache_fresh(cache: dict) -> bool:
    try:
        fetched_at = datetime.fromisoformat(str(cache.get("fetched_at") or ""))
        ttl_days = int(MACRO_EVENTS_CACHE_TTL_DAYS or 7)
        return datetime.now() - fetched_at <= timedelta(days=ttl_days)
    except Exception:
        return False


def _cache_response(cache: dict, status: str, warnings: list[str] | None = None) -> dict:
    merged_warnings = list(cache.get("warnings") or [])
    merged_warnings.extend(warnings or [])
    return {
        "source": "bls_cpi",
        "events": cache.get("events") if isinstance(cache.get("events"), list) else [],
        "status": status,
        "warnings": merged_warnings,
        "fetched_at": cache.get("fetched_at"),
        "url": cache.get("url") or BLS_CPI_URL,
    }


def _html_to_text(html: str) -> str:
    text = re.sub(r"<script\b.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"</(?:tr|li|p|div)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:td|th)>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _html_fragment_to_line(html: str) -> str:
    text = re.sub(r"<script\b.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _candidate_lines(html: str) -> list[str]:
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, flags=re.IGNORECASE | re.DOTALL)
    if rows:
        return [line for line in (_html_fragment_to_line(row) for row in rows) if line]
    return _html_to_text(html).splitlines()


def _date_from_parts(year: int, month_name: str, day: str) -> str | None:
    month = MONTHS.get(month_name.lower())
    if month is None:
        return None
    try:
        return date(year, month, int(day)).isoformat()
    except ValueError:
        return None


def _date_from_numeric(month: str, day: str, year: str) -> str | None:
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _extract_date(line: str) -> str | None:
    month_date = re.search(
        rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)?\s*,?\s*"
        rf"\b({MONTH_PATTERN})\.?\s+(\d{{1,2}}),\s*(20\d{{2}})\b",
        line,
        flags=re.IGNORECASE,
    )
    if month_date:
        return _date_from_parts(int(month_date.group(3)), month_date.group(1), month_date.group(2))

    numeric = re.search(r"\b(\d{1,2})/(\d{1,2})/(20\d{2})\b", line)
    if numeric:
        return _date_from_numeric(numeric.group(1), numeric.group(2), numeric.group(3))

    iso = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", line)
    if iso:
        return _date_from_numeric(iso.group(2), iso.group(3), iso.group(1))

    return None


def _is_cpi_line(line: str) -> bool:
    text = line.lower()
    if "archived" in text or "latest numbers" in text:
        return False
    return "consumer price index" in text or re.search(r"\bcpi\b", text) is not None


def _schedule_section_lines(html: str) -> list[str]:
    text = _html_to_text(html)
    lower = text.lower()
    start = lower.find("schedule of releases for the consumer price index")
    if start < 0:
        return []
    end_candidates = [
        lower.find("subscribe to the bls online calendar", start),
        lower.find("online calendar subscription", start),
    ]
    end_candidates = [idx for idx in end_candidates if idx > start]
    end = min(end_candidates) if end_candidates else len(text)
    return text[start:end].splitlines()


def _is_in_window(date_text: str) -> bool:
    try:
        event_date = date.fromisoformat(date_text)
    except ValueError:
        return False
    today = date.today()
    return today - timedelta(days=30) <= event_date <= today + timedelta(days=400)


def _parse_bls_cpi_events(html: str, url: str) -> list[dict]:
    events = []
    tagged_lines = [(line, False) for line in _candidate_lines(html)]
    tagged_lines.extend((line, True) for line in _schedule_section_lines(html))
    for line, from_cpi_section in tagged_lines:
        if not from_cpi_section and not _is_cpi_line(line):
            continue
        date_text = _extract_date(line)
        if not date_text:
            continue
        raw = {
            "date": date_text,
            "title": "미국 CPI 발표",
            "importance": "high",
            "source": "bls_cpi",
            "region": "US",
            "related_themes": BLS_RELATED_THEMES,
            "note": "BLS Consumer Price Index news release",
            "url": url,
            "raw_id": f"bls_cpi_{date_text}",
            "verified": True,
        }
        events.append(normalize_macro_event(raw))
    return events


def _dedupe_events(events: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for event in sorted(events, key=lambda item: str(item.get("date") or "")):
        event_id = str(event.get("id") or "")
        if not event_id or event_id in seen:
            continue
        seen.add(event_id)
        result.append(event)
    return result


def _validate_events(events: list[dict]) -> tuple[list[dict], list[str]]:
    accepted = []
    warnings = []
    for index, event in enumerate(events):
        normalized = normalize_macro_event(event)
        ok, errors = validate_macro_event(normalized)
        if not ok:
            warnings.append(f"bls_cpi event {index} validation failed: {'; '.join(errors)}")
            continue
        accepted.append(normalized)
    return accepted, warnings


def fetch_bls_cpi_events(force_refresh: bool = False) -> dict:
    cache = _load_cache()
    if cache and not force_refresh and _is_cache_fresh(cache):
        return _cache_response(cache, "cached")

    fetched_at = _now_iso()
    warnings: list[str] = []

    try:
        html = _fetch_bls_page(BLS_CPI_URL)
        events = _parse_bls_cpi_events(html, BLS_CPI_URL)
        events, validation_warnings = _validate_events(events)
        events = _dedupe_events(events)
        events = [event for event in events if _is_in_window(str(event.get("date") or ""))]
        warnings.extend(validation_warnings)
        status = "ok" if events else "empty"
        if not events:
            warnings.append("No BLS CPI events parsed from official page.")

        cache_data = {
            "fetched_at": fetched_at,
            "source": "bls_cpi",
            "url": BLS_CPI_URL,
            "events": events,
            "warnings": warnings,
        }
        _write_cache(cache_data)
        return {
            "source": "bls_cpi",
            "events": events,
            "status": status,
            "warnings": warnings,
            "fetched_at": fetched_at,
            "url": BLS_CPI_URL,
        }
    except Exception as exc:
        warning = f"BLS CPI fetch failed: {exc}"
        if cache:
            return _cache_response(cache, "cached", [warning, "Using stale BLS CPI cache."])
        return {
            "source": "bls_cpi",
            "events": [],
            "status": "error",
            "warnings": [warning],
            "fetched_at": fetched_at,
            "url": BLS_CPI_URL,
        }
