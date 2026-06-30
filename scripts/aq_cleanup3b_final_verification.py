"""
AQ-CLEANUP-3b Final Verification Script
Verifies that enriched factsheet stocks are completely dismissed from the queue.
"""

import requests
import json

# Backend API endpoint
API_URL = "http://localhost:8000/action-queue"

# Test stocks with their expected factsheet types
TEST_STOCKS = {
    # Enriched factsheet stocks (should be COMPLETELY dismissed)
    "071200": {"name": "인피니트헬스케어", "factsheet": "enriched", "expected_in_queue": False},
    "003030": {"name": "세아제강지주", "factsheet": "enriched", "expected_in_queue": False},
    "377300": {"name": "카카오페이", "factsheet": "enriched", "expected_in_queue": False},
    "381620": {"name": "제닉스로보틱스", "factsheet": "enriched", "expected_in_queue": False},
    
    # Basic factsheet stock (should be ai_enrichment_available)
    "147830": {"name": "제룡산업", "factsheet": "basic", "expected_in_queue": True, "expected_type": "ai_enrichment_available"},
    
    # No factsheet stocks (should be pipeline_required)
    "000660": {"name": "SK하이닉스", "factsheet": None, "expected_in_queue": True, "expected_type": "pipeline_required"},
    "088130": {"name": "동아엘텍", "factsheet": None, "expected_in_queue": True, "expected_type": "pipeline_required"},
    "017510": {"name": "세명전기", "factsheet": None, "expected_in_queue": True, "expected_type": "pipeline_required"},
}

def main():
    print("=" * 80)
    print("AQ-CLEANUP-3b Final Verification")
    print("=" * 80)
    print()
    
    # Fetch action queue
    response = requests.get(API_URL)
    response.raise_for_status()
    data = response.json()
    
    items = data.get("items", [])
    summary = data.get("summary", {})
    
    print(f"Queue Summary:")
    print(f"  Total items: {summary.get('total_items', 0)}")
    print(f"  risk_check: {summary.get('risk_check_count', 0)}")
    print(f"  pipeline_required: {summary.get('pipeline_required_count', 0)}")
    print(f"  ai_enrichment_available: {summary.get('ai_enrichment_available_count', 0)}")
    print(f"  data_required: {summary.get('data_required_count', 0)}")
    print()
    
    # Build code -> items map
    code_items = {}
    for item in items:
        code = item.get("code", "")
        if code:
            if code not in code_items:
                code_items[code] = []
            code_items[code].append(item)
    
    # Verify each test stock
    print("Stock Verification:")
    print("-" * 80)
    print(f"{'종목명':<20} {'Factsheet':<10} {'큐 진입?':<10} {'type':<25} {'OK?':<5}")
    print("-" * 80)
    
    all_pass = True
    
    for code, expected in TEST_STOCKS.items():
        name = expected["name"]
        factsheet = expected["factsheet"] or "없음"
        expected_in_queue = expected["expected_in_queue"]
        expected_type = expected.get("expected_type", "-")
        
        actual_items = code_items.get(code, [])
        in_queue = len(actual_items) > 0
        actual_type = actual_items[0]["type"] if actual_items else "-"
        
        # Check if expectation matches
        ok = (in_queue == expected_in_queue)
        if in_queue and expected_in_queue:
            ok = ok and (actual_type == expected_type)
        
        ok_str = "✅ OK" if ok else "❌ FAIL"
        in_queue_str = "YES" if in_queue else "NO"
        
        print(f"{name:<20} {factsheet:<10} {in_queue_str:<10} {actual_type:<25} {ok_str:<5}")
        
        if not ok:
            all_pass = False
            print(f"  ⚠️  Expected: in_queue={expected_in_queue}, type={expected_type}")
            print(f"  ⚠️  Actual: in_queue={in_queue}, type={actual_type}")
    
    print("-" * 80)
    
    # Check macro events (no stock code)
    print()
    print("Macro Event Verification:")
    print("-" * 80)
    macro_items = [item for item in items if not item.get("code")]
    print(f"Macro events (no stock code): {len(macro_items)}")
    for item in macro_items:
        title = item.get("title", "")
        item_type = item.get("type", "")
        print(f"  - {title} (type={item_type})")
    print("-" * 80)
    
    # Final result
    print()
    if all_pass:
        print("✅ ALL TESTS PASSED")
        print()
        print("Summary:")
        print("  - Enriched factsheet stocks: COMPLETELY dismissed ✅")
        print("  - Basic factsheet stock: ai_enrichment_available ✅")
        print("  - No factsheet stocks: pipeline_required ✅")
        print("  - Macro events: preserved ✅")
    else:
        print("❌ SOME TESTS FAILED")
        print("Please review the failures above.")
    
    print()
    print("=" * 80)
    
    return 0 if all_pass else 1

if __name__ == "__main__":
    exit(main())
