"""Action Queue builder.

The queue is a local, rule-based checklist for review tasks. It reads only
local generated/config files: candidate_registry.csv, portfolio_positions.csv,
upcoming_events.json, market_snapshot.json, and news_impacts.json. It does not
call LLMs, external APIs, broker APIs, or stock_database.db.
"""

from __future__ import annotations

import csv
from copy import deepcopy
import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from config import (
    ACTION_QUEUE_JSON_PATH,
    ACTION_QUEUE_MD_PATH,
    CANDIDATE_REGISTRY_CSV,
    FACTSHEETS_PATH,
    MARKET_SNAPSHOT_JSON_PATH,
    NEWS_IMPACTS_JSON_PATH,
    PORTFOLIO_NOTES_PATH,
    PORTFOLIO_POSITIONS_PATH,
    UPCOMING_EVENTS_JSON_PATH,
)
from insights.action_queue_state import merge_action_queue_state

PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}
TYPE_RANK = {
    "risk_check": 0,
    "pipeline_required": 1,
    "data_required": 2,
    "ai_enrichment_available": 3,
    "debate_rerun": 4,
    "portfolio_update": 5,
    "monitoring": 6,
    "review": 7,
    "other": 8,
}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _today_iso() -> str:
    return date.today().isoformat()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _clean_match_text(value: object) -> str:
    return str(value or "").strip().lower()


def _build_factsheet_index(path: Path) -> dict[str, Any]:
    """Build a small reusable index of factsheet markdown files."""
    try:
        if not path.exists():
            return {"status": "missing_path", "files": []}
        files = []
        for md_path in path.rglob("*.md"):
            if not md_path.is_file():
                continue
            files.append({
                "path": md_path,
                "filename": md_path.name.lower(),
                "stem": md_path.stem.lower(),
                "preview": None,
            })
        return {"status": "ok", "files": files}
    except Exception as exc:
        return {"status": "error", "files": [], "warning": f"factsheet index failed: {exc}"}


def _build_debate_note_index(path: Path) -> dict[str, Any]:
    """Build a reusable index of debate note markdown files."""
    data = _build_factsheet_index(path)
    if data.get("status") == "error":
        data["warning"] = str(data.get("warning") or "").replace("factsheet", "debate note")
    return data


def _read_factsheet_preview(entry: dict[str, Any]) -> str:
    if entry.get("preview") is not None:
        return str(entry.get("preview") or "")
    md_path = entry.get("path")
    try:
        if isinstance(md_path, Path):
            entry["preview"] = md_path.read_text(encoding="utf-8", errors="ignore")[:4000].lower()
        else:
            entry["preview"] = ""
    except Exception:
        entry["preview"] = ""
    return str(entry.get("preview") or "")


def _get_factsheet_type(factsheet_path: Path | None) -> str | None:
    """Read factsheet frontmatter to determine type (basic/enriched).
    
    Returns:
        "basic" if factsheet_type: basic in frontmatter
        "enriched" if factsheet_type: enriched in frontmatter
        "enriched" if AI enrichment metadata indicates completion
        None if file doesn't exist, can't be read, or no usable metadata exists
    """
    if factsheet_path is None or not isinstance(factsheet_path, Path):
        return None
    try:
        from stock_db.ai_enrichment import get_factsheet_enrichment_state

        state = get_factsheet_enrichment_state(factsheet_path)
        if state.get("is_enriched"):
            return "enriched"
        factsheet_type = str(state.get("factsheet_type") or "").strip().lower()
        if factsheet_type == "basic":
            return "basic"
        return None
    except Exception:
        return None


def _resolve_factsheet_for_stock(stock_name: str) -> tuple[bool, str | None]:
    """Resolve factsheet existence and type from filesystem (single source of truth).
    
    AQ-CLEANUP-5: This function checks FACTSHEETS_PATH directly, ignoring registry columns.
    Registry factsheet_path/factsheet_type columns can become stale after factsheet generation.
    
    Args:
        stock_name: Stock name to look for (e.g., "삼성전자")
    
    Returns:
        (exists, type) tuple where:
        - exists: True if factsheet file exists
        - type: "enriched" / "basic" / None (for legacy files without factsheet_type field)
    """
    try:
        factsheet_path = FACTSHEETS_PATH / f"{stock_name}.md"
        if not factsheet_path.exists():
            return False, None
        ftype = _get_factsheet_type(factsheet_path)
        return True, ftype
    except Exception:
        return False, None


def _find_factsheet(index: dict[str, Any] | None, code: str = "", name: str = "") -> Path | None:
    if not isinstance(index, dict) or index.get("status") != "ok":
        return None
    files = index.get("files") if isinstance(index.get("files"), list) else []
    code_text = _clean_match_text(code)
    name_text = _clean_match_text(name)

    if code_text:
        for entry in files:
            if code_text in str(entry.get("filename") or ""):
                return entry.get("path") if isinstance(entry.get("path"), Path) else None
    if name_text:
        for entry in files:
            if name_text in str(entry.get("stem") or ""):
                return entry.get("path") if isinstance(entry.get("path"), Path) else None

    for entry in files:
        preview = _read_factsheet_preview(entry)
        if code_text and code_text in preview:
            return entry.get("path") if isinstance(entry.get("path"), Path) else None
        if name_text and name_text in preview:
            return entry.get("path") if isinstance(entry.get("path"), Path) else None
    return None


def _display_path(path: Path) -> str:
    try:
        return str(path)
    except Exception:
        return ""


def _parse_float(value: object) -> float | None:
    text = str(value or "").replace("%", "").replace(",", "").strip()
    if not text or text.lower() in {"null", "none", "nan"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _is_missing(value: object) -> bool:
    text = str(value or "").strip().lower()
    return text in {"", "null", "none", "nan", "n/a", "-"}


def _item(
    *,
    item_type: str,
    priority: str,
    source: str,
    title: str,
    reason: str = "",
    action_hint: str = "",
    code: str = "",
    name: str = "",
    related_event_date: str | None = None,
    due_date: str | None = None,
    related_filings: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    safe_type = item_type if item_type in TYPE_RANK else "other"
    safe_priority = priority if priority in PRIORITY_RANK else "medium"
    raw_id = "|".join([safe_type, source, code, name, title, related_event_date or "", due_date or ""])
    digest = hashlib.sha1(raw_id.encode("utf-8")).hexdigest()[:12]
    return {
        "id": f"aq_{digest}",
        "type": safe_type,
        "priority": safe_priority,
        "status": "open",
        "source": source,
        "code": code,
        "name": name,
        "title": title,
        "reason": reason,
        "action_hint": action_hint or safe_type,
        "related_event_date": related_event_date,
        "due_date": due_date,
        "related_filings": related_filings or [],
        "metadata": metadata or {},
    }


def _dedupe(items: list[dict]) -> list[dict]:
    """Deduplicate action queue items.
    
    Merging rules:
    1. Exact match (type, code, title) → merge
    2. Same (type, code) → merge
    3. Cross-type: data_required + pipeline_required for same code → keep pipeline_required only
    """
    result: list[dict] = []
    exact_index: dict[tuple[str, str, str], int] = {}
    code_type_index: dict[tuple[str, str], int] = {}
    code_only_index: dict[str, int] = {}  # For cross-type dedup
    
    for item in items:
        item_type = str(item.get("type") or "")
        code = str(item.get("code") or "")
        title = str(item.get("title") or "")
        exact_key = (item_type, code, title)
        code_type_key = (item_type, code)

        # Rule 1: Exact match
        merge_index = exact_index.get(exact_key)
        
        # Rule 2: Same type + code
        if merge_index is None and code:
            merge_index = code_type_index.get(code_type_key)
        
        # Rule 3: Cross-type dedup (data_required + pipeline_required)
        if merge_index is None and code and item_type in ("data_required", "pipeline_required"):
            existing_index = code_only_index.get(code)
            if existing_index is not None:
                existing_type = str(result[existing_index].get("type") or "")
                # If existing is pipeline_required or data_required, merge
                if existing_type in ("data_required", "pipeline_required"):
                    # Keep pipeline_required, discard data_required
                    if item_type == "pipeline_required" and existing_type == "data_required":
                        # Replace existing data_required with incoming pipeline_required
                        result[existing_index] = _merge_duplicate_item(item, result[existing_index])
                        exact_index[exact_key] = existing_index
                        code_type_index[code_type_key] = existing_index
                        continue
                    elif item_type == "data_required" and existing_type == "pipeline_required":
                        # Keep existing pipeline_required, discard incoming data_required
                        result[existing_index] = _merge_duplicate_item(result[existing_index], item)
                        continue
                    else:
                        # Both same type, merge normally
                        merge_index = existing_index
        
        if merge_index is not None:
            result[merge_index] = _merge_duplicate_item(result[merge_index], item)
            exact_index[exact_key] = merge_index
            continue

        # Add new item
        exact_index[exact_key] = len(result)
        if code:
            code_type_index[code_type_key] = len(result)
            if item_type in ("data_required", "pipeline_required"):
                code_only_index[code] = len(result)
        result.append(item)
    return result


def _merge_duplicate_item(existing: dict, incoming: dict) -> dict:
    merged = dict(existing)
    if PRIORITY_RANK.get(str(incoming.get("priority") or "medium"), 1) < PRIORITY_RANK.get(
        str(merged.get("priority") or "medium"), 1
    ):
        merged["priority"] = incoming.get("priority")

    existing_reason = str(merged.get("reason") or "").strip()
    incoming_reason = str(incoming.get("reason") or "").strip()
    if incoming_reason and incoming_reason not in existing_reason:
        merged["reason"] = _reason(existing_reason, incoming_reason)

    sources = []
    for source in [merged.get("source"), incoming.get("source")]:
        for part in str(source or "").split("+"):
            clean = part.strip()
            if clean and clean not in sources:
                sources.append(clean)
    if sources:
        merged["source"] = "+".join(sources)

    related_filings = []
    seen_filings: set[tuple[str, str, str]] = set()
    for source_item in (merged, incoming):
        for filing in source_item.get("related_filings") or []:
            if not isinstance(filing, dict):
                continue
            key = (
                str(filing.get("url") or "").strip(),
                str(filing.get("title") or "").strip(),
                str(filing.get("date") or "").strip(),
            )
            if key in seen_filings:
                continue
            seen_filings.add(key)
            related_filings.append(filing)
    if related_filings:
        merged["related_filings"] = related_filings

    metadata = {}
    if isinstance(merged.get("metadata"), dict):
        metadata.update(merged["metadata"])
    if isinstance(incoming.get("metadata"), dict):
        metadata.update(incoming["metadata"])
    if sources:
        metadata["merged_sources"] = sources
    if related_filings:
        metadata["related_filings"] = related_filings
    merged["metadata"] = metadata
    return merged


def _sort_items(items: list[dict]) -> list[dict]:
    far_future = "9999-12-31"
    return sorted(
        items,
        key=lambda item: (
            PRIORITY_RANK.get(str(item.get("priority") or "medium"), 1),
            str(item.get("due_date") or far_future),
            TYPE_RANK.get(str(item.get("type") or "other"), 7),
            str(item.get("title") or ""),
        ),
    )


def _filter_completed_ai_enrichment_items(items: list[dict]) -> list[dict]:
    """Hide stale AI-enrichment tasks when the factsheet is already enriched."""
    factsheet_index = _build_factsheet_index(FACTSHEETS_PATH)
    result: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("type") or "") != "ai_enrichment_available":
            result.append(item)
            continue
        factsheet_match = _find_factsheet(
            factsheet_index,
            code=str(item.get("code") or ""),
            name=str(item.get("name") or ""),
        )
        if _get_factsheet_type(factsheet_match) == "enriched":
            continue
        result.append(item)
    return result


def _normalize_deprecated_data_required_items(items: list[dict]) -> list[dict]:
    """Remove deprecated data_required tasks from the user-facing queue.

    data_required used to mean both "no factsheet exists" and "a free/basic
    factsheet can be AI-enriched". Keep those workflows, but express them as
    pipeline_required or ai_enrichment_available so Dashboard and Action Queue
    stay synchronized.
    """
    factsheet_index = _build_factsheet_index(FACTSHEETS_PATH)
    result: list[dict] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        if str(item.get("type") or "") != "data_required":
            result.append(item)
            continue

        normalized = dict(item)
        metadata = normalized.get("metadata") if isinstance(normalized.get("metadata"), dict) else {}
        metadata = dict(metadata)
        code = str(normalized.get("code") or "").strip()
        name = str(normalized.get("name") or code or "종목 식별 필요").strip()
        factsheet_match = _find_factsheet(factsheet_index, code=code, name=name)
        factsheet_type = _get_factsheet_type(factsheet_match) if factsheet_match else None

        if factsheet_type == "enriched":
            continue

        if factsheet_match is not None:
            normalized["type"] = "ai_enrichment_available"
            normalized["priority"] = "low"
            normalized["action_hint"] = "ai_enrichment"
            normalized["title"] = f"{name} AI 보강 가능"
            normalized["reason"] = "Basic Factsheet가 존재합니다. AI 보강을 통해 심층 분석을 추가할 수 있습니다."
            metadata["factsheet_type"] = factsheet_type or "basic"
            metadata["factsheet_path"] = _display_path(factsheet_match)
        else:
            normalized["type"] = "pipeline_required"
            normalized["priority"] = "high"
            normalized["action_hint"] = "pipeline_required"
            normalized["title"] = f"{name} 기초자료 생성 필요"
            metadata["pipeline_status"] = "not_found"
            metadata["factsheet_type"] = None

        normalized["metadata"] = metadata
        result.append(normalized)

    return result


def _filter_optional_debate_items(items: list[dict]) -> list[dict]:
    """Drop legacy automatic Debate tasks.

    Debate v2 is an optional premium deep-review feature. Missing or stale
    debate notes must not create Action Queue work.
    """
    result: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("type") or "").strip()
        action_hint = str(item.get("action_hint") or "").strip()
        if item_type == "debate_rerun" or action_hint == "debate_rerun":
            continue
        result.append(item)
    return result


def _reason(*values: object) -> str:
    return " / ".join(str(value).strip() for value in values if str(value or "").strip())


def _candidate_items(path: Path, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    if not path.exists():
        source_status["candidate_registry"] = "missing"
        return []
    try:
        rows = _read_csv(path)
        source_status["candidate_registry"] = "ok"
    except Exception as exc:
        source_status["candidate_registry"] = "error"
        warnings.append(f"candidate_registry read failed: {exc}")
        return []

    items: list[dict] = []
    for row in rows:
        code = str(row.get("code") or "").strip()
        name = str(row.get("name") or code or "Candidate").strip()
        action = str(row.get("action") or "").strip().lower()
        conviction = str(row.get("conviction") or "").strip().lower()
        risk_score = _parse_float(row.get("risk_score")) or 0.0
        base_reason = _reason(row.get("key_issues"), row.get("monitoring_triggers"), row.get("risk_summary"))

        # AQ-CLEANUP-1: Remove data_required item creation from candidate_registry.
        # These candidates are already handled by news_impacts → what_to_watch → _news_impact_items.
        # Creating items here causes duplicates.
        # if action == "data_required":
        #     items.append(_item(...))

        if action == "watchlist":
            items.append(_item(
                item_type="review",
                priority="high" if conviction == "high" else "medium",
                source="candidate_registry",
                code=code,
                name=name,
                title=f"{name} 관찰 후보 재검토",
                reason=base_reason,
                action_hint="review",
                metadata={"action": action, "conviction": conviction},
            ))

        if action == "include" and _is_missing(row.get("quality_score")):
            items.append(_item(
                item_type="data_required",
                priority="high",
                source="candidate_registry",
                code=code,
                name=name,
                title=f"{name} 편입 후보 품질점수 확인 필요",
                reason=base_reason or "quality_score is missing",
                action_hint="quality_check",
                metadata={"action": action},
            ))

        if risk_score >= 70:
            items.append(_item(
                item_type="risk_check",
                priority="high",
                source="candidate_registry",
                code=code,
                name=name,
                title=f"{name} 고위험 후보 점검",
                reason=base_reason or f"risk_score={risk_score:g}",
                action_hint="risk_check",
                metadata={"risk_score": risk_score},
            ))

        if not _is_missing(row.get("monitoring_triggers")):
            items.append(_item(
                item_type="monitoring",
                priority="medium",
                source="candidate_registry",
                code=code,
                name=name,
                title=f"{name} 모니터링 조건 확인",
                reason=str(row.get("monitoring_triggers") or "").strip(),
                action_hint="monitoring",
                metadata={"action": action},
            ))

    return items


def _portfolio_items(path: Path, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    if not path.exists():
        source_status["portfolio_positions"] = "missing"
        return []
    try:
        rows = _read_csv(path)
        source_status["portfolio_positions"] = "ok"
    except Exception as exc:
        source_status["portfolio_positions"] = "error"
        warnings.append(f"portfolio_positions read failed: {exc}")
        return []

    items: list[dict] = []
    for row in rows:
        if str(row.get("asset_type") or "").strip().lower() == "cash":
            continue
        code = str(row.get("ticker") or "").strip()
        name = str(row.get("name") or code or "Position").strip()
        current_weight = _parse_float(row.get("current_weight_pct")) or 0.0
        target_weight = _parse_float(row.get("target_weight_pct")) or 0.0
        risk_level = str(row.get("risk_level") or "").strip().lower()
        exit_trigger = str(row.get("exit_trigger") or "").strip()

        if exit_trigger:
            items.append(_item(
                item_type="risk_check",
                priority="high" if risk_level == "high" else "medium",
                source="portfolio_positions",
                code=code,
                name=name,
                title=f"{name} exit trigger 점검",
                reason=exit_trigger,
                action_hint="risk_check",
                metadata={"risk_level": risk_level},
            ))

        if current_weight > target_weight and target_weight > 0:
            items.append(_item(
                item_type="review",
                priority="medium",
                source="portfolio_positions",
                code=code,
                name=name,
                title=f"{name} 목표비중 초과 점검",
                reason=f"current_weight_pct {current_weight:.1f} > target_weight_pct {target_weight:.1f}",
                action_hint="rebalance_review",
                metadata={"current_weight_pct": current_weight, "target_weight_pct": target_weight},
            ))

        if risk_level == "high":
            items.append(_item(
                item_type="risk_check",
                priority="high",
                source="portfolio_positions",
                code=code,
                name=name,
                title=f"{name} 고위험 보유종목 점검",
                reason="risk_level=high",
                action_hint="risk_check",
                metadata={"risk_level": risk_level},
            ))

    return items


def _upcoming_event_items(path: Path, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    """Build action queue items from upcoming events.
    
    AQ-CLEANUP-2: Apply factsheet checks to candidate events to avoid duplicates
    and dismiss enriched factsheet stocks.
    """
    if not path.exists():
        source_status["upcoming_events"] = "missing"
        return []
    try:
        data = _read_json(path)
        events = data.get("events") or []
        if not isinstance(events, list):
            raise ValueError("events must be a list")
        source_status["upcoming_events"] = "ok"
    except Exception as exc:
        source_status["upcoming_events"] = "error"
        warnings.append(f"upcoming_events read failed: {exc}")
        return []

    # AQ-CLEANUP-5: Use filesystem as single source of truth for factsheet existence
    # Registry factsheet_path/factsheet_type columns can become stale after factsheet generation
    # No longer read from candidate_registry - check FACTSHEETS_PATH directly instead

    items: list[dict] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        
        category = str(event.get("category") or "").strip().lower()
        source = str(event.get("source") or "").strip().lower()
        importance = str(event.get("importance") or "").strip().lower()
        hint = str(event.get("action_hint") or "review").strip()
        
        # AQ-CLEANUP-2 Task 4.5: Filter out market_snapshot items
        # These should not appear in Action Queue - they belong in Dashboard data health section
        if source == "market_snapshot" or category == "market_data":
            continue
        
        # Filter out macro events - they belong in Upcoming Events section only
        if category == "macro":
            continue
        
        item_type = ""
        if hint in {"pipeline_required", "risk_check"}:
            item_type = hint
        elif importance == "high":
            item_type = "monitoring"
        if not item_type:
            continue

        names = event.get("related_names") if isinstance(event.get("related_names"), list) else []
        codes = event.get("related_codes") if isinstance(event.get("related_codes"), list) else []
        code = str(codes[0]).strip() if codes else ""
        name = str(names[0]).strip() if names else ""
        
        # AQ-CLEANUP-5: Apply filesystem-first factsheet checks for candidate events
        if category == "candidate" and name:
            fs_exists, fs_type = _resolve_factsheet_for_stock(name)
            
            # Case 1: Enriched factsheet → dismiss (don't create item)
            if fs_type == "enriched":
                continue
            
            # Case 2: Basic factsheet → create ai_enrichment_available instead
            if fs_type == "basic":
                item_type = "ai_enrichment_available"
                hint = "ai_enrichment"
                # Override title to remove raw enum
                title = f"{name} AI 보강 가능"
            # Case 3: Legacy factsheet (no type field) → treat as basic (conservative)
            elif fs_exists and fs_type is None:
                item_type = "ai_enrichment_available"
                hint = "ai_enrichment"
                title = f"{name} AI 보강 가능"
            else:
                # Case 4: No factsheet → use original logic but clean up title
                title = str(event.get("title") or "Upcoming event").strip()
                # Remove raw enum from title if present
                if "data_required review" in title:
                    title = f"{name} 기초자료 생성 필요"
                elif "pipeline_required" in title:
                    title = f"{name} 분석 자료 생성 필요"
        else:
            # Non-candidate events: use original title
            title = str(event.get("title") or "Upcoming event").strip()
        
        items.append(_item(
            item_type=item_type,
            priority="high" if category == "candidate" and fs_type == "basic" else "low" if item_type == "ai_enrichment_available" else "high",
            source="upcoming_events",
            code=code,
            name=name,
            title=title,
            reason=str(event.get("note") or "").strip(),
            action_hint=hint,
            related_event_date=str(event.get("date") or "").strip() or None,
            due_date=str(event.get("date") or "").strip() or None,
            metadata={"category": category, "importance": importance},
        ))
    return items
    return items


def _market_snapshot_items(path: Path, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    """Build action queue items from market snapshot.
    
    AQ-CLEANUP-2 Task 4.5: Market Snapshot warnings should NOT appear in Action Queue.
    They belong in Dashboard data health section only.
    Only create items for actionable market regime changes (risk_off, overheated).
    """
    if not path.exists():
        source_status["market_snapshot"] = "missing"
        return []
    try:
        data = _read_json(path)
        source_status["market_snapshot"] = "ok"
    except Exception as exc:
        source_status["market_snapshot"] = "error"
        warnings.append(f"market_snapshot read failed: {exc}")
        return []

    items: list[dict] = []
    market_regime = str(data.get("market_regime") or "").strip()
    risk_label = str(data.get("risk_label") or "").strip()
    # snapshot_warnings are intentionally NOT converted to queue items
    # They are displayed in Dashboard data health section instead

    if market_regime == "risk_off":
        items.append(_item(
            item_type="portfolio_update",
            priority="high",
            source="market_snapshot",
            title="Risk-Off 시장: 포트폴리오 리스크 점검",
            reason="market_regime=risk_off",
            action_hint="portfolio_update_auto",
        ))

    if risk_label == "Overheated":
        items.append(_item(
            item_type="risk_check",
            priority="high",
            source="market_snapshot",
            title="시장 과열 가능성 점검",
            reason="risk_label=Overheated",
            action_hint="risk_check",
        ))

    # AQ-CLEANUP-2: Removed "Market Snapshot 경고 확인" item creation
    # Market data quality issues should be shown in Dashboard, not Action Queue
    
    return items


def _news_impact_items(path: Path, warnings: list[str], source_status: dict[str, str]) -> list[dict]:
    if not path.exists():
        source_status["news_impacts"] = "missing"
        return []
    try:
        data = _read_json(path)
        watch_items = data.get("what_to_watch") or []
        if not isinstance(watch_items, list):
            raise ValueError("what_to_watch must be a list")
        source_status["news_impacts"] = "ok"
    except Exception as exc:
        source_status["news_impacts"] = "error"
        warnings.append(f"news_impacts read failed: {exc}")
        return []

    factsheet_index = _build_factsheet_index(FACTSHEETS_PATH)
    if factsheet_index.get("status") == "error" and factsheet_index.get("warning"):
        warnings.append(str(factsheet_index["warning"]))
    items: list[dict] = []
    for watch in watch_items:
        if not isinstance(watch, dict):
            continue
        queue_item = _news_impact_watch_item(
            watch,
            factsheet_index=factsheet_index,
        )
        if queue_item:
            items.append(queue_item)
    return items


def _should_create_news_impact_review(watch: dict[str, Any]) -> bool:
    status = str(watch.get("status") or "").strip().lower()
    source = str(watch.get("source") or "").strip().lower()
    reason = str(watch.get("reason") or "").strip().lower()
    warnings = watch.get("warnings") if isinstance(watch.get("warnings"), list) else []
    warning_text = " ".join(str(warning or "").strip().lower() for warning in warnings)
    max_impact_score = _parse_float(watch.get("max_impact_score")) or 0.0

    if status in {"portfolio_holding", "data_required"}:
        return True
    if max_impact_score >= 65:
        return True
    if "candidate_registry" in source or "portfolio_positions" in source:
        return True
    if "dart risk filing" in reason or "dart risk filing" in warning_text:
        return True
    return False


def _news_impact_watch_item(
    watch: dict[str, Any],
    *,
    factsheet_index: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    next_action = str(watch.get("next_action") or "").strip().lower()
    status = str(watch.get("status") or "").strip().lower()
    if not next_action or next_action == "none":
        if status != "data_required":
            return None
        next_action = "data_required"

    item_type = ""
    priority = "medium"
    action_hint = next_action
    code = str(watch.get("code") or "").strip()
    name = str(watch.get("name") or code or "Watch item").strip()
    source = str(watch.get("source") or "").strip().lower()
    is_radar = source == "radar_outputs"

    # Always check factsheet for ALL candidates to enable proper dismissal logic.
    # Previously this was conditional on (is_radar or next_action == "pipeline_required"),
    # but that caused enriched factsheet stocks with next_action=risk_check to not be dismissed.
    factsheet_match = _find_factsheet(factsheet_index, code=code, name=name)
    
    # Check factsheet type (basic/enriched/None)
    factsheet_type = _get_factsheet_type(factsheet_match) if factsheet_match else None
    
    # AQ-CLEANUP-1 + AQ-CLEANUP-3b: Handle three factsheet cases
    # Case 1: Enriched factsheet exists → dismiss ALL items (analysis complete)
    # Updated: 2026-05-11 - Complete dismissal for all enriched factsheet stocks
    if factsheet_type == "enriched":
        # Enriched factsheet means analysis is complete. No queue items needed.
        # Risk analysis is already included in the enriched factsheet.
        return None
    
    # Case 2: Non-enriched factsheet exists → create ai_enrichment_available.
    # Some existing free factsheets were created before factsheet_type metadata was
    # standardized. Treat those legacy/unknown files as basic for queue purposes.
    if factsheet_match is not None:
        original_next_action = str(watch.get("next_action") or "").strip().lower()
        # risk_check keeps its own lane
        if original_next_action == "risk_check":
            pass  # Continue to risk_check handling below
        # data_required and pipeline_required → ai_enrichment_available
        elif original_next_action in ("data_required", "pipeline_required", "review", "none", ""):
            item_type = "ai_enrichment_available"
            priority = "low"
            action_hint = "ai_enrichment"
            title = f"{name} AI 보강 가능"
            factsheet_type = factsheet_type or "basic"
        else:
            # Other types keep their original behavior
            pass

    # Case 3: No factsheet → pipeline_required (existing logic)
    # Radar candidates without a factsheet must surface as pipeline_required,
    # but only when the original intent was review/none.  data_required and
    # risk_check should keep their own lanes.
    if factsheet_type is None and is_radar and next_action in ("review", "none", ""):
        next_action = "pipeline_required"
        status = "pipeline_required"

    # Continue with existing type assignment if not already set by factsheet_type logic
    if not item_type:
        if status == "data_required" or next_action == "data_required":
            item_type = "data_required"
            priority = "high"
            action_hint = "pipeline_required"
            title = f"{name} 데이터 보강 필요"
        elif next_action == "pipeline_required" and factsheet_match is not None:
            item_type = "review"
            priority = "medium"
            action_hint = "review"
            title = f"{name} factsheet 검토 필요"
        elif next_action == "pipeline_required":
            item_type = "pipeline_required"
            priority = "high"
            action_hint = "pipeline_required"
            title = f"{name} 분석 자료 생성 필요"
        elif next_action == "risk_check":
            item_type = "risk_check"
            priority = "high"
            action_hint = "risk_check"
            title = f"{name} 리스크 점검 필요"
        elif next_action == "review":
            if is_radar and factsheet_match is not None:
                # Radar candidates with an existing factsheet surface as review
                # regardless of max_impact_score, so the user knows to check it.
                item_type = "review"
                priority = "medium"
                action_hint = "review"
                title = f"{name} factsheet 검토 필요"
            elif not _should_create_news_impact_review(watch):
                return None
            else:
                item_type = "review"
                priority = "medium"
                action_hint = "review"
                title = f"{name} 후보 재검토"
        elif next_action == "monitoring":
            item_type = "monitoring"
            priority = "medium"
            action_hint = "monitoring"
            title = f"{name} 모니터링 필요"
        else:
            return None

    risk_score = _parse_float(watch.get("risk_score"))
    if risk_score is not None and risk_score >= 70:
        priority = "high"
    if status == "pipeline_required" and item_type == "pipeline_required":
        priority = "high"
    if status == "portfolio_holding" and priority not in {"high", "medium"}:
        priority = "medium"

    metadata = {
        "watch_status": watch.get("status"),
        "watch_source": watch.get("source"),
        "theme": watch.get("theme"),
        "action": watch.get("action"),
        "conviction": watch.get("conviction"),
        "quality_score": watch.get("quality_score"),
        "investment_score": watch.get("investment_score"),
        "risk_score": watch.get("risk_score"),
        "current_weight_pct": watch.get("current_weight_pct"),
        "max_impact_score": watch.get("max_impact_score"),
        "filing_impact_count": watch.get("filing_impact_count"),
        "risk_filing_count": watch.get("risk_filing_count"),
        "latest_filing_date": watch.get("latest_filing_date"),
        "warnings": watch.get("warnings") if isinstance(watch.get("warnings"), list) else [],
        "factsheet_type": factsheet_type,  # Add factsheet_type to metadata
    }
    if next_action == "pipeline_required" or (is_radar and factsheet_match is not None):
        if factsheet_match is not None:
            metadata["pipeline_status"] = "factsheet_exists"
            metadata["factsheet_path"] = _display_path(factsheet_match)
        else:
            metadata["pipeline_status"] = (
                "missing_path"
                if isinstance(factsheet_index, dict) and factsheet_index.get("status") == "missing_path"
                else "not_found"
            )
    related_filings = watch.get("related_filings") if isinstance(watch.get("related_filings"), list) else []
    if related_filings:
        metadata["related_filings"] = related_filings

    reason = str(watch.get("reason") or "").strip()
    if item_type == "ai_enrichment_available":
        reason = "Basic Factsheet가 존재합니다. AI 보강을 통해 심층 분석을 추가할 수 있습니다."
    elif next_action == "pipeline_required" and factsheet_match is not None:
        factsheet_path = str(metadata.get("factsheet_path") or "")
        reason = (
            "01_Factsheets에 factsheet가 생성되어 pipeline 실행 대신 검토/토론 단계로 전환합니다."
            + (f" factsheet_path={factsheet_path}" if factsheet_path else "")
        )

    return _item(
        item_type=item_type,
        priority=priority,
        source="news_impacts",
        code=code,
        name=name,
        title=title,
        reason=reason,
        action_hint=action_hint,
        related_filings=related_filings,
        metadata=metadata,
    )


def _summary(items: list[dict]) -> dict[str, int]:
    return {
        "total_items": len(items),
        "high_priority_count": sum(1 for item in items if item.get("priority") == "high"),
        "pipeline_required_count": sum(1 for item in items if item.get("type") == "pipeline_required"),
        "debate_rerun_count": sum(1 for item in items if item.get("type") == "debate_rerun"),
        "risk_check_count": sum(1 for item in items if item.get("type") == "risk_check"),
        "data_required_count": sum(1 for item in items if item.get("type") == "data_required"),
        "ai_enrichment_available_count": sum(1 for item in items if item.get("type") == "ai_enrichment_available"),
        "review_count": sum(1 for item in items if item.get("type") == "review"),
    }


def _parse_health_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if len(text) >= 10 and text[4] == "-" and text[7] == "-":
            return date.fromisoformat(text[:10])
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _is_open_status(item: dict) -> bool:
    return str(item.get("status") or "open").strip().lower() == "open"


def _item_source_date(item: dict) -> date | None:
    metadata = item.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    candidates = [
        metadata.get("latest_filing_date"),
        item.get("related_event_date"),
        item.get("due_date"),
        metadata.get("source_date"),
        metadata.get("published_at"),
        metadata.get("date"),
    ]
    for value in candidates:
        parsed = _parse_health_date(value)
        if parsed:
            return parsed
    return None


def _type_sort_key(item_type: str) -> tuple[int, str]:
    return (TYPE_RANK.get(item_type, 99), item_type)


def _empty_group_counts() -> dict:
    return {
        "open_count": 0,
        "high_priority_count": 0,
        "pipeline_required_count": 0,
        "risk_check_count": 0,
        "review_count": 0,
        "data_required_count": 0,
        "ai_enrichment_available_count": 0,
        "overdue_count": 0,
        "stale_open_count": 0,
        "types": [],
    }


def _update_group_counts(group: dict, item: dict) -> None:
    group["open_count"] += 1
    if item.get("priority") == "high":
        group["high_priority_count"] += 1
    item_type = str(item.get("type") or "").strip()
    if item_type == "pipeline_required":
        group["pipeline_required_count"] += 1
    elif item_type == "risk_check":
        group["risk_check_count"] += 1
    elif item_type == "review":
        group["review_count"] += 1
    elif item_type == "data_required":
        group["data_required_count"] += 1
    elif item_type == "ai_enrichment_available":
        group["ai_enrichment_available_count"] += 1
    if item_type:
        group.setdefault("_types", set()).add(item_type)
    flags = item.get("health_flags") if isinstance(item.get("health_flags"), list) else []
    if "overdue" in flags:
        group["overdue_count"] += 1
    if "stale_open" in flags:
        group["stale_open_count"] += 1
    item_id = str(item.get("id") or "").strip()
    if item_id and len(group.setdefault("item_ids", [])) < 20:
        group["item_ids"].append(item_id)


def build_action_queue_groups(items: list[dict]) -> dict:
    """Build an open-item grouping summary by stock code.

    Groups are a task-management aid only. They do not change individual item
    priority, type, or state.
    """
    stock_groups: dict[str, dict] = {}
    ungrouped = _empty_group_counts()
    ungrouped["item_ids"] = []

    for item in items:
        if not isinstance(item, dict) or not _is_open_status(item):
            continue
        code = str(item.get("code") or "").strip()
        if not code:
            _update_group_counts(ungrouped, item)
            continue

        group = stock_groups.get(code)
        if group is None:
            group = {
                "code": code,
                "name": str(item.get("name") or "").strip(),
                "item_ids": [],
                "_due_dates": [],
                **_empty_group_counts(),
            }
            stock_groups[code] = group
        elif not group.get("name") and item.get("name"):
            group["name"] = str(item.get("name") or "").strip()

        _update_group_counts(group, item)
        due_date = _parse_health_date(item.get("due_date"))
        if due_date:
            group.setdefault("_due_dates", []).append(due_date)

    stocks = []
    for group in stock_groups.values():
        due_dates = group.pop("_due_dates", [])
        types = sorted(group.pop("_types", set()), key=_type_sort_key)
        group["types"] = types
        group["latest_due_date"] = min(due_dates).isoformat() if due_dates else None
        stocks.append(group)

    ungrouped_types = sorted(ungrouped.pop("_types", set()), key=_type_sort_key)
    ungrouped["types"] = ungrouped_types
    stocks.sort(
        key=lambda group: (
            -int(group.get("overdue_count") or 0),
            -int(group.get("stale_open_count") or 0),
            -int(group.get("high_priority_count") or 0),
            -int(group.get("open_count") or 0),
            str(group.get("code") or ""),
        )
    )
    return {"stocks": stocks, "ungrouped": ungrouped}


def enrich_action_queue_health(
    queue_data: dict,
    today: date | str | None = None,
    stale_days: int = 14,
) -> dict:
    """Add task-management health metadata after state merge.

    This does not change item priority/type/urgency. It only marks open tasks
    that are overdue by due_date or stale against a source date.
    """
    data = deepcopy(queue_data)
    items = data.get("items") if isinstance(data.get("items"), list) else []
    today_date = _parse_health_date(today) if today is not None else date.today()
    today_date = today_date or date.today()
    stale_days = max(0, int(stale_days or 0))

    open_count = 0
    high_priority_open_count = 0
    overdue_count = 0
    stale_open_count = 0
    grouped_codes: set[str] = set()

    for item in items:
        if not isinstance(item, dict):
            continue
        item.pop("health_flags", None)
        item.pop("age_reference_date", None)
        item.pop("age_days", None)

        if not _is_open_status(item):
            continue

        open_count += 1
        if item.get("priority") == "high":
            high_priority_open_count += 1
        code = str(item.get("code") or "").strip()
        if code:
            grouped_codes.add(code)

        flags: list[str] = []
        due_date = _parse_health_date(item.get("due_date"))
        if due_date and due_date < today_date:
            flags.append("overdue")

        source_date = _item_source_date(item)
        if source_date:
            age_days = (today_date - source_date).days
            if age_days >= stale_days:
                flags.append("stale_open")
            if flags:
                item["age_reference_date"] = source_date.isoformat()
                item["age_days"] = age_days

        if flags:
            unique_flags = list(dict.fromkeys(flags))
            item["health_flags"] = unique_flags
            if "overdue" in unique_flags:
                overdue_count += 1
            if "stale_open" in unique_flags:
                stale_open_count += 1

    summary = data.get("summary") if isinstance(data.get("summary"), dict) else {}
    try:
        expired_snooze_count = int(summary.get("expired_snooze_count") or 0)
    except Exception:
        expired_snooze_count = 0

    data["health"] = {
        "open_count": open_count,
        "high_priority_open_count": high_priority_open_count,
        "overdue_count": overdue_count,
        "stale_open_count": stale_open_count,
        "grouped_stock_count": len(grouped_codes),
        "expired_snooze_count": expired_snooze_count,
    }
    data["groups"] = build_action_queue_groups(items)
    return data


def _strip_user_state(queue_data: dict) -> dict:
    data = json.loads(json.dumps(queue_data, ensure_ascii=False))
    for item in data.get("items") or []:
        if not isinstance(item, dict):
            continue
        item.pop("user_note", None)
        item.pop("snoozed_until", None)
        item.pop("state_updated_at", None)
    return data


def _build_action_queue_raw() -> dict:
    warnings: list[str] = []
    source_status = {
        "candidate_registry": "missing",
        "portfolio_positions": "missing",
        "upcoming_events": "missing",
        "market_snapshot": "missing",
        "news_impacts": "missing",
    }
    items: list[dict] = []
    items.extend(_candidate_items(CANDIDATE_REGISTRY_CSV, warnings, source_status))
    items.extend(_portfolio_items(PORTFOLIO_POSITIONS_PATH, warnings, source_status))
    items.extend(_upcoming_event_items(UPCOMING_EVENTS_JSON_PATH, warnings, source_status))
    items.extend(_market_snapshot_items(MARKET_SNAPSHOT_JSON_PATH, warnings, source_status))
    items.extend(_news_impact_items(NEWS_IMPACTS_JSON_PATH, warnings, source_status))
    items = _filter_optional_debate_items(_normalize_deprecated_data_required_items(items))
    items = _sort_items(_filter_completed_ai_enrichment_items(_dedupe(items)))

    return {
        "generated_at": _now_iso(),
        "items": items,
        "summary": _summary(items),
        "warnings": warnings,
        "source_status": source_status,
    }


def build_action_queue() -> dict:
    return enrich_action_queue_health(merge_action_queue_state(_build_action_queue_raw()))


def _items_by_type(queue_data: dict, item_type: str | None = None, high_only: bool = False) -> list[dict]:
    result = []
    for item in queue_data.get("items") or []:
        if item_type is not None and item.get("type") != item_type:
            continue
        if high_only and item.get("priority") != "high":
            continue
        result.append(item)
    return result


def _render_items(items: list[dict]) -> list[str]:
    if not items:
        return ["- None"]
    lines = []
    for item in items:
        code = f" ({item.get('code')})" if item.get("code") else ""
        due = f" due={item.get('due_date')}" if item.get("due_date") else ""
        lines.append(
            f"- **[{item.get('priority', '-')}] {item.get('title', '-')}**{code}"
            f" - {item.get('type', '-')}/{item.get('action_hint', '-')}{due}"
        )
        if item.get("reason"):
            lines.append(f"  - reason: {item['reason']}")
    return lines


def build_action_queue_markdown(queue_data: dict) -> str:
    summary = queue_data.get("summary") or {}
    warnings = queue_data.get("warnings") or []
    lines = [
        "# Action Queue",
        "",
        f"- Generated at: {queue_data.get('generated_at', '-')}",
        "",
        "## Summary",
        "",
        f"- total_items: {summary.get('total_items', 0)}",
        f"- high_priority_count: {summary.get('high_priority_count', 0)}",
        f"- pipeline_required_count: {summary.get('pipeline_required_count', 0)}",
        f"- debate_rerun_count: {summary.get('debate_rerun_count', 0)}",
        f"- risk_check_count: {summary.get('risk_check_count', 0)}",
        f"- data_required_count: {summary.get('data_required_count', 0)}",
        f"- ai_enrichment_available_count: {summary.get('ai_enrichment_available_count', 0)}",
        f"- review_count: {summary.get('review_count', 0)}",
        "",
        "## High Priority",
        "",
        *_render_items(_items_by_type(queue_data, high_only=True)),
        "",
        "## Pipeline Required",
        "",
        *_render_items(_items_by_type(queue_data, "pipeline_required")),
        "",
        "## Risk Checks",
        "",
        *_render_items(_items_by_type(queue_data, "risk_check")),
        "",
        "## AI Enrichment Available",
        "",
        *_render_items(_items_by_type(queue_data, "ai_enrichment_available")),
        "",
        "## Reviews",
        "",
        *_render_items(_items_by_type(queue_data, "review")),
        "",
        "## Warnings",
        "",
    ]
    if warnings:
        lines.extend(f"- {warning}" for warning in warnings)
    else:
        lines.append("- None")
    lines.append("")
    return "\n".join(lines)


def write_action_queue(queue_data: dict | None = None) -> dict:
    data = _strip_user_state(queue_data) if queue_data else _build_action_queue_raw()
    data["items"] = _filter_completed_ai_enrichment_items(
        _filter_optional_debate_items(_normalize_deprecated_data_required_items(data.get("items") or []))
    )

    try:
        ACTION_QUEUE_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        ACTION_QUEUE_JSON_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"action_queue.json write failed: {exc}")

    try:
        ACTION_QUEUE_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
        ACTION_QUEUE_MD_PATH.write_text(
            build_action_queue_markdown(data),
            encoding="utf-8",
        )
    except Exception as exc:
        data.setdefault("warnings", []).append(f"action_queue.md write failed: {exc}")

    data["summary"] = _summary(data.get("items") or [])
    return enrich_action_queue_health(merge_action_queue_state(data))


def load_action_queue() -> dict:
    if ACTION_QUEUE_JSON_PATH.exists():
        try:
            data = json.loads(ACTION_QUEUE_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data["items"] = _filter_completed_ai_enrichment_items(
                    _filter_optional_debate_items(_normalize_deprecated_data_required_items(data.get("items") or []))
                )
                data["summary"] = _summary(data.get("items") or [])
                return enrich_action_queue_health(merge_action_queue_state(data))
        except Exception:
            pass
    return build_action_queue()
