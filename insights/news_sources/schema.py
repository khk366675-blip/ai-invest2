"""Common schema for local news, filings, and report-derived source items."""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import Any

ALLOWED_SOURCES = {"local_reports", "dart_filings", "naver_news", "google_news", "manual"}
ALLOWED_SOURCE_TYPES = {"news", "filing", "macro_event", "report", "manual"}
ALLOWED_CATEGORIES = {"market", "macro", "sector", "policy", "company", "filing", "event", "manual", "unknown"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class NewsSourceItem:
    id: str
    source: str
    source_type: str
    date: str
    title: str
    code: str = ""
    name: str = ""
    url: str = ""
    summary: str = ""
    category: str = "unknown"
    themes: list[str] = field(default_factory=list)
    raw_text: str = ""
    verified: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


def _clean_text(value: object) -> str:
    return str(value or "").strip()


def _clean_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [_clean_text(item) for item in value if _clean_text(item)]
    text = _clean_text(value)
    if not text:
        return []
    for sep in (";", ",", "|"):
        if sep in text:
            return [part.strip() for part in text.split(sep) if part.strip()]
    return [text]


def make_news_source_item_id(item: dict) -> str:
    source = _clean_text(item.get("source"))
    source_type = _clean_text(item.get("source_type"))
    date = _clean_text(item.get("date"))
    entity = _clean_text(item.get("code")) or _clean_text(item.get("name"))
    title = _clean_text(item.get("title"))
    raw = "|".join([source, source_type, date, entity, title])
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
    return f"nsi_{digest}"


def normalize_news_source_item(raw: dict) -> dict:
    data = raw if isinstance(raw, dict) else {}
    item = NewsSourceItem(
        id=_clean_text(data.get("id")),
        source=_clean_text(data.get("source")),
        source_type=_clean_text(data.get("source_type")),
        date=_clean_text(data.get("date")),
        title=_clean_text(data.get("title")),
        code=_clean_text(data.get("code")),
        name=_clean_text(data.get("name")),
        url=_clean_text(data.get("url")),
        summary=_clean_text(data.get("summary")),
        category=_clean_text(data.get("category")) or "unknown",
        themes=_clean_list(data.get("themes")),
        raw_text=_clean_text(data.get("raw_text")),
        verified=bool(data.get("verified")),
        metadata=data.get("metadata") if isinstance(data.get("metadata"), dict) else {},
    )
    out = asdict(item)
    if out["category"] not in ALLOWED_CATEGORIES:
        out["category"] = "unknown"
    if not out["id"]:
        out["id"] = make_news_source_item_id(out)
    return out


def validate_news_source_item(item: dict) -> tuple[bool, list[str]]:
    errors: list[str] = []
    data = item if isinstance(item, dict) else {}
    source = _clean_text(data.get("source"))
    source_type = _clean_text(data.get("source_type"))
    date = _clean_text(data.get("date"))
    title = _clean_text(data.get("title"))

    if source not in ALLOWED_SOURCES:
        errors.append(f"unknown source: {source or '-'}")
    if source_type not in ALLOWED_SOURCE_TYPES:
        errors.append(f"unknown source_type: {source_type or '-'}")
    if not title:
        errors.append("title is required")
    if date and not DATE_RE.match(date):
        errors.append(f"date must be YYYY-MM-DD or empty: {date}")
    return not errors, errors

