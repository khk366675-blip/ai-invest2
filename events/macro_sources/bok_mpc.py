"""BOK Monetary Policy Board schedule source.

This source reads the official Bank of Korea monetary policy decision meeting
schedule page. It is intentionally isolated from events/calendar.py until the
later merge step.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from html import unescape
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import MACRO_EVENTS_CACHE_DIR, MACRO_EVENTS_CACHE_TTL_DAYS
from events.macro_sources.schema import normalize_macro_event, validate_macro_event

BOK_MPC_URL = "https://www.bok.or.kr/portal/singl/crncyPolicyDrcMtg/listYear.do"
BOK_MPC_PARAMS = {"menuNo": "200755", "mtgSe": "A"}
BOK_MPC_CACHE_PATH = MACRO_EVENTS_CACHE_DIR / "bok_mpc.json"
BOK_RELATED_THEMES = ["금리", "은행", "부동산", "환율"]


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _source_url(year: int | None = None) -> str:
    params = dict(BOK_MPC_PARAMS)
    if year is not None:
        params["pYear"] = str(year)
    return f"{BOK_MPC_URL}?{urlencode(params)}"


def _fetch_bok_page(url: str) -> str:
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
        if not BOK_MPC_CACHE_PATH.exists():
            return None
        data = json.loads(BOK_MPC_CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(data: dict) -> None:
    try:
        BOK_MPC_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        BOK_MPC_CACHE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def _is_cache_fresh(cache: dict) -> bool:
    try:
        fetched_at = datetime.fromisoformat(str(cache.get("fetched_at") or ""))
        return datetime.now() - fetched_at <= timedelta(days=MACRO_EVENTS_CACHE_TTL_DAYS)
    except Exception:
        return False


def _cache_response(cache: dict, status: str, warnings: list[str] | None = None) -> dict:
    merged_warnings = list(cache.get("warnings") or [])
    merged_warnings.extend(warnings or [])
    return {
        "source": "bok_mpc",
        "events": cache.get("events") if isinstance(cache.get("events"), list) else [],
        "status": status,
        "warnings": merged_warnings,
        "fetched_at": cache.get("fetched_at"),
        "url": cache.get("url") or _source_url(),
    }


def _html_to_text(html: str) -> str:
    text = re.sub(r"<script\b.*?</script>", " ", html, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    text = unescape(text)
    return re.sub(r"\s+", " ", text)


def _infer_year(text: str, url: str) -> int | None:
    match = re.search(r"[?&]pYear=(20\d{2})", url)
    if match:
        return int(match.group(1))
    match = re.search(r"(20\d{2})\s*년", text)
    if match:
        return int(match.group(1))
    return None


def _date_from_match(year: int, month: str, day: str) -> str | None:
    try:
        return date(year, int(month), int(day)).isoformat()
    except ValueError:
        return None


def _iter_date_strings(text: str, url: str) -> list[str]:
    dates: list[str] = []
    seen = set()

    full_patterns = [
        r"(20\d{2})\s*[.-]\s*(\d{1,2})\s*[.-]\s*(\d{1,2})",
        r"(20\d{2})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일",
    ]
    for pattern in full_patterns:
        for year, month, day in re.findall(pattern, text):
            date_text = _date_from_match(int(year), month, day)
            if date_text and date_text not in seen:
                seen.add(date_text)
                dates.append(date_text)

    year = _infer_year(text, url)
    if year is not None:
        for month, day in re.findall(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
            date_text = _date_from_match(year, month, day)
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


def _parse_bok_mpc_events(html: str, url: str) -> list[dict]:
    text = _html_to_text(html)
    events = []
    for date_text in _iter_date_strings(text, url):
        raw = {
            "date": date_text,
            "title": "한국은행 금통위",
            "importance": "high",
            "source": "bok_mpc",
            "region": "KR",
            "related_themes": BOK_RELATED_THEMES,
            "note": "한국은행 통화정책방향 결정회의",
            "url": url,
            "raw_id": f"bok_mpc_{date_text}",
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
            warnings.append(f"bok_mpc event {index} validation failed: {'; '.join(errors)}")
            continue
        accepted.append(normalized)
    return accepted, warnings


def fetch_bok_mpc_events(force_refresh: bool = False) -> dict:
    cache = _load_cache()
    if cache and not force_refresh and _is_cache_fresh(cache):
        return _cache_response(cache, "cached")

    fetched_at = _now_iso()
    warnings: list[str] = []
    events: list[dict] = []
    fetched_urls: list[str] = []
    current_year = date.today().year

    try:
        for year in [current_year, current_year + 1]:
            url = _source_url(year)
            fetched_urls.append(url)
            html = _fetch_bok_page(url)
            events.extend(_parse_bok_mpc_events(html, url))

        events, validation_warnings = _validate_events(events)
        events = _dedupe_events(events)
        events = [event for event in events if _is_in_window(str(event.get("date") or ""))]
        warnings.extend(validation_warnings)
        status = "ok" if events else "empty"
        if not events:
            warnings.append("No BOK MPC events parsed from official page.")

        result = {
            "fetched_at": fetched_at,
            "source": "bok_mpc",
            "url": _source_url(),
            "fetched_urls": fetched_urls,
            "events": events,
            "warnings": warnings,
        }
        _write_cache(result)
        return {
            "source": "bok_mpc",
            "events": events,
            "status": status,
            "warnings": warnings,
            "fetched_at": fetched_at,
            "url": _source_url(),
        }
    except Exception as exc:
        warning = f"BOK MPC fetch failed: {exc}"
        if cache:
            return _cache_response(cache, "cached", [warning, "Using stale BOK MPC cache."])
        return {
            "source": "bok_mpc",
            "events": [],
            "status": "error",
            "warnings": [warning],
            "fetched_at": fetched_at,
            "url": _source_url(),
        }
