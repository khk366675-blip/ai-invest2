"""Normalized schema helpers for official macro event sources."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

VALID_IMPORTANCE = {"high", "medium", "low"}
VALID_SOURCES = {"bls_cpi", "fed_fomc", "bok_mpc", "manual_macro_events"}
VALID_REGIONS = {"US", "KR", "GLOBAL"}


@dataclass
class MacroEvent:
    date: str
    title: str
    category: str
    importance: str
    source: str
    region: str
    related_themes: list[str] = field(default_factory=list)
    note: str = ""
    url: str = ""
    raw_id: str = ""
    verified: bool = False


def _text(value: object) -> str:
    return str(value or "").strip()


def _themes(value: object) -> list[str]:
    if isinstance(value, list):
        return [_text(item) for item in value if _text(item)]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


def make_event_id(event: dict) -> str:
    """Return a stable id from source, date, and title."""
    source = _text(event.get("source")).lower()
    date = _text(event.get("date"))
    title = _text(event.get("title")).lower()
    raw = "|".join([source, date, title])
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"macro_{digest}"


def normalize_macro_event(raw: dict) -> dict:
    """Normalize a raw source event into the common dict shape."""
    data = raw if isinstance(raw, dict) else {}
    source = _text(data.get("source")).lower()
    region = _text(data.get("region")).upper() or "GLOBAL"
    event = MacroEvent(
        date=_text(data.get("date")),
        title=_text(data.get("title")),
        category="macro",
        importance=_text(data.get("importance")).lower() or "medium",
        source=source,
        region=region,
        related_themes=_themes(data.get("related_themes")),
        note=_text(data.get("note")),
        url=_text(data.get("url")),
        raw_id=_text(data.get("raw_id")),
        verified=_bool(data.get("verified")),
    )
    result = asdict(event)
    result["id"] = _text(data.get("id")) or make_event_id(result)
    return result


def validate_macro_event(event: dict) -> tuple[bool, list[str]]:
    """Validate without raising; return ok flag and validation errors."""
    data = event if isinstance(event, dict) else {}
    errors: list[str] = []

    date_text = _text(data.get("date"))
    if not date_text:
        errors.append("date is required")
    else:
        try:
            datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError:
            errors.append("date must be YYYY-MM-DD")

    if not _text(data.get("title")):
        errors.append("title is required")

    if data.get("category") != "macro":
        errors.append("category must be macro")

    if _text(data.get("importance")).lower() not in VALID_IMPORTANCE:
        errors.append("importance must be high, medium, or low")

    if _text(data.get("source")).lower() not in VALID_SOURCES:
        errors.append("source is unknown")

    if _text(data.get("region")).upper() not in VALID_REGIONS:
        errors.append("region must be US, KR, or GLOBAL")

    themes = data.get("related_themes")
    if themes is not None and not isinstance(themes, list):
        errors.append("related_themes must be a list")

    return not errors, errors

