"""Unit test for _get_factsheet_type function."""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from insights.action_queue import _get_factsheet_type

# Test cases
test_cases = [
    {
        "name": "세아제강지주",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\세아제강지주.md",
        "expected": "enriched"
    },
    {
        "name": "인피니트헬스케어",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\인피니트헬스케어.md",
        "expected": "enriched"
    },
    {
        "name": "제룡산업",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\제룡산업.md",
        "expected": "basic"
    },
    {
        "name": "카카오페이",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\카카오페이.md",
        "expected": "enriched"
    },
    {
        "name": "제닉스로보틱스",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\제닉스로보틱스.md",
        "expected": "enriched"
    },
    {
        "name": "존재하지 않는 종목",
        "path": None,
        "expected": None
    },
    {
        "name": "동아엘텍 (파일 없음)",
        "path": r"C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\동아엘텍.md",
        "expected": None
    },
]

print("=" * 80)
print("_get_factsheet_type 단위 테스트")
print("=" * 80)
print()

results = []
for test in test_cases:
    name = test["name"]
    path_str = test["path"]
    expected = test["expected"]
    
    # Convert to Path object if not None
    path_obj = Path(path_str) if path_str else None
    
    # Call function
    try:
        result = _get_factsheet_type(path_obj)
        match = "✓" if result == expected else "✗"
        status = "PASS" if result == expected else "FAIL"
    except Exception as e:
        result = f"ERROR: {e}"
        match = "✗"
        status = "ERROR"
    
    results.append({
        "name": name,
        "path": path_str or "(None)",
        "expected": expected or "(None)",
        "result": result or "(None)",
        "match": match,
        "status": status
    })

# Print table
print(f"{'종목명':<20} {'기대 결과':<12} {'실제 결과':<12} {'일치':<6} {'상태':<8}")
print("-" * 80)
for r in results:
    print(f"{r['name']:<20} {str(r['expected']):<12} {str(r['result']):<12} {r['match']:<6} {r['status']:<8}")

print()
print("=" * 80)
passed = sum(1 for r in results if r["status"] == "PASS")
failed = sum(1 for r in results if r["status"] == "FAIL")
errors = sum(1 for r in results if r["status"] == "ERROR")
print(f"결과: {passed} PASS, {failed} FAIL, {errors} ERROR (총 {len(results)}개)")
print("=" * 80)
