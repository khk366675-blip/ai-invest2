"""Candidate registry builder for debate_agent markdown outputs.

This module is deliberately rule-based. It parses previously generated
debate result markdown files and never calls an LLM or external API.
"""

from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

import yaml

from config import CANDIDATE_REGISTRY_CSV, FACTSHEETS_PATH, PORTFOLIO_NOTES_PATH, RADAR_PATH, REPORTS_PATH


FIELDS = [
    "code",
    "name",
    "date",
    "action",
    "include",
    "weight_pct",
    "watch_weight_pct",
    "conviction",
    "status",
    "sector",
    "theme",
    "risk_tags",
    "report_mode",
    "quality_grade",
    "quality_score",
    "quality_score_source",
    "investment_score",
    "optionality_score",
    "risk_score",
    "max_position_pct",
    "key_issues",
    "monitoring_triggers",
    "risk_summary",
    "source_file",
    "updated_at",
    "factsheet_path",
    "factsheet_type",
    "latest_factsheet_at",
]

VALID_ACTIONS = {"include", "watchlist", "watch", "speculative_watch", "data_required", "exclude"}

_FRONTMATTER_RE = re.compile(r"\A\s*---\s*\n(.*?)\n\s*---\s*", re.DOTALL)
_TABLE_ROW_RE = re.compile(r"^\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*$")
_DATE_IN_NAME_RE = re.compile(r"_(20\d{6})\.md$", re.IGNORECASE)
_PCT_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*%?")
_SECTION_RE = re.compile(r"^\s*##\s+(.+?)\s*$", re.MULTILINE)
_INDUSTRY_RE = re.compile(r"\*\*업종\*\*\s*:\s*([^\n]+)")
_QUALITY_GRADE_RE = re.compile(r"\*\*품질\s*등급\*\*\s*:\s*([a-zA-Z]+)")
_REPORT_MODE_RE = re.compile(r"\*\*리포트\s*모드\*\*\s*:\s*([A-Z_]+)")

THEME_KEYWORDS = {
    "OLED/디스플레이 장비": ("OLED", "OLEDoS", "디스플레이", "증착기"),
    "미용의료": ("리쥬란", "보툴리눔", "톡신", "의료기기", "화장품"),
    "반도체": ("반도체", "HBM", "메모리"),
    "전력기기": ("전력기기", "변압기", "전선"),
    "배당": ("배당", "고배당"),
    "수주/장비": ("수주", "프로젝트", "장비"),
    "AI인프라": ("AI", "데이터센터"),
}

_ACTION_KO = {
    "편입": "include",
    "관찰 보류": "watchlist",
    "관찰": "watchlist",
    "watchlist": "watchlist",
    "watch": "watch",
    "speculative_watch": "speculative_watch",
    "데이터 필요": "data_required",
    "데이터 보강 필요": "data_required",
    "data_required": "data_required",
    "제외": "exclude",
    "exclude": "exclude",
    "include": "include",
}

_CONVICTION_KO = {
    "높음": "high",
    "보통": "medium",
    "중간": "medium",
    "낮음": "low",
    "high": "high",
    "medium": "medium",
    "low": "low",
}


@dataclass(frozen=True)
class CandidateRecord:
    values: dict[str, str]
    sort_key: tuple[str, float, str]


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _default_input_dirs() -> list[Path]:
    return _dedupe_paths([PORTFOLIO_NOTES_PATH])


def _default_db_dirs() -> list[Path]:
    root = _repo_root()
    candidates = [
        FACTSHEETS_PATH,
        REPORTS_PATH,
        root / "01_Factsheets",
        root / "factsheets",
        root / "data",
    ]
    return _dedupe_paths(candidates)


def _dedupe_paths(paths: Iterable[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for path in paths:
        key = str(path)
        if key not in seen:
            seen.add(key)
            out.append(path)
    return out


def _extract_frontmatter(text: str) -> tuple[dict, str]:
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    raw = match.group(1)
    try:
        meta = yaml.safe_load(raw) or {}
    except yaml.YAMLError:
        meta = {}
    return meta, text[match.end():]


def _load_markdown(path: Path) -> tuple[dict, str, str]:
    text = path.read_text(encoding="utf-8")
    meta, body = _extract_frontmatter(text)
    return meta, body, text


def _extract_summary_table(body: str) -> dict[str, str]:
    section = _extract_section(body, "판단 요약")
    if not section:
        section = _extract_section(body, "최종 판단")
    rows: dict[str, str] = {}
    for line in section.splitlines():
        match = _TABLE_ROW_RE.match(line.strip())
        if not match:
            continue
        key, value = match.groups()
        key = _strip_md(key)
        value = _strip_md(value)
        if key and key not in {"항목", "---"} and not key.startswith("---"):
            rows[key] = value
    return rows


def _extract_markdown_table(section: str) -> list[dict[str, str]]:
    rows: list[list[str]] = []
    for line in section.splitlines():
        match = _TABLE_ROW_RE.match(line.strip())
        if not match:
            continue
        cells = [_strip_md(cell) for cell in line.strip().strip("|").split("|")]
        if cells and not all(set(cell) <= {"-", " "} for cell in cells):
            rows.append(cells)
    if len(rows) < 2:
        return []
    header = rows[0]
    out: list[dict[str, str]] = []
    for cells in rows[1:]:
        if len(cells) == len(header):
            out.append(dict(zip(header, cells)))
    return out


def _extract_section(body: str, title_prefix: str) -> str:
    matches = list(_SECTION_RE.finditer(body))
    for idx, match in enumerate(matches):
        title = match.group(1).strip()
        if title.startswith(title_prefix):
            start = match.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
            return body[start:end].strip()
    return ""


def _strip_md(value: object) -> str:
    text = "" if value is None else str(value).strip()
    text = re.sub(r"`|\*\*|__", "", text)
    text = re.sub(r"^[✅❌📋⚠️\s]+", "", text)
    return text.strip()


def _first(*values: object) -> str:
    for value in values:
        text = _strip_md(value)
        if text:
            return text
    return ""


def _normalize_action(value: str) -> str:
    text = _strip_md(value).lower()
    if text in VALID_ACTIONS:
        return text
    for key, action in _ACTION_KO.items():
        if key.lower() in text:
            return action
    return ""


def _normalize_conviction(value: str) -> str:
    text = _strip_md(value).lower()
    for key, conviction in _CONVICTION_KO.items():
        if key.lower() in text:
            return conviction
    return text


def _parse_bool(value: object) -> bool:
    text = _strip_md(value).lower()
    if text in {"true", "yes", "y", "1"}:
        return True
    if text in {"false", "no", "n", "0"}:
        return False
    if "편입" in text and "제외" not in text:
        return True
    return False


def _parse_number(value: object, default: float | None = None) -> float | None:
    match = _PCT_RE.search(_strip_md(value).replace(",", ""))
    if not match:
        return default
    return float(match.group(1))


def _fmt_number(value: float | None) -> str:
    if value is None:
        return ""
    if abs(value) < 0.00001:
        value = 0.0
    return f"{value:.1f}"


def _parse_score_and_source(value: str) -> tuple[str, str]:
    score = _parse_number(value)
    source = ""
    source_match = re.search(r"source\s*:\s*([^)]+)", value, re.IGNORECASE)
    if source_match:
        source = source_match.group(1).strip()
    return (_fmt_number(score), source)


def _join_tags(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ";".join(_strip_md(v) for v in value if _strip_md(v))
    text = _strip_md(value)
    text = text.strip("[]")
    parts = [p.strip().strip("\"'") for p in re.split(r"[,;]", text) if p.strip().strip("\"'")]
    return ";".join(parts)


def _parse_date(meta: dict, source: Path) -> str:
    raw = _first(meta.get("date"), meta.get("날짜"))
    if raw:
        raw = raw.replace(".", "-").replace("/", "-")
        if re.fullmatch(r"20\d{6}", raw):
            return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
        try:
            return datetime.fromisoformat(raw[:10]).strftime("%Y-%m-%d")
        except ValueError:
            pass
    match = _DATE_IN_NAME_RE.search(source.name)
    if match:
        raw = match.group(1)
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
    return ""


def _bullet_lines(section: str) -> list[str]:
    items: list[str] = []
    for line in section.splitlines():
        stripped = line.strip()
        stripped = re.sub(r"^>\s*", "", stripped)
        stripped = re.sub(r"^-\s+\[[ xX]\]\s*", "- ", stripped)
        if stripped.startswith(("- ", "* ")):
            item = stripped[2:].strip()
            if item and item != "없음":
                items.append(item)
    return items


def _extract_key_issues(body: str) -> str:
    issues = _bullet_lines(body.split("## 판단 요약", 1)[0])
    if not issues:
        issues = _bullet_lines(_extract_section(body, "근거"))[:3]
    return " | ".join(issues)


def _looks_like_debate_result(meta: dict, table: dict[str, str], source: Path) -> bool:
    if source.suffix.lower() != ".md":
        return False
    if "action" in meta or "편입" in meta or "비중" in meta:
        return True
    if "debate_mode" in meta or "include" in meta or "weight_pct" in meta:
        return True
    return bool(table.get("Action") and table.get("편입 여부"))


def _looks_like_stock_db(meta: dict, body: str, source: Path) -> bool:
    if source.suffix.lower() != ".md":
        return False
    tags = meta.get("tags", [])
    if isinstance(tags, list) and "stockdb" in tags:
        return True
    return bool(meta.get("리스크태그") or "## AI 공시/뉴스 분석" in body or "## 데이터 품질 점검" in body)


def _index_db_markdown_files(db_dirs: Iterable[Path]) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in discover_markdown_files(db_dirs):
        try:
            meta, body, _ = _load_markdown(path)
        except Exception:
            continue
        if not _looks_like_stock_db(meta, body, path):
            continue
        code = _first(meta.get("code"), meta.get("ticker"), meta.get("종목코드")).strip('"')
        if not code and re.fullmatch(r"\d{6}", path.stem):
            code = path.stem
        name = _first(meta.get("name"), meta.get("종목명"), path.stem.rsplit("_", 1)[0])
        for key in (code, name):
            if key and key not in index:
                index[key] = path
    return index


def _find_db_markdown(record: dict[str, str], db_index: dict[str, Path]) -> Path | None:
    for key in (record.get("code", ""), record.get("name", "")):
        if key and key in db_index:
            return db_index[key]
    return None


def _extract_db_metadata(path: Path | None) -> dict[str, str]:
    if path is None:
        return {"sector": "", "theme": "", "risk_tags": "", "report_mode": "", "quality_grade": ""}
    try:
        meta, body, text = _load_markdown(path)
    except Exception:
        return {"sector": "", "theme": "", "risk_tags": "", "report_mode": "", "quality_grade": ""}

    risk_tags = _join_tags(meta.get("리스크태그"))
    sector = _extract_sector(meta, body)
    theme = _extract_theme(body, risk_tags)
    quality_section = _extract_section(body, "데이터 품질 점검")
    return {
        "sector": sector,
        "theme": theme,
        "risk_tags": risk_tags,
        "report_mode": _regex_first(_REPORT_MODE_RE, quality_section),
        "quality_grade": _regex_first(_QUALITY_GRADE_RE, quality_section).lower(),
    }


def _find_factsheet_for_candidate(code: str, name: str) -> tuple[str, str, str]:
    """
    Find factsheet file for a candidate by code or name.
    
    Returns:
        (factsheet_path, factsheet_type, latest_factsheet_at)
        Empty strings if not found.
    """
    if not FACTSHEETS_PATH.exists():
        return "", "", ""
    
    # Normalize name for matching (strip whitespace, remove special chars)
    normalized_name = name.strip()
    
    # Try to find by name (most reliable for factsheets)
    factsheet_path = FACTSHEETS_PATH / f"{normalized_name}.md"
    
    if not factsheet_path.exists():
        # Try to find by scanning directory
        for file_path in FACTSHEETS_PATH.glob("*.md"):
            if file_path.stem == normalized_name:
                factsheet_path = file_path
                break
        else:
            return "", "", ""
    
    # File exists, extract type and mtime
    try:
        meta, _, _ = _load_markdown(factsheet_path)
        factsheet_type = meta.get("factsheet_type", "unknown")
        mtime = factsheet_path.stat().st_mtime
        latest_factsheet_at = datetime.fromtimestamp(mtime).isoformat(timespec="seconds")
        return str(factsheet_path), factsheet_type, latest_factsheet_at
    except Exception as exc:
        print(f"[registry] WARNING: failed to read factsheet {factsheet_path}: {exc}")
        return str(factsheet_path), "unknown", ""


def _extract_sector(meta: dict, body: str) -> str:
    front_sector = _strip_md(meta.get("업종"))
    if front_sector:
        return front_sector
    industry_section = _extract_section(body, "동종업계 분석")
    industry = _regex_first(_INDUSTRY_RE, industry_section)
    if industry:
        return industry
    segment_section = _extract_section(body, "사업부문 매출 구성")
    segment = _largest_segment_name(segment_section)
    return segment


def _largest_segment_name(section: str) -> str:
    best_name = ""
    best_pct = -1.0
    for row in _extract_markdown_table(section):
        name = _first(row.get("사업부문"), row.get("부문"), row.get("segment"))
        pct = _parse_number(_first(row.get("매출 비중"), row.get("비중")), None)
        if name and pct is not None and pct > best_pct:
            best_name = name
            best_pct = pct
    return best_name


def _extract_theme(body: str, risk_tags: str) -> str:
    source_parts = [
        _extract_section(body, "사업부문 매출 구성"),
        _extract_section(body, "AI 공시/뉴스 분석"),
        _extract_section(body, "동종업계 분석"),
        risk_tags,
    ]
    source = "\n".join(source_parts)
    source = re.sub(r"AI\s*(요약|공시|뉴스|분석)", "", source, flags=re.IGNORECASE)
    themes = []
    for theme, keywords in THEME_KEYWORDS.items():
        if any(_keyword_in_text(keyword, source) for keyword in keywords):
            themes.append(theme)
    return ";".join(themes)


def _keyword_in_text(keyword: str, text: str) -> bool:
    if keyword == "AI":
        return bool(re.search(r"(?<![A-Za-z])AI(?![A-Za-z])", text))
    return keyword.lower() in text.lower()


def _regex_first(pattern: re.Pattern, text: str) -> str:
    match = pattern.search(text)
    return _strip_md(match.group(1)) if match else ""


def parse_debate_markdown(path: Path, db_metadata: dict[str, str] | None = None) -> CandidateRecord | None:
    meta, body, _ = _load_markdown(path)
    table = _extract_summary_table(body)
    if not _looks_like_debate_result(meta, table, path):
        return None

    action = _normalize_action(_first(meta.get("action"), table.get("Action")))
    include = _parse_bool(_first(meta.get("include"), meta.get("편입"), table.get("실제 편입"), table.get("편입 여부")))
    weight_pct = _parse_number(
        _first(meta.get("weight_pct"), meta.get("비중"), table.get("실제 비중"), table.get("실제 편입 비중")),
        0.0,
    )
    watch_weight_pct = _parse_number(
        _first(meta.get("watch_weight_pct"), meta.get("관찰비중"), table.get("관찰 비중")),
        0.0,
    )

    if action in {"watchlist", "watch", "speculative_watch", "data_required", "exclude"} or not include:
        include = False
        weight_pct = 0.0
    if action == "exclude":
        watch_weight_pct = 0.0

    quality_score, quality_source = _parse_score_and_source(table.get("데이터 품질", ""))
    
    code = _first(meta.get("code"), meta.get("ticker"), meta.get("종목코드")).strip('"')
    name = _first(meta.get("name"), meta.get("종목명"), path.stem.rsplit("_", 1)[0])
    
    # Find factsheet
    factsheet_path, factsheet_type, latest_factsheet_at = _find_factsheet_for_candidate(code, name)
    
    values = {
        "code": code,
        "name": name,
        "date": _parse_date(meta, path),
        "action": action,
        "include": str(include).lower(),
        "weight_pct": _fmt_number(weight_pct),
        "watch_weight_pct": _fmt_number(watch_weight_pct),
        "conviction": _normalize_conviction(_first(meta.get("conviction"), meta.get("확신도"), table.get("확신도"))),
        "status": _first(meta.get("status"), meta.get("상태"), "active" if include else action),
        "sector": "",
        "theme": "",
        "risk_tags": "",
        "report_mode": "",
        "quality_grade": "",
        "quality_score": quality_score,
        "quality_score_source": quality_source,
        "investment_score": _fmt_number(_parse_number(table.get("투자 매력"))),
        "optionality_score": _fmt_number(_parse_number(table.get("Optionality Score"))),
        "risk_score": _fmt_number(_parse_number(_first(table.get("리스크 강도"), table.get("Survival Risk Score")))),
        "max_position_pct": _fmt_number(_parse_number(table.get("최대 허용 비중"))),
        "key_issues": _extract_key_issues(body),
        "monitoring_triggers": " | ".join(_bullet_lines(_extract_section(body, "모니터링 지표"))),
        "risk_summary": " | ".join(_bullet_lines(_extract_section(body, "리스크"))),
        "source_file": str(path),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "factsheet_path": factsheet_path,
        "factsheet_type": factsheet_type,
        "latest_factsheet_at": latest_factsheet_at,
    }
    if db_metadata:
        for key in ("sector", "theme", "risk_tags", "report_mode", "quality_grade"):
            values[key] = db_metadata.get(key, "")
    mtime = path.stat().st_mtime
    return CandidateRecord(values=values, sort_key=(values["date"], mtime, values["source_file"]))


def discover_markdown_files(input_dirs: Iterable[Path]) -> list[Path]:
    files: list[Path] = []
    for input_dir in input_dirs:
        if input_dir.is_file() and input_dir.suffix.lower() == ".md":
            files.append(input_dir)
        elif input_dir.exists():
            files.extend(input_dir.rglob("*.md"))
    return files


def build_registry(
    input_dirs: Iterable[Path] | None = None,
    output_path: Path = CANDIDATE_REGISTRY_CSV,
    db_dirs: Iterable[Path] | None = None,
    radar_path: Path | None = None,
) -> list[dict[str, str]]:
    dirs = list(input_dirs) if input_dirs is not None else _default_input_dirs()
    db_index = _index_db_markdown_files(db_dirs if db_dirs is not None else _default_db_dirs())
    latest: dict[str, CandidateRecord] = {}
    for path in discover_markdown_files(dirs):
        try:
            record = parse_debate_markdown(path)
            if record is not None:
                db_path = _find_db_markdown(record.values, db_index)
                record = CandidateRecord(
                    values={**record.values, **_extract_db_metadata(db_path)},
                    sort_key=record.sort_key,
                )
        except Exception as exc:
            print(f"[registry] WARNING: parse failed: {path} ({exc})")
            continue
        if record is None:
            continue
        code = record.values["code"]
        if not code:
            print(f"[registry] WARNING: missing code: {path}")
            continue
        prev = latest.get(code)
        if prev is None or record.sort_key > prev.sort_key:
            latest[code] = record

    _merge_radar_candidates(latest, radar_path=radar_path)

    rows = [latest[code].values for code in sorted(latest)]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def _read_radar_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _merge_radar_candidates(latest: dict[str, CandidateRecord], radar_path: Path | None = None) -> None:
    """Add Radar CSV candidates to registry when no debate result exists."""
    radar_path = radar_path or RADAR_PATH
    if not radar_path.exists():
        return
    today = datetime.now().strftime("%Y-%m-%d")
    now_iso = datetime.now().isoformat(timespec="seconds")
    for path in sorted(radar_path.glob("오늘의후보_*.csv")):
        for row in _read_radar_csv(path):
            code = str(row.get("종목코드") or row.get("code") or "").strip()
            name = str(row.get("종목명") or row.get("name") or "").strip()
            if not code:
                continue
            # Normalize code to 6-digit string
            code = code.zfill(6) if code.isdigit() else code
            if code in latest:
                continue
            
            # Find factsheet for radar candidate
            factsheet_path, factsheet_type, latest_factsheet_at = _find_factsheet_for_candidate(code, name)
            
            values = {field: "" for field in FIELDS}
            values.update({
                "code": code,
                "name": name,
                "date": today,
                "action": "data_required",
                "include": "false",
                "weight_pct": "0",
                "watch_weight_pct": "0",
                "conviction": "",
                "status": "radar_candidate",
                "source_file": str(path),
                "updated_at": now_iso,
                "factsheet_path": factsheet_path,
                "factsheet_type": factsheet_type,
                "latest_factsheet_at": latest_factsheet_at,
            })
            mtime = path.stat().st_mtime
            record = CandidateRecord(
                values=values,
                sort_key=(values["date"], mtime, values["source_file"]),
            )
            latest[code] = record


def read_registry(path: Path = CANDIDATE_REGISTRY_CSV) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def show_registry(action: str | None = None, path: Path = CANDIDATE_REGISTRY_CSV) -> list[dict[str, str]]:
    rows = read_registry(path)
    if action:
        rows = [row for row in rows if row.get("action") == action]
    return rows


def _print_rows(rows: list[dict[str, str]]) -> None:
    cols = ["code", "name", "date", "action", "include", "weight_pct", "watch_weight_pct", "conviction"]
    print("\t".join(cols))
    for row in rows:
        print("\t".join(row.get(col, "") for col in cols))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build/show debate candidate registry")
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="Build data/candidate_registry.csv from debate markdown")
    build_p.add_argument("--input-dir", action="append", type=Path, help="Debate markdown directory or file")
    build_p.add_argument("--db-dir", action="append", type=Path, help="Stock DB markdown directory or file")
    build_p.add_argument("--output", type=Path, default=CANDIDATE_REGISTRY_CSV)

    show_p = sub.add_parser("show", help="Show candidate registry")
    show_p.add_argument("--action", choices=sorted(VALID_ACTIONS))
    show_p.add_argument("--path", type=Path, default=CANDIDATE_REGISTRY_CSV)

    args = parser.parse_args()
    if args.command == "build":
        rows = build_registry(args.input_dir, args.output, args.db_dir)
        print(f"built {len(rows)} candidates -> {args.output}")
    elif args.command == "show":
        _print_rows(show_registry(args.action, args.path))


if __name__ == "__main__":
    main()
