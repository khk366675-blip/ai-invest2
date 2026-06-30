"""Verification script for STOCK-DETAIL-2 changes.

This script helps verify that the quality check section changes are working correctly.
It checks backend responses and provides a checklist for manual UI verification.
"""
import requests

STOCKS = [
    ("088130", "동아엘텍", "Basic Factsheet"),
    ("377300", "카카오페이", "Enriched Factsheet"),
    ("480370", "씨케이솔루션", "Basic Factsheet"),
]

def verify_backend():
    """Verify backend quality check responses."""
    print("="*70)
    print("STOCK-DETAIL-2 Backend Verification")
    print("="*70)
    
    results = []
    for code, name, ftype in STOCKS:
        try:
            response = requests.get(f"http://localhost:8000/stocks/{code}/detail", timeout=10)
            data = response.json()
            factsheet = data.get("factsheet", {})
            quality = factsheet.get("report_quality", {})
            
            status = quality.get("status", "?")
            score = quality.get("quality_score", 0)
            conf = quality.get("confidence", "?")
            checks = quality.get("checks", {})
            hallucination = checks.get("hallucination_risk", "?")
            warn_count = len(quality.get("warnings", []))
            miss_count = len(quality.get("missing_sections", []))
            
            results.append({
                "name": name,
                "code": code,
                "status": status,
                "score": score,
                "conf": conf,
                "hallucination": hallucination,
                "warnings": warn_count,
                "missing": miss_count,
            })
            
            print(f"\n{name} ({code}) - {ftype}")
            print(f"  Status: {status}")
            print(f"  Score: {score}")
            print(f"  Confidence: {conf}")
            print(f"  hallucination_risk: {hallucination}")
            print(f"  Warnings: {warn_count}")
            print(f"  Missing sections: {miss_count}")
            
        except Exception as e:
            print(f"\n{name} ({code}) - ERROR: {e}")
            results.append({
                "name": name,
                "code": code,
                "status": "ERROR",
                "score": 0,
                "conf": "?",
                "hallucination": "?",
                "warnings": 0,
                "missing": 0,
            })
    
    print("\n" + "="*70)
    print("Backend Summary Table")
    print("="*70)
    print(f"{'Stock':<20} {'Status':<10} {'Score':<6} {'hallucination':<15} {'Warnings':<10}")
    print("-"*70)
    for r in results:
        print(f"{r['name']:<20} {r['status']:<10} {r['score']:<6} {r['hallucination']:<15} {r['warnings']:<10}")
    
    return results

def print_ui_checklist(results):
    """Print manual UI verification checklist."""
    print("\n" + "="*70)
    print("Manual UI Verification Checklist")
    print("="*70)
    print("\nOpen Stock Detail page for each stock and verify:")
    
    for r in results:
        if r["status"] == "ERROR":
            continue
            
        print(f"\n{r['name']} ({r['code']}):")
        print("  [ ] Section collapsed by default")
        print(f"  [ ] Summary shows: '자료 완성도: [상태] · 확인 항목 {r['warnings'] + r['missing']}건'")
        print("  [ ] Click to expand shows all detail")
        print("  [ ] Arrow (▶) rotates to (▼) when expanded")
        
        if r["hallucination"] == "high":
            print("  [ ] '강한 판단 표현' card is LIGHT YELLOW (not red)")
            print("  [ ] Label shows '확인 권장' (not '높음')")
        elif r["hallucination"] == "medium":
            print("  [ ] '강한 판단 표현' card is LIGHT YELLOW (not amber)")
            print("  [ ] Label shows '참고' (not '중간')")
        
        print("  [ ] No disclaimer text visible")
        print("  [ ] All 7 check cards visible when expanded")
        print(f"  [ ] {r['missing']} missing sections shown")
        print(f"  [ ] {r['warnings']} warnings shown")
    
    print("\nRegression Testing:")
    print("  [ ] Factsheet card still works")
    print("  [ ] AI Enrichment button still works")
    print("  [ ] Report prompt copy still works")
    print("  [ ] Focused toggle still works")
    print("  [ ] Price scenario card still works")
    print("  [ ] Freshness section unchanged")
    print("  [ ] Source Status section unchanged")

def print_color_reference():
    """Print color reference for verification."""
    print("\n" + "="*70)
    print("Color Reference")
    print("="*70)
    print("\nExpected Colors:")
    print("  hallucination_risk: high")
    print("    BEFORE: RED (border-red-200 bg-red-50 text-red-700)")
    print("    AFTER:  LIGHT YELLOW (border-yellow-100 bg-yellow-50 text-yellow-700)")
    print("\n  hallucination_risk: medium")
    print("    BEFORE: AMBER (border-amber-200 bg-amber-50 text-amber-700)")
    print("    AFTER:  LIGHT YELLOW (border-yellow-100 bg-yellow-50 text-yellow-700)")
    print("\n  warning, unknown")
    print("    BEFORE: AMBER (border-amber-200 bg-amber-50 text-amber-700)")
    print("    AFTER:  LIGHT YELLOW (border-yellow-100 bg-yellow-50 text-yellow-700)")
    print("\n  ok, low")
    print("    UNCHANGED: GREEN (border-emerald-200 bg-emerald-50 text-emerald-700)")
    print("\n  poor, missing")
    print("    UNCHANGED: RED (border-red-200 bg-red-50 text-red-700)")

def print_label_reference():
    """Print label reference for verification."""
    print("\n" + "="*70)
    print("Label Reference")
    print("="*70)
    print("\nExpected Labels:")
    print("  high:")
    print("    BEFORE: '높음'")
    print("    AFTER:  '확인 권장'")
    print("\n  medium:")
    print("    BEFORE: '중간'")
    print("    AFTER:  '참고'")
    print("\n  warning, ok, low, poor, missing:")
    print("    UNCHANGED")

if __name__ == "__main__":
    print("\n" + "="*70)
    print("STOCK-DETAIL-2 Verification Script")
    print("="*70)
    print("\nThis script verifies the quality check section changes.")
    print("It checks backend responses and provides a UI verification checklist.")
    
    # Verify backend
    results = verify_backend()
    
    # Print UI checklist
    print_ui_checklist(results)
    
    # Print color reference
    print_color_reference()
    
    # Print label reference
    print_label_reference()
    
    print("\n" + "="*70)
    print("Verification Complete")
    print("="*70)
    print("\nNext Steps:")
    print("1. Start Next.js dev server: cd frontend && npm run dev")
    print("2. Open Stock Detail pages for 3 test stocks")
    print("3. Check off items in the UI verification checklist above")
    print("4. Verify no regressions in other sections")
    print("5. If all checks pass, STOCK-DETAIL-2 is complete!")
    print("\nDocumentation:")
    print("  - STOCK-DETAIL-2_ANALYSIS.md")
    print("  - STOCK-DETAIL-2_COMPLETED.md")
    print("  - STOCK-DETAIL-2_VISUAL_COMPARISON.md")
    print("  - STOCK-DETAIL-2_SUMMARY.md")
    print()
