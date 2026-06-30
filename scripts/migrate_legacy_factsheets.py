"""
migrate_legacy_factsheets.py
-----------------------------
레거시 Factsheet 파일에 factsheet_type frontmatter 필드를 추가하는 마이그레이션 스크립트.

Usage:
    python scripts/migrate_legacy_factsheets.py          # dry-run (실제 수정 안 함)
    python scripts/migrate_legacy_factsheets.py --apply  # 실제 파일 수정
"""

import argparse
import re
import shutil
from pathlib import Path
from datetime import datetime
from typing import Literal

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import FACTSHEETS_PATH


# 제외할 파일명
EXCLUDED_FILES = {"_인덱스.md", "샘플종목.md", "테스트종목.md"}


def parse_frontmatter(content: str) -> tuple[dict[str, str], str, str]:
    """
    Parse frontmatter from markdown content.
    
    Returns:
        (frontmatter_dict, frontmatter_raw, body)
    """
    match = re.match(r'^---\n(.*?)\n---\n(.*)$', content, re.DOTALL)
    if not match:
        return {}, "", content
    
    frontmatter_raw = match.group(1)
    body = match.group(2)
    
    # Parse frontmatter as simple key: value pairs
    frontmatter_dict = {}
    for line in frontmatter_raw.split('\n'):
        if ':' in line:
            key, value = line.split(':', 1)
            frontmatter_dict[key.strip()] = value.strip()
    
    return frontmatter_dict, frontmatter_raw, body


def estimate_factsheet_type(frontmatter_dict: dict[str, str], body: str) -> Literal["enriched", "basic", "unknown"]:
    """
    Estimate factsheet type based on heuristics.
    
    Heuristics:
    1. ai_enrichment_used: true → enriched
    2. ai_enrichment_model exists → enriched
    3. Body contains "AI 공시/뉴스 분석" or "AI 요약" → enriched
    4. Body contains "기초자료 (Basic Factsheet)" → basic
    5. Otherwise → unknown
    """
    # Check frontmatter for ai_enrichment fields
    if frontmatter_dict.get('ai_enrichment_used') == 'true':
        return "enriched"
    
    if 'ai_enrichment_model' in frontmatter_dict and frontmatter_dict['ai_enrichment_model']:
        return "enriched"
    
    # Check for nested ai_enrichment block (legacy format)
    if 'ai_enrichment:' in '\n'.join(frontmatter_dict.keys()):
        # This is a rough check - nested YAML is harder to parse
        # Look for "used: true" in the raw frontmatter
        return "enriched"
    
    # Check body for AI sections
    if "## AI 공시/뉴스 분석" in body or "## AI 요약" in body:
        return "enriched"
    
    # Check body for basic factsheet marker
    if "기초자료 (Basic Factsheet)" in body or "## 기초자료" in body:
        return "basic"
    
    return "unknown"


def add_factsheet_type_to_frontmatter(frontmatter_raw: str, factsheet_type: str) -> str:
    """
    Add factsheet_type field to frontmatter.
    
    Rules:
    - Add after the last existing field
    - Use flat key format: factsheet_type: enriched
    - No double quotes
    - Preserve existing formatting
    """
    lines = frontmatter_raw.split('\n')
    
    # Find the last non-empty line
    insert_index = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip():
            insert_index = i + 1
            break
    
    # Insert factsheet_type
    lines.insert(insert_index, f'factsheet_type: {factsheet_type}')
    
    return '\n'.join(lines)


def migrate_file(file_path: Path, dry_run: bool = True) -> dict:
    """
    Migrate a single factsheet file.
    
    Returns:
        {
            'file': str,
            'before_type': str,
            'estimated_type': str,
            'reason': str,
            'status': str  # 'skip', 'migrated', 'unknown'
        }
    """
    result = {
        'file': file_path.name,
        'before_type': None,
        'estimated_type': None,
        'reason': '',
        'status': 'skip'
    }
    
    try:
        content = file_path.read_text(encoding='utf-8')
    except Exception as e:
        result['status'] = 'error'
        result['reason'] = f'Read error: {e}'
        return result
    
    frontmatter_dict, frontmatter_raw, body = parse_frontmatter(content)
    
    # Check if factsheet_type already exists
    if 'factsheet_type' in frontmatter_dict:
        result['before_type'] = frontmatter_dict['factsheet_type']
        result['status'] = 'skip'
        result['reason'] = 'Already has factsheet_type'
        return result
    
    result['before_type'] = 'missing'
    
    # Estimate type
    estimated_type = estimate_factsheet_type(frontmatter_dict, body)
    result['estimated_type'] = estimated_type
    
    if estimated_type == "unknown":
        result['status'] = 'unknown'
        result['reason'] = 'Cannot auto-determine type'
        return result
    
    # Determine reason
    if frontmatter_dict.get('ai_enrichment_used') == 'true':
        result['reason'] = 'ai_enrichment_used: true'
    elif 'ai_enrichment_model' in frontmatter_dict:
        result['reason'] = 'ai_enrichment_model exists'
    elif "## AI 공시/뉴스 분석" in body:
        result['reason'] = 'AI 공시/뉴스 분석 section exists'
    elif "## AI 요약" in body:
        result['reason'] = 'AI 요약 section exists'
    elif "기초자료 (Basic Factsheet)" in body:
        result['reason'] = 'Basic Factsheet marker in body'
    else:
        result['reason'] = 'Heuristic match'
    
    # Apply migration
    if not dry_run:
        # Backup original file
        backup_path = file_path.with_suffix('.md.bak')
        shutil.copy2(file_path, backup_path)
        
        # Add factsheet_type to frontmatter
        new_frontmatter = add_factsheet_type_to_frontmatter(frontmatter_raw, estimated_type)
        new_content = f'---\n{new_frontmatter}\n---\n{body}'
        
        # Write back
        file_path.write_text(new_content, encoding='utf-8')
        result['status'] = 'migrated'
    else:
        result['status'] = 'would_migrate'
    
    return result


def main():
    parser = argparse.ArgumentParser(description='Migrate legacy factsheet files')
    parser.add_argument('--apply', action='store_true', help='Actually modify files (default: dry-run)')
    args = parser.parse_args()
    
    dry_run = not args.apply
    
    print(f"=== Factsheet Migration Script ===")
    print(f"Mode: {'DRY-RUN (no changes)' if dry_run else 'APPLY (will modify files)'}")
    print(f"Factsheets path: {FACTSHEETS_PATH}")
    print()
    
    if not FACTSHEETS_PATH.exists():
        print(f"ERROR: Factsheets path does not exist: {FACTSHEETS_PATH}")
        return 1
    
    # Scan all .md files
    all_files = list(FACTSHEETS_PATH.glob("*.md"))
    print(f"Found {len(all_files)} .md files")
    
    # Filter out excluded files
    files_to_process = [f for f in all_files if f.name not in EXCLUDED_FILES]
    print(f"Processing {len(files_to_process)} files (excluded: {len(all_files) - len(files_to_process)})")
    print()
    
    # Process each file
    results = []
    for file_path in files_to_process:
        result = migrate_file(file_path, dry_run=dry_run)
        results.append(result)
    
    # Summarize results
    already_has_type = [r for r in results if r['status'] == 'skip' and r['before_type'] != 'missing']
    would_migrate_enriched = [r for r in results if r['status'] in ('would_migrate', 'migrated') and r['estimated_type'] == 'enriched']
    would_migrate_basic = [r for r in results if r['status'] in ('would_migrate', 'migrated') and r['estimated_type'] == 'basic']
    unknown_files = [r for r in results if r['status'] == 'unknown']
    error_files = [r for r in results if r['status'] == 'error']
    
    print("=== Summary ===")
    print(f"Total scanned: {len(results)}")
    print(f"Already has factsheet_type: {len(already_has_type)}")
    print(f"{'Would migrate' if dry_run else 'Migrated'} to enriched: {len(would_migrate_enriched)}")
    print(f"{'Would migrate' if dry_run else 'Migrated'} to basic: {len(would_migrate_basic)}")
    print(f"Unknown (manual review needed): {len(unknown_files)}")
    print(f"Errors: {len(error_files)}")
    print()
    
    # Detailed results
    if would_migrate_enriched:
        print(f"=== {'Would migrate' if dry_run else 'Migrated'} to enriched ===")
        for r in would_migrate_enriched:
            print(f"  - {r['file']}: {r['reason']}")
        print()
    
    if would_migrate_basic:
        print(f"=== {'Would migrate' if dry_run else 'Migrated'} to basic ===")
        for r in would_migrate_basic:
            print(f"  - {r['file']}: {r['reason']}")
        print()
    
    if unknown_files:
        print("=== Unknown (manual review needed) ===")
        for r in unknown_files:
            print(f"  - {r['file']}: {r['reason']}")
        print()
    
    if error_files:
        print("=== Errors ===")
        for r in error_files:
            print(f"  - {r['file']}: {r['reason']}")
        print()
    
    # Save detailed report
    report_path = FACTSHEETS_PATH.parent / f"migration_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(f"Factsheet Migration Report\n")
        f.write(f"Generated: {datetime.now().isoformat()}\n")
        f.write(f"Mode: {'DRY-RUN' if dry_run else 'APPLY'}\n")
        f.write(f"\n")
        f.write(f"Total scanned: {len(results)}\n")
        f.write(f"Already has factsheet_type: {len(already_has_type)}\n")
        f.write(f"{'Would migrate' if dry_run else 'Migrated'} to enriched: {len(would_migrate_enriched)}\n")
        f.write(f"{'Would migrate' if dry_run else 'Migrated'} to basic: {len(would_migrate_basic)}\n")
        f.write(f"Unknown: {len(unknown_files)}\n")
        f.write(f"Errors: {len(error_files)}\n")
        f.write(f"\n")
        f.write(f"=== Detailed Results ===\n")
        for r in results:
            f.write(f"{r['file']}: {r['status']} | before={r['before_type']} | estimated={r['estimated_type']} | reason={r['reason']}\n")
    
    print(f"Detailed report saved to: {report_path}")
    
    if dry_run:
        print()
        print("This was a DRY-RUN. No files were modified.")
        print("Run with --apply to actually modify files.")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
