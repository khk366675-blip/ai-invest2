"""Safety helpers for future candidate-scoped news sources.

This module does not call external APIs or stock_database.db. It prepares the
guardrails Naver/Google-style title sources must pass before their items can
feed News Impact or Action Queue.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from config import CANDIDATE_REGISTRY_CSV, NEWS_IMPACTS_JSON_PATH, PORTFOLIO_POSITIONS_PATH, RADAR_PATH
from insights.news_sources.matching import (
    evaluate_news_stock_match,
    get_default_related_keywords,
    get_default_unrelated_keywords,
)

SOURCE_PRIORITY = {
    "portfolio_positions": 4,
    "candidate_registry": 3,
    "news_impacts": 2,
    "radar_outputs": 1,
}
QUALITY_REJECT_KEYWORDS = [
    "무료추천", "종목추천", "리딩방", "급등주", "대박주",
    "세력주", "작전주", "문자추천", "수익 보장", "추천주",
]
QUALITY_LOW_KEYWORDS = [
    "상한가", "급등", "폭등", "테마주", "단독추천", "광고", "홍보",
    "단타", "매수 타점", "오늘의 추천",
]
SOURCE_STATUS_KEYS = ("portfolio_positions", "candidate_registry", "news_impacts", "radar_outputs")


def collect_news_target_universe(max_codes: int = 50) -> dict:
    """Collect a narrow news target universe from local candidate/portfolio files."""

    warnings: list[str] = []
    source_status = {key: "missing" for key in SOURCE_STATUS_KEYS}
    targets: dict[str, dict[str, Any]] = {}

    _collect_portfolio_targets(targets, warnings, source_status)
    _collect_candidate_targets(targets, warnings, source_status)
    _collect_news_impact_targets(targets, warnings, source_status)
    _collect_radar_targets(targets, warnings, source_status)

    ordered = sorted(
        targets.values(),
        key=lambda item: (-int(item.get("priority") or 0), str(item.get("code") or "")),
    )
    limit = max(0, int(max_codes or 0))
    if limit and len(ordered) > limit:
        warnings.append(f"news target universe capped at {limit}; {len(ordered) - limit} lower-priority targets excluded")
        ordered = ordered[:limit]

    metadata = {
        item["code"]: {
            key: item.get(key)
            for key in ("name", "sources", "priority", "theme", "status")
            if item.get(key) not in (None, "")
        }
        for item in ordered
    }
    return {
        "targets": ordered,
        "metadata": metadata,
        "warnings": warnings,
        "source_status": source_status,
    }


def build_news_query_terms(code: str, name: str, metadata: dict | None = None) -> dict:
    """Build conservative query terms without performing a search."""

    metadata = metadata if isinstance(metadata, dict) else {}
    clean_code = _normalize_code(code)
    clean_name = _clean_text(name or metadata.get("name"))
    warnings: list[str] = []
    required_terms: list[str] = []
    optional_terms: list[str] = []

    if clean_name:
        required_terms.append(clean_name)
    else:
        warnings.append(f"news query target {clean_code or '-'} has no stock name; name-based search is safer")
    if clean_code:
        optional_terms.append(clean_code)
    theme = _clean_text(metadata.get("theme"))
    if theme:
        optional_terms.append(theme)

    related = get_default_related_keywords(clean_code, clean_name)
    unrelated = get_default_unrelated_keywords(clean_code, clean_name)
    if related:
        optional_terms.extend(term for term in related if term not in optional_terms)
    if unrelated:
        warnings.append("homonym guard keywords available; future source must apply negative-term filtering")

    query = f'"{clean_name}"' if clean_name else clean_code
    return {
        "required_terms": required_terms,
        "optional_terms": optional_terms,
        "negative_terms": unrelated,
        "query": query,
        "warnings": warnings,
    }


def dedupe_news_items(items: list[dict]) -> dict:
    """Remove obvious duplicates while preserving cross-stock article links.

    Three-pass dedup:
    1. Exact URL match (catches same article from different Naver redirect vs original)
    2. (code, date, normalized_title) cross-source match (catches redistribution across outlets)
    3. (code, source, date, normalized_title) per-source match (legacy fallback)
    """

    deduped: list[dict] = []
    seen_urls: set[str] = set()
    seen_cross_keys: set[tuple[str, str, str]] = set()   # (code, date, title) across sources
    seen_keys: set[tuple[str, str, str, str]] = set()    # (code, source, date, title)
    duplicates = 0

    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        item = dict(raw)
        url = _clean_text(item.get("url")).lower()
        if url:
            if url in seen_urls:
                duplicates += 1
                continue
            seen_urls.add(url)

        code = _normalize_code(item.get("code"))
        title_key = _normalize_title(item.get("title"))
        date_key = _clean_text(item.get("published_at") or item.get("date"))
        source_key = _clean_text(item.get("source"))

        cross_key = (code, date_key, title_key)
        if code and title_key and cross_key in seen_cross_keys:
            duplicates += 1
            continue
        if code and title_key:
            seen_cross_keys.add(cross_key)

        duplicate_key = (code, source_key, date_key, title_key)
        if code and title_key and duplicate_key in seen_keys:
            duplicates += 1
            continue
        if code and title_key:
            seen_keys.add(duplicate_key)

        deduped.append(item)

    return {"items": deduped, "duplicates_removed": duplicates, "warnings": []}


def classify_news_item_quality(item: dict) -> dict:
    """Classify title-source item hygiene. This is not an investment score."""

    data = item if isinstance(item, dict) else {}
    title = _clean_text(data.get("title"))
    source_type = _clean_text(data.get("source_type")).lower()
    reasons: list[str] = []
    warnings: list[str] = []

    if not title:
        return {"quality": "reject", "score": 0, "reasons": ["title is required"], "warnings": warnings}

    score = 80
    text = title.lower()
    if source_type == "filing":
        reasons.append("filing source; title quality filter only")
    if not _clean_text(data.get("url")):
        score -= 15
        reasons.append("url missing")
    if not _clean_text(data.get("source")):
        score -= 10
        reasons.append("source missing")
    event_date = _clean_text(data.get("published_at") or data.get("date"))
    if not event_date:
        score -= 15
        reasons.append("date missing")
    elif _days_old(event_date) is not None and _days_old(event_date) > 90:
        score -= 20
        reasons.append("news is older than 90 days")
    if len(title) < 8:
        score -= 15
        reasons.append("title is very short")
    if any(keyword.lower() in text for keyword in QUALITY_REJECT_KEYWORDS):
        return {
            "quality": "reject",
            "score": max(0, min(100, score - 40)),
            "reasons": reasons + ["promotional/recommendation keyword detected"],
            "warnings": warnings,
        }
    if any(keyword.lower() in text for keyword in QUALITY_LOW_KEYWORDS):
        score -= 40
        reasons.append("hype/promotional keyword detected")

    score = max(0, min(100, score))
    if score >= 70:
        quality = "high"
    elif score >= 45:
        quality = "medium"
    else:
        quality = "low"
    return {"quality": quality, "score": score, "reasons": reasons, "warnings": warnings}


def filter_news_items_for_safety(
    items: list[dict],
    target_metadata: dict | None = None,
    min_confidence: float = 0.25,
) -> dict:
    """Apply dedupe, quality checks, and stock-name matching confidence."""

    warnings: list[str] = []
    target_metadata = target_metadata if isinstance(target_metadata, dict) else {}
    deduped = dedupe_news_items(items or [])
    safe_items: list[dict] = []
    excluded_count = 0
    weak_count = 0
    threshold = max(0.0, min(1.0, float(min_confidence or 0.0)))

    for raw in deduped["items"]:
        item = dict(raw)
        code = _normalize_code(item.get("code"))
        target = target_metadata.get(code, {}) if code else {}
        name = _clean_text(item.get("name") or target.get("name"))
        related = get_default_related_keywords(code, name)
        unrelated = get_default_unrelated_keywords(code, name)
        source_type = _clean_text(item.get("source_type")).lower()
        match_metadata = {
            "summary": item.get("summary"),
            "raw_text": item.get("raw_text"),
            "source_type": item.get("source_type"),
            **(item.get("metadata") if isinstance(item.get("metadata"), dict) else {}),
        }
        if source_type == "filing":
            match_metadata["code"] = code
        match = evaluate_news_stock_match(
            _clean_text(item.get("title")),
            name,
            code=code,
            related_keywords=related,
            unrelated_keywords=unrelated,
            metadata=match_metadata,
        )
        quality = classify_news_item_quality(item)
        if match["status"] == "rejected" or quality["quality"] == "reject":
            excluded_count += 1
            continue
        if match["confidence"] < threshold:
            excluded_count += 1
            continue
        if match["status"] == "weak":
            weak_count += 1
            warnings.append(f"뉴스 매칭 재검증 필요: {code or name or '-'} / {item.get('title') or '-'}")
        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        metadata = {
            **metadata,
            "match_status": match["status"],
            "match_confidence": match["confidence"],
            "match_reasons": match["reasons"],
            "news_quality": quality["quality"],
            "news_quality_score": quality["score"],
            "news_quality_reasons": quality["reasons"],
            "review_only": True,
            "direct_action_allowed": False,
        }
        item["metadata"] = metadata
        safe_items.append(item)

    warnings.extend(deduped["warnings"])
    return {
        "items": safe_items,
        "excluded_count": excluded_count,
        "weak_count": weak_count,
        "duplicates_removed": deduped["duplicates_removed"],
        "warnings": warnings,
    }


def _collect_portfolio_targets(targets: dict[str, dict], warnings: list[str], source_status: dict[str, str]) -> None:
    path = Path(PORTFOLIO_POSITIONS_PATH)
    if not path.exists():
        return
    try:
        rows = _read_csv(path)
        source_status["portfolio_positions"] = "ok"
    except Exception as exc:
        source_status["portfolio_positions"] = "error"
        warnings.append(f"portfolio_positions read failed: {exc}")
        return
    for row in rows:
        if _clean_text(row.get("asset_type")).lower() == "cash":
            continue
        _add_target(
            targets,
            row.get("ticker") or row.get("code"),
            row.get("name"),
            "portfolio_positions",
            warnings,
            theme=row.get("theme"),
            status=row.get("conviction") or row.get("risk_level"),
        )


def _collect_candidate_targets(targets: dict[str, dict], warnings: list[str], source_status: dict[str, str]) -> None:
    path = Path(CANDIDATE_REGISTRY_CSV)
    if not path.exists():
        return
    try:
        rows = _read_csv(path)
        source_status["candidate_registry"] = "ok"
    except Exception as exc:
        source_status["candidate_registry"] = "error"
        warnings.append(f"candidate_registry read failed: {exc}")
        return
    for row in rows:
        _add_target(
            targets,
            row.get("code") or row.get("ticker"),
            row.get("name"),
            "candidate_registry",
            warnings,
            theme=row.get("theme"),
            status=row.get("action") or row.get("conviction"),
        )


def _collect_news_impact_targets(targets: dict[str, dict], warnings: list[str], source_status: dict[str, str]) -> None:
    path = Path(NEWS_IMPACTS_JSON_PATH)
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        source_status["news_impacts"] = "ok"
    except Exception as exc:
        source_status["news_impacts"] = "error"
        warnings.append(f"news_impacts read failed: {exc}")
        return
    if not isinstance(data, dict):
        source_status["news_impacts"] = "error"
        warnings.append("news_impacts is not a JSON object")
        return
    for item in data.get("what_to_watch") or []:
        if isinstance(item, dict):
            _add_target(
                targets,
                item.get("code"),
                item.get("name"),
                "news_impacts",
                warnings,
                theme=_first_list_value(item.get("related_themes") or item.get("themes")),
                status=item.get("next_action") or item.get("action_hint"),
            )


def _collect_radar_targets(targets: dict[str, dict], warnings: list[str], source_status: dict[str, str]) -> None:
    root = Path(RADAR_PATH)
    if not root.exists():
        return
    files = [path for path in sorted(root.glob("*.csv")) if "요약" not in path.name and "summary" not in path.name.lower()]
    if not files:
        return
    source_status["radar_outputs"] = "ok"
    for path in files:
        try:
            rows = _read_csv(path)
        except Exception as exc:
            source_status["radar_outputs"] = "error"
            warnings.append(f"radar output read failed: {path.name}: {exc}")
            continue
        for row in rows:
            _add_target(
                targets,
                row.get("code") or row.get("ticker") or row.get("종목코드"),
                row.get("name") or row.get("종목명"),
                "radar_outputs",
                warnings,
                theme=row.get("theme"),
                status=row.get("recommended_next_step") or row.get("radar"),
            )


def _add_target(
    targets: dict[str, dict],
    raw_code: object,
    raw_name: object,
    source: str,
    warnings: list[str],
    theme: object = "",
    status: object = "",
) -> None:
    raw_text = _clean_text(raw_code)
    code = _normalize_code(raw_code)
    if not _is_valid_code(code):
        if raw_text:
            warnings.append(f"invalid news target code skipped from {source}: {raw_text}")
        return
    name = _clean_text(raw_name)
    if not name:
        warnings.append(f"news target {code} from {source} has no name")
    current = targets.setdefault(
        code,
        {"code": code, "name": name, "sources": [], "priority": 0, "theme": "", "status": ""},
    )
    if name and not current.get("name"):
        current["name"] = name
    if source not in current["sources"]:
        current["sources"].append(source)
    current["priority"] = max(int(current.get("priority") or 0), SOURCE_PRIORITY.get(source, 0))
    if _clean_text(theme) and not current.get("theme"):
        current["theme"] = _clean_text(theme)
    if _clean_text(status) and not current.get("status"):
        current["status"] = _clean_text(status)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _normalize_code(value: object) -> str:
    text = "".join(ch for ch in str(value or "").strip() if ch.isdigit())
    return text if len(text) == 6 else ""


def _is_valid_code(code: str) -> bool:
    return bool(code and len(code) == 6 and code.isdigit())


def _clean_text(value: object) -> str:
    return str(value or "").strip()


def _first_list_value(value: object) -> str:
    if isinstance(value, list):
        return _clean_text(value[0]) if value else ""
    return _clean_text(value)


def _normalize_title(value: object) -> str:
    text = _clean_text(value).lower()
    text = re.sub(r"[\[\]()<>{}\"'“”‘’|:·,]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _days_old(value: str) -> int | None:
    text = _clean_text(value)[:10]
    try:
        event_date = datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None
    return (date.today() - event_date).days
