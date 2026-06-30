"""
factsheet_fix1_verification.py
-------------------------------
Verify FACTSHEET-FIX-1 results by checking all 13 stocks.

Creates before/after comparison matrix.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from stock_db.db.reader import has_financial_data, read_latest_metrics, read_quarterly_financials

# 13 stocks from AQ-CLEANUP-5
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


def check_stock_data(name: str, code: str) -> dict:
    """
    Check financial data availability for a stock.
    
    Returns:
        Dict with data availability status
    """
    result = {
        'name': name,
        'code': code,
        'has_db_data': False,
        'quarterly_count': 0,
        'roe': None,
        'op_margin': None,
        'debt_ratio': None,
        'status': 'No Data'
    }
    
    # Check if data exists
    has_data = has_financial_data(code)
    result['has_db_data'] = has_data
    
    if not has_data:
        result['status'] = 'Missing from DB'
        return result
    
    # Get quarterly data
    quarterly = read_quarterly_financials(code, num_quarters=8)
    result['quarterly_count'] = len(quarterly)
    
    # Get latest metrics
    metrics = read_latest_metrics(code)
    
    if metrics:
        result['roe'] = metrics.get('ttm_roe')
        result['op_margin'] = metrics.get('op_margin')
        result['debt_ratio'] = metrics.get('debt_ratio')
        
        # Determine status
        if result['roe'] is not None and result['op_margin'] is not None and result['debt_ratio'] is not None:
            result['status'] = 'Complete'
        elif result['roe'] is not None or result['op_margin'] is not None:
            result['status'] = 'Partial'
        else:
            result['status'] = 'No Key Metrics'
    else:
        result['status'] = 'No Metrics Calculated'
    
    return result


def format_value(val, is_percent=True):
    """Format a numeric value for display."""
    if val is None:
        return "-"
    if is_percent:
        return f"{val:.2f}%"
    return f"{val:.2f}"


def main():
    """Main verification script."""
    print("=" * 100)
    print("FACTSHEET-FIX-1 VERIFICATION")
    print("=" * 100)
    print(f"Checking {len(STOCKS)} stocks...\n")
    
    results = []
    
    for name, code in STOCKS:
        result = check_stock_data(name, code)
        results.append(result)
    
    # Print results table
    print("=" * 100)
    print(f"{'Stock':<25} {'Code':<10} {'DB':<8} {'Qtrs':<6} {'ROE':<12} {'OP Margin':<12} {'Debt Ratio':<12} {'Status':<20}")
    print("=" * 100)
    
    for r in results:
        db_str = "[OK]" if r['has_db_data'] else "[NO]"
        qtrs_str = str(r['quarterly_count']) if r['quarterly_count'] > 0 else "-"
        roe_str = format_value(r['roe'])
        op_str = format_value(r['op_margin'])
        debt_str = format_value(r['debt_ratio'])
        
        print(f"{r['name']:<25} {r['code']:<10} {db_str:<8} {qtrs_str:<6} {roe_str:<12} {op_str:<12} {debt_str:<12} {r['status']:<20}")
    
    # Statistics
    print("=" * 100)
    
    complete = sum(1 for r in results if r['status'] == 'Complete')
    partial = sum(1 for r in results if r['status'] == 'Partial')
    no_metrics = sum(1 for r in results if r['status'] in ['No Key Metrics', 'No Metrics Calculated'])
    missing = sum(1 for r in results if r['status'] == 'Missing from DB')
    
    print(f"\nStatistics:")
    print(f"  Complete data (ROE + OP Margin + Debt Ratio): {complete}/13")
    print(f"  Partial data (some metrics): {partial}/13")
    print(f"  No key metrics: {no_metrics}/13")
    print(f"  Missing from DB: {missing}/13")
    
    # Expected vs Actual
    print(f"\nExpected Results:")
    print(f"  - 5 stocks (already had data): Should remain Complete")
    print(f"  - 4 stocks (DART load attempted): Likely still Missing (DART has no data)")
    print(f"  - 4 stocks (already Complete): Should remain Complete")
    
    # Detailed breakdown by category
    print(f"\nDetailed Breakdown:")
    
    print(f"\n[1] Already had DB data (should remain same):")
    already_had = ["씨케이솔루션", "엠엑스로보틱스", "오로스테크놀로지", "포바이포", "동아엘텍"]
    for r in results:
        if r['name'] in already_had:
            print(f"  - {r['name']:<25} {r['code']:<10} {r['status']:<20} (Qtrs: {r['quarterly_count']})")
    
    print(f"\n[2] Missing from DB (DART load attempted):")
    missing_stocks = ["나라스페이스테크놀로지", "우원개발", "제룡산업", "진흥기업"]
    for r in results:
        if r['name'] in missing_stocks:
            print(f"  - {r['name']:<25} {r['code']:<10} {r['status']:<20} (Qtrs: {r['quarterly_count']})")
    
    print(f"\n[3] Already Complete (should remain same):")
    already_complete = ["카카오페이", "파마리서치", "SK스퀘어", "SK하이닉스"]
    for r in results:
        if r['name'] in already_complete:
            print(f"  - {r['name']:<25} {r['code']:<10} {r['status']:<20} (Qtrs: {r['quarterly_count']})")
    
    # Save results to file
    report_path = Path(__file__).parent / "factsheet_fix1_verification_report.md"
    
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("# FACTSHEET-FIX-1 Verification Report\n\n")
        f.write(f"**Date**: 2026-05-11\n\n")
        f.write("## Results Matrix\n\n")
        f.write("| Stock | Code | DB Data | Quarters | ROE | OP Margin | Debt Ratio | Status |\n")
        f.write("|---|---|---|---|---|---|---|---|\n")
        
        for r in results:
            db_mark = "✓" if r['has_db_data'] else "✗"
            qtrs_str = str(r['quarterly_count']) if r['quarterly_count'] > 0 else "-"
            roe_str = format_value(r['roe'])
            op_str = format_value(r['op_margin'])
            debt_str = format_value(r['debt_ratio'])
            
            f.write(f"| {r['name']} | {r['code']} | {db_mark} | {qtrs_str} | {roe_str} | {op_str} | {debt_str} | {r['status']} |\n")
        
        f.write(f"\n## Statistics\n\n")
        f.write(f"- Complete data: {complete}/13\n")
        f.write(f"- Partial data: {partial}/13\n")
        f.write(f"- No key metrics: {no_metrics}/13\n")
        f.write(f"- Missing from DB: {missing}/13\n")
    
    print(f"\nReport saved to: {report_path}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
