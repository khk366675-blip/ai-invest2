"""Registry for News/Filing source fetchers."""

from __future__ import annotations

from datetime import datetime

from insights.news_sources.dart_filings import fetch_dart_filing_items
from insights.news_sources.google_news import fetch_google_news_items
from insights.news_sources.local_reports import fetch_local_report_items
from insights.news_sources.naver_news import fetch_naver_news_items
from insights.news_sources.schema import normalize_news_source_item, validate_news_source_item

FETCHERS = {
    "local_reports": fetch_local_report_items,
    "dart_filings": fetch_dart_filing_items,
    "naver_news": fetch_naver_news_items,
    "google_news": fetch_google_news_items,
}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def list_news_sources() -> list[str]:
    return ["local_reports", "dart_filings", "naver_news", "google_news"]


def _source_summary(result: dict, item_count: int) -> dict:
    return {
        "status": str(result.get("status") or "unknown"),
        "item_count": item_count,
        "warnings": [str(w) for w in result.get("warnings") or [] if str(w).strip()],
    }


def _source_kwargs(source_name: str, kwargs: dict) -> dict:
    if source_name == "local_reports":
        return {
            key: kwargs[key]
            for key in ("limit_per_report", "max_reports", "reports_path")
            if key in kwargs
        }
    if source_name == "dart_filings":
        return {
            key: kwargs[key]
            for key in ("codes", "days_back", "max_codes", "force_refresh")
            if key in kwargs
        }
    if source_name == "naver_news":
        return {
            key: kwargs[key]
            for key in ("max_codes", "display", "days_back", "force_refresh")
            if key in kwargs
        }
    return {}


def fetch_all_news_sources(enabled_sources: list[str] | None = None, **kwargs) -> dict:
    warnings: list[str] = []
    sources: dict[str, dict] = {}
    items: list[dict] = []
    requested = enabled_sources or list_news_sources()

    for source_name in requested:
        if source_name not in FETCHERS:
            warnings.append(f"Unknown news source skipped: {source_name}")
            continue
        try:
            raw_result = FETCHERS[source_name](**_source_kwargs(source_name, kwargs))
            result = raw_result if isinstance(raw_result, dict) else {
                "source": source_name,
                "items": [],
                "status": "error",
                "warnings": ["source returned non-dict result"],
            }
        except Exception as exc:
            result = {
                "source": source_name,
                "items": [],
                "status": "error",
                "warnings": [f"{source_name} fetch failed: {exc}"],
            }

        source_items: list[dict] = []
        for idx, raw_item in enumerate(result.get("items") or []):
            item = normalize_news_source_item(raw_item)
            ok, errors = validate_news_source_item(item)
            if ok:
                source_items.append(item)
            else:
                warnings.append(f"{source_name} item {idx} skipped: {'; '.join(errors)}")
        items.extend(source_items)
        sources[source_name] = _source_summary(result, len(source_items))
        warnings.extend(sources[source_name]["warnings"])

    return {
        "generated_at": _now_iso(),
        "sources": sources,
        "items": items,
        "warnings": warnings,
    }
