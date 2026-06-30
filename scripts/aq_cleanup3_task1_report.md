# AQ-CLEANUP-3 Task 1: Missing "데이터 보강 필요" Path Identification

## Problem Summary

**Issue**: 인피니트헬스케어 (Enriched factsheet) still appears in Action Queue with "데이터 보강 필요" type despite AQ-CLEANUP-1 and AQ-CLEANUP-2 fixes.

**Evidence from UI**:
- Item: "인피니트헬스케어 데이터 보강 필요"
- Tag: "기초자료 미생성"
- Reason: "DART 공시: 배당락 / DART 공시: 소송등의판결·결정 / DART 공시: [기재정정]현금·현물배당결정 ... 외 1건"
- Date: 05/11

**Factsheet Status** (from candidate_registry.csv):
```
code,name,factsheet_path,factsheet_type
071200,인피니트헬스케어,C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\01_Factsheets\인피니트헬스케어.md,enriched
```

## Root Cause Analysis

### 1. Data Flow

```
news_impacts.json (what_to_watch)
  → code: 071200
  → name: 인피니트헬스케어
  → status: "data_required"
  → next_action: "risk_check"
  → source: "candidate_registry+upcoming_events+radar_outputs+dart_filings"
  → reason: "candidate_registry / upcoming event: 인피니트헬스케어 data_required review / Radar_B 후보 / DART 공시: ..."
  
  ↓
  
_news_impact_watch_item() in action_queue.py
  → factsheet_type = "enriched" (detected correctly)
  → next_action = "risk_check"
  → status = "data_required"
  
  ↓
  
BUG: Line 760-764 enriched check passes risk_check through
BUG: Line 797-802 creates data_required item because status == "data_required"
```

### 2. Bug Location

**File**: `insights/action_queue.py`
**Function**: `_news_impact_watch_item()`
**Lines**: 760-764 (enriched check) and 797-802 (data_required creation)

**Buggy Code**:
```python
# Line 760-764: Enriched check
if factsheet_type == "enriched":
    # Only exclude candidates whose original next_action was pipeline/review/none/data_required.
    # risk_check should remain visible even with enriched factsheet.
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    if original_next_action not in ("risk_check",):
        return None

# Line 797-802: data_required creation (RUNS EVEN FOR ENRICHED STOCKS!)
if not item_type:
    if status == "data_required" or next_action == "data_required":
        item_type = "data_required"
        priority = "high"
        action_hint = "pipeline_required"
        title = f"{name} 데이터 보강 필요"
```

### 3. Why This Happens

1. **인피니트헬스케어** has:
   - `next_action = "risk_check"` (because of DART risk filing: 소송등의판결·결정)
   - `status = "data_required"` (from candidate_registry)
   - `factsheet_type = "enriched"`

2. **Line 760-764** checks `if original_next_action not in ("risk_check",):`
   - Since `next_action == "risk_check"`, this condition is FALSE
   - So the function does NOT return None
   - The item continues to be processed

3. **Line 767-776** (basic factsheet check) only handles `factsheet_type == "basic"`
   - Since `factsheet_type == "enriched"`, this block is skipped

4. **Line 797** checks `if not item_type:`
   - Since `item_type` is still empty (not set by any previous block), this is TRUE

5. **Line 798** checks `if status == "data_required" or next_action == "data_required":`
   - Since `status == "data_required"`, this is TRUE
   - Creates a "data_required" item with title "인피니트헬스케어 데이터 보강 필요"

### 4. The Logic Flaw

The enriched factsheet check (line 760-764) was designed to:
- **Allow** risk_check items to pass through (because risk checks are always relevant)
- **Dismiss** pipeline/data_required/review items (because enriched factsheet means no more pipeline work needed)

However, the code has a **logic gap**:
- It allows risk_check items to pass through the enriched check
- But then the `status == "data_required"` check (line 798) creates a data_required item
- This happens because `status` and `next_action` are different fields:
  - `next_action = "risk_check"` (what the item SHOULD be)
  - `status = "data_required"` (legacy status from candidate_registry)

## Fix Strategy

### Option 1: Strict Enriched Dismissal (RECOMMENDED)

**Logic**: Enriched factsheet stocks should ONLY create risk_check items, nothing else.

```python
# Line 760-770: Enhanced enriched check
if factsheet_type == "enriched":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    # Enriched factsheet: ONLY allow risk_check to pass through
    if original_next_action == "risk_check":
        # Force item_type to risk_check, ignore status field
        item_type = "risk_check"
        priority = "high"
        action_hint = "risk_check"
        title = f"{name} 리스크 점검 필요"
        # Skip to metadata creation (don't run data_required logic)
    else:
        # All other next_actions: dismiss
        return None
```

**Pros**:
- Clear semantics: enriched = done with pipeline, only risk checks remain
- Prevents status/next_action conflicts
- Generalizable to all enriched stocks

**Cons**:
- None

### Option 2: Status Field Filtering

**Logic**: Check both `status` and `next_action` in the enriched dismissal logic.

```python
# Line 760-764: Enhanced enriched check
if factsheet_type == "enriched":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    original_status = str(watch.get("status") or "").strip().lower()
    # Dismiss if next_action OR status indicates pipeline/data work
    if original_next_action not in ("risk_check",) or original_status == "data_required":
        return None
```

**Pros**:
- Minimal code change

**Cons**:
- Doesn't handle the case where we WANT a risk_check item but status is data_required
- Less clear semantics

## Recommended Fix

**Use Option 1**: Strict Enriched Dismissal with explicit risk_check handling.

This ensures:
1. Enriched factsheet stocks ONLY create risk_check items
2. No data_required/pipeline_required items for enriched stocks
3. Clear separation between factsheet status and action type

## Verification Plan

After fix, verify with these stocks:

| 종목명 | Factsheet 상태 | next_action | status | 기대 결과 |
|---|---|---|---|---|
| 인피니트헬스케어 | enriched | risk_check | data_required | risk_check 항목만 생성 (data_required 항목 없음) |
| 세아제강지주 | enriched | review | data_required | 큐 진입 안 함 |
| 카카오페이 | enriched | review | data_required | 큐 진입 안 함 |
| 제닉스로보틱스 | enriched | review | data_required | 큐 진입 안 함 |
| 제룡산업 | basic | review | data_required | ai_enrichment_available 항목 생성 |
| SK하이닉스 | none | review | data_required | data_required 항목 생성 |
| 동아엘텍 | none | review | data_required | data_required 항목 생성 |
| 세명전기 | none | review | data_required | data_required 항목 생성 |

## Next Steps

1. **작업 2**: Implement Option 1 fix in `_news_impact_watch_item()`
2. **작업 3**: Create comprehensive table of ALL queue creation paths with factsheet check status
3. **작업 4**: Backend verification with 8+ stocks table
4. **작업 5**: UI verification after Next.js dev server restart
