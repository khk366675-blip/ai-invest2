"""Stock Detail assembly helper.

Reads from existing generated artifacts only — no external API calls, no LLM
calls, no stock_database.db inclusion filter.

Sources:
  - data/candidate_registry.csv
  - data/news_source_items.json
  - data/news_source_status.json
  - data/news_impacts.json
  - data/action_queue.json
  - data/action_queue_state.json
  - data/portfolio_manager_report.json
  - data/portfolio_positions.csv
  - RADAR_PATH/*.csv        (오늘의후보_*.csv)
  - FACTSHEETS_PATH/*.md   (Obsidian factsheets)
  - PORTFOLIO_NOTES_PATH/*.md  (debate notes)

Missing data is returned as null/[]/missing_sections/warnings — never a crash.
pipeline_status summarises work state, not investment conclusions.
Naver weak news is shown in naver_news section but marked review_only=True
and must not appear in news_impacts unless an independent impact reason exists.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from backend.report_quality import build_factsheet_quality
from config import (
    ACTION_QUEUE_JSON_PATH,
    ACTION_QUEUE_STATE_PATH,
    CANDIDATE_REGISTRY_CSV,
    FACTSHEETS_PATH,
    FOCUSED_STOCKS_JSON_PATH,
    NEWS_IMPACTS_JSON_PATH,
    NEWS_SOURCE_ITEMS_JSON_PATH,
    PORTFOLIO_NOTES_PATH,
    PORTFOLIO_POSITIONS_PATH,
    PORTFOLIO_REPORT_JSON_PATH,
    RADAR_PATH,
    REPORTS_PATH,
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _parse_datetime(value: Any) -> datetime | None:
    """Parse common local artifact date strings without raising."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text).replace(tzinfo=None)
    except Exception:
        pass
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y.%m.%d %H:%M",
        "%Y-%m-%d",
        "%Y.%m.%d",
        "%Y%m%d",
    ):
        try:
            return datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt)
        except Exception:
            continue
    return None


def _iso_or_none(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def _safe_read_json(path: Path, warnings: list[str], label: str) -> Any:
    try:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        warnings.append(f"{label} JSON 파싱 실패: {exc}")
        return None


def _match(item_code: str, item_name: str, code: str, name: str) -> bool:
    """True if item matches the requested code or name (either is sufficient)."""
    if code and str(item_code or "").strip() == code:
        return True
    if name and str(item_name or "").strip() == name:
        return True
    return False


def _parse_frontmatter(content: str) -> dict:
    """Parse simple YAML frontmatter (--- ... ---). Returns key→str dict."""
    result: dict = {}
    if not content.startswith("---"):
        return result
    end = content.find("\n---", 3)
    if end < 0:
        return result
    for line in content[3:end].splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        result[key.strip()] = val.strip().strip('"')
    return result


# ── Factsheet structured parser ────────────────────────────────────────────────

_VALUATION_HEADINGS = ["밸류에이션", "Valuation", "밸류에이션 요약"]
_FINANCIAL_HEADINGS = ["재무 요약", "재무요약", "Financial Summary", "재무 시계열", "재무시계열"]
_KEY_POINTS_HEADINGS = ["핵심 투자 포인트", "투자 포인트", "핵심 포인트", "Key Points", "핵심투자포인트"]
_RISK_HEADINGS = ["리스크", "위험 요인", "위험요인", "리스크 요인"]
_CHECK_ITEMS_HEADINGS = ["확인 필요 항목", "확인 필요", "확인필요항목", "추가 확인"]

_VALUATION_KEY_MAP: dict[str, frozenset] = {
    "PER": frozenset({"per", "p/e", "주가수익비율", "per(배)", "per (배)", "per(ttm)", "per (ttm)"}),
    "PBR": frozenset({"pbr", "p/b", "주가순자산비율", "pbr(배)", "pbr (배)"}),
    "EV/EBITDA": frozenset({"ev/ebitda", "ev_ebitda", "ev ebitda", "ev/에비타", "ev/ebitda(배)", "ev/ebitda (배)"}),
    "배당수익률": frozenset({"배당수익률", "배당 수익률", "배당수익율", "dy", "배당율", "배당수익률(%)", "배당수익률(%)"}),
    "시가총액": frozenset({"시가총액", "시총", "market cap", "시가 총액", "시총(억원)", "시총(조원)"}),
}
_MD_SEP_RE = re.compile(r'^[-:\s]+$')

# All names we recognize as financial metric headers (used for table format detection)
_KNOWN_METRIC_ALIASES: frozenset[str] = frozenset({
    # Valuation
    "per", "pbr", "ev/ebitda", "ev_ebitda", "ev ebitda", "ev/에비타",
    "배당수익률", "배당수익율", "배당 수익률", "배당율", "dy",
    "시가총액", "시총", "market cap", "p/e", "p/b",
    # Financial / profitability
    "roe", "roa", "opm", "영업이익률", "순이익률", "net margin",
    "매출", "매출액", "revenue",
    "영업이익", "operating income",
    "순이익", "net income", "net profit",
    "fcf", "ocf", "ebitda",
    "부채비율", "debt ratio", "icr",
    "eps", "bps", "dps",
})
# Words that mark the first cell of a vertical-table label header row
_LABEL_HEADER_WORDS: frozenset[str] = frozenset({
    "항목", "지표", "구분", "지표명", "항목명",
    "item", "key", "label", "category",
})
# Words that mark the second cell of a vertical-table label header row
_VALUE_HEADER_WORDS: frozenset[str] = frozenset({
    "값", "수치", "내용", "금액",
    "value", "amount",
})


def _extract_md_section(content: str, heading: str) -> str | None:
    """Return body text of the markdown section with the given heading.

    Scans lines for a heading match (any level), then collects lines until
    a heading of equal or higher level is found. Returns None if not found.
    """
    lines = content.splitlines()
    found = False
    heading_level = 0
    section_lines: list[str] = []
    for line in lines:
        if not found:
            m = re.match(r'^(#{1,6})\s+(.+)$', line)
            if m and m.group(2).strip() == heading.strip():
                found = True
                heading_level = len(m.group(1))
        else:
            m = re.match(r'^(#{1,6})\s+', line)
            if m and len(m.group(1)) <= heading_level:
                break
            section_lines.append(line)
    if not found:
        return None
    return "\n".join(section_lines).strip()


def _find_md_section(content: str, headings: list[str]) -> tuple[str | None, str | None]:
    """Return (heading_found, section_text) for first matching heading."""
    for heading in headings:
        text = _extract_md_section(content, heading)
        if text is not None:
            return heading, text
    return None, None


def _parse_table_rows(text: str) -> list[list[str]]:
    """Split markdown table text into rows of stripped cell strings.

    Separator rows (|---|---|) are excluded.  Leading/trailing empty strings
    from the pipe-split are discarded.
    """
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        parts = [p for p in parts if p]
        if not parts:
            continue
        if all(_MD_SEP_RE.match(p) for p in parts):
            continue
        rows.append(parts)
    return rows


def _is_metric_name(text: str) -> bool:
    """Return True if text is a recognised financial metric alias."""
    return text.lower().strip() in _KNOWN_METRIC_ALIASES


def _detect_table_format(rows: list[list[str]]) -> str:
    """Classify a parsed row list as one of three table layouts.

    Returns
    -------
    'horizontal'
        First row = metric header names, second row = their values.
        Example::
            | PER | PBR | EV/EBITDA |
            |---|---|---|
            | 3.2 | 0.4 | 2.1 |
    'vertical_label_header'
        First row is a [항목, 값] style label row to skip; remaining rows
        are key/value pairs.
        Example::
            | 항목 | 값 |
            |---|---|
            | PER | 3.2 |
    'vertical'
        Default: first column = key, second column = value (no header row).
        Example::
            | PER | 3.2 |
            | PBR | 0.4 |
    """
    if not rows:
        return "vertical"

    first = rows[0]

    # ["항목","값"] / ["지표","수치"] / multi-column ["항목", year, year, ...] style
    if first and first[0].lower() in _LABEL_HEADER_WORDS:
        return "vertical_label_header"

    # All first-row cells are known metric names → horizontal header row
    if all(_is_metric_name(cell) for cell in first):
        return "horizontal"

    # 3+ column table with ≥ 2 recognised metric names in the first row
    if len(first) >= 3 and sum(_is_metric_name(c) for c in first) >= 2:
        return "horizontal"

    return "vertical"


def _parse_md_table_kv(text: str, warnings: list[str] | None = None) -> dict[str, str]:
    """Parse a markdown table into a key→value dict supporting two layouts.

    Layout A — vertical key/value (default)::

        | PER | 12.5배 |
        | PBR | 1.8배  |

    Layout B — horizontal header/value::

        | PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |
        |---|---|---|---|---|
        | 3.2 | 0.4 | 2.1 | 5.1% | 8,000억 |

    A ``[항목, 값]`` label row is recognised and skipped automatically.

    Values are preserved as strings — %, 배, 억/조 units and commas are
    allowed.  Empty values become ``"-"``.

    Parameters
    ----------
    text:
        Raw text of the markdown section (heading already stripped).
    warnings:
        Optional mutable list; parse issues are appended here.
    """
    rows = _parse_table_rows(text)
    if not rows:
        return {}

    fmt = _detect_table_format(rows)
    result: dict[str, str] = {}

    if fmt == "horizontal":
        headers = rows[0]
        if len(rows) < 2:
            if warnings is not None:
                warnings.append("가로형 테이블에 수치 행이 없음")
            return {}
        values = rows[1]
        if len(headers) != len(values) and warnings is not None:
            warnings.append(
                f"테이블 컬럼 수 불일치 (헤더 {len(headers)}개 vs 값 {len(values)}개)"
            )
        for i, header in enumerate(headers):
            val = values[i] if i < len(values) else "-"
            result[header] = val if val else "-"

    elif fmt == "vertical_label_header":
        for row in rows[1:]:
            if len(row) >= 2:
                key, value = row[0], row[1]
                if key:
                    result[key] = value if value else "-"
            elif len(row) == 1 and row[0]:
                result[row[0]] = "-"

    else:  # vertical
        for row in rows:
            if len(row) >= 2:
                key, value = row[0], row[1]
                if key:
                    result[key] = value if value else "-"
            elif len(row) == 1 and row[0]:
                result[row[0]] = "-"

    return result


def _parse_md_list_items(text: str) -> list[str]:
    """Parse bullet or numbered list items from markdown text."""
    items: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r'^(?:[-*+]|\d+\.)\s+(.+)$', line)
        if m:
            items.append(m.group(1).strip())
    return items


def _normalize_valuation_kv(raw_kv: dict[str, str]) -> dict[str, str]:
    """Map raw table keys to standard valuation key names (PER/PBR/etc.)."""
    result: dict[str, str] = {}
    for raw_key, value in raw_kv.items():
        normalized = raw_key.lower().strip()
        for std_key, aliases in _VALUATION_KEY_MAP.items():
            if normalized in aliases:
                result[std_key] = value
                break
    return result


def _parse_factsheet_structured(content: str) -> dict:
    """Parse Factsheet markdown into structured fields.

    Returns a dict with:
      valuation        – standard valuation keys (PER, PBR, EV/EBITDA, 배당수익률, 시가총액)
      financial_summary – list of {key, value} rows from financial section
      key_points        – list of bullet items
      risks             – list of bullet items
      check_items       – list of bullet items
      parse_status      – 'ok' | 'partial' | 'failed' | 'not_found'
      missing_sections  – section names not found in markdown
      parse_warnings    – human-readable parse issues
    """
    parse_warnings: list[str] = []
    missing_sections: list[str] = []

    # Strip frontmatter
    body = content
    if content.startswith("---"):
        end = content.find("\n---", 3)
        if end >= 0:
            body = content[end + 4:]

    # ── Valuation ──────────────────────────────────────────────────────────────
    _, val_text = _find_md_section(body, _VALUATION_HEADINGS)
    valuation: dict[str, str] | None = None
    if val_text is not None:
        val_w: list[str] = []
        raw_kv = _parse_md_table_kv(val_text, warnings=val_w)
        parse_warnings.extend(val_w)
        valuation = _normalize_valuation_kv(raw_kv)
        if not valuation:
            parse_warnings.append(
                "Factsheet는 있으나 밸류에이션 섹션 핵심 수치 파싱 실패 — 원문에서 직접 확인 필요"
            )
    else:
        missing_sections.append("valuation")

    # ── Financial Summary ──────────────────────────────────────────────────────
    _, fin_text = _find_md_section(body, _FINANCIAL_HEADINGS)
    financial_summary: list[dict[str, str]] | None = None
    if fin_text is not None:
        fin_w: list[str] = []
        kv = _parse_md_table_kv(fin_text, warnings=fin_w)
        parse_warnings.extend(fin_w)
        if kv:
            financial_summary = [{"key": k, "value": v} for k, v in kv.items()]
        if not financial_summary:
            parse_warnings.append(
                "Factsheet는 있으나 재무 요약 섹션 수치 파싱 실패 — 원문에서 직접 확인 필요"
            )
    else:
        missing_sections.append("financial_summary")

    # ── Key Points ────────────────────────────────────────────────────────────
    _, kp_text = _find_md_section(body, _KEY_POINTS_HEADINGS)
    key_points: list[str] | None = None
    if kp_text is not None:
        items = _parse_md_list_items(kp_text)
        key_points = items if items else None

    # ── Risks ─────────────────────────────────────────────────────────────────
    _, risk_text = _find_md_section(body, _RISK_HEADINGS)
    risks: list[str] | None = None
    if risk_text is not None:
        items = _parse_md_list_items(risk_text)
        risks = items if items else None

    # ── Check Items ───────────────────────────────────────────────────────────
    _, check_text = _find_md_section(body, _CHECK_ITEMS_HEADINGS)
    check_items: list[str] | None = None
    if check_text is not None:
        items = _parse_md_list_items(check_text)
        check_items = items if items else None

    # ── Parse status ──────────────────────────────────────────────────────────
    has_any = any(
        x is not None
        for x in [valuation, financial_summary, key_points, risks, check_items]
    )
    if has_any and not parse_warnings:
        parse_status = "ok"
    elif has_any:
        parse_status = "partial"
    elif parse_warnings:
        parse_status = "failed"
    else:
        parse_status = "not_found"

    return {
        "valuation": valuation,
        "financial_summary": financial_summary,
        "key_points": key_points,
        "risks": risks,
        "check_items": check_items,
        "parse_status": parse_status,
        "missing_sections": missing_sections,
        "parse_warnings": parse_warnings,
    }


# ── Section A: Candidate Registry ─────────────────────────────────────────────


def _load_candidate(code: str, name: str, warnings: list[str]) -> tuple[dict, str]:
    try:
        if not CANDIDATE_REGISTRY_CSV.exists():
            return {}, "missing"
        df = pd.read_csv(
            CANDIDATE_REGISTRY_CSV, dtype=str,
            encoding="utf-8-sig", keep_default_na=False,
        )
        if df.empty:
            return {}, "missing"
        mask = pd.Series([False] * len(df), index=df.index)
        if code and "code" in df.columns:
            mask |= df["code"].str.strip() == code
        if name and "name" in df.columns:
            mask |= df["name"].str.strip() == name
        rows = df[mask]
        if rows.empty:
            return {}, "missing"
        return rows.iloc[-1].to_dict(), "ok"
    except Exception as exc:
        warnings.append(f"candidate_registry 로드 실패: {exc}")
        return {}, "error"


# ── Section B: Radar ──────────────────────────────────────────────────────────


def _load_radar(code: str, name: str, warnings: list[str]) -> tuple[list[dict], str]:
    try:
        if not RADAR_PATH.exists():
            return [], "missing"
        results: list[dict] = []
        for csv_path in sorted(RADAR_PATH.glob("오늘의후보_*.csv")):
            try:
                df = pd.read_csv(
                    csv_path, dtype=str,
                    encoding="utf-8-sig", keep_default_na=False,
                )
                radar_key = csv_path.stem.split("_")[-1]
                # A-D use '종목코드'/'종목명'; E-F use 'code'/'name'
                code_col = "code" if "code" in df.columns else "종목코드"
                name_col = "name" if "name" in df.columns else "종목명"
                mask = pd.Series([False] * len(df), index=df.index)
                if code and code_col in df.columns:
                    mask |= df[code_col].str.strip() == code
                if name and name_col in df.columns:
                    mask |= df[name_col].str.strip() == name
                for _, row in df[mask].iterrows():
                    rec = row.to_dict()
                    rec["_radar"] = radar_key
                    results.append(rec)
            except Exception as exc:
                warnings.append(f"Radar CSV {csv_path.name} 로드 실패: {exc}")
        return results, ("ok" if results else "missing")
    except Exception as exc:
        warnings.append(f"Radar 디렉터리 접근 실패: {exc}")
        return [], "error"


# ── Section C: Factsheet ──────────────────────────────────────────────────────


def _load_factsheet(code: str, name: str, warnings: list[str]) -> tuple[dict, str]:
    empty: dict = {"exists": False}
    try:
        if not FACTSHEETS_PATH.exists():
            return empty, "missing"
        for md_path in sorted(FACTSHEETS_PATH.glob("*.md")):
            if md_path.stem.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                fm = _parse_frontmatter(content)
                fm_code = str(fm.get("종목코드") or fm.get("code") or "").strip().strip('"')
                fm_name = str(fm.get("종목명") or fm.get("name") or md_path.stem).strip()
                if not _match(fm_code, fm_name, code, name):
                    continue
                # Build short preview (skip frontmatter)
                lines = content.splitlines()
                in_fm, past_fm = False, False
                preview_lines: list[str] = []
                for i, line in enumerate(lines):
                    if i == 0 and line.strip() == "---":
                        in_fm = True
                        continue
                    if in_fm and line.strip() == "---":
                        past_fm = True
                        in_fm = False
                        continue
                    if past_fm and line.strip():
                        preview_lines.append(line.strip())
                        if len(preview_lines) >= 3:
                            break
                safe_fm = {
                    k: fm[k]
                    for k in ("종목명", "종목코드", "현재가", "PER", "PBR", "ROE", "시가총액")
                    if k in fm
                }
                try:
                    structured = _parse_factsheet_structured(content)
                except Exception as _exc:
                    structured = {
                        "valuation": None,
                        "financial_summary": None,
                        "key_points": None,
                        "risks": None,
                        "check_items": None,
                        "parse_status": "failed",
                        "missing_sections": [],
                        "parse_warnings": [f"구조화 파싱 오류: {_exc}"],
                    }
                return {
                    "exists": True,
                    "path": str(md_path),
                    "title": fm_name or md_path.stem,
                    "updated_at": datetime.fromtimestamp(
                        md_path.stat().st_mtime
                    ).strftime("%Y-%m-%d %H:%M"),
                    "preview": "\n".join(preview_lines)[:300],
                    "frontmatter": safe_fm,
                    "structured": structured,
                }, "ok"
            except Exception as exc:
                warnings.append(f"Factsheet {md_path.name} 읽기 실패: {exc}")
        return empty, "missing"
    except Exception as exc:
        warnings.append(f"Factsheet 디렉터리 접근 실패: {exc}")
        return empty, "error"


def _load_reports(code: str, name: str, warnings: list[str]) -> tuple[dict, str]:
    empty: dict = {"exists": False, "items": [], "count": 0}
    try:
        if not REPORTS_PATH.exists():
            return empty, "missing"
        matches: list[tuple[float, Path, str, str]] = []
        code = str(code or "").strip()
        name = str(name or "").strip()

        for md_path in REPORTS_PATH.rglob("*.md"):
            if md_path.name.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                fm = _parse_frontmatter(content)
                fm_code = str(fm.get("종목코드") or fm.get("code") or fm.get("ticker") or "").strip().strip('"')
                fm_name = str(fm.get("종목명") or fm.get("name") or md_path.stem).strip()
                haystack = f"{md_path.stem}\n{fm_name}\n{fm_code}\n{content[:4000]}"
                matched_by = ""
                if code and (code == fm_code or code in haystack):
                    matched_by = "code"
                elif name and name in haystack:
                    matched_by = "name"
                if matched_by:
                    matches.append((md_path.stat().st_mtime, md_path, fm_name, matched_by))
            except Exception as exc:
                warnings.append(f"Report {md_path.name} 읽기 실패: {exc}")

        if not matches:
            return empty, "missing"
        matches.sort(key=lambda row: row[0], reverse=True)
        items = [
            {
                "path": str(path),
                "filename": path.name,
                "title": title or path.stem,
                "updated_at": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
                "matched_by": matched_by,
            }
            for mtime, path, title, matched_by in matches[:2]
        ]
        return {
            "exists": True,
            "items": items,
            "count": len(matches),
            "latest_path": items[0]["path"],
            "latest_updated_at": items[0]["updated_at"],
        }, "ok"
    except Exception as exc:
        warnings.append(f"Report 디렉터리 접근 실패: {exc}")
        return empty, "error"


# ── Section D: Debate Note ────────────────────────────────────────────────────

_EMPTY_DEBATE: dict = {
    "exists": False, "path": None,
    "version": None,
    "action": None, "conviction": None,
    "weight_pct": None, "watch_weight_pct": None,
    "quality_score": None, "investment_score": None, "risk_score": None,
    "updated_at": None,
    "preview": "",
    "rounds": [],
    "synthesis": {},
    "source_quality_warnings": [],
}


def _parse_debate_json_block(content: str) -> dict:
    """Extract JSON block (```json ... ```) from a debate note."""
    m = re.search(r"```json\s*(\{.*?\})\s*```", content, re.DOTALL)
    if not m:
        return {}
    try:
        return json.loads(m.group(1))
    except Exception:
        return {}


def _extract_markdown_sections(content: str) -> dict[str, str]:
    """Extract section contents from a markdown file by headings."""
    sections = {}
    current_heading = None
    current_lines = []
    
    for line in content.splitlines():
        m = re.match(r'^##\s+(.+)$', line)
        if m:
            if current_heading:
                sections[current_heading] = "\n".join(current_lines).strip()
            h_name = m.group(1).strip()
            # Clean heading number prefixes like '1. ', '2. '
            h_name_clean = re.sub(r'^\d+[\.\s]*', '', h_name).strip()
            current_heading = h_name_clean
            current_lines = []
        else:
            if current_heading is not None:
                current_lines.append(line)
                
    if current_heading:
        sections[current_heading] = "\n".join(current_lines).strip()
        
    return sections


def _load_debate(code: str, name: str, warnings: list[str]) -> tuple[dict, str]:
    try:
        if not PORTFOLIO_NOTES_PATH.exists():
            return dict(_EMPTY_DEBATE), "missing"
        candidates: list[tuple[float, Path, str]] = []
        for md_path in PORTFOLIO_NOTES_PATH.glob("*.md"):
            if md_path.stem.startswith("_"):
                continue
            try:
                content = md_path.read_text(encoding="utf-8", errors="replace")
                # Match: code in file content, OR name in filename stem
                if (code and code in content) or (name and name in md_path.stem):
                    candidates.append((md_path.stat().st_mtime, md_path, content))
            except Exception:
                pass
        if not candidates:
            return dict(_EMPTY_DEBATE), "missing"
        candidates.sort(key=lambda x: x[0], reverse=True)
        _, md_path, content = candidates[0]
        
        fm = _parse_frontmatter(content)
        parsed = _parse_debate_json_block(content)
        
        if not parsed:
            # Only append JSON warning if the file was expected to have it
            is_v2 = (fm.get("version") == "debate_v2")
            has_json_block_indicator = "```json" in content
            if is_v2 or has_json_block_indicator:
                warnings.append(f"Debate note JSON 파싱 실패: {md_path.name}")
            
            # Extract section contents directly from the markdown
            sections = _extract_markdown_sections(content)
            
            bull_content = ""
            bear_content = ""
            skep_content = ""
            summary_content = ""
            questions_content = ""
            
            for key, val in sections.items():
                key_lower = key.lower()
                if "bull" in key_lower or "상승" in key_lower:
                    bull_content = val
                elif "bear" in key_lower or "하락" in key_lower or "비관" in key_lower:
                    bear_content = val
                elif "skeptical" in key_lower or "contrarian" in key_lower or "의문" in key_lower or "반대" in key_lower:
                    skep_content = val
                elif "summary" in key_lower or "요약" in key_lower or "쟁점" in key_lower:
                    summary_content = val
                elif "질문" in key_lower or "확인" in key_lower or "check" in key_lower:
                    if "모니터링" not in key_lower and "fit" not in key_lower:
                        questions_content = val
            
            # Build rounds and synthesis to mimic debate_v2
            rounds = []
            messages = []
            if bull_content:
                messages.append({
                    "agent": "Bull Analyst",
                    "role": "Bull Analyst",
                    "perspective": "bull",
                    "content": bull_content
                })
            if bear_content:
                messages.append({
                    "agent": "Bear Analyst",
                    "role": "Bear Analyst",
                    "perspective": "bear",
                    "content": bear_content
                })
            if skep_content:
                messages.append({
                    "agent": "Skeptical Analyst",
                    "role": "Skeptical Analyst",
                    "perspective": "skeptical",
                    "content": skep_content
                })
                
            if messages:
                rounds.append({
                    "round": 1,
                    "type": "opening_arguments",
                    "messages": messages
                })
                
            synthesis = {
                "key_debates": _parse_md_list_items(summary_content) if summary_content else [],
                "must_check_data": _parse_md_list_items(questions_content) if questions_content else [],
                "bull_case_conditions": [],
                "bear_case_signals": [],
                "user_decision_checklist": [],
                "raw_summary": summary_content if not _parse_md_list_items(summary_content) else ""
            }
            
            if messages or synthesis["key_debates"] or synthesis["must_check_data"] or synthesis["raw_summary"]:
                parsed = {
                    "version": "debate_v2",
                    "rounds": rounds,
                    "synthesis": synthesis,
                    "source_quality_warnings": [],
                }
                
        preview_lines = [
            l for l in content.splitlines()
            if l.strip() and not l.startswith("#") and not l.startswith("---")
        ][:3]
        
        if parsed.get("version") == "debate_v2":
            return {
                "exists": True,
                "path": str(md_path),
                "version": "debate_v2",
                "updated_at": datetime.fromtimestamp(
                    md_path.stat().st_mtime
                ).strftime("%Y-%m-%d %H:%M"),
                "rounds": parsed.get("rounds") if isinstance(parsed.get("rounds"), list) else [],
                "synthesis": parsed.get("synthesis") if isinstance(parsed.get("synthesis"), dict) else {},
                "source_quality_warnings": (
                    parsed.get("source_quality_warnings")
                    if isinstance(parsed.get("source_quality_warnings"), list)
                    else []
                ),
                "preview": "\n".join(preview_lines)[:300],
            }, "ok"
            
        return {
            "exists": True,
            "path": str(md_path),
            "version": parsed.get("version") or fm.get("version") or "legacy",
            "updated_at": datetime.fromtimestamp(
                md_path.stat().st_mtime
            ).strftime("%Y-%m-%d %H:%M"),
            "action": parsed.get("action") or fm.get("recommendation") or fm.get("action"),
            "conviction": parsed.get("conviction") or fm.get("conviction"),
            "weight_pct": parsed.get("weight_pct") or fm.get("weight_pct"),
            "watch_weight_pct": parsed.get("watch_weight_pct") or fm.get("watch_weight_pct"),
            "quality_score": parsed.get("quality_score") or fm.get("quality_score"),
            "investment_score": parsed.get("investment_score") or fm.get("investment_score"),
            "risk_score": parsed.get("risk_score") or fm.get("risk_score"),
            "preview": "\n".join(preview_lines)[:300],
        }, "ok"
    except Exception as exc:
        warnings.append(f"Debate note 로드 실패: {exc}")
        return dict(_EMPTY_DEBATE), "error"


# ── Sections E/F: News Source Items ──────────────────────────────────────────


def _load_news_source_items(
    code: str, name: str, warnings: list[str]
) -> tuple[list[dict], list[dict], str]:
    """Return (filings, naver_news_items, source_status)."""
    data = _safe_read_json(NEWS_SOURCE_ITEMS_JSON_PATH, warnings, "news_source_items")
    if data is None:
        status = "missing" if not NEWS_SOURCE_ITEMS_JSON_PATH.exists() else "error"
        return [], [], status
    items = data.get("items") if isinstance(data.get("items"), list) else []
    filings: list[dict] = []
    naver: list[dict] = []
    for item in items:
        ic = str(item.get("code") or "").strip()
        iname = str(item.get("name") or "").strip()
        if not _match(ic, iname, code, name):
            continue
        source = str(item.get("source") or "")
        meta = item.get("metadata") or {}
        if source == "naver_news":
            naver.append({
                "title": item.get("title", ""),
                "date": item.get("date", ""),
                "url": item.get("url", ""),
                "summary": str(item.get("summary") or "")[:200],
                "category": item.get("category", ""),
                "match_status": meta.get("match_status", ""),
                "match_confidence": meta.get("match_confidence"),
                "quality": meta.get("quality", ""),
                "review_only": True,
                "direct_action_allowed": False,
            })
        elif source == "dart_filings":
            filings.append({
                "title": item.get("title", ""),
                "date": item.get("date", ""),
                "url": item.get("url", ""),
                "category": item.get("category", ""),
                "source": source,
                "importance_hint": meta.get("importance_hint", ""),
                "action_hint": meta.get("action_hint", ""),
            })
    status = "ok" if (filings or naver) else "missing"
    return filings, naver, status


# ── Section G: News Impacts ───────────────────────────────────────────────────


def _load_news_impacts(
    code: str, name: str, warnings: list[str]
) -> tuple[dict, str]:
    """Return ({"impacts": [...], "what_to_watch": [...]}, status)."""
    empty: dict = {"impacts": [], "what_to_watch": []}
    data = _safe_read_json(NEWS_IMPACTS_JSON_PATH, warnings, "news_impacts")
    if data is None:
        status = "missing" if not NEWS_IMPACTS_JSON_PATH.exists() else "error"
        return empty, status
    all_impacts = data.get("impacts") if isinstance(data.get("impacts"), list) else []
    all_wtw = data.get("what_to_watch") if isinstance(data.get("what_to_watch"), list) else []
    matched_impacts: list[dict] = []
    for impact in all_impacts:
        related = impact.get("related_candidates") or []
        if any(
            _match(str(r.get("code") or ""), str(r.get("name") or ""), code, name)
            for r in related
        ):
            matched_impacts.append({
                "id": impact.get("id", ""),
                "source_type": impact.get("source_type", ""),
                "source_title": impact.get("source_title", ""),
                "source_date": impact.get("source_date", ""),
                "date": impact.get("date", ""),
                "generated_at": impact.get("generated_at", ""),
                "impact_score": impact.get("impact_score"),
                "direction": impact.get("direction", ""),
                "what_it_means": impact.get("what_it_means") or [],
                "action_hints": impact.get("action_hints") or [],
            })
    matched_wtw = [
        {k: v for k, v in item.items() if k != "related_filings"}
        for item in all_wtw
        if _match(str(item.get("code") or ""), str(item.get("name") or ""), code, name)
    ]
    has_data = bool(matched_impacts or matched_wtw)
    return {"impacts": matched_impacts, "what_to_watch": matched_wtw}, (
        "ok" if has_data else "missing"
    )


# ── Section H: Action Queue ───────────────────────────────────────────────────


def _load_action_queue(
    code: str, name: str, warnings: list[str]
) -> tuple[list[dict], str]:
    data = _safe_read_json(ACTION_QUEUE_JSON_PATH, warnings, "action_queue")
    if data is None:
        status = "missing" if not ACTION_QUEUE_JSON_PATH.exists() else "error"
        return [], status
    state_raw = _safe_read_json(ACTION_QUEUE_STATE_PATH, warnings, "action_queue_state") or {}
    state_items: dict = state_raw.get("items") or {} if isinstance(state_raw, dict) else {}
    items = data.get("items") if isinstance(data.get("items"), list) else []
    matched: list[dict] = []
    for item in items:
        ic = str(item.get("code") or "").strip()
        iname = str(item.get("name") or "").strip()
        if not _match(ic, iname, code, name):
            continue
        item_id = item.get("id", "")
        override = state_items.get(item_id) or {}
        override = override if isinstance(override, dict) else {}
        effective_status = override.get("status") or item.get("status", "open")
        matched.append({
            "id": item_id,
            "type": item.get("type", ""),
            "priority": item.get("priority", ""),
            "status": effective_status,
            "title": item.get("title", ""),
            "reason": item.get("reason", ""),
            "action_hint": item.get("action_hint", ""),
            "due_date": item.get("due_date"),
            "created_at": item.get("created_at"),
            "source_date": item.get("source_date"),
            "metadata": item.get("metadata") or {},
            "health_flags": item.get("health_flags") or [],
            "age_reference_date": item.get("age_reference_date"),
            "age_days": item.get("age_days"),
            "related_filings": item.get("related_filings") or [],
            "snoozed_until": override.get("snoozed_until"),
            "user_note": override.get("user_note", ""),
        })
    try:
        from insights.action_queue import enrich_action_queue_health
        enriched = enrich_action_queue_health({"items": matched, "summary": {}})
        matched = enriched.get("items") if isinstance(enriched.get("items"), list) else matched
    except Exception as exc:
        warnings.append(f"stock_detail action_queue health enrichment failed: {exc}")
    return matched, ("ok" if matched else "missing")


# ── Section I: Portfolio ──────────────────────────────────────────────────────


def _load_portfolio(code: str, name: str, warnings: list[str]) -> tuple[dict, str]:
    """Load portfolio position from portfolio_positions.csv (P-1 schema).
    
    Returns position data with status, weights, and memo.
    Falls back to portfolio_manager_report.json candidates if CSV is missing.
    """
    # Primary: portfolio_positions.csv (P-1 schema)
    try:
        from portfolio.state import load_positions_with_status
        result = load_positions_with_status()
        
        # File doesn't exist - not configured yet
        if result["source_status"] == "not_configured":
            return {"in_positions": False, "in_candidates": False}, "not_configured"
        
        # File exists but parse error
        if result["source_status"] == "error":
            warnings.extend(result["warnings"])
            # Fall through to legacy fallback
        else:
            # File loaded successfully - search for position
            for position in result["positions"]:
                if position.get("code") == code:
                    return {
                        "in_positions": True,
                        "code": position.get("code", ""),
                        "name": position.get("name", ""),
                        "status": position.get("status", "unknown"),
                        "current_weight_pct": position.get("current_weight_pct", ""),
                        "target_weight_pct": position.get("target_weight_pct", ""),
                        "avg_price": position.get("avg_price", ""),
                        "quantity": position.get("quantity", ""),
                        "market_value": position.get("market_value", ""),
                        "memo": position.get("memo", ""),
                        "updated_at": position.get("updated_at", ""),
                    }, "ok"
    except Exception as exc:
        warnings.append(f"portfolio_positions 로드 실패: {exc}")
    
    # Fallback: portfolio_manager_report.json candidates (legacy)
    data = _safe_read_json(PORTFOLIO_REPORT_JSON_PATH, warnings, "portfolio_manager_report")
    if data is not None:
        for cand in (data.get("candidates") or []):
            ic = str(cand.get("code") or "").strip()
            iname = str(cand.get("name") or "").strip()
            if _match(ic, iname, code, name):
                return {
                    "in_candidates": True,
                    "action": cand.get("action"),
                    "conviction": cand.get("conviction"),
                    "quality_score": cand.get("quality_score"),
                    "investment_score": cand.get("investment_score"),
                    "risk_score": cand.get("risk_score"),
                    "current_weight_pct": cand.get("current_weight_pct"),
                    "recommended_weight_pct": cand.get("recommended_weight_pct"),
                    "reason": cand.get("reason", ""),
                }, "ok:legacy"
    
    return {"in_positions": False, "in_candidates": False}, "missing"


# ── pipeline_status ───────────────────────────────────────────────────────────


def _pipeline_status(factsheet: dict, debate: dict) -> str:
    """Pipeline status based on factsheet and debate availability."""
    has_fs = factsheet.get("exists", False)
    has_db = debate.get("exists", False)
    if has_fs and has_db:
        return "reviewed"
    if has_fs and not has_db:
        return "needs_factsheet_review"
    return "needs_pipeline"


def _source_candidate(
    source_type: str,
    title: str,
    value: Any,
    priority: int,
) -> dict | None:
    dt = _parse_datetime(value)
    if not dt:
        return None
    return {
        "dt": dt,
        "source_type": source_type,
        "title": str(title or ""),
        "priority": priority,
    }


def _latest_source_candidate(
    filings: list[dict],
    naver_news: list[dict],
    news_impacts: dict,
    action_queue: list[dict],
) -> dict | None:
    """Return latest parseable stock-specific source event.

    Event dates beat artifact generated_at where available. If dates tie, source
    priority follows DART filing, News Impact, Naver news, then Action Queue.
    """
    candidates: list[dict] = []
    for item in filings:
        cand = _source_candidate(
            "dart_filing",
            item.get("title", ""),
            item.get("date") or item.get("published_at") or item.get("received_at"),
            1,
        )
        if cand:
            candidates.append(cand)
    for impact in news_impacts.get("impacts") or []:
        cand = _source_candidate(
            "news_impact",
            impact.get("source_title", ""),
            impact.get("source_date") or impact.get("date") or impact.get("generated_at"),
            2,
        )
        if cand:
            candidates.append(cand)
    for item in news_impacts.get("what_to_watch") or []:
        cand = _source_candidate(
            "news_impact",
            item.get("reason", ""),
            item.get("latest_filing_date") or item.get("source_date") or item.get("date"),
            2,
        )
        if cand:
            candidates.append(cand)
    for item in naver_news:
        cand = _source_candidate(
            "naver_news",
            item.get("title", ""),
            item.get("date") or item.get("published_at"),
            3,
        )
        if cand:
            candidates.append(cand)
    for item in action_queue:
        cand = _source_candidate(
            "action_queue",
            item.get("title", ""),
            item.get("source_date") or item.get("created_at") or item.get("due_date"),
            4,
        )
        if cand:
            candidates.append(cand)
    if not candidates:
        return None
    return max(candidates, key=lambda x: (x["dt"], -x["priority"]))


def _freshness_status(
    label: str,
    updated_at: Any,
    exists: bool,
    latest_source: dict | None,
) -> tuple[str, bool, list[str]]:
    reasons: list[str] = []
    if not exists:
        if label == "factsheet":
            reasons.append("Factsheet 생성 이력이 없어 Pipeline/검토 작업이 필요합니다.")
            return "missing", True, reasons
        else:
            reasons.append("Debate note 생성 이력이 없어 검토 작업이 필요합니다.")
            return "missing", True, reasons
    updated_dt = _parse_datetime(updated_at)
    if not latest_source:
        reasons.append("비교 가능한 최신 원천 이벤트 날짜가 없어 최신으로 가정하지 않습니다.")
        return "unknown", True, reasons
    if not updated_dt:
        target = "Factsheet" if label == "factsheet" else "Debate note"
        reasons.append(f"{target} 업데이트 시각을 파싱할 수 없어 최신성 확인이 필요합니다.")
        return "unknown", True, reasons
    source_dt = latest_source["dt"]
    target = "Factsheet" if label == "factsheet" else "Debate note"
    source_label = {
        "dart_filing": "최신 DART 공시",
        "news_impact": "최신 News Impact",
        "naver_news": "최신 Naver 뉴스",
        "action_queue": "최신 Action Queue 항목",
    }.get(str(latest_source.get("source_type") or ""), "최신 원천")
    if updated_dt >= source_dt:
        return "fresh", False, [f"{target}가 {source_label} 이후에 갱신되었습니다."]
    return "stale", True, [f"{source_label}가 {target} 이후에 발생했습니다."]


def _build_freshness(
    factsheet: dict,
    debate: dict,
    filings: list[dict],
    naver_news: list[dict],
    news_impacts: dict,
    action_queue: list[dict],
) -> dict:
    latest = _latest_source_candidate(filings, naver_news, news_impacts, action_queue)
    fs_status, needs_fs, fs_reasons = _freshness_status(
        "factsheet", factsheet.get("updated_at"), bool(factsheet.get("exists")), latest
    )
    # Debate freshness check restored - for backward compatibility and test stability
    debate_status, needs_debate, debate_reasons = _freshness_status(
        "debate", debate.get("updated_at"), bool(debate.get("exists")), latest
    )
    reasons = fs_reasons + debate_reasons
    return {
        "latest_source_at": _iso_or_none(latest["dt"]) if latest else None,
        "latest_source_type": latest.get("source_type") if latest else None,
        "latest_source_title": latest.get("title") if latest else "",
        "factsheet_updated_at": factsheet.get("updated_at"),
        "debate_updated_at": debate.get("updated_at"),
        "factsheet_status": fs_status,
        "debate_status": debate_status,
        "needs_factsheet_refresh": needs_fs,
        "needs_debate_refresh": needs_debate,
        "reasons": reasons,
    }


# ── Public entry point ────────────────────────────────────────────────────────


def _load_focused(code: str) -> dict:
    """Return focused status for the given stock code."""
    try:
        if not FOCUSED_STOCKS_JSON_PATH.exists():
            return {"is_focused": False}
        data = json.loads(FOCUSED_STOCKS_JSON_PATH.read_text(encoding="utf-8"))
        match = next((i for i in data.get("items", []) if i.get("code") == code), None)
        if match:
            return {
                "is_focused": True,
                "reason": match.get("reason", ""),
                "updated_at": match.get("updated_at"),
                "created_at": match.get("created_at"),
            }
        return {"is_focused": False}
    except Exception:
        return {"is_focused": False}


def build_stock_detail(code: str, name: str = "") -> dict:
    """Assemble stock detail from existing generated artifacts.

    No external API calls. No LLM calls. No stock_database.db inclusion filter.
    Missing data is expressed via null/[]/missing_sections/warnings.

    Parameters
    ----------
    code : str
        6-digit KRX stock code (primary lookup key).
    name : str, optional
        Korean stock name (fallback / supplementary match).
    """
    code = str(code or "").strip()
    name = str(name or "").strip()
    warnings: list[str] = []
    missing_sections: list[str] = []
    source_status: dict[str, str] = {}

    if not code and not name:
        factsheet_quality = build_factsheet_quality(None)
        return {
            "code": "", "name": "",
            "generated_at": _now_iso(),
            "summary": {},
            "source_status": {},
            "missing_sections": ["code_or_name_required"],
            "warnings": ["code 또는 name 중 하나가 필요합니다."],
            "candidate": {}, "radar": [],
            "factsheet": {"exists": False, "report_quality": factsheet_quality},
            "debate": dict(_EMPTY_DEBATE),
            "filings": [], "naver_news": [],
            "news_impacts": {"impacts": [], "what_to_watch": []},
            "action_queue": [], "portfolio": {},
            "links": {"factsheet_path": None, "debate_note_path": None, "source_files": []},
        }

    # A: candidate_registry
    candidate, cand_status = _load_candidate(code, name, warnings)
    source_status["candidate_registry"] = cand_status
    if cand_status in ("missing", "error"):
        missing_sections.append("candidate_registry")
    # Enrich code/name from registry row
    if candidate:
        code = code or str(candidate.get("code") or "").strip()
        name = name or str(candidate.get("name") or "").strip()

    # B: radar
    radar_rows, radar_status = _load_radar(code, name, warnings)
    source_status["radar"] = radar_status
    if radar_status in ("missing", "error"):
        missing_sections.append("radar")

    # C: factsheet
    factsheet, fs_status = _load_factsheet(code, name, warnings)
    source_status["factsheet"] = fs_status
    if fs_status in ("missing", "error"):
        missing_sections.append("factsheet")
    if factsheet.get("exists") and not name:
        name = factsheet.get("title", "")

    # C2: reports (Debate v2 primary input)
    reports, reports_status = _load_reports(code, name, warnings)
    source_status["reports"] = reports_status

    # D: debate note (optional). Missing Debate is not a pipeline warning.
    debate, debate_status = _load_debate(code, name, warnings)
    source_status["debate_note"] = debate_status

    # E/F: news source items (filings + naver_news)
    filings, naver_news, ns_status = _load_news_source_items(code, name, warnings)
    source_status["news_source_items"] = ns_status

    # G: news_impacts
    ni_result, ni_status = _load_news_impacts(code, name, warnings)
    source_status["news_impacts"] = ni_status

    # H: action_queue
    aq_items, aq_status = _load_action_queue(code, name, warnings)
    source_status["action_queue"] = aq_status

    # I: portfolio
    portfolio, port_status = _load_portfolio(code, name, warnings)
    source_status["portfolio"] = port_status

    open_action_count = sum(1 for item in aq_items if item.get("status") == "open")
    freshness = _build_freshness(
        factsheet=factsheet,
        debate=debate,
        filings=filings,
        naver_news=naver_news,
        news_impacts=ni_result,
        action_queue=aq_items,
    )
    try:
        fs_path = Path(str(factsheet.get("path"))) if factsheet.get("path") else None
        factsheet["report_quality"] = build_factsheet_quality(fs_path, freshness=freshness)
    except Exception as exc:
        warnings.append(f"factsheet report_quality 점검 실패: {exc}")
        fallback_quality = build_factsheet_quality(None, freshness=freshness)
        fallback_quality["status"] = "unknown"
        fallback_quality["display_status"] = "판정 보류"
        fallback_quality["warnings"] = [f"분석 자료 품질 점검 실패: {exc}"]
        factsheet["report_quality"] = fallback_quality

    summary = {
        "pipeline_status": _pipeline_status(factsheet, debate),
        "candidate_status": str(candidate.get("action") or "") if candidate else "",
        "has_factsheet": factsheet.get("exists", False),
        "has_debate_note": debate.get("exists", False),
        "has_news": bool(filings or naver_news),
        "has_filings": bool(filings),
        "open_action_count": open_action_count,
        "needs_refresh": bool(
            freshness.get("needs_factsheet_refresh")
            or freshness.get("needs_debate_refresh")
        ),
        "needs_factsheet_refresh": freshness.get("needs_factsheet_refresh", False),
        "needs_debate_refresh": freshness.get("needs_debate_refresh", False),
        "latest_source_at": freshness.get("latest_source_at"),
    }

    focused = _load_focused(code) if code else {"is_focused": False}

    return {
        "code": code,
        "name": name,
        "generated_at": _now_iso(),
        "summary": summary,
        "freshness": freshness,
        "source_status": source_status,
        "missing_sections": missing_sections,
        "warnings": warnings,
        "focused": focused,
        "candidate": candidate,
        "radar": radar_rows,
        "factsheet": factsheet,
        "reports": reports,
        "debate_input": {
            "input_mode": "report_primary" if reports.get("exists") else "factsheet_fallback" if factsheet.get("exists") else "unavailable",
            "report_path": reports.get("latest_path"),
            "report_count": reports.get("count", 0),
            "factsheet_path": factsheet.get("path") if factsheet.get("exists") else None,
            "can_run": bool(reports.get("exists") or factsheet.get("exists")),
        },
        "debate": debate,
        "deep_debate": debate,
        "filings": filings,
        "naver_news": naver_news,
        "news_impacts": ni_result,
        "action_queue": aq_items,
        "portfolio": portfolio,
        "links": {
            "factsheet_path": factsheet.get("path") if factsheet.get("exists") else None,
            "debate_note_path": debate.get("path") if debate.get("exists") else None,
            "source_files": [],
        },
    }
