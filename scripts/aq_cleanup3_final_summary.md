# AQ-CLEANUP-3 Final Summary

## Problem

**Issue**: 인피니트헬스케어 (Enriched factsheet) appeared in Action Queue with "데이터 보강 필요" type despite AQ-CLEANUP-1 and AQ-CLEANUP-2 fixes.

**Root Cause**: Logic gap in `_news_impact_watch_item()` function where:
1. Enriched factsheet check allowed `next_action="risk_check"` items to pass through
2. But then `status="data_required"` check created a data_required item
3. This happened because `status` and `next_action` are different fields in what_to_watch

## Solution

**Fix Location**: `insights/action_queue.py`, function `_news_impact_watch_item()`, lines 758-773

**Fix Strategy**: Strict Enriched Dismissal with explicit risk_check handling

**Before** (buggy code):
```python
# Line 760-764: Enriched check
if factsheet_type == "enriched":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    if original_next_action not in ("risk_check",):
        return None
# ... later ...
# Line 797-802: data_required creation (RUNS EVEN FOR ENRICHED STOCKS!)
if not item_type:
    if status == "data_required" or next_action == "data_required":
        item_type = "data_required"
        title = f"{name} 데이터 보강 필요"
```

**After** (fixed code):
```python
# AQ-CLEANUP-1 + AQ-CLEANUP-3: Handle three factsheet cases
# Case 1: Enriched factsheet exists → ONLY allow risk_check, dismiss everything else
if factsheet_type == "enriched":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    # Enriched factsheet: ONLY allow risk_check to pass through
    if original_next_action == "risk_check":
        # Force item_type to risk_check, ignore status field to prevent data_required creation
        item_type = "risk_check"
        priority = "high"
        action_hint = "risk_check"
        title = f"{name} 리스크 점검 필요"
        # Continue to metadata creation (skip data_required logic below)
    else:
        # All other next_actions: dismiss (no pipeline/data_required work needed)
        return None
```

**Key Changes**:
1. Enriched factsheet stocks with `next_action="risk_check"` now explicitly set `item_type="risk_check"`
2. This prevents the `status="data_required"` check from running (because `item_type` is already set)
3. All other `next_action` values for enriched stocks are dismissed (return None)

## Verification Results

### Backend Verification (8 stocks)

| 종목명 | Factsheet 상태 | 큐 진입? | type | 기대 결과 일치? |
|---|---|---|---|---|
| 인피니트헬스케어 | enriched | ✅ YES | risk_check | ✅ PASS |
| 세아제강지주 | enriched | ❌ NO | - | ✅ PASS |
| 카카오페이 | enriched | ❌ NO | - | ✅ PASS |
| 제닉스로보틱스 | enriched | ❌ NO | - | ✅ PASS |
| 제룡산업 | basic | ✅ YES | ai_enrichment_available | ✅ PASS |
| SK하이닉스 | none | ✅ YES | pipeline_required | ✅ PASS |
| 동아엘텍 | none | ✅ YES | pipeline_required | ✅ PASS |
| 세명전기 | none | ✅ YES | pipeline_required | ✅ PASS |

**All 8 tests passed** ✅

### Queue Summary

**Total items**: 12
- pipeline_required: 8
- risk_check: 3
- ai_enrichment_available: 1
- **data_required: 0** ✅

**Key Metrics**:
- No data_required items for enriched factsheet stocks ✅
- 인피니트헬스케어 has ONLY risk_check item (no data_required) ✅
- Enriched stocks without risk filings are completely dismissed ✅

## Comprehensive Path Analysis

All 5 queue creation paths analyzed:

| Path | Factsheet Check | Status | Enriched Stocks in Queue? |
|---|---|---|---|
| 1. candidate_registry | ❌ NO (not needed) | ✅ SAFE | NO |
| 2. portfolio_positions | ❌ NO (not needed) | ✅ SAFE | NO |
| 3. upcoming_events | ✅ YES | ✅ FIXED | NO |
| 4. market_snapshot | ❌ NO (not applicable) | ✅ SAFE | NO |
| 5. news_impacts (what_to_watch) | ✅ YES | ✅ FIXED | NO (except risk_check) |

**All paths are now safe**. No enriched factsheet stocks create data_required or pipeline_required items.

## Files Changed

1. **`insights/action_queue.py`** (lines 758-773)
   - Enhanced enriched factsheet check with explicit risk_check handling
   - Prevents status="data_required" from creating data_required items for enriched stocks

## Files Created

1. **`scripts/aq_cleanup3_task1_report.md`** - Root cause analysis
2. **`scripts/aq_cleanup3_verify.py`** - Verification script
3. **`scripts/aq_cleanup3_task3_all_paths.md`** - Comprehensive path analysis
4. **`scripts/aq_cleanup3_final_summary.md`** - This file

## Next Steps

### Task 5: UI Verification (REQUIRED)

**CRITICAL**: The backend fix is complete, but the frontend must be restarted to see the changes.

**Steps**:
1. Stop the Next.js dev server (if running)
2. Restart: `npm run dev`
3. Navigate to `/action-queue` page
4. Verify:
   - 인피니트헬스케어 appears with "리스크 점검" tag ONLY (no "기초자료 미생성" tag)
   - 세아제강지주, 카카오페이, 제닉스로보틱스 do NOT appear in queue
   - 제룡산업 appears with "AI 보강 가능" tag
   - SK하이닉스, 동아엘텍, 세명전기 appear with "분석 자료 생성 필요" tag

**Expected UI State**:
- Total items: 12
- "기초자료 미생성" count: 0 (was 1 before fix)
- "리스크 점검" count: 3 (includes 인피니트헬스케어)
- "AI 보강 가능" count: 1 (제룡산업)

## Success Criteria

✅ Backend verification passed (8/8 stocks)
✅ No data_required items for enriched factsheet stocks
✅ 인피니트헬스케어 has ONLY risk_check item
✅ All 5 queue creation paths analyzed and verified
⏳ UI verification pending (requires Next.js restart)

## Conclusion

AQ-CLEANUP-3 successfully fixed the missing "데이터 보강 필요" path that was creating duplicate items for enriched factsheet stocks. The fix is generalizable and applies to all enriched factsheet stocks, not just 인피니트헬스케어.

**Key Insight**: The bug was caused by a logic gap where `next_action` and `status` fields were checked separately, allowing enriched stocks to create data_required items even when they should only create risk_check items. The fix explicitly sets `item_type` for enriched stocks with risk_check, preventing the status field from being checked.
