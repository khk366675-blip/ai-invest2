"""Collector for normalized News/Filing source items."""

from __future__ import annotations

import json

from config import NEWS_SOURCE_ITEMS_JSON_PATH, NEWS_SOURCE_STATUS_JSON_PATH
from insights.news_sources.registry import fetch_all_news_sources


def collect_news_source_items(enabled_sources: list[str] | None = None, **kwargs) -> dict:
    return fetch_all_news_sources(enabled_sources=enabled_sources, **kwargs)


def write_news_source_items(result: dict | None = None) -> dict:
    data = result or collect_news_source_items()
    try:
        NEWS_SOURCE_ITEMS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        NEWS_SOURCE_ITEMS_JSON_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"news_source_items.json write failed: {exc}")
    try:
        status_payload = {
            "generated_at": data.get("generated_at"),
            "sources": data.get("sources") or {},
            "warnings": data.get("warnings") or [],
        }
        NEWS_SOURCE_STATUS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        NEWS_SOURCE_STATUS_JSON_PATH.write_text(
            json.dumps(status_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"news_source_status.json write failed: {exc}")
    return data


def load_news_source_items() -> dict:
    if NEWS_SOURCE_ITEMS_JSON_PATH.exists():
        try:
            data = json.loads(NEWS_SOURCE_ITEMS_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return collect_news_source_items()
