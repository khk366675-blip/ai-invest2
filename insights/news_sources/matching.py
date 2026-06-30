"""Rule-based news/event to stock-name matching guard.

This module is deliberately local-only. It does not call external APIs, LLMs, or
stock_database.db; callers pass in the title, stock identity, and optional
keywords they already have.
"""

from __future__ import annotations

from typing import Any

MATCH_STATUSES = {"strong", "medium", "weak", "rejected", "unknown"}

DEFAULT_RELATED_KEYWORDS = {
    "079370": ["반도체", "디스플레이", "장비", "세정", "웨이퍼", "로봇", "제조장비"],
}

DEFAULT_UNRELATED_KEYWORDS = {
    "079370": ["컴투스", "게임", "신작", "오만의 신", "티저", "출시", "모바일"],
}


def get_default_related_keywords(code: str, stock_name: str = "") -> list[str]:
    return list(DEFAULT_RELATED_KEYWORDS.get(_normalize_code(code), []))


def get_default_unrelated_keywords(code: str, stock_name: str = "") -> list[str]:
    return list(DEFAULT_UNRELATED_KEYWORDS.get(_normalize_code(code), []))


def evaluate_news_stock_match(
    title: str,
    stock_name: str,
    code: str = "",
    related_keywords: list[str] | None = None,
    unrelated_keywords: list[str] | None = None,
    metadata: dict | None = None,
) -> dict[str, Any]:
    metadata = metadata if isinstance(metadata, dict) else {}
    clean_title = str(title or "").strip()
    clean_name = str(stock_name or "").strip()
    clean_code = _normalize_code(code or metadata.get("code") or metadata.get("stock_code") or "")

    if not clean_title:
        return _result("unknown", 0.0, ["title is empty"])
    if not clean_name and not clean_code:
        return _result("unknown", 0.0, ["stock_name and code are empty"])

    text = " ".join([
        clean_title,
        str(metadata.get("summary") or ""),
        str(metadata.get("raw_text") or ""),
        str(metadata.get("code") or ""),
        str(metadata.get("stock_code") or ""),
    ])
    matched_keywords = _keyword_hits(text, related_keywords or [])
    rejected_keywords = _keyword_hits(text, unrelated_keywords or [])

    if clean_code and _code_is_explicit(clean_code, text):
        return _result(
            "strong",
            0.95,
            ["stock code matched explicitly"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    source_type = str(metadata.get("source_type") or "").strip().lower()
    if source_type == "filing" and clean_code and _code_is_explicit(clean_code, str(metadata.get("code") or metadata.get("stock_code") or "")):
        return _result(
            "strong",
            0.93,
            ["filing source with explicit stock code"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    name_in_title = bool(clean_name and clean_name.lower() in clean_title.lower())
    if not name_in_title:
        return _result(
            "rejected",
            0.0,
            ["stock name not found in title"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    if rejected_keywords and not matched_keywords:
        return _result(
            "rejected",
            0.1,
            ["unrelated homonym keyword matched"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    if matched_keywords and rejected_keywords:
        return _result(
            "medium",
            0.65,
            ["related and unrelated keywords both matched; manual review recommended"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    if matched_keywords:
        confidence = 0.88 if len(matched_keywords) >= 2 else 0.72
        status = "strong" if confidence >= 0.85 else "medium"
        return _result(
            status,
            confidence,
            ["stock name and related keyword matched"],
            matched_keywords=matched_keywords,
            rejected_keywords=rejected_keywords,
        )

    return _result(
        "weak",
        0.35,
        ["stock name matched without disambiguating keyword"],
        matched_keywords=matched_keywords,
        rejected_keywords=rejected_keywords,
    )


def _result(
    status: str,
    confidence: float,
    reasons: list[str],
    matched_keywords: list[str] | None = None,
    rejected_keywords: list[str] | None = None,
) -> dict[str, Any]:
    safe_status = status if status in MATCH_STATUSES else "unknown"
    return {
        "status": safe_status,
        "confidence": round(max(0.0, min(1.0, float(confidence))), 3),
        "reasons": reasons,
        "matched_keywords": matched_keywords or [],
        "rejected_keywords": rejected_keywords or [],
    }


def _keyword_hits(text: str, keywords: list[str]) -> list[str]:
    haystack = str(text or "").lower()
    hits: list[str] = []
    for keyword in keywords:
        clean = str(keyword or "").strip()
        if clean and clean.lower() in haystack and clean not in hits:
            hits.append(clean)
    return hits


def _normalize_code(code: object) -> str:
    digits = "".join(ch for ch in str(code or "") if ch.isdigit())
    return digits.zfill(6) if digits else ""


def _code_is_explicit(code: str, text: str) -> bool:
    if not code:
        return False
    compact = str(text or "").replace(" ", "")
    return code in compact
