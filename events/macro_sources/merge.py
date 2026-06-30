"""Pure merge helpers for manual and official macro events."""

from __future__ import annotations

from events.macro_sources.schema import make_event_id


def _event_id(event: dict) -> str:
    if not isinstance(event, dict):
        return ""
    return str(event.get("id") or make_event_id(event))


def _date_key(event: dict) -> str:
    if not isinstance(event, dict):
        return "9999-12-31"
    return str(event.get("date") or "9999-12-31")


def _event_fingerprint(event: dict) -> tuple[str, str]:
    if not isinstance(event, dict):
        return ("", "")
    return (
        str(event.get("date") or "").strip(),
        str(event.get("title") or "").strip().lower(),
    )


def dedupe_macro_events(events: list[dict]) -> list[dict]:
    seen = set()
    seen_fingerprints = set()
    result = []
    for event in events or []:
        if not isinstance(event, dict):
            continue
        event_id = _event_id(event)
        fingerprint = _event_fingerprint(event)
        if not event_id or event_id in seen or fingerprint in seen_fingerprints:
            continue
        seen.add(event_id)
        seen_fingerprints.add(fingerprint)
        item = dict(event)
        item.setdefault("id", event_id)
        result.append(item)
    return result


def merge_manual_and_auto_events(manual_events: list[dict], auto_events: list[dict]) -> list[dict]:
    merged = []
    seen = set()
    seen_fingerprints = set()

    for event in manual_events or []:
        if not isinstance(event, dict):
            continue
        event_id = _event_id(event)
        fingerprint = _event_fingerprint(event)
        if not event_id or event_id in seen or fingerprint in seen_fingerprints:
            continue
        seen.add(event_id)
        seen_fingerprints.add(fingerprint)
        item = dict(event)
        item.setdefault("id", event_id)
        merged.append(item)

    for event in auto_events or []:
        if not isinstance(event, dict):
            continue
        event_id = _event_id(event)
        fingerprint = _event_fingerprint(event)
        if not event_id or event_id in seen or fingerprint in seen_fingerprints:
            continue
        seen.add(event_id)
        seen_fingerprints.add(fingerprint)
        item = dict(event)
        item.setdefault("id", event_id)
        merged.append(item)

    return sorted(merged, key=lambda event: (_date_key(event), str(event.get("title") or "")))
