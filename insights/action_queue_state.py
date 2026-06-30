"""User state for Action Queue items.

The generated action_queue.json remains a rule-based queue. This module stores
only user-managed status and notes in a separate JSON file.
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime
from typing import Any

from config import ACTION_QUEUE_STATE_PATH

VALID_STATUSES = {"open", "done", "snoozed"}
STATE_FIELDS = {"status", "user_note", "snoozed_until"}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _default_state() -> dict[str, Any]:
    return {"updated_at": None, "items": {}}


def _clean_status(value: object, default: str = "open") -> str:
    text = str(value or "").strip().lower()
    return text if text in VALID_STATUSES else default


def _clean_entry(entry: object) -> dict[str, Any]:
    if not isinstance(entry, dict):
        entry = {}
    return {
        "status": _clean_status(entry.get("status")),
        "user_note": str(entry.get("user_note") or ""),
        "snoozed_until": entry.get("snoozed_until") or None,
        "updated_at": entry.get("updated_at") or None,
    }


def _is_snooze_expired(snoozed_until: str | None) -> bool:
    """snoozed_until이 오늘 또는 그 이전이면 True (만료).

    None 또는 날짜 파싱 실패 → False (safe fallback, snoozed 유지).
    """
    if not snoozed_until:
        return False
    try:
        snooze_date = date.fromisoformat(str(snoozed_until).strip()[:10])
        return snooze_date <= date.today()
    except Exception:
        return False


def load_action_queue_state() -> dict[str, Any]:
    """Load user state, returning a safe empty structure on any failure."""
    try:
        if not ACTION_QUEUE_STATE_PATH.exists():
            return _default_state()
        data = json.loads(ACTION_QUEUE_STATE_PATH.read_text(encoding="utf-8"))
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


def write_action_queue_state(state: dict) -> dict:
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
        ACTION_QUEUE_STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        ACTION_QUEUE_STATE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"action_queue_state write failed: {exc}")
    return data


def merge_action_queue_state(queue_data: dict, state: dict | None = None) -> dict:
    """Merge user status/note fields into generated queue data.

    snoozed_until <= today 인 항목은 status를 open으로 자동 복귀시킨다.
    done 상태와 user_note는 절대 변경하지 않는다.
    """
    data = copy.deepcopy(queue_data) if isinstance(queue_data, dict) else {}
    state_data = state if isinstance(state, dict) else load_action_queue_state()
    state_items = state_data.get("items") if isinstance(state_data.get("items"), dict) else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []

    open_count = 0
    done_count = 0
    snoozed_count = 0
    expired_snooze_count = 0
    merged_items = []

    for item in items:
        if not isinstance(item, dict):
            continue
        merged = copy.deepcopy(item)
        item_id = str(merged.get("id") or "").strip()
        user_state = _clean_entry(state_items.get(item_id)) if item_id in state_items else {}
        status = _clean_status(user_state.get("status") if user_state else merged.get("status"))
        snoozed_until = user_state.get("snoozed_until") if user_state else None

        # snoozed_until 만료 시 open 복귀 (done은 건드리지 않음)
        if status == "snoozed" and _is_snooze_expired(snoozed_until):
            status = "open"
            expired_snooze_count += 1

        merged["status"] = status
        merged["user_note"] = str(user_state.get("user_note") or "") if user_state else ""
        merged["snoozed_until"] = snoozed_until
        merged["state_updated_at"] = user_state.get("updated_at") if user_state else None

        if status == "done":
            done_count += 1
        elif status == "snoozed":
            snoozed_count += 1
        else:
            open_count += 1
        merged_items.append(merged)

    data["items"] = merged_items
    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    summary.update({
        "open_count": open_count,
        "done_count": done_count,
        "snoozed_count": snoozed_count,
        "expired_snooze_count": expired_snooze_count,
    })
    data["summary"] = summary
    if expired_snooze_count > 0:
        data.setdefault("warnings", []).append(
            f"{expired_snooze_count} snoozed item(s) expired and are shown as open"
        )
    return data


def update_action_item_state(item_id: str, updates: dict) -> dict:
    """Apply allowed state updates for one action item and return full state."""
    safe_id = str(item_id or "").strip()
    if not safe_id:
        state = load_action_queue_state()
        state.setdefault("warnings", []).append("item_id is required")
        state["ok"] = False
        return state

    state = load_action_queue_state()
    items = state.setdefault("items", {})
    current = _clean_entry(items.get(safe_id))
    updates = updates if isinstance(updates, dict) else {}

    if "status" in updates:
        status = str(updates.get("status") or "").strip().lower()
        if status in VALID_STATUSES:
            current["status"] = status

    if "user_note" in updates:
        current["user_note"] = str(updates.get("user_note") or "")

    if "snoozed_until" in updates:
        current["snoozed_until"] = updates.get("snoozed_until") or None
    elif current["status"] == "snoozed":
        current["snoozed_until"] = current.get("snoozed_until") or None

    current["updated_at"] = _now_iso()
    items[safe_id] = current
    state["updated_at"] = current["updated_at"]
    return write_action_queue_state(state)


def clear_missing_action_state(valid_item_ids: set[str]) -> dict:
    """Remove state rows whose item id is no longer present in the queue."""
    valid_ids = {str(item_id) for item_id in valid_item_ids}
    state = load_action_queue_state()
    items = state.get("items") if isinstance(state.get("items"), dict) else {}
    state["items"] = {
        item_id: entry
        for item_id, entry in items.items()
        if item_id in valid_ids
    }
    state["updated_at"] = _now_iso()
    return write_action_queue_state(state)
