"""Upcoming Events builder.

This module is intentionally rule-based. It reads local manual macro events,
official macro source fetchers, candidate_registry.csv, and
portfolio_positions.csv. It does not call LLMs, broker APIs, or
stock_database.db.
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

try:
    import yaml
except Exception:  # pragma: no cover - exercised only when PyYAML is absent
    yaml = None

from config import (
    CANDIDATE_REGISTRY_CSV,
    MACRO_EVENTS_PATH,
    PORTFOLIO_POSITIONS_PATH,
    UPCOMING_EVENTS_JSON_PATH,
    UPCOMING_EVENTS_MD_PATH,
)
from events.macro_sources.merge import merge_manual_and_auto_events
from events.macro_sources.registry import fetch_all_macro_sources
from events.macro_sources.schema import normalize_macro_event

VALID_IMPORTANCE = {"low", "medium", "high"}
IMPORTANCE_RANK = {"high": 0, "medium": 1, "low": 2}
CATEGORY_RANK = {"macro": 0, "portfolio": 1, "candidate": 2, "manual": 3}
AUTO_MACRO_ACTION_HINTS = {
    "bok_mpc": "risk_check",
    "fed_fomc": "risk_check",
    "bls_cpi": "risk_check",
}


def _today() -> date:
    return date.today()


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _parse_float(value: object) -> float:
    try:
        return float(str(value or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def _parse_date(value: object) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _split_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value or "").strip()
    if not text:
        return []
    for sep in (";", ",", "|"):
        if sep in text:
            return [part.strip() for part in text.split(sep) if part.strip()]
    return [text]


def _event(
    *,
    event_date: date,
    title: str,
    category: str,
    importance: str,
    source: str,
    related_codes: list[str] | None = None,
    related_names: list[str] | None = None,
    related_themes: list[str] | None = None,
    action_hint: str = "review",
    note: str = "",
    today: date,
) -> dict[str, Any]:
    safe_importance = importance if importance in VALID_IMPORTANCE else "medium"
    return {
        "date": event_date.isoformat(),
        "title": title,
        "category": category,
        "importance": safe_importance,
        "source": source,
        "related_codes": related_codes or [],
        "related_names": related_names or [],
        "related_themes": related_themes or [],
        "action_hint": action_hint,
        "note": note,
        "days_until": (event_date - today).days,
    }


def _manual_macro_to_normalized(row: dict) -> dict:
    source = str(row.get("source") or "manual_macro_events").strip() or "manual_macro_events"
    event = normalize_macro_event({
        "id": row.get("id"),
        "date": row.get("date"),
        "title": row.get("title") or "Macro event",
        "category": row.get("category") or "macro",
        "importance": row.get("importance") or "medium",
        "source": source,
        "region": row.get("region") or "GLOBAL",
        "related_themes": _split_list(row.get("related_themes")),
        "note": row.get("note") or "",
        "url": row.get("url") or "",
        "raw_id": row.get("raw_id") or "",
        "verified": row.get("verified") or False,
        "action_hint": row.get("action_hint") or "review",
        "display_source": row.get("display_source") or "macro_events",
    })
    event["action_hint"] = str(row.get("action_hint") or "review").strip() or "review"
    event["display_source"] = str(row.get("display_source") or "macro_events").strip() or "macro_events"
    return event


def _upcoming_from_macro_event(event: dict, start: date, end: date, today: date) -> dict | None:
    event_date = _parse_date(event.get("date"))
    if event_date is None or event_date < start or event_date > end:
        return None

    source = str(event.get("source") or "macro_events").strip()
    is_manual = source == "manual_macro_events"
    display_source = str(event.get("display_source") or ("macro_events" if is_manual else source)).strip()
    action_hint = str(event.get("action_hint") or "").strip()
    if not action_hint:
        action_hint = "review" if is_manual else AUTO_MACRO_ACTION_HINTS.get(source, "review")

    return _event(
        event_date=event_date,
        title=str(event.get("title") or "Macro event").strip(),
        category="macro",
        importance=str(event.get("importance") or "medium").strip().lower(),
        source=display_source,
        related_themes=_split_list(event.get("related_themes")),
        action_hint=action_hint,
        note=str(event.get("note") or "").strip(),
        today=today,
    )


def _auto_macro_source_status(sources: dict, event_count: int) -> str:
    if not sources:
        return "empty"
    statuses = [str(info.get("status") or "unknown") for info in sources.values() if isinstance(info, dict)]
    if event_count > 0 and not any(status == "error" for status in statuses):
        return "ok"
    if event_count > 0:
        return "partial"
    if statuses and all(status == "error" for status in statuses):
        return "error"
    return "empty"


def _macro_events(start: date, end: date, today: date, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    manual_events: list[dict] = []
    if not MACRO_EVENTS_PATH.exists():
        source_status["macro_events"] = "missing"
    else:
        try:
            # Try JSON first (new format)
            data = json.loads(MACRO_EVENTS_PATH.read_text(encoding="utf-8"))
            rows = data.get("events") or []
            if not isinstance(rows, list):
                raise ValueError("events must be a list")
            source_status["macro_events"] = "ok"
            for row in rows:
                if isinstance(row, dict):
                    manual_events.append(_manual_macro_to_normalized(row))
        except json.JSONDecodeError:
            # Fallback to YAML for legacy files
            if yaml is None:
                source_status["macro_events"] = "error"
                warnings.append("PyYAML is not available; macro_events file was skipped.")
            else:
                try:
                    data = yaml.safe_load(MACRO_EVENTS_PATH.read_text(encoding="utf-8")) or {}
                    rows = data.get("macro_events") or []
                    if not isinstance(rows, list):
                        raise ValueError("macro_events must be a list")
                    source_status["macro_events"] = "ok"
                    for row in rows:
                        if isinstance(row, dict):
                            manual_events.append(_manual_macro_to_normalized(row))
                except Exception as exc:
                    source_status["macro_events"] = "error"
                    warnings.append(f"macro_events file parse failed: {exc}")
        except Exception as exc:
            source_status["macro_events"] = "error"
            warnings.append(f"macro_events.json parse failed: {exc}")

    auto_events: list[dict] = []
    auto_sources: dict = {}
    try:
        auto_data = fetch_all_macro_sources()
        if isinstance(auto_data, dict):
            auto_events = auto_data.get("events") if isinstance(auto_data.get("events"), list) else []
            auto_sources = auto_data.get("sources") if isinstance(auto_data.get("sources"), dict) else {}
            for source_name, info in auto_sources.items():
                if not isinstance(info, dict):
                    continue
                status = str(info.get("status") or "unknown")
                source_status[f"macro_auto_{source_name}"] = status
                for warning in info.get("warnings") or []:
                    if str(warning).strip():
                        warnings.append(f"[{source_name}] {warning}")
            for warning in auto_data.get("warnings") or []:
                text = str(warning).strip()
                if text:
                    warnings.append(text)
        else:
            warnings.append("macro auto sources returned a non-dict value.")
    except Exception as exc:
        source_status["macro_auto"] = "error"
        warnings.append(f"macro auto sources failed: {exc}")
        auto_events = []
        auto_sources = {}

    if "macro_auto" not in source_status:
        source_status["macro_auto"] = _auto_macro_source_status(auto_sources, len(auto_events))
    for source_name in ("bok_mpc", "fed_fomc", "bls_cpi"):
        source_status.setdefault(f"macro_auto_{source_name}", "missing")

    merged_macro_events = merge_manual_and_auto_events(manual_events, auto_events)
    events: list[dict] = []
    for macro_event in merged_macro_events:
        upcoming = _upcoming_from_macro_event(macro_event, start, end, today)
        if upcoming is None:
            continue
        events.append(upcoming)
    return events


def _candidate_events(today: date, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    if not CANDIDATE_REGISTRY_CSV.exists():
        source_status["candidate_registry"] = "missing"
        return []
    try:
        rows = _read_csv(CANDIDATE_REGISTRY_CSV)
        source_status["candidate_registry"] = "ok"
    except Exception as exc:
        source_status["candidate_registry"] = "error"
        warnings.append(f"candidate_registry.csv read failed: {exc}")
        return []

    events: list[dict] = []
    for row in rows:
        action = str(row.get("action") or "").strip().lower()
        risk_score = _parse_float(row.get("risk_score"))
        monitoring = str(row.get("monitoring_triggers") or "").strip()
        if action == "data_required":
            continue
        if action not in {"watchlist", "watch", "speculative_watch"} and risk_score < 70:
            continue

        code = str(row.get("code") or "").strip()
        name = str(row.get("name") or code or "Candidate").strip()
        hint = "review"
        importance = "medium"
        if risk_score >= 70:
            hint = "risk_check"
            importance = "high"

        note_parts = [
            str(row.get("monitoring_triggers") or "").strip(),
            str(row.get("key_issues") or "").strip(),
            str(row.get("risk_summary") or "").strip(),
        ]
        note = " / ".join(part for part in note_parts if part)

        title_action = action or "candidate"
        events.append(
            _event(
                event_date=today,
                title=f"{name} {title_action} review",
                category="candidate",
                importance=importance,
                source="candidate_registry",
                related_codes=[code] if code else [],
                related_names=[name] if name else [],
                related_themes=_split_list(row.get("theme")),
                action_hint=hint,
                note=note or monitoring,
                today=today,
            )
        )
    return events


def _portfolio_events(today: date, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    if not PORTFOLIO_POSITIONS_PATH.exists():
        source_status["portfolio_positions"] = "missing"
        return []
    try:
        rows = _read_csv(PORTFOLIO_POSITIONS_PATH)
        source_status["portfolio_positions"] = "ok"
    except Exception as exc:
        source_status["portfolio_positions"] = "error"
        warnings.append(f"portfolio_positions.csv read failed: {exc}")
        return []

    events: list[dict] = []
    for row in rows:
        asset_type = str(row.get("asset_type") or "").strip().lower()
        if asset_type == "cash":
            continue
        current_weight = _parse_float(row.get("current_weight_pct"))
        target_weight = _parse_float(row.get("target_weight_pct"))
        exit_trigger = str(row.get("exit_trigger") or "").strip()
        risk_level = str(row.get("risk_level") or "").strip().lower()
        needs_event = bool(exit_trigger) or current_weight > target_weight or risk_level == "high"
        if not needs_event:
            continue

        code = str(row.get("ticker") or "").strip()
        name = str(row.get("name") or code or "Position").strip()
        importance = "high" if risk_level == "high" else "medium"
        note_parts = []
        if exit_trigger:
            note_parts.append(f"exit_trigger: {exit_trigger}")
        if current_weight > target_weight:
            note_parts.append(f"current_weight_pct {current_weight:.1f} > target_weight_pct {target_weight:.1f}")

        events.append(
            _event(
                event_date=today,
                title=f"{name} portfolio risk check",
                category="portfolio",
                importance=importance,
                source="portfolio_positions",
                related_codes=[code] if code else [],
                related_names=[name] if name else [],
                related_themes=_split_list(row.get("theme")),
                action_hint="risk_check" if exit_trigger or risk_level == "high" else "review",
                note=" / ".join(note_parts),
                today=today,
            )
        )
    return events


def _sort_events(events: list[dict]) -> list[dict]:
    return sorted(
        events,
        key=lambda e: (
            str(e.get("date") or ""),
            IMPORTANCE_RANK.get(str(e.get("importance") or "medium"), 1),
            CATEGORY_RANK.get(str(e.get("category") or "manual"), 3),
            str(e.get("title") or ""),
        ),
    )


def _summary(events: list[dict]) -> dict[str, int]:
    return {
        "total_events": len(events),
        "high_importance_count": sum(1 for e in events if e.get("importance") == "high"),
        "candidate_event_count": sum(1 for e in events if e.get("category") == "candidate"),
        "portfolio_event_count": sum(1 for e in events if e.get("category") == "portfolio"),
        "macro_event_count": sum(1 for e in events if e.get("category") == "macro"),
    }


def build_upcoming_events(days_ahead: int = 30) -> dict:
    today = _today()
    safe_days = max(0, int(days_ahead or 30))
    end = today + timedelta(days=safe_days)
    warnings: list[str] = []
    source_status = {
        "macro_events": "missing",
        "candidate_registry": "missing",
        "portfolio_positions": "missing",
    }

    events: list[dict] = []
    events.extend(_macro_events(today, end, today, warnings, source_status))
    events.extend(_candidate_events(today, warnings, source_status))
    events.extend(_portfolio_events(today, warnings, source_status))
    events = _sort_events(events)

    return {
        "generated_at": _now_iso(),
        "window": {
            "start": today.isoformat(),
            "end": end.isoformat(),
            "days_ahead": safe_days,
        },
        "events": events,
        "summary": _summary(events),
        "warnings": warnings,
        "source_status": source_status,
    }


def _events_by_category(events_data: dict, category: str | None = None, high_only: bool = False) -> list[dict]:
    events = events_data.get("events") or []
    result = []
    for event in events:
        if category is not None and event.get("category") != category:
            continue
        if high_only and event.get("importance") != "high":
            continue
        result.append(event)
    return result


def _render_event_list(events: list[dict]) -> list[str]:
    if not events:
        return ["- None"]
    lines = []
    for event in events:
        names = ", ".join(event.get("related_names") or [])
        suffix = f" ({names})" if names else ""
        lines.append(
            f"- **{event.get('date', '-')}** [{event.get('importance', '-')}] "
            f"{event.get('title', '-')}{suffix} - {event.get('source', '-')}/{event.get('action_hint', '-')}"
        )
        if event.get("note"):
            lines.append(f"  - note: {event['note']}")
    return lines


def build_upcoming_events_markdown(events_data: dict) -> str:
    summary = events_data.get("summary") or {}
    window = events_data.get("window") or {}
    warnings = events_data.get("warnings") or []
    source_status = events_data.get("source_status") or {}

    lines = [
        "# Upcoming Events",
        "",
        f"- Generated at: {events_data.get('generated_at', '-')}",
        f"- Window: {window.get('start', '-')} ~ {window.get('end', '-')} ({window.get('days_ahead', '-')} days)",
        "",
        "## Summary",
        "",
        f"- total_events: {summary.get('total_events', 0)}",
        f"- high_importance_count: {summary.get('high_importance_count', 0)}",
        f"- candidate_event_count: {summary.get('candidate_event_count', 0)}",
        f"- portfolio_event_count: {summary.get('portfolio_event_count', 0)}",
        f"- macro_event_count: {summary.get('macro_event_count', 0)}",
        "",
        "## High Importance",
        "",
        *_render_event_list(_events_by_category(events_data, high_only=True)),
        "",
        "## Candidate Events",
        "",
        *_render_event_list(_events_by_category(events_data, "candidate")),
        "",
        "## Portfolio Events",
        "",
        *_render_event_list(_events_by_category(events_data, "portfolio")),
        "",
        "## Macro Events",
        "",
        *_render_event_list(_events_by_category(events_data, "macro")),
        "",
        "## Warnings",
        "",
    ]
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- None")
    lines.extend(["", "## Source Status", ""])
    if source_status:
        lines.extend(f"- {key}: {value}" for key, value in sorted(source_status.items()))
    else:
        lines.append("- None")
    lines.append("")
    return "\n".join(lines)


def write_upcoming_events(events_data: dict | None = None) -> dict:
    data = events_data or build_upcoming_events()

    try:
        UPCOMING_EVENTS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        UPCOMING_EVENTS_JSON_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"upcoming_events.json write failed: {exc}")

    try:
        UPCOMING_EVENTS_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
        UPCOMING_EVENTS_MD_PATH.write_text(
            build_upcoming_events_markdown(data),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"upcoming_events.md write failed: {exc}")

    data["summary"] = _summary(data.get("events") or [])
    return data


def load_upcoming_events() -> dict:
    if UPCOMING_EVENTS_JSON_PATH.exists():
        try:
            data = json.loads(UPCOMING_EVENTS_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return build_upcoming_events()
