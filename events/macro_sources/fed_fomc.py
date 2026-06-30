"""Fed FOMC official calendar source.

This source reads the official Federal Reserve FOMC calendars page. It remains
isolated from events/calendar.py until the later merge step.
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

FED_FOMC_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED_FOMC_CACHE_PATH = MACRO_EVENTS_CACHE_DIR / "fed_fomc.json"
FED_RELATED_THEMES = ["금리", "환율", "성장주", "은행"]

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


def _fetch_fed_page(url: str) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "ai-invest/1.0 macro-event-source",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urlopen(request, timeout=20) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="ignore")


def _load_cache() -> dict | None:
    try:
        if not FED_FOMC_CACHE_PATH.exists():
            return None
        data = json.loads(FED_FOMC_CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(data: dict) -> None:
    try:
        FED_FOMC_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        FED_FOMC_CACHE_PATH.write_text(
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
        "source": "fed_fomc",
        "events": cache.get("events") if isinstance(cache.get("events"), list) else [],
        "status": status,
        "warnings": merged_warnings,
        "fetched_at": cache.get("fetched_at"),
        "url": cache.get("url") or FED_FOMC_URL,
    }


def _html_to_text(html: str) -> str:
    text = re.sub(r"<script\b.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return re.sub(r"\s+", " ", text)


def _date_from_parts(year: int, month_name: str, start_day: str, end_day: str | None = None) -> str | None:
    month = MONTHS.get(month_name.lower())
    if month is None:
        return None
    day = int(end_day or start_day)
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _iter_sections(text: str) -> list[tuple[int, str]]:
    sections: list[tuple[int, str]] = []
    matches = list(re.finditer(r"(20\d{2})\s+FOMC\s+Meetings", text, flags=re.IGNORECASE))
    for index, match in enumerate(matches):
        year = int(match.group(1))
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append((year, text[match.end():end]))
    if sections:
        return sections

    years = [int(year) for year in re.findall(r"\b(20\d{2})\b", text)]
    fallback_year = years[0] if years else date.today().year
    return [(fallback_year, text)]


def _iter_date_strings(text: str) -> list[str]:
    dates: list[str] = []
    seen = set()
    text = re.sub(
        rf"\(\s*Released\s+({MONTH_PATTERN})\s+\d{{1,2}}\s*,\s*20\d{{2}}\s*\)",
        " ",
        text,
        flags=re.IGNORECASE,
    )

    full_pattern = re.compile(
        rf"\b({MONTH_PATTERN})\s+(\d{{1,2}})(?:\s*[-–]\s*(\d{{1,2}}))?\*?\s*,\s*(20\d{{2}})\b",
        flags=re.IGNORECASE,
    )
    for month_name, start_day, end_day, year in full_pattern.findall(text):
        date_text = _date_from_parts(int(year), month_name, start_day, end_day or None)
        if date_text and date_text not in seen:
            seen.add(date_text)
            dates.append(date_text)

    section_pattern = re.compile(
        rf"\b({MONTH_PATTERN})\s+(\d{{1,2}})(?:\s*[-–]\s*(\d{{1,2}}))?\*?\b",
        flags=re.IGNORECASE,
    )
    for year, section in _iter_sections(text):
        for month_name, start_day, end_day in section_pattern.findall(section):
            date_text = _date_from_parts(year, month_name, start_day, end_day or None)
            if date_text and date_text not in seen:
                seen.add(date_text)
                dates.append(date_text)

    return dates


def _is_in_window(date_text: str) -> bool:
    try:
        event_date = date.fromisoformat(date_text)
    except ValueError:
        return False
    today = date.today()
    return today - timedelta(days=30) <= event_date <= today + timedelta(days=400)


def _parse_fed_fomc_events(html: str, url: str) -> list[dict]:
    text = _html_to_text(html)
    events = []
    for date_text in _iter_date_strings(text):
        raw = {
            "date": date_text,
            "title": "FOMC",
            "importance": "high",
            "source": "fed_fomc",
            "region": "US",
            "related_themes": FED_RELATED_THEMES,
            "note": "Federal Open Market Committee meeting",
            "url": url,
            "raw_id": f"fed_fomc_{date_text}",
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
            warnings.append(f"fed_fomc event {index} validation failed: {'; '.join(errors)}")
            continue
        accepted.append(normalized)
    return accepted, warnings


def fetch_fed_fomc_events(force_refresh: bool = False) -> dict:
    cache = _load_cache()
    if cache and not force_refresh and _is_cache_fresh(cache):
        return _cache_response(cache, "cached")

    fetched_at = _now_iso()
    warnings: list[str] = []

    try:
        html = _fetch_fed_page(FED_FOMC_URL)
        events = _parse_fed_fomc_events(html, FED_FOMC_URL)
        events, validation_warnings = _validate_events(events)
        events = _dedupe_events(events)
        events = [event for event in events if _is_in_window(str(event.get("date") or ""))]
        warnings.extend(validation_warnings)
        status = "ok" if events else "empty"
        if not events:
            warnings.append("No Fed FOMC events parsed from official page.")

        cache_data = {
            "fetched_at": fetched_at,
            "source": "fed_fomc",
            "url": FED_FOMC_URL,
            "events": events,
            "warnings": warnings,
        }
        _write_cache(cache_data)
        return {
            "source": "fed_fomc",
            "events": events,
            "status": status,
            "warnings": warnings,
            "fetched_at": fetched_at,
            "url": FED_FOMC_URL,
        }
    except Exception as exc:
        warning = f"Fed FOMC fetch failed: {exc}"
        if cache:
            return _cache_response(cache, "cached", [warning, "Using stale Fed FOMC cache."])
        return {
            "source": "fed_fomc",
            "events": [],
            "status": "error",
            "warnings": [warning],
            "fetched_at": fetched_at,
            "url": FED_FOMC_URL,
        }
