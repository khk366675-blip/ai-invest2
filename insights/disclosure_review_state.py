"""User state for Disclosure Review items.

The generated news_impacts.json remains a rule-based queue. This module stores
only user-managed status in a separate JSON file.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from typing import Any

from config import DISCLOSURE_REVIEW_STATE_PATH

VALID_STATUSES = {"active", "done", "hidden", "duplicate", "low_relevance"}
STATE_FIELDS = {"status", "updated_at"}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _default_state() -> dict[str, Any]:
    return {"updated_at": None, "items": {}}


def _clean_status(value: object, default: str = "active") -> str:
    text = str(value or "").strip().lower()
    return text if text in VALID_STATUSES else default


def _clean_entry(entry: object) -> dict[str, Any]:
    if not isinstance(entry, dict):
        entry = {}
    return {
        "status": _clean_status(entry.get("status")),
        "updated_at": entry.get("updated_at") or None,
    }


def load_disclosure_review_state() -> dict[str, Any]:
    """Load user state, returning a safe empty structure on any failure."""
    try:
        if not DISCLOSURE_REVIEW_STATE_PATH.exists():
            return _default_state()
        data = json.loads(DISCLOSURE_REVIEW_STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return _default_state()
        items = data.get("items")
        if not isinstance(items, dict):
            items = {}
        return {
            "updated_at": data.get("updated_at"),
            "items": {
                str(item_id): _clean_entry(entry)
                for item_id, entry in items.items()
                if str(item_id).strip()
            },
        }
    except Exception:
        return _default_state()


def write_disclosure_review_state(state: dict) -> dict:
    """Persist user state. Exceptions are converted into a warning field."""
    safe_state = state if isinstance(state, dict) else _default_state()
    items = safe_state.get("items")
    if not isinstance(items, dict):
        items = {}
    data = {
        "updated_at": safe_state.get("updated_at") or _now_iso(),
        "items": {
            str(item_id): _clean_entry(entry)
            for item_id, entry in items.items()
            if str(item_id).strip()
        },
    }
    try:
        DISCLOSURE_REVIEW_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        DISCLOSURE_REVIEW_STATE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"disclosure_review_state write failed: {exc}")
    return data


def merge_disclosure_review_state(news_data: dict, state: dict | None = None) -> dict:
    """Merge user status fields into generated news impacts data.
    
    Items with status done/hidden/duplicate/low_relevance are marked but not removed.
    Frontend will filter them from default queues.
    """
    data = copy.deepcopy(news_data) if isinstance(news_data, dict) else {}
    state_data = state if isinstance(state, dict) else load_disclosure_review_state()
    state_items = state_data.get("items") if isinstance(state_data.get("items"), dict) else {}
    impacts = data.get("impacts") if isinstance(data.get("impacts"), list) else []

    active_count = 0
    done_count = 0
    hidden_count = 0
    duplicate_count = 0
    low_relevance_count = 0
    merged_impacts = []

    for item in impacts:
        if not isinstance(item, dict):
            continue
        merged = copy.deepcopy(item)
        item_id = str(merged.get("id") or "").strip()
        user_state = _clean_entry(state_items.get(item_id)) if item_id in state_items else {}
        status = _clean_status(user_state.get("status") if user_state else "active")

        merged["review_status"] = status
        merged["review_updated_at"] = user_state.get("updated_at") if user_state else None

        if status == "done":
            done_count += 1
        elif status == "hidden":
            hidden_count += 1
        elif status == "duplicate":
            duplicate_count += 1
        elif status == "low_relevance":
            low_relevance_count += 1
        else:
            active_count += 1
        merged_impacts.append(merged)

    data["impacts"] = merged_impacts
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    summary.update({
        "active_count": active_count,
        "done_count": done_count,
        "hidden_count": hidden_count,
        "duplicate_count": duplicate_count,
        "low_relevance_count": low_relevance_count,
    })
    data["summary"] = summary
    return data


def update_disclosure_item_state(item_id: str, updates: dict) -> dict:
    """Apply allowed state updates for one disclosure item and return full state."""
    safe_id = str(item_id or "").strip()
    if not safe_id:
        state = load_disclosure_review_state()
        state.setdefault("warnings", []).append("item_id is required")
        state["ok"] = False
        return state

    state = load_disclosure_review_state()
    items = state.setdefault("items", {})
    current = _clean_entry(items.get(safe_id))
    updates = updates if isinstance(updates, dict) else {}

    if "status" in updates:
        status = str(updates.get("status") or "").strip().lower()
        if status in VALID_STATUSES:
            current["status"] = status

    current["updated_at"] = _now_iso()
    items[safe_id] = current
    state["updated_at"] = current["updated_at"]
    return write_disclosure_review_state(state)


def clear_missing_disclosure_state(valid_item_ids: set[str]) -> dict:
    """Remove state rows whose item id is no longer present in the impacts."""
    valid_ids = {str(item_id) for item_id in valid_item_ids}
    state = load_disclosure_review_state()
    items = state.get("items") if isinstance(state.get("items"), dict) else {}
    state["items"] = {
        item_id: entry
        for item_id, entry in items.items()
        if item_id in valid_ids
    }
    state["updated_at"] = _now_iso()
    return write_disclosure_review_state(state)
