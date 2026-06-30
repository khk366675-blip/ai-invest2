"""
market/investors_risk.py
------------------------
Investors Risk Radar markdown file loader and parser.

Reads user-maintained Risk markdown files from Finance_AI_Vault/05_Risk.
No paid API calls. No LLM calls. No automatic trading.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from config import INVESTORS_RISK_DIR, INVESTORS_RISK_LATEST_FILENAME
except Exception:
    _ROOT = Path(__file__).resolve().parent.parent
    INVESTORS_RISK_DIR = _ROOT / "data" / "risk"
    INVESTORS_RISK_LATEST_FILENAME = "latest.md"


def _find_latest_risk_file() -> Path | None:
    """Find the latest Risk markdown file. Returns None if directory or file doesn't exist."""
    try:
        risk_dir = Path(INVESTORS_RISK_DIR)
        if not risk_dir.exists():
            return None
        
        # Try exact filename first
        latest_path = risk_dir / INVESTORS_RISK_LATEST_FILENAME
        if latest_path.exists() and latest_path.is_file():
            return latest_path
        
        # Fallback: find most recent .md file
        md_files = list(risk_dir.glob("*.md"))
        if not md_files:
            return None
        
        # Sort by modification time, newest first
        md_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return md_files[0]
    except Exception:
        return None


def _parse_number(text: str) -> float | None:
    """Parse a number from text, handling Korean/English formats."""
    if not text:
        return None
    try:
        # Remove common non-numeric characters
        cleaned = re.sub(r'[^\d.+-]', '', str(text).strip())
        if not cleaned:
            return None
        return float(cleaned)
    except (ValueError, TypeError):
        return None


def _parse_markdown_table(lines: list[str], start_idx: int) -> tuple[list[dict[str, Any]], int]:
    """
    Parse a markdown table starting at start_idx.
    Returns (rows, next_line_index).
    
    Expected format:
    | Header1 | Header2 | ... |
    |---|---|---|
    | Value1 | Value2 | ... |
    """
    rows: list[dict[str, Any]] = []
    headers: list[str] = []
    
    idx = start_idx
    while idx < len(lines):
        line = lines[idx].strip()
        
        # Skip empty lines
        if not line:
            idx += 1
            continue
        
        # Check if this is a table row
        if not line.startswith('|'):
            break
        
        # Parse cells
        cells = [cell.strip() for cell in line.split('|')[1:-1]]  # Remove first/last empty
        
        if not headers:
            # First row is headers
            headers = cells
            idx += 1
            continue
        
        # Skip separator row (|---|---|)
        if all(re.match(r'^-+$', cell.strip()) for cell in cells if cell.strip()):
            idx += 1
            continue
        
        # Data row
        if len(cells) == len(headers):
            row = {headers[i]: cells[i] for i in range(len(headers))}
            rows.append(row)
        
        idx += 1
    
    return rows, idx


def _parse_investors_risk_markdown(text: str, source_path: Path) -> dict:
    """
    Parse Investors Risk markdown content.
    
    Expected structure:
    - Title: 📊 시장 리스크 점검 — YYYY-MM-DD HH:MM KST
    - 종합: 🎯 종합: XX / 100 (label)
    - 종합 코멘트: > blockquote
    - 투자자별 한눈에 보기 table
    - 핵심 거시·금융 지표 table
    - 메타데이터: 생성 시각, 데이터 출처
    """
    lines = text.split('\n')
    
    result = {
        "status": "ok",
        "score": None,
        "max_score": 100,
        "label": None,
        "summary": None,
        "generated_at": None,
        "generated_at_kst": None,
        "source_file": source_path.name,
        "source_dir": str(source_path.parent),
        "direction": "higher_is_riskier",
        "investor_scores": [],
        "key_indicators": [],
        "warnings": [],
    }
    
    # Parse title for timestamp
    title_pattern = r'📊\s*시장\s*리스크\s*점검\s*[—-]\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})\s*KST'
    
    # Parse overall score
    score_pattern = r'🎯\s*종합[:：]\s*(\d+)\s*/\s*(\d+)\s*\(([^)]+)\)'
    
    summary_lines: list[str] = []
    in_summary_blockquote = False
    
    idx = 0
    while idx < len(lines):
        line = lines[idx].strip()
        
        # Parse title timestamp
        if match := re.search(title_pattern, line):
            kst_time = match.group(1)
            try:
                # Parse KST time and convert to ISO
                dt = datetime.strptime(kst_time, "%Y-%m-%d %H:%M")
                result["generated_at_kst"] = f"{kst_time} KST"
                # Assume KST is UTC+9 for ISO conversion
                result["generated_at"] = dt.isoformat()
            except Exception:
                result["warnings"].append(f"Failed to parse timestamp: {kst_time}")
        
        # Parse overall score
        if match := re.search(score_pattern, line):
            score = _parse_number(match.group(1))
            max_score = _parse_number(match.group(2))
            label = match.group(3).strip()
            
            result["score"] = score
            if max_score:
                result["max_score"] = int(max_score)
            result["label"] = label
        
        # Parse summary blockquote
        if line.startswith('>'):
            in_summary_blockquote = True
            summary_lines.append(line[1:].strip())
        elif in_summary_blockquote and line:
            if line.startswith('>'):
                summary_lines.append(line[1:].strip())
            else:
                in_summary_blockquote = False
        
        # Parse investor table
        if '투자자별' in line and '한눈에' in line:
            investor_rows, next_idx = _parse_markdown_table(lines, idx + 1)
            for row in investor_rows:
                investor_name = row.get('투자자', row.get('Investor', ''))
                score_text = row.get('점수', row.get('Score', ''))
                level_text = row.get('수준', row.get('Level', ''))
                
                score = _parse_number(score_text)
                if investor_name and score is not None:
                    result["investor_scores"].append({
                        "investor": investor_name,
                        "score": score,
                        "level": level_text,
                    })
            idx = next_idx
            continue
        
        # Parse key indicators table
        if '핵심' in line and '거시' in line and '지표' in line:
            indicator_rows, next_idx = _parse_markdown_table(lines, idx + 1)
            for row in indicator_rows:
                indicator_name = row.get('지표', row.get('Indicator', ''))
                value_text = row.get('현재값', row.get('Value', ''))
                status_text = row.get('상태', row.get('Status', ''))
                
                if indicator_name:
                    result["key_indicators"].append({
                        "indicator": indicator_name,
                        "value": value_text,
                        "status": status_text,
                    })
            idx = next_idx
            continue
        
        idx += 1
    
    # Combine summary lines
    if summary_lines:
        result["summary"] = ' '.join(summary_lines)
    
    # Validation warnings
    if result["score"] is None:
        result["warnings"].append("Overall risk score not found in markdown.")
    if not result["investor_scores"]:
        result["warnings"].append("No investor scores found in markdown.")
    if not result["generated_at"]:
        result["warnings"].append("Timestamp not found in markdown.")
    
    return result


def load_investors_risk() -> dict:
    """
    Load and parse the latest Investors Risk markdown file.
    
    Returns a dict with:
    - status: "ok" | "missing" | "error"
    - score: overall risk score (0-100, higher = riskier)
    - label: risk level label
    - summary: brief summary text
    - investor_scores: list of {investor, score, level}
    - key_indicators: list of {indicator, value, status}
    - warnings: list of warning messages
    - source_file, source_dir, generated_at, etc.
    
    File not found or parse errors are graceful - no exceptions raised.
    """
    try:
        source_path = _find_latest_risk_file()
        
        if source_path is None:
            return {
                "status": "missing",
                "score": None,
                "max_score": 100,
                "label": None,
                "summary": None,
                "generated_at": None,
                "generated_at_kst": None,
                "source_file": None,
                "source_dir": str(INVESTORS_RISK_DIR),
                "direction": "higher_is_riskier",
                "investor_scores": [],
                "key_indicators": [],
                "warnings": ["Risk file not found in directory."],
            }
        
        # Read file content
        try:
            content = source_path.read_text(encoding='utf-8')
        except Exception as read_exc:
            return {
                "status": "error",
                "score": None,
                "max_score": 100,
                "label": None,
                "summary": None,
                "generated_at": None,
                "generated_at_kst": None,
                "source_file": source_path.name,
                "source_dir": str(source_path.parent),
                "direction": "higher_is_riskier",
                "investor_scores": [],
                "key_indicators": [],
                "warnings": [f"Failed to read Risk file: {read_exc}"],
            }
        
        # Parse markdown
        result = _parse_investors_risk_markdown(content, source_path)
        
        # If parsing failed completely, mark as error
        if result["score"] is None and not result["investor_scores"]:
            result["status"] = "error"
            result["warnings"].append("Failed to parse Risk markdown structure.")
        
        return result
        
    except Exception as exc:
        return {
            "status": "error",
            "score": None,
            "max_score": 100,
            "label": None,
            "summary": None,
            "generated_at": None,
            "generated_at_kst": None,
            "source_file": None,
            "source_dir": str(INVESTORS_RISK_DIR),
            "direction": "higher_is_riskier",
            "investor_scores": [],
            "key_indicators": [],
            "warnings": [f"Unexpected error loading Risk file: {exc}"],
        }


if __name__ == "__main__":
    # Test loader
    import json
    result = load_investors_risk()
    print(json.dumps(result, ensure_ascii=False, indent=2))
