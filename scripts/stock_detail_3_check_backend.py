"""Check backend source_status responses for STOCK-DETAIL-3."""
import requests
import json

STOCKS = [
    ("088130", "동아엘텍", "Basic Factsheet"),
    ("377300", "카카오페이", "Enriched Factsheet"),
    ("480370", "씨케이솔루션", "Basic Factsheet"),
]

def check_stock(code, name, factsheet_type):
    print(f"\n{'='*70}")
    print(f"{name} ({code}) - {factsheet_type}")
    print('='*70)
    
    try:
        response = requests.get(f"http://localhost:8000/stocks/{code}/detail", timeout=10)
        response.raise_for_status()
        data = response.json()
        
        source_status = data.get("source_status", {})
        missing_sections = data.get("missing_sections", [])
        warnings = data.get("warnings", [])
        
        print(f"\nsource_status ({len(source_status)} items):")
        for key, value in source_status.items():
            print(f"  {key}: {value}")
        
        print(f"\nmissing_sections ({len(missing_sections)} items):")
        for item in missing_sections:
            print(f"  - {item}")
        
        print(f"\nwarnings ({len(warnings)} items):")
        for w in warnings[:5]:
            print(f"  - {w}")
        if len(warnings) > 5:
            print(f"  ... and {len(warnings) - 5} more")
        
        # Calculate summary status
        portfolio_status = source_status.get("portfolio", "")
        is_portfolio_not_configured = portfolio_status == "not_configured"
        
        # Count issues (excluding not_configured portfolio)
        issue_count = 0
        for key, value in source_status.items():
            if key == "portfolio" and value == "not_configured":
                continue  # Not an issue
            if value in ["error", "missing", "partial", "stale"]:
                issue_count += 1
        
        issue_count += len(missing_sections)
        issue_count += len(warnings)
        
        # Determine summary
        if issue_count == 0:
            if is_portfolio_not_configured:
                summary = "운영 상태: 정상 · 포트폴리오 미설정"
            else:
                summary = "운영 상태: 정상"
        elif len(missing_sections) > 0:
            summary = f"운영 상태: 일부 누락 ({issue_count}건)"
        elif len(warnings) > 0:
            summary = f"운영 상태: 점검 필요 ({issue_count}건)"
        else:
            summary = f"운영 상태: 점검 필요 ({issue_count}건)"
        
        print(f"\n종합 상태: {summary}")
        
        return {
            "name": name,
            "code": code,
            "source_count": len(source_status),
            "missing_count": len(missing_sections),
            "warning_count": len(warnings),
            "issue_count": issue_count,
            "portfolio_status": portfolio_status,
            "summary": summary,
        }
            
    except Exception as e:
        print(f"ERROR: {e}")
        return {
            "name": name,
            "code": code,
            "source_count": 0,
            "missing_count": 0,
            "warning_count": 0,
            "issue_count": 0,
            "portfolio_status": "error",
            "summary": "ERROR",
        }

if __name__ == "__main__":
    print("="*70)
    print("STOCK-DETAIL-3 Backend Source Status Check")
    print("="*70)
    
    results = []
    for code, name, ftype in STOCKS:
        result = check_stock(code, name, ftype)
        results.append(result)
    
    print(f"\n{'='*70}")
    print("Summary Table")
    print('='*70)
    print(f"{'Stock':<20} {'Sources':<8} {'Missing':<8} {'Warnings':<9} {'Portfolio':<15} {'Summary':<30}")
    print('-'*70)
    
    for r in results:
        print(f"{r['name']:<20} {r['source_count']:<8} {r['missing_count']:<8} {r['warning_count']:<9} {r['portfolio_status']:<15} {r['summary']:<30}")
    
    print(f"\n{'='*70}")
    print("Summary Status Logic")
    print('='*70)
    print("1. Count issues (excluding portfolio not_configured):")
    print("   - source_status with error/missing/partial/stale")
    print("   - missing_sections count")
    print("   - warnings count")
    print("\n2. Determine summary:")
    print("   - issue_count == 0 + portfolio not_configured → '정상 · 포트폴리오 미설정'")
    print("   - issue_count == 0 → '정상'")
    print("   - missing_sections > 0 → '일부 누락 (N건)'")
    print("   - warnings > 0 → '점검 필요 (N건)'")
    print("   - else → '점검 필요 (N건)'")
    print("\n3. Colors:")
    print("   - '정상' → gray (no emphasis)")
    print("   - '정상 · 포트폴리오 미설정' → gray (not an error)")
    print("   - '일부 누락' / '점검 필요' → light yellow")
    print("   - RED forbidden (system issues not critical on stock page)")
