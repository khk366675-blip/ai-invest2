"""Rule-based Debate v2 input pack builder.

The pack keeps Debate v2 report-centered without repeatedly sending full raw
reports to every agent. No AI/API calls happen in this module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import frontmatter

try:
    from config import FACTSHEETS_PATH, REPORTS_PATH
except Exception:  # pragma: no cover - defensive fallback for isolated imports
    _ROOT = Path(__file__).resolve().parents[2]
    REPORTS_PATH = Path("C:/Users/khdkf/OneDrive/문서/Finance_AI_Vault/02_Reports")
    FACTSHEETS_PATH = _ROOT / "data" / "factsheets"


class DebateInputError(RuntimeError):
    pass


@dataclass
class MarkdownSource:
    path: Path
    metadata: dict[str, Any]
    body: str
    text: str
    name: str
    code: str
    modified_at: str
    raw_length: int
    source_type: str


_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(https?://[^)]+\)")
_DATE_RE = re.compile(r"(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?([0-3]\d)")
_SECTION_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$", re.MULTILINE)
_METRIC_RE = re.compile(
    r"(?i)\b(PER|PBR|ROE|EPS|BPS|EV/EBITDA|OPM)\b|"
    r"(시가총액|매출|영업이익|순이익|영업이익률|부채비율|현금흐름|FCF|목표가|손절가|매수 관심가)"
)
_WARNING_RE = re.compile(r"(?i)(warning|source_status|확인 필요|데이터 없음|누락|부족|충돌|리스크|risk)")
_NEWS_RE = re.compile(r"(?i)(공시|DART|뉴스|news|filing|계약|소송|증자|자사주|실적)")

SECTION_BUCKETS: dict[str, tuple[str, ...]] = {
    "report_summary": ("summary", "executive", "요약", "핵심", "결론"),
    "investment_thesis": ("thesis", "투자", "포인트", "논리", "investment"),
    "key_catalysts": ("catalyst", "모멘텀", "트리거", "이벤트", "촉매"),
    "valuation_logic": ("valuation", "밸류", "가치", "per", "pbr", "multiple"),
    "target_price_or_price_scenario": ("목표가", "가격", "시나리오", "손절", "매수 관심"),
    "financial_snapshot": ("재무", "실적", "매출", "영업이익", "마진", "roe"),
    "risk_factors": ("risk", "리스크", "위험", "downside"),
    "bear_case": ("bear", "하락", "약점", "깨지는", "downside"),
    "data_gaps": ("확인", "데이터", "공백", "부족", "check", "gap"),
    "user_decision_questions": ("질문", "체크리스트", "확인해야", "decision"),
}


def _strip_urls(text: str) -> str:
    return _MD_LINK_RE.sub(r"\1", text)


def _norm(value: object) -> str:
    return str(value or "").strip().strip('"').strip("'")


def _norm_code(value: object) -> str:
    text = re.sub(r"\D", "", _norm(value))
    return text.zfill(6) if text and len(text) <= 6 else text


def _read_markdown(path: Path, source_type: str) -> MarkdownSource:
    post = frontmatter.load(str(path))
    metadata = dict(post.metadata)
    body = post.content.strip()
    text = _strip_urls(body)
    name = (
        _norm(metadata.get("종목명"))
        or _norm(metadata.get("name"))
        or _norm(metadata.get("stock_name"))
        or path.stem
    )
    code = _norm_code(metadata.get("종목코드") or metadata.get("ticker") or metadata.get("code"))
    modified_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    return MarkdownSource(
        path=path,
        metadata=metadata,
        body=body,
        text=text,
        name=name,
        code=code,
        modified_at=modified_at,
        raw_length=len(body),
        source_type=source_type,
    )


def _path_date(path: Path) -> str:
    m = _DATE_RE.search(path.stem)
    if not m:
        return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y%m%d")
    return "".join(m.groups())


def _matches(source: MarkdownSource, *, code: str, name: str, mode: str) -> bool:
    haystack = f"{source.path.stem}\n{source.name}\n{source.code}\n{source.text[:4000]}".lower()
    if mode == "code" and code:
        return code in haystack or _norm_code(source.code) == code
    if mode == "name" and name:
        return name.lower() in haystack
    return False


def _latest_matching_sources(
    root: Path,
    *,
    code: str,
    name: str,
    source_type: str,
    max_items: int,
) -> tuple[list[MarkdownSource], list[str]]:
    warnings: list[str] = []
    if not root.exists():
        return [], [f"{source_type} path missing: {root}"]

    scanned: list[MarkdownSource] = []
    for path in root.rglob("*.md"):
        if path.name.startswith("_"):
            continue
        try:
            scanned.append(_read_markdown(path, source_type))
        except Exception as exc:
            warnings.append(f"{source_type} read failed: {path.name}: {exc}")

    matches = [src for src in scanned if _matches(src, code=code, name=name, mode="code")]
    if not matches:
        matches = [src for src in scanned if _matches(src, code=code, name=name, mode="name")]

    matches.sort(key=lambda src: (_path_date(src.path), src.path.stat().st_mtime), reverse=True)
    return matches[:max_items], warnings


def _split_sections(text: str) -> list[tuple[str, str]]:
    matches = list(_SECTION_RE.finditer(text))
    if not matches:
        return [("body", text)]
    sections: list[tuple[str, str]] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        title = match.group(2).strip()
        sections.append((title, text[start:end].strip()))
    return sections


def _collect_bucket(sources: list[MarkdownSource], bucket: str, max_chars: int = 2600) -> str:
    keywords = SECTION_BUCKETS[bucket]
    chunks: list[str] = []
    for source in sources:
        for title, body in _split_sections(source.text):
            hay = f"{title}\n{body[:500]}".lower()
            if any(keyword.lower() in hay for keyword in keywords):
                chunks.append(f"[{source.path.name} / {title}]\n{body[:900].strip()}")
    if not chunks:
        for source in sources:
            chunks.append(f"[{source.path.name}]\n{source.text[:900].strip()}")
    return "\n\n".join(chunks)[:max_chars].strip()


def _collect_lines(sources: list[MarkdownSource], pattern: re.Pattern[str], max_lines: int = 18) -> list[str]:
    lines: list[str] = []
    for source in sources:
        for line in source.text.splitlines():
            clean = line.strip().strip("|").strip()
            if clean and pattern.search(clean):
                item = f"{source.path.name}: {clean}"
                if item not in lines:
                    lines.append(item)
            if len(lines) >= max_lines:
                return lines
    return lines


def _extract_metrics(text: str) -> dict[str, str]:
    metrics: dict[str, str] = {}
    for key in ("PER", "PBR", "ROE", "EPS", "BPS", "OPM", "EV/EBITDA"):
        m = re.search(rf"(?i)\b{re.escape(key)}\b\s*[:|]?\s*([+-]?\d+(?:\.\d+)?%?x?)", text)
        if m:
            metrics[key.upper()] = m.group(1)
    for key in ("시가총액", "매출", "영업이익", "순이익", "영업이익률", "목표가"):
        m = re.search(rf"{re.escape(key)}\s*[:|]?\s*([0-9,.]+%?[^|\n\r]*)", text)
        if m:
            metrics[key] = m.group(1).strip()
    return metrics


def _metric_conflict_warnings(report_sources: list[MarkdownSource], factsheet: MarkdownSource | None) -> list[str]:
    if not report_sources or factsheet is None:
        return []
    report_metrics: dict[str, str] = {}
    for source in report_sources:
        report_metrics.update(_extract_metrics(source.text))
    factsheet_metrics = _extract_metrics(factsheet.text)
    warnings: list[str] = []
    for key, report_value in report_metrics.items():
        fact_value = factsheet_metrics.get(key)
        if fact_value and report_value and fact_value != report_value:
            warnings.append(f"metric conflict: {key} report={report_value} factsheet={fact_value}; factsheet preferred")
    return warnings[:10]


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _trim_pack_text(text: str, max_chars: int) -> tuple[str, bool]:
    if len(text) <= max_chars:
        return text, False
    marker = "\n\n[TRUNCATED] Debate Input Pack trimmed by character budget. See report_path/factsheet_path for originals."
    return text[: max_chars - len(marker)].rstrip() + marker, True


def _format_list(values: list[str]) -> str:
    return "\n".join(f"- {value}" for value in values) if values else "- 없음"


def build_debate_input_pack(
    *,
    target: Path | str,
    input_mode: str = "auto",
    reports_path: Path = REPORTS_PATH,
    factsheets_path: Path = FACTSHEETS_PATH,
    max_chars: int = 24_000,
    max_reports: int = 2,
) -> dict[str, Any]:
    requested = str(input_mode or "auto").strip().lower()
    if requested not in {"auto", "report_primary", "factsheet_only"}:
        requested = "auto"

    target_path = Path(str(target))
    seed: MarkdownSource | None = None
    code = ""
    name = ""
    warnings: list[str] = []
    if target_path.exists() and target_path.is_file():
        try:
            source_type = "report" if reports_path in target_path.parents else "factsheet"
            seed = _read_markdown(target_path, source_type)
            code = _norm_code(seed.code)
            name = seed.name
        except Exception as exc:
            warnings.append(f"target read failed: {target_path}: {exc}")
    else:
        raw = str(target).strip()
        code = _norm_code(raw) if re.fullmatch(r"\d{1,6}", raw) else ""
        name = "" if code else raw

    report_sources: list[MarkdownSource] = []
    factsheet_sources: list[MarkdownSource] = []

    if requested != "factsheet_only":
        report_sources, report_warnings = _latest_matching_sources(
            reports_path,
            code=code,
            name=name,
            source_type="report",
            max_items=max_reports,
        )
        warnings.extend(report_warnings)
    if seed and seed.source_type == "report" and all(src.path != seed.path for src in report_sources):
        report_sources = [seed, *report_sources][:max_reports]

    factsheet_sources, fact_warnings = _latest_matching_sources(
        factsheets_path,
        code=code,
        name=name,
        source_type="factsheet",
        max_items=1,
    )
    warnings.extend(fact_warnings)
    if seed and seed.source_type == "factsheet" and all(src.path != seed.path for src in factsheet_sources):
        factsheet_sources = [seed]

    factsheet = factsheet_sources[0] if factsheet_sources else None
    if not code:
        code = _norm_code((report_sources[0].code if report_sources else "") or (factsheet.code if factsheet else ""))
    if not name:
        name = (report_sources[0].name if report_sources else "") or (factsheet.name if factsheet else "") or str(target)

    if requested == "report_primary" and not report_sources:
        raise DebateInputError("Report is required for input_mode=report_primary, but no matching report was found.")

    if report_sources and requested != "factsheet_only":
        mode_used = "report_primary"
    elif factsheet:
        mode_used = "factsheet_fallback"
        warnings.append("Report 없음 - Factsheet 기반 심층토론으로 fallback")
    else:
        raise DebateInputError("Report 또는 Factsheet가 필요합니다.")

    primary_sources = report_sources if mode_used == "report_primary" else ([factsheet] if factsheet else [])
    factsheet_lines = _collect_lines([factsheet], _METRIC_RE, max_lines=24) if factsheet else []
    recent_lines = _collect_lines(primary_sources + ([factsheet] if factsheet else []), _NEWS_RE, max_lines=18)
    source_warnings = _collect_lines(primary_sources + ([factsheet] if factsheet else []), _WARNING_RE, max_lines=18)
    source_warnings.extend(_metric_conflict_warnings(report_sources, factsheet))
    warnings.extend(w for w in source_warnings if w not in warnings)

    pack = {
        "stock_name": name,
        "stock_code": code,
        "input_source": mode_used,
        "report_paths": [str(src.path) for src in report_sources],
        "factsheet_path": str(factsheet.path) if factsheet else "",
        "report_generated_at": report_sources[0].modified_at if report_sources else "",
        "factsheet_generated_at": factsheet.modified_at if factsheet else "",
        "report_summary": _collect_bucket(primary_sources, "report_summary"),
        "investment_thesis": _collect_bucket(primary_sources, "investment_thesis"),
        "key_catalysts": _collect_bucket(primary_sources, "key_catalysts"),
        "valuation_logic": _collect_bucket(primary_sources, "valuation_logic"),
        "target_price_or_price_scenario": _collect_bucket(primary_sources, "target_price_or_price_scenario"),
        "financial_snapshot": _collect_bucket(primary_sources + ([factsheet] if factsheet else []), "financial_snapshot"),
        "risk_factors": _collect_bucket(primary_sources + ([factsheet] if factsheet else []), "risk_factors"),
        "bear_case": _collect_bucket(primary_sources, "bear_case"),
        "data_gaps": _collect_bucket(primary_sources + ([factsheet] if factsheet else []), "data_gaps"),
        "source_quality_warnings": warnings,
        "factsheet_key_numbers": factsheet_lines,
        "recent_filings_or_news": recent_lines,
        "user_decision_questions": _collect_bucket(primary_sources, "user_decision_questions"),
    }

    raw_report_length = sum(src.raw_length for src in report_sources)
    raw_factsheet_length = factsheet.raw_length if factsheet else 0
    text = "\n".join(
        [
            "# Debate Input Pack",
            "",
            f"stock_name: {name}",
            f"stock_code: {code or 'unknown'}",
            f"input_source: {mode_used}",
            f"report_paths: {', '.join(pack['report_paths']) or 'none'}",
            f"factsheet_path: {pack['factsheet_path'] or 'none'}",
            "",
            "## Source Policy",
            "- Report is the primary source for thesis/scenario discussion when input_source=report_primary.",
            "- Factsheet is the source of truth for numeric verification.",
            "- If Report and Factsheet conflict, prefer Factsheet and flag the conflict.",
            "- Do not invent figures, filings, news, customers, products, or forecasts.",
            "",
            "## Report Summary",
            str(pack["report_summary"]),
            "",
            "## Investment Thesis",
            str(pack["investment_thesis"]),
            "",
            "## Key Catalysts",
            str(pack["key_catalysts"]),
            "",
            "## Valuation Logic",
            str(pack["valuation_logic"]),
            "",
            "## Target Price Or Price Scenario",
            str(pack["target_price_or_price_scenario"]),
            "",
            "## Financial Snapshot",
            str(pack["financial_snapshot"]),
            "",
            "## Risk Factors",
            str(pack["risk_factors"]),
            "",
            "## Bear Case",
            str(pack["bear_case"]),
            "",
            "## Data Gaps",
            str(pack["data_gaps"]),
            "",
            "## Factsheet Key Numbers",
            _format_list(factsheet_lines),
            "",
            "## Recent Filings Or News",
            _format_list(recent_lines),
            "",
            "## Source Quality Warnings",
            _format_list(warnings),
            "",
            "## User Decision Questions",
            str(pack["user_decision_questions"]),
        ]
    )
    text, trimmed = _trim_pack_text(text, max_chars)

    pack_meta = {
        "token_estimate": _estimate_tokens(text),
        "raw_token_estimate": _estimate_tokens(
            "\n\n".join([src.text for src in report_sources] + ([factsheet.text] if factsheet else []))
        ),
        "max_chars": max_chars,
        "trimmed": trimmed,
        "report_raw_length": raw_report_length,
        "factsheet_raw_length": raw_factsheet_length,
        "source_summary": (
            f"{mode_used}; reports={len(report_sources)}; "
            f"factsheet={'yes' if factsheet else 'no'}"
        ),
        "warnings": warnings,
    }

    return {
        "metadata": {"input_mode": mode_used, "report_paths": pack["report_paths"], "factsheet_path": pack["factsheet_path"]},
        "body": text,
        "full_text": text,
        "ticker": code,
        "name": name,
        "path": Path(pack["report_paths"][0]) if pack["report_paths"] else (factsheet.path if factsheet else None),
        "report_paths": [Path(p) for p in pack["report_paths"]],
        "factsheet_path": Path(pack["factsheet_path"]) if pack["factsheet_path"] else None,
        "input_mode": mode_used,
        "input_pack": pack_meta,
        "source_quality_warnings": warnings,
        "report_raw_length": raw_report_length,
        "factsheet_raw_length": raw_factsheet_length,
        "db_quality_score": None,
        "enrichment_missing_count": None,
    }
