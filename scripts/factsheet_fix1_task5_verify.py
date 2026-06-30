"""
FACTSHEET-FIX-1 Task 5: Verify Regenerated Factsheets
------------------------------------------------------
Check actual factsheet content for financial metrics and quarterly data.
"""

import sys
from pathlib import Path
import re

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import config

# 13 affected stocks
STOCKS = [
    ("나라스페이스테크놀로지", "478340"),
    ("씨케이솔루션", "480370"),
    ("엠엑스로보틱스", "007820"),
    ("오로스테크놀로지", "322310"),
    ("우원개발", "046940"),
    ("제룡산업", "147830"),
    ("진흥기업", "002780"),
    ("카카오페이", "377300"),
    ("포바이포", "389140"),
    ("동아엘텍", "088130"),
    ("파마리서치", "214450"),
    ("SK스퀘어", "402340"),
    ("SK하이닉스", "000660"),
]

def extract_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from markdown."""
    match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not match:
        return {}
    
    frontmatter = {}
    for line in match.group(1).split('\n'):
        if ':' in line:
            key, value = line.split(':', 1)
            frontmatter[key.strip()] = value.strip()
    
    return frontmatter

def check_financial_metrics(content: str) -> dict:
    """Check if financial metrics are present in the factsheet."""
    # Check frontmatter ROE
    frontmatter = extract_frontmatter(content)
    roe_fm = frontmatter.get('ROE', '-')
    
    # Check 재무 요약 table
    roe_match = re.search(r'\|\s*ROE\s*\|\s*영업이익률\s*\|\s*부채비율\s*\|.*?\|\s*([^|]+?)\s*%\s*\|\s*([^|]+?)\s*%\s*\|\s*([^|]+?)\s*%\s*\|', content, re.DOTALL)
    
    if roe_match:
        roe_table = roe_match.group(1).strip()
        op_margin = roe_match.group(2).strip()
        debt_ratio = roe_match.group(3).strip()
    else:
        roe_table = "-"
        op_margin = "-"
        debt_ratio = "-"
    
    # Check for quarterly financials section
    has_quarterly = '재무 시계열' in content or '| 기간 | 매출액 | 영업이익 | 당기순이익 | 영업이익률 |' in content
    
    # Count quarterly rows (if present)
    quarterly_rows = 0
    if has_quarterly:
        quarterly_rows = len(re.findall(r'\|\s*\d{4}\s+[1-4]Q\s*\|', content))
    
    return {
        'roe_frontmatter': roe_fm,
        'roe_table': roe_table,
        'op_margin': op_margin,
        'debt_ratio': debt_ratio,
        'has_quarterly': has_quarterly,
        'quarterly_rows': quarterly_rows
    }

def check_frontmatter_compliance(content: str) -> dict:
    """Check COST-2C frontmatter compliance."""
    issues = []
    
    # Check starts with ---
    if not content.startswith('---\n'):
        issues.append("Does not start with ---")
    
    # Check for nested structures (should be flat)
    if re.search(r'^\s{2,}\w+:', content, re.MULTILINE):
        issues.append("Contains nested YAML (should be flat)")
    
    # Check for invalid strings
    if 'null---' in content or 'true---' in content or 'false---' in content:
        issues.append("Contains invalid YAML strings")
    
    # Check factsheet_type
    if 'factsheet_type: basic' not in content:
        issues.append("Missing or wrong factsheet_type")
    
    # Check ai_enrichment_used (flat key)
    if 'ai_enrichment_used: false' not in content:
        issues.append("Missing or wrong ai_enrichment_used")
    
    return {
        'compliant': len(issues) == 0,
        'issues': issues
    }

def verify_all():
    """Verify all 13 regenerated factsheets."""
    print("=" * 80)
    print("FACTSHEET-FIX-1 Task 5: Verification Report")
    print("=" * 80)
    print()
    
    results = []
    
    for name, code in STOCKS:
        factsheet_path = config.OBSIDIAN_STOCKDB_DIR / f"{name}.md"
        
        if not factsheet_path.exists():
            results.append({
                'name': name,
                'code': code,
                'exists': False,
                'metrics': {},
                'frontmatter': {}
            })
            continue
        
        content = factsheet_path.read_text(encoding='utf-8')
        metrics = check_financial_metrics(content)
        frontmatter = check_frontmatter_compliance(content)
        
        results.append({
            'name': name,
            'code': code,
            'exists': True,
            'metrics': metrics,
            'frontmatter': frontmatter
        })
    
    # Print results table
    print("## Financial Metrics Verification")
    print()
    print("| Stock | Code | ROE | OP Margin | Debt Ratio | Quarterly | Status |")
    print("|---|---|---|---|---|---|---|")
    
    for r in results:
        if not r['exists']:
            print(f"| {r['name']} | {r['code']} | - | - | - | - | File Missing |")
            continue
        
        m = r['metrics']
        roe = m['roe_table']
        op = m['op_margin']
        debt = m['debt_ratio']
        quarterly = f"{m['quarterly_rows']}Q" if m['has_quarterly'] else "No"
        
        # Determine status
        has_roe = roe != '-'
        has_op = op != '-'
        has_debt = debt != '-'
        
        if has_roe and has_op and has_debt:
            status = "✓ Complete"
        elif not has_roe and not has_op and not has_debt:
            status = "✗ No Metrics"
        else:
            status = "⚠ Partial"
        
        print(f"| {r['name']} | {r['code']} | {roe}% | {op}% | {debt}% | {quarterly} | {status} |")
    
    print()
    print("## Frontmatter Compliance (COST-2C)")
    print()
    
    compliant_count = sum(1 for r in results if r['exists'] and r['frontmatter']['compliant'])
    total_count = sum(1 for r in results if r['exists'])
    
    print(f"Compliant: {compliant_count}/{total_count}")
    print()
    
    for r in results:
        if not r['exists']:
            continue
        
        if not r['frontmatter']['compliant']:
            print(f"✗ {r['name']} ({r['code']}):")
            for issue in r['frontmatter']['issues']:
                print(f"  - {issue}")
    
    if compliant_count == total_count:
        print("✓ All factsheets are COST-2C compliant")
    
    print()
    print("=" * 80)
    print("Summary Statistics")
    print("=" * 80)
    
    complete = sum(1 for r in results if r['exists'] and 
                   r['metrics']['roe_table'] != '-' and 
                   r['metrics']['op_margin'] != '-' and 
                   r['metrics']['debt_ratio'] != '-')
    
    no_metrics = sum(1 for r in results if r['exists'] and 
                     r['metrics']['roe_table'] == '-' and 
                     r['metrics']['op_margin'] == '-' and 
                     r['metrics']['debt_ratio'] == '-')
    
    partial = total_count - complete - no_metrics
    
    with_quarterly = sum(1 for r in results if r['exists'] and r['metrics']['has_quarterly'])
    
    print(f"Complete data: {complete}/{total_count}")
    print(f"Partial data: {partial}/{total_count}")
    print(f"No key metrics: {no_metrics}/{total_count}")
    print(f"With quarterly financials: {with_quarterly}/{total_count}")
    print(f"Frontmatter compliant: {compliant_count}/{total_count}")
    
    return results

if __name__ == "__main__":
    verify_all()
