"""Naver news source — candidate-scoped title/description collection.

This source only queries Naver Search News API for stocks already in the target
universe (portfolio, candidates, what_to_watch, Radar). Full-market crawl is
forbidden. All items pass through safety.py dedupe, quality, and matching
confidence filters before being returned.

Items are review candidates, not investment conclusions. Weak/rejected news
must not drive Radar score, News Impact priority, or Action Queue urgency.

Environment variables:
    NAVER_CLIENT_ID, NAVER_CLIENT_SECRET  (optional — missing key = graceful skip)
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from config import (
    NAVER_CLIENT_ID,
    NAVER_CLIENT_SECRET,
    NEWS_SOURCE_CACHE_DIR,
    NEWS_SOURCE_CACHE_TTL_DAYS,
)
from insights.news_sources.safety import (
    build_news_query_terms,
    collect_news_target_universe,
    filter_news_items_for_safety,
)
from insights.news_sources.schema import normalize_news_source_item

NAVER_CACHE_PATH: Path = NEWS_SOURCE_CACHE_DIR / "naver_news.json"
NAVER_SOURCE = "naver_news"
NAVER_API_URL = "https://openapi.naver.com/v1/search/news.json"

_HTML_TAG_RE = re.compile(r"<[^>]+>")


# ── HTML / date helpers ────────────────────────────────────────────────────────


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _strip_html(text: str) -> str:
    """Remove HTML tags and unescape entities."""
    cleaned = _HTML_TAG_RE.sub("", str(text or ""))
    return html.unescape(cleaned).strip()


def _parse_pub_date(pub_date: str) -> str:
    """Parse Naver pubDate (RFC 2822) to YYYY-MM-DD. Returns '' on failure."""
    text = str(pub_date or "").strip()
    if not text:
        return ""
    # RFC 2822: "Tue, 07 May 2026 10:00:00 +0900"
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(text)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    # ISO 8601 fallback
    try:
        dt = datetime.fromisoformat(text[:19])
        return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    # Regex fallback: extract DD Mon YYYY
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})", text)
    if m:
        try:
            dt = datetime.strptime(
                f"{m.group(1).zfill(2)} {m.group(2)} {m.group(3)}", "%d %b %Y"
            )
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


# ── Cache helpers ──────────────────────────────────────────────────────────────


def _universe_hash(targets: list[dict], params: dict) -> str:
    codes = sorted(str(t.get("code") or "") for t in targets)
    raw = "|".join(codes) + "|" + json.dumps(params, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _is_cache_fresh(cache: dict) -> bool:
    try:
        generated_at = datetime.fromisoformat(str(cache.get("generated_at") or ""))
        ttl_days = int(NEWS_SOURCE_CACHE_TTL_DAYS or 1)
        return datetime.now() - generated_at <= timedelta(days=ttl_days)
    except Exception:
        return False


def _cache_age_hours(cache: dict) -> float | None:
    try:
        generated_at = datetime.fromisoformat(str(cache.get("generated_at") or ""))
        return round((datetime.now() - generated_at).total_seconds() / 3600, 1)
    except Exception:
        return None


def _cache_matches(cache: dict, codes_hash: str, params: dict) -> bool:
    if str(cache.get("codes_hash") or "") != codes_hash:
        return False
    cp = cache.get("params") or {}
    return (
        cp.get("max_codes") == params["max_codes"]
        and cp.get("display") == params["display"]
        and cp.get("days_back") == params["days_back"]
    )


def _load_cache() -> dict | None:
    try:
        if not NAVER_CACHE_PATH.exists():
            return None
        data = json.loads(NAVER_CACHE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _write_cache(payload: dict) -> None:
    try:
        NAVER_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        NAVER_CACHE_PATH.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def _cached_response(cache: dict, extra_warnings: list[str], *, stale: bool = False) -> dict:
    merged: list[str] = list(cache.get("warnings") or [])
    for w in extra_warnings:
        if w not in merged:
            merged.append(w)
    items = cache.get("items") if isinstance(cache.get("items"), list) else []
    cached_meta = dict(cache.get("metadata") or {})
    age = _cache_age_hours(cache)
    cached_meta["cache_used"] = True
    cached_meta["cache_status"] = "stale" if stale else "fresh"
    cached_meta["cache_age_hours"] = age
    cached_meta["stale_cache_used"] = stale
    return {
        "source": NAVER_SOURCE,
        "items": items,
        "status": "cached",
        "warnings": merged,
        "generated_at": _now_iso(),
        "metadata": cached_meta,
    }


# ── Naver API fetch ────────────────────────────────────────────────────────────


def _fetch_naver_search(
    query: str, display: int, client_id: str, client_secret: str
) -> list[dict]:
    """Call Naver Search News API. Returns raw Naver item list."""
    qs = urllib.parse.urlencode({"query": query, "display": display, "sort": "date"})
    url = f"{NAVER_API_URL}?{qs}"
    req = urllib.request.Request(url)
    req.add_header("X-Naver-Client-Id", client_id)
    req.add_header("X-Naver-Client-Secret", client_secret)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("items") or []


# ── Item normalization ─────────────────────────────────────────────────────────


def _normalize_naver_item(
    raw: dict, code: str, name: str, query: str, target_sources: list
) -> dict:
    """Convert a raw Naver API item to a normalized NewsSourceItem dict."""
    title = _strip_html(raw.get("title") or "")
    if not title:
        return {}
    summary = _strip_html(raw.get("description") or "")
    url = str(raw.get("originallink") or raw.get("link") or "").strip()
    naver_link = str(raw.get("link") or "").strip()
    pub_date = _parse_pub_date(str(raw.get("pubDate") or ""))

    return normalize_news_source_item({
        "source": NAVER_SOURCE,
        "source_type": "news",
        "date": pub_date,
        "title": title,
        "code": code,
        "name": name,
        "url": url,
        "summary": summary[:500],
        "category": "company",
        "themes": [],
        "raw_text": "",
        "verified": False,
        "metadata": {
            "original_link": url,
            "naver_link": naver_link,
            "query": query,
            "target_sources": target_sources,
        },
    })


# ── Metadata builder ───────────────────────────────────────────────────────────


def _build_metadata(
    params: dict,
    target_count: int,
    raw_item_count: int,
    safe_item_count: int,
    duplicates_removed: int,
    excluded_count: int,
    weak_count: int,
    cache_used: bool = False,
    cache_status: str = "none",
    cache_age_hours: float | None = None,
    stale_cache_used: bool = False,
    fetch_error_count: int = 0,
    rate_limited_count: int = 0,
) -> dict:
    return {
        "target_count": target_count,
        "raw_item_count": raw_item_count,
        "safe_item_count": safe_item_count,
        "duplicates_removed": duplicates_removed,
        "excluded_count": excluded_count,
        "weak_count": weak_count,
        "days_back": params.get("days_back", 14),
        "display": params.get("display", 5),
        "max_codes": params.get("max_codes", 20),
        "full_market_scan_allowed": False,
        "safety_filters_applied": True,
        "cache_used": cache_used,
        "cache_status": cache_status,
        "cache_age_hours": cache_age_hours,
        "stale_cache_used": stale_cache_used,
        "fetch_error_count": fetch_error_count,
        "rate_limited_count": rate_limited_count,
    }


# ── Public entry point ─────────────────────────────────────────────────────────


def fetch_naver_news_items(
    max_codes: int = 20,
    display: int = 5,
    days_back: int = 14,
    force_refresh: bool = False,
) -> dict:
    """Fetch candidate-scoped Naver news items.

    Only queries stocks in the target universe (portfolio / candidates /
    what_to_watch / Radar). Never performs a full-market crawl.
    All items pass safety.py dedupe, quality, and matching-confidence filters.
    """
    warnings: list[str] = []
    params: dict = {
        "max_codes": max(1, int(max_codes or 20)),
        "display": max(1, int(display or 5)),
        "days_back": max(1, int(days_back or 14)),
    }

    # ── Step 1: Collect target universe ───────────────────────────────────────
    universe = collect_news_target_universe(max_codes=params["max_codes"])
    targets: list[dict] = universe.get("targets") or []
    target_metadata: dict = universe.get("metadata") or {}
    warnings.extend(universe.get("warnings") or [])

    if not targets:
        return {
            "source": NAVER_SOURCE,
            "items": [],
            "status": "empty",
            "warnings": warnings,
            "generated_at": _now_iso(),
            "metadata": _build_metadata(params, 0, 0, 0, 0, 0, 0),
        }

    # ── Step 2: API key check ──────────────────────────────────────────────────
    client_id = str(NAVER_CLIENT_ID or "").strip()
    client_secret = str(NAVER_CLIENT_SECRET or "").strip()
    if not client_id or not client_secret:
        missing_warn = (
            "NAVER_CLIENT_ID or NAVER_CLIENT_SECRET is missing; "
            "naver_news source skipped."
        )
        warnings.append(missing_warn)
        # Try any stale cache as fallback
        cache = _load_cache()
        codes_hash = _universe_hash(targets, params)
        if cache and _cache_matches(cache, codes_hash, params):
            return _cached_response(
                cache,
                warnings + ["stale cache used: missing Naver API key"],
                stale=True,
            )
        return {
            "source": NAVER_SOURCE,
            "items": [],
            "status": "missing_key",
            "warnings": warnings,
            "generated_at": _now_iso(),
            "metadata": _build_metadata(params, len(targets), 0, 0, 0, 0, 0),
        }

    # ── Step 3: Fresh cache check ──────────────────────────────────────────────
    codes_hash = _universe_hash(targets, params)
    cache = _load_cache()
    if (
        cache
        and not force_refresh
        and _is_cache_fresh(cache)
        and _cache_matches(cache, codes_hash, params)
    ):
        items: list[dict] = cache.get("items") or []
        return _cached_response(cache, warnings)

    # ── Step 4: Fetch from Naver API ───────────────────────────────────────────
    raw_items: list[dict] = []
    error_count = 0
    rate_limited_count = 0
    display_limit = params["display"]

    for target in targets:
        code = str(target.get("code") or "").strip()
        name = str(target.get("name") or "").strip()
        if not name:
            warnings.append(
                f"naver_news: target {code or '-'} has no name; skipped"
            )
            continue

        query_terms = build_news_query_terms(
            code, name, target_metadata.get(code)
        )
        warnings.extend(query_terms.get("warnings") or [])
        query = query_terms.get("query") or f'"{name}"'
        target_sources: list = target.get("sources") or []

        try:
            naver_items = _fetch_naver_search(
                query, display_limit, client_id, client_secret
            )
            for raw in naver_items:
                if not isinstance(raw, dict):
                    continue
                normalized = _normalize_naver_item(raw, code, name, query, target_sources)
                if normalized:
                    raw_items.append(normalized)
        except urllib.error.HTTPError as exc:
            error_count += 1
            if exc.code == 429:
                rate_limited_count += 1
                warnings.append(
                    f"naver_news: HTTP 429 Too Many Requests for {code} {name}"
                )
            else:
                warnings.append(
                    f"naver_news fetch failed for {code} {name}: {exc}"
                )
        except Exception as exc:
            error_count += 1
            warnings.append(
                f"naver_news fetch failed for {code} {name}: {exc}"
            )

    # ── Step 4.5: Filter items older than days_back ───────────────────────────
    if raw_items:
        cutoff = (datetime.now() - timedelta(days=params["days_back"])).strftime("%Y-%m-%d")
        date_filtered: list[dict] = []
        stale_count = 0
        for item in raw_items:
            item_date = str(item.get("date") or "")
            if item_date and item_date < cutoff:
                stale_count += 1
            else:
                date_filtered.append(item)
        if stale_count:
            warnings.append(
                f"naver_news: {stale_count} item(s) older than {params['days_back']} days filtered out"
            )
        raw_items = date_filtered

    # ── Step 5: Stale-cache fallback on complete failure ───────────────────────
    if error_count > 0 and not raw_items:
        if cache and _cache_matches(cache, codes_hash, params):
            stale_warn = (
                "stale cache used: all fetch attempts failed (429 rate limit)"
                if rate_limited_count == error_count
                else "stale cache used: all fetch attempts failed"
            )
            return _cached_response(cache, warnings + [stale_warn], stale=True)

    # ── Step 6: Apply safety filters ──────────────────────────────────────────
    raw_count = len(raw_items)
    safety = filter_news_items_for_safety(
        raw_items,
        target_metadata=target_metadata,
        min_confidence=0.25,
    )
    safe_items: list[dict] = safety.get("items") or []
    excluded_count: int = int(safety.get("excluded_count") or 0)
    weak_count: int = int(safety.get("weak_count") or 0)
    duplicates_removed: int = int(safety.get("duplicates_removed") or 0)
    warnings.extend(safety.get("warnings") or [])

    # ── Step 7: Write cache ────────────────────────────────────────────────────
    if safe_items or not error_count:
        cache_payload = {
            "generated_at": _now_iso(),
            "source": NAVER_SOURCE,
            "codes_hash": codes_hash,
            "params": params,
            "items": safe_items,
            "warnings": warnings,
            "metadata": _build_metadata(
                params,
                len(targets),
                raw_count,
                len(safe_items),
                duplicates_removed,
                excluded_count,
                weak_count,
                cache_status="fresh",
                fetch_error_count=error_count,
                rate_limited_count=rate_limited_count,
            ),
        }
        _write_cache(cache_payload)

    # ── Step 8: Determine status ───────────────────────────────────────────────
    if safe_items and error_count:
        status = "partial"
    elif safe_items:
        status = "ok"
    elif error_count:
        status = "error"
    else:
        status = "empty"

    return {
        "source": NAVER_SOURCE,
        "items": safe_items,
        "status": status,
        "warnings": warnings,
        "generated_at": _now_iso(),
        "metadata": _build_metadata(
            params,
            len(targets),
            raw_count,
            len(safe_items),
            duplicates_removed,
            excluded_count,
            weak_count,
            cache_status="none",
            fetch_error_count=error_count,
            rate_limited_count=rate_limited_count,
        ),
    }
