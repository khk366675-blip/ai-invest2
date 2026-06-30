"""Local markdown report source for News Impact.

This source reads existing local reports only. It does not call external APIs,
LLMs, or stock_database.db.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from config import FACTSHEETS_PATH, PORTFOLIO_NOTES_PATH, REPORTS_PATH
from insights.news_sources.schema import normalize_news_source_item, validate_news_source_item

TARGET_SECTIONS = {
    "최근 뉴스": ("news", "company"),
    "최근 공시": ("filing", "filing"),
    "AI 공시/뉴스 분석": ("report", "company"),
}
SECTION_ALIASES = {
    "최근 뉴스": ("최근 뉴스", "뉴스"),
    "최근 공시": ("최근 공시", "공시"),
    "AI 공시/뉴스 분석": ("AI 공시/뉴스 분석", "공시/뉴스 분석", "AI 뉴스 분석"),
}
CODE_RE = re.compile(r"\b\d{6}\b")
DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _strip_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta, parts[2]


def _report_identity(path: Path, meta: dict[str, str], body: str) -> tuple[str, str]:
    code = (
        meta.get("code")
        or meta.get("ticker")
        or meta.get("종목코드")
        or ""
    ).strip()
    if not code:
        match = CODE_RE.search(body) or CODE_RE.search(path.stem)
        code = match.group(0) if match else ""
    name = (
        meta.get("name")
        or meta.get("stock_name")
        or meta.get("종목명")
        or path.stem
    ).strip()
    return code, name


def _section_blocks(body: str) -> list[tuple[str, str]]:
    lines = body.splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_title = ""
    current_lines: list[str] = []
    for line in lines:
        match = re.match(r"^##\s+(.+?)\s*$", line)
        if match:
            if current_title:
                sections.append((current_title, current_lines))
            current_title = match.group(1).strip()
            current_lines = []
        elif current_title:
            current_lines.append(line)
    if current_title:
        sections.append((current_title, current_lines))
    return [(title, "\n".join(content)) for title, content in sections]


def _canonical_section(title: str) -> str:
    clean = title.strip()
    for canonical, aliases in SECTION_ALIASES.items():
        if any(alias in clean for alias in aliases):
            return canonical
    return ""


def _clean_candidate_line(line: str) -> str:
    text = line.strip()
    text = re.sub(r"^\s*[-*]\s+", "", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text)
    text = text.strip()
    if not text or text in {"---", "None", "없음"}:
        return ""
    if text.startswith("#") or text.startswith("|") or re.match(r"^https?://", text):
        return ""
    return text


def _item_date(text: str) -> str:
    match = DATE_RE.search(text)
    return match.group(1) if match else ""


def _items_from_section(
    path: Path,
    section: str,
    content: str,
    code: str,
    name: str,
    limit: int,
    report_type: str,
) -> list[dict[str, Any]]:
    source_type, category = TARGET_SECTIONS[section]
    if report_type == "portfolio_note":
        source_type = "report"
    items: list[dict[str, Any]] = []
    for line in content.splitlines():
        title = _clean_candidate_line(line)
        if not title:
            continue
        raw = {
            "source": "local_reports",
            "source_type": source_type,
            "date": _item_date(title),
            "title": title[:240],
            "code": code,
            "name": name,
            "summary": "로컬 보고서에서 추출",
            "category": category,
            "themes": [],
            "raw_text": "",
            "verified": False,
            "metadata": {
                "report_path": str(path),
                "section": section,
                "report_type": report_type,
            },
        }
        item = normalize_news_source_item(raw)
        ok, _ = validate_news_source_item(item)
        if ok:
            items.append(item)
        if len(items) >= limit:
            break
    return items


def _default_roots() -> list[tuple[Path, str]]:
    return [
        (FACTSHEETS_PATH, "factsheet"),
        (REPORTS_PATH, "report"),
        (PORTFOLIO_NOTES_PATH, "portfolio_note"),
    ]


def _normalize_roots(reports_path: Path | list[Path] | tuple[Path, ...] | None) -> list[tuple[Path, str]]:
    if reports_path is None:
        return _default_roots()
    if isinstance(reports_path, (list, tuple)):
        return [(Path(path), "report") for path in reports_path]
    return [(Path(reports_path), "report")]


def fetch_local_report_items(
    limit_per_report: int = 10,
    max_reports: int = 50,
    reports_path: Path | list[Path] | tuple[Path, ...] | None = None,
) -> dict:
    warnings: list[str] = []
    items: list[dict] = []
    source_status: dict[str, str] = {}
    roots = _normalize_roots(reports_path)

    try:
        per_report_limit = max(0, int(limit_per_report or 0))
        for root, report_type in roots:
            status_key = report_type
            try:
                if not root.exists() or not root.is_dir():
                    source_status[status_key] = "missing"
                    warnings.append(f"local report path not found: {root}")
                    continue
                report_paths = sorted(root.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:max_reports]
                if not report_paths:
                    source_status[status_key] = "empty"
                    continue
                source_status[status_key] = "ok"
                for path in report_paths:
                    try:
                        meta, body = _strip_frontmatter(path.read_text(encoding="utf-8"))
                        code, name = _report_identity(path, meta, body)
                        used = 0
                        for raw_section, content in _section_blocks(body):
                            section = _canonical_section(raw_section)
                            if not section or used >= per_report_limit:
                                continue
                            section_limit = per_report_limit - used
                            section_items = _items_from_section(
                                path, section, content, code, name, section_limit, report_type
                            )
                            items.extend(section_items)
                            used += len(section_items)
                    except Exception as exc:
                        warnings.append(f"local report parse failed: {path.name}: {exc}")
            except Exception as exc:
                source_status[status_key] = "error"
                warnings.append(f"local report path failed: {root}: {exc}")

        return {
            "source": "local_reports",
            "items": items,
            "status": "ok" if items else "empty",
            "warnings": warnings,
            "source_status": source_status,
            "generated_at": _now_iso(),
        }
    except Exception as exc:
        return {
            "source": "local_reports",
            "items": [],
            "status": "error",
            "warnings": [f"local_reports failed: {exc}"],
            "source_status": source_status,
            "generated_at": _now_iso(),
        }
