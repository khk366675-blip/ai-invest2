"""Read-only factsheet quality checks for Stock Detail.

The checks in this module are workflow/data-quality hints only. They do not
validate investment conclusions and must not create Action Queue items.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any


_CHECK_KEYS = {
    "source_coverage": "unknown",
    "recency": "unknown",
    "section_completeness": "unknown",
    "numeric_traceability": "unknown",
    "hallucination_risk": "low",
    "actionability": "warning",
    "readability": "unknown",
}

_DISPLAY_STATUS = {
    "ok": "자료 양호",
    "warning": "확인 필요",
    "poor": "자료 취약",
    "missing": "자료 없음",
    "unknown": "판정 보류",
}

_SECTION_ALIASES: dict[str, list[str]] = {
    "사업 개요": ["사업", "사업 개요", "사업 내용", "비즈니스", "business", "segment", "매출 구성"],
    "재무/실적": ["재무", "실적", "매출", "영업이익", "financial", "roe", "pbr", "per"],
    "밸류에이션": ["valuation", "밸류", "per", "pbr", "ev/ebitda", "시가총액"],
    "리스크": ["리스크", "위험", "risk"],
    "최근 공시": ["공시", "dart", "filing"],
    "최근 뉴스": ["뉴스", "news"],
    "데이터 품질 점검": ["데이터 품질", "품질 점검", "data quality", "source status"],
    "확인 필요 항목": ["확인 필요", "추가 확인", "원문 확인", "데이터 보강", "보강 필요"],
}

_STRONG_JUDGMENT_TERMS = [
    "확실",
    "반드시",
    "강력",
    "매수",
    "추천",
    "목표가",
    "진입",
    "투자 기회",
    "급등",
    "보장",
]

_NUMERIC_KEYWORDS = [
    "per",
    "pbr",
    "roe",
    "ev/ebitda",
    "매출",
    "영업이익",
    "부채비율",
    "시가총액",
    "순이익",
    "margin",
]

_SOURCE_KEYWORDS = ["출처", "source", "dart", "공시", "단위", "krx", "fdr", "재무", "표"]

_MOJIBAKE_MARKERS = ["�", "醫", "諛", "怨", "吏", "?꾩", "?댁", "?곗", "?섏"]


def _empty_result(status: str = "unknown") -> dict:
    return {
        "status": status,
        "display_status": _DISPLAY_STATUS.get(status, "판정 보류"),
        "quality_score": 0,
        "confidence": "low",
        "checks": dict(_CHECK_KEYS),
        "warnings": [],
        "missing_sections": [],
        "suggested_next_actions": [],
    }


def _clamp_score(value: int) -> int:
    return max(0, min(100, int(value)))


def _parse_frontmatter(markdown: str) -> dict[str, str]:
    if not markdown.startswith("---"):
        return {}
    end = markdown.find("\n---", 3)
    if end < 0:
        return {}
    frontmatter: dict[str, str] = {}
    for line in markdown[3:end].splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        frontmatter[key.strip()] = value.strip().strip('"')
    return frontmatter


def _contains_any(text: str, aliases: list[str]) -> bool:
    lowered = text.lower()
    return any(alias.lower() in lowered for alias in aliases)


def _has_identity(frontmatter: dict[str, str], markdown: str) -> tuple[bool, bool]:
    lowered = markdown.lower()
    code = (
        frontmatter.get("종목코드")
        or frontmatter.get("code")
        or frontmatter.get("ticker")
        or frontmatter.get("醫낅ぉ肄붾뱶")
        or ""
    )
    name = (
        frontmatter.get("종목명")
        or frontmatter.get("name")
        or frontmatter.get("醫낅ぉ紐?")
        or ""
    )
    has_code = bool(str(code).strip()) or bool(re.search(r"\b\d{6}\b", markdown))
    has_name = bool(str(name).strip()) or "종목명" in lowered or "name:" in lowered
    return has_code, has_name


def _section_completeness(markdown: str) -> tuple[str, list[str]]:
    missing = [label for label, aliases in _SECTION_ALIASES.items() if not _contains_any(markdown, aliases)]
    if len(missing) >= 5:
        return "missing", missing
    if len(missing) >= 2:
        return "warning", missing
    return "ok", missing


def _readability(markdown: str) -> tuple[str, list[str]]:
    warnings: list[str] = []
    marker_count = sum(markdown.count(marker) for marker in _MOJIBAKE_MARKERS)
    ratio = marker_count / max(1, len(markdown))
    header_count = len(re.findall(r"^\s*#{1,4}\s+\S+", markdown, flags=re.MULTILINE))
    if "�" in markdown or ratio >= 0.04:
        warnings.append("문서 인코딩/라벨 깨짐 가능성이 있어 원문 확인이 필요합니다.")
        return "poor", warnings
    if len(markdown.strip()) < 120:
        warnings.append("문서 본문이 짧아 자료 완성도 확인이 제한적입니다.")
        return "warning", warnings
    if header_count < 2:
        warnings.append("인식 가능한 섹션 헤더가 적어 구조 확인이 필요합니다.")
        return "warning", warnings
    return "ok", warnings


def _numeric_traceability(markdown: str) -> tuple[str, list[str]]:
    lowered = markdown.lower()
    numbers = re.findall(r"\d+(?:[,.]\d+)*(?:\.\d+)?\s*(?:%|배|억|조|원)?", markdown)
    has_numeric_context = any(keyword in lowered for keyword in _NUMERIC_KEYWORDS)
    has_trace = "|" in markdown or any(keyword in lowered for keyword in _SOURCE_KEYWORDS)
    if (len(numbers) >= 10 or has_numeric_context) and not has_trace:
        return "warning", ["수치가 있으나 표/출처/단위 맥락이 부족해 수치 출처 확인이 필요합니다."]
    return "ok", []


def _hallucination_risk(markdown: str) -> tuple[str, list[str]]:
    found = [term for term in _STRONG_JUDGMENT_TERMS if term in markdown]
    if not found:
        return "low", []
    risk = "high" if len(found) >= 2 or any(term in found for term in ("매수", "추천", "목표가", "보장")) else "medium"
    return risk, ["강한 판단 표현 포함 - 원문/수치 출처 확인 필요"]


def _source_coverage(path: Path | None, markdown: str, frontmatter: dict[str, str]) -> tuple[str, list[str]]:
    has_code, has_name = _has_identity(frontmatter, markdown)
    has_link_or_ref = bool(re.search(r"https?://", markdown)) or _contains_any(markdown, ["dart", "공시", "뉴스", "source", "출처"])
    has_financial = _contains_any(markdown, _SECTION_ALIASES["재무/실적"])
    warnings: list[str] = []
    if not path or not has_code or not has_name:
        if not path:
            warnings.append("분석 자료 파일 경로가 없어 출처 확인이 제한됩니다.")
        if not has_code or not has_name:
            warnings.append("종목 식별자(종목코드/종목명) 확인이 필요합니다.")
        return "missing", warnings
    if not has_link_or_ref or not has_financial:
        warnings.append("원문/재무 출처 맥락이 부족해 출처 보강이 필요합니다.")
        return "warning", warnings
    return "ok", warnings


def _recency_from_freshness(freshness: dict | None) -> tuple[str, list[str], list[str]]:
    status = str((freshness or {}).get("factsheet_status") or "").strip().lower()
    if status == "fresh":
        return "ok", [], []
    if status == "stale":
        return (
            "stale",
            ["최신 원천 이후 분석 자료가 오래되어 재검토가 필요합니다."],
            ["최신 공시 이후 분석 자료 재검토 필요"],
        )
    if status == "missing":
        return "unknown", [], ["분석 자료 생성 필요"]
    return "unknown", [], []


def build_factsheet_quality(
    path: Path | None,
    markdown: str | None = None,
    freshness: dict | None = None,
) -> dict:
    """Build read-only quality metadata for a factsheet markdown file.

    This helper only reads markdown content. It never writes files and never
    creates Action Queue work.
    """
    if markdown is None:
        if not path:
            result = _empty_result("missing")
            result["checks"]["source_coverage"] = "missing"
            result["checks"]["recency"] = "unknown"
            result["suggested_next_actions"] = ["분석 자료 생성 필요"]
            return result
        try:
            markdown = Path(path).read_text(encoding="utf-8", errors="replace")
        except Exception as exc:
            result = _empty_result("unknown")
            result["warnings"] = [f"분석 자료 읽기 실패: {exc}"]
            result["suggested_next_actions"] = ["분석 자료 파일 확인 필요"]
            return result

    if not str(markdown or "").strip():
        result = _empty_result("missing")
        result["checks"]["source_coverage"] = "missing"
        result["suggested_next_actions"] = ["분석 자료 생성 필요"]
        return result

    try:
        frontmatter = _parse_frontmatter(markdown)
        checks = dict(_CHECK_KEYS)
        warnings: list[str] = []
        suggested: list[str] = []

        source_status, source_warnings = _source_coverage(path, markdown, frontmatter)
        checks["source_coverage"] = source_status
        warnings.extend(source_warnings)
        if source_status != "ok":
            suggested.append("원문 출처 보강 필요")

        recency_status, recency_warnings, recency_actions = _recency_from_freshness(freshness)
        checks["recency"] = recency_status
        warnings.extend(recency_warnings)
        suggested.extend(recency_actions)

        section_status, missing_sections = _section_completeness(markdown)
        checks["section_completeness"] = section_status
        if missing_sections:
            warnings.append("필수/권장 섹션 일부가 부족합니다.")
            suggested.append("확인 필요 항목 보강")

        numeric_status, numeric_warnings = _numeric_traceability(markdown)
        checks["numeric_traceability"] = numeric_status
        warnings.extend(numeric_warnings)
        if numeric_status == "warning":
            suggested.append("수치 출처 확인 필요")

        hallucination_status, hallucination_warnings = _hallucination_risk(markdown)
        checks["hallucination_risk"] = hallucination_status
        warnings.extend(hallucination_warnings)
        if hallucination_status in {"medium", "high"}:
            suggested.append("원문/수치 출처 확인 필요")

        actionability_status = "ok" if _contains_any(markdown, _SECTION_ALIASES["확인 필요 항목"]) else "warning"
        checks["actionability"] = actionability_status
        if actionability_status == "warning":
            warnings.append("추가 확인 필요 항목이 명시적으로 정리되어 있지 않습니다.")
            suggested.append("확인 필요 항목 보강")

        readability_status, readability_warnings = _readability(markdown)
        checks["readability"] = readability_status
        warnings.extend(readability_warnings)
        if readability_status in {"warning", "poor"}:
            suggested.append("문서 인코딩/라벨 확인 필요")

        score = 100
        if source_status == "missing":
            score -= 25
        elif source_status == "warning":
            score -= 12
        if section_status == "missing":
            score -= min(35, 6 * len(missing_sections))
        elif section_status == "warning":
            score -= min(24, 4 * len(missing_sections))
        if numeric_status == "warning":
            score -= 10
        if hallucination_status == "medium":
            score -= 15
        elif hallucination_status == "high":
            score -= 25
        if recency_status == "stale":
            score -= 15
        if readability_status == "warning":
            score -= 10
        elif readability_status == "poor":
            score -= 25
        if actionability_status == "warning":
            score -= 8

        if readability_status == "poor" or source_status == "missing" or section_status == "missing":
            status = "poor"
        elif warnings or recency_status == "stale" or hallucination_status in {"medium", "high"}:
            status = "warning"
        else:
            status = "ok"

        confidence = "high" if status == "ok" and source_status == "ok" and section_status == "ok" else "medium"
        if status in {"poor", "missing", "unknown"}:
            confidence = "low"

        unique_suggested = list(dict.fromkeys(suggested))
        return {
            "status": status,
            "display_status": _DISPLAY_STATUS.get(status, "판정 보류"),
            "quality_score": _clamp_score(score),
            "confidence": confidence,
            "checks": checks,
            "warnings": list(dict.fromkeys(warnings)),
            "missing_sections": missing_sections,
            "suggested_next_actions": unique_suggested,
        }
    except Exception as exc:
        result = _empty_result("unknown")
        result["warnings"] = [f"분석 자료 품질 점검 실패: {exc}"]
        result["suggested_next_actions"] = ["분석 자료 파일 확인 필요"]
        return result
