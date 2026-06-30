"""
AQ-CLEANUP-5 Verification Script
Verify that filesystem is the single source of truth for factsheet existence
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import json
from config import ACTION_QUEUE_JSON_PATH, FACTSHEETS_PATH

# 13 stocks that should have basic factsheets
EXPECTED_BASIC_STOCKS = [
    ("478340", "나라스페이스테크놀로지"),
    ("480370", "휴메딕스"),  # Note: might be different name
    ("007820", "엠엑스로보틱스"),
    ("322310", "오로스테크놀로지"),
    ("046940", "우원개발"),
    ("147830", "제룡산업"),
    ("002780", "진흥기업"),
    ("377300", "카카오페이"),
    ("389140", "대명코퍼"),  # Note: might be different name
    ("088130", "동아엘텍"),
    ("214450", "파마리서치"),
    ("402340", "SK스퀘어"),
    ("000660", "SK하이닉스"),
]

def main():
    print("=" * 80)
    print("AQ-CLEANUP-5 Verification")
    print("=" * 80)
    
    # Step 1: Check factsheet files exist
    print("\n[Step 1] Checking factsheet files in filesystem...")
    factsheet_status = {}
    for code, name in EXPECTED_BASIC_STOCKS:
        factsheet_path = FACTSHEETS_PATH / f"{name}.md"
        exists = factsheet_path.exists()
        factsheet_status[name] = {
            "code": code,
            "exists": exists,
            "path": str(factsheet_path) if exists else None
        }
        status_icon = "✅" if exists else "❌"
        print(f"  {status_icon} {code} {name:30s} | File: {factsheet_path.name if exists else 'NOT FOUND'}")
    
    # Step 2: Load Action Queue
    print(f"\n[Step 2] Loading Action Queue from {ACTION_QUEUE_JSON_PATH}...")
    if not ACTION_QUEUE_JSON_PATH.exists():
        print(f"  ❌ Action Queue file not found: {ACTION_QUEUE_JSON_PATH}")
        print("  Run: python -m operations.refresh_board --cleanup-generated --market-regime auto")
        return
    
    with open(ACTION_QUEUE_JSON_PATH, "r", encoding="utf-8") as f:
        aq_data = json.load(f)
    
    items = aq_data.get("items", [])
    summary = aq_data.get("summary", {})
    
    print(f"  Total items: {len(items)}")
    print(f"  Summary: {summary}")
    
    # Step 3: Verify each stock
    print("\n[Step 3] Verification Table")
    print("=" * 80)
    
    results = []
    for code, name in EXPECTED_BASIC_STOCKS:
        fs_exists = factsheet_status[name]["exists"]
        
        # Find items for this stock
        stock_items = [item for item in items if item.get("code") == code or item.get("name") == name]
        
        # Expected: 1 item of type ai_enrichment_available
        expected_count = 1
        expected_type = "ai_enrichment_available"
        
        actual_count = len(stock_items)
        actual_types = [item.get("type") for item in stock_items]
        
        ok = (
            fs_exists and
            actual_count == expected_count and
            all(t == expected_type for t in actual_types)
        )
        
        results.append({
            "code": code,
            "name": name,
            "fs_exists": fs_exists,
            "queue_count": actual_count,
            "queue_types": actual_types,
            "ok": ok
        })
        
        status_icon = "✅" if ok else "❌"
        types_str = ", ".join(actual_types) if actual_types else "None"
        print(f"{status_icon} {code} {name:30s} | FS: {'YES' if fs_exists else 'NO'} | Queue: {actual_count} ({types_str})")
    
    # Step 4: Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    
    print(f"Passed: {passed}/{len(results)}")
    print(f"Failed: {failed}/{len(results)}")
    
    if failed > 0:
        print("\n❌ FAILED stocks:")
        for r in results:
            if not r["ok"]:
                print(f"  {r['code']} {r['name']}: FS={r['fs_exists']}, Queue={r['queue_count']} {r['queue_types']}")
    
    # Step 5: Check for duplicates
    print("\n[Step 5] Checking for duplicates...")
    code_counts = {}
    for item in items:
        code = item.get("code")
        if code:
            code_counts[code] = code_counts.get(code, 0) + 1
    
    duplicates = {code: count for code, count in code_counts.items() if count > 1}
    if duplicates:
        print(f"  ❌ Found {len(duplicates)} stocks with duplicate items:")
        for code, count in duplicates.items():
            stock_items = [item for item in items if item.get("code") == code]
            name = stock_items[0].get("name") if stock_items else "Unknown"
            types = [item.get("type") for item in stock_items]
            print(f"    {code} {name}: {count} items ({', '.join(types)})")
    else:
        print("  ✅ No duplicates found")
    
    # Step 6: Check queue statistics
    print("\n[Step 6] Queue Statistics")
    print("=" * 80)
    
    type_counts = {}
    for item in items:
        item_type = item.get("type", "unknown")
        type_counts[item_type] = type_counts.get(item_type, 0) + 1
    
    print("Type distribution:")
    for item_type, count in sorted(type_counts.items()):
        print(f"  {item_type:30s}: {count:3d}")
    
    print(f"\nExpected:")
    print(f"  ai_enrichment_available        : {len(EXPECTED_BASIC_STOCKS):3d} (13 basic factsheet stocks)")
    print(f"  risk_check                     :   2 (macro events)")
    print(f"  Total                          : ~15")
    
    actual_ai_enrichment = type_counts.get("ai_enrichment_available", 0)
    actual_pipeline_required = type_counts.get("pipeline_required", 0)
    actual_data_required = type_counts.get("data_required", 0)
    
    print(f"\nActual:")
    print(f"  ai_enrichment_available        : {actual_ai_enrichment:3d}")
    print(f"  pipeline_required              : {actual_pipeline_required:3d}")
    print(f"  data_required                  : {actual_data_required:3d}")
    
    if actual_ai_enrichment == len(EXPECTED_BASIC_STOCKS) and actual_pipeline_required == 0 and actual_data_required == 0:
        print("\n✅ Queue statistics match expectations!")
    else:
        print("\n❌ Queue statistics do NOT match expectations")

if __name__ == "__main__":
    main()
