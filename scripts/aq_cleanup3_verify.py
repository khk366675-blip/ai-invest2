"""AQ-CLEANUP-3 Verification Script

Verifies that enriched factsheet stocks do not create data_required items.
"""

import json
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from insights.action_queue import build_action_queue

def main():
    print("=" * 80)
    print("AQ-CLEANUP-3 Verification: Enriched Factsheet Data Required Bug Fix")
    print("=" * 80)
    print()
    
    # Build action queue
    print("Building action queue...")
    result = build_action_queue()
    items = result.get("items", [])
    summary = result.get("summary", {})
    
    print(f"Total items: {len(items)}")
    print(f"Summary: {json.dumps(summary, indent=2, ensure_ascii=False)}")
    print()
    
    # Test stocks with their expected behavior
    test_cases = [
        {
            "code": "071200",
            "name": "인피니트헬스케어",
            "factsheet_type": "enriched",
            "expected_types": [],  # Should have NO items (even risk_check dismissed)
            "forbidden_types": ["data_required", "pipeline_required", "risk_check"],
        },
        {
            "code": "003030",
            "name": "세아제강지주",
            "factsheet_type": "enriched",
            "expected_types": [],  # Should have NO items
            "forbidden_types": ["data_required", "pipeline_required", "risk_check"],
        },
        {
            "code": "377300",
            "name": "카카오페이",
            "factsheet_type": "enriched",
            "expected_types": [],  # Should have NO items
            "forbidden_types": ["data_required", "pipeline_required", "risk_check"],
        },
        {
            "code": "381620",
            "name": "제닉스로보틱스",
            "factsheet_type": "enriched",
            "expected_types": [],  # Should have NO items
            "forbidden_types": ["data_required", "pipeline_required", "risk_check"],
        },
        {
            "code": "147830",
            "name": "제룡산업",
            "factsheet_type": "basic",
            "expected_types": ["ai_enrichment_available"],
            "forbidden_types": ["data_required", "pipeline_required"],
        },
        {
            "code": "000660",
            "name": "SK하이닉스",
            "factsheet_type": "none",
            "expected_types": ["pipeline_required"],  # Radar candidates without factsheet
            "forbidden_types": [],
        },
        {
            "code": "088130",
            "name": "동아엘텍",
            "factsheet_type": "none",
            "expected_types": ["pipeline_required"],  # Radar candidates without factsheet
            "forbidden_types": [],
        },
        {
            "code": "017510",
            "name": "세명전기",
            "factsheet_type": "none",
            "expected_types": ["pipeline_required"],  # Radar candidates without factsheet
            "forbidden_types": [],
        },
    ]
    
    print("=" * 80)
    print("Verification Results")
    print("=" * 80)
    print()
    
    all_passed = True
    
    for test_case in test_cases:
        code = test_case["code"]
        name = test_case["name"]
        factsheet_type = test_case["factsheet_type"]
        expected_types = test_case["expected_types"]
        forbidden_types = test_case["forbidden_types"]
        
        # Find all items for this stock
        stock_items = [item for item in items if item.get("code") == code]
        actual_types = [item.get("type") for item in stock_items]
        
        # Check if expected types are present
        expected_pass = True
        if expected_types:
            for expected_type in expected_types:
                if expected_type not in actual_types:
                    expected_pass = False
                    break
        else:
            # If expected_types is empty, we expect NO items
            if stock_items:
                expected_pass = False
        
        # Check if forbidden types are absent
        forbidden_pass = True
        for forbidden_type in forbidden_types:
            if forbidden_type in actual_types:
                forbidden_pass = False
                break
        
        # Overall pass/fail
        test_passed = expected_pass and forbidden_pass
        all_passed = all_passed and test_passed
        
        # Print result
        status = "✅ PASS" if test_passed else "❌ FAIL"
        print(f"{status} | {name} ({code})")
        print(f"  Factsheet: {factsheet_type}")
        print(f"  Items in queue: {len(stock_items)}")
        print(f"  Actual types: {actual_types}")
        print(f"  Expected types: {expected_types}")
        print(f"  Forbidden types: {forbidden_types}")
        
        if not test_passed:
            print(f"  ⚠️  FAILURE DETAILS:")
            if not expected_pass:
                if expected_types:
                    print(f"     - Missing expected types: {set(expected_types) - set(actual_types)}")
                else:
                    print(f"     - Expected NO items, but found {len(stock_items)} items")
            if not forbidden_pass:
                print(f"     - Found forbidden types: {set(forbidden_types) & set(actual_types)}")
            
            # Print item details for failed cases
            for item in stock_items:
                print(f"     - Item: {item.get('title')}")
                print(f"       Type: {item.get('type')}, Priority: {item.get('priority')}")
                print(f"       Reason: {item.get('reason')[:100]}...")
        
        print()
    
    print("=" * 80)
    if all_passed:
        print("✅ ALL TESTS PASSED")
    else:
        print("❌ SOME TESTS FAILED")
    print("=" * 80)
    
    return 0 if all_passed else 1

if __name__ == "__main__":
    sys.exit(main())
