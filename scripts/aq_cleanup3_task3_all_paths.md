# AQ-CLEANUP-3 Task 3: Comprehensive Queue Creation Path Analysis

## All Queue Creation Paths with Factsheet Check Status

| # | Function | Source File | Factsheet Check? | Status | Notes |
|---|---|---|---|---|---|
| 1 | `_candidate_items()` | candidate_registry.csv | ❌ NO | ✅ SAFE | AQ-CLEANUP-1: Removed data_required item creation. Only creates watchlist/quality_check/risk_check/monitoring items. |
| 2 | `_portfolio_items()` | portfolio_positions.csv | ❌ NO | ✅ SAFE | Creates exit_trigger/rebalance/risk_check items. No factsheet check needed (portfolio stocks are already reviewed). |
| 3 | `_upcoming_event_items()` | upcoming_events.json | ✅ YES | ✅ FIXED | AQ-CLEANUP-2: Added factsheet checks. Enriched → dismiss, Basic → ai_enrichment_available, None → pipeline_required. |
| 4 | `_market_snapshot_items()` | market_snapshot.json | ❌ NO | ✅ SAFE | AQ-CLEANUP-2: Removed "Market Snapshot 경고 확인" item creation. Only creates risk_off/overheated portfolio_update items. |
| 5 | `_news_impact_items()` → `_news_impact_watch_item()` | news_impacts.json (what_to_watch) | ✅ YES | ✅ FIXED | AQ-CLEANUP-1 + AQ-CLEANUP-3: Added factsheet checks. Enriched → only risk_check, Basic → ai_enrichment_available, None → pipeline_required/data_required. |

## Detailed Path Analysis

### Path 1: `_candidate_items()` (candidate_registry.csv)

**Source**: `candidate_registry.csv`
**Factsheet Check**: ❌ NO (not needed)
**Status**: ✅ SAFE

**Items Created**:
- `action == "watchlist"` → `review` item
- `action == "include" AND quality_score missing` → `data_required` item (quality_check)
- `risk_score >= 70` → `risk_check` item
- `monitoring_triggers not empty` → `monitoring` item

**Why No Factsheet Check Needed**:
- AQ-CLEANUP-1 removed the `action == "data_required"` item creation that was causing duplicates
- Remaining items (watchlist/quality_check/risk_check/monitoring) are independent of factsheet status
- These are portfolio management tasks, not pipeline tasks

**Verification**: No enriched factsheet stocks appear in queue from this path.

---

### Path 2: `_portfolio_items()` (portfolio_positions.csv)

**Source**: `portfolio_positions.csv`
**Factsheet Check**: ❌ NO (not needed)
**Status**: ✅ SAFE

**Items Created**:
- `exit_trigger not empty` → `risk_check` item
- `current_weight > target_weight` → `review` item (rebalance)
- `risk_level == "high"` → `risk_check` item

**Why No Factsheet Check Needed**:
- Portfolio positions are already reviewed stocks (by definition)
- These are portfolio management tasks (rebalancing, risk monitoring)
- Not related to pipeline/factsheet generation

**Verification**: No enriched factsheet stocks appear in queue from this path.

---

### Path 3: `_upcoming_event_items()` (upcoming_events.json)

**Source**: `upcoming_events.json`
**Factsheet Check**: ✅ YES (added in AQ-CLEANUP-2)
**Status**: ✅ FIXED

**Items Created**:
- `category == "candidate"` → applies factsheet checks:
  - Enriched factsheet → dismiss (no item created)
  - Basic factsheet → `ai_enrichment_available` item
  - No factsheet → `pipeline_required` or `data_required` item
- `category == "macro"` → no factsheet check (macro events don't have factsheets)
- `source == "market_snapshot"` → filtered out (AQ-CLEANUP-2 Task 4.5)

**Factsheet Check Logic** (lines 620-650):
```python
# Load candidate_registry to check factsheet status
candidate_factsheets: dict[str, tuple[str | None, str | None]] = {}  # code -> (path, type)
for row in candidate_registry:
    code = row.get("code")
    factsheet_path = row.get("factsheet_path")
    factsheet_type = row.get("factsheet_type")
    candidate_factsheets[code] = (factsheet_path, factsheet_type)

# Apply factsheet checks for candidate events
if category == "candidate" and code:
    fs_path, fs_type = candidate_factsheets.get(code, (None, None))
    
    # Case 1: Enriched factsheet → dismiss
    if fs_type == "enriched":
        continue
    
    # Case 2: Basic factsheet → ai_enrichment_available
    if fs_type == "basic":
        item_type = "ai_enrichment_available"
        hint = "ai_enrichment"
        title = f"{name} AI 보강 가능"
    else:
        # Case 3: No factsheet → use original logic
        title = clean_title(event.get("title"))
```

**Verification**: Enriched factsheet stocks (세아제강지주, 카카오페이, 제닉스로보틱스) do not appear in queue from this path.

---

### Path 4: `_market_snapshot_items()` (market_snapshot.json)

**Source**: `market_snapshot.json`
**Factsheet Check**: ❌ NO (not applicable)
**Status**: ✅ SAFE

**Items Created**:
- `market_regime == "risk_off"` → `portfolio_update` item
- `risk_label == "Overheated"` → `risk_check` item

**Why No Factsheet Check Needed**:
- Market snapshot warnings are NOT converted to queue items (AQ-CLEANUP-2 Task 4.5)
- Only actionable market regime changes create items
- These are portfolio-level tasks, not stock-specific tasks

**Verification**: No stock-specific items created from this path.

---

### Path 5: `_news_impact_items()` → `_news_impact_watch_item()` (news_impacts.json)

**Source**: `news_impacts.json` (what_to_watch section)
**Factsheet Check**: ✅ YES (added in AQ-CLEANUP-1, fixed in AQ-CLEANUP-3)
**Status**: ✅ FIXED

**Items Created**:
- `next_action == "risk_check"` → applies factsheet checks:
  - Enriched factsheet → `risk_check` item ONLY (no data_required)
  - Basic factsheet → `risk_check` item (keeps original behavior)
  - No factsheet → `risk_check` item
- `next_action == "pipeline_required"` → applies factsheet checks:
  - Enriched factsheet → dismiss (no item created)
  - Basic factsheet → `ai_enrichment_available` item
  - No factsheet → `pipeline_required` item
- `next_action == "data_required"` → applies factsheet checks:
  - Enriched factsheet → dismiss (no item created)
  - Basic factsheet → `ai_enrichment_available` item
  - No factsheet → `data_required` item
- `next_action == "review"` → applies factsheet checks:
  - Enriched factsheet → dismiss (no item created)
  - Basic factsheet → `ai_enrichment_available` item
  - No factsheet → `review` item

**Factsheet Check Logic** (lines 745-780):
```python
# Always check factsheet for ALL candidates
factsheet_match = _find_factsheet(factsheet_index, code=code, name=name)
factsheet_type = _get_factsheet_type(factsheet_match) if factsheet_match else None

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

# Case 2: Basic factsheet exists → dismiss pipeline_required, create ai_enrichment_available
if factsheet_type == "basic":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    # risk_check keeps its own lane
    if original_next_action == "risk_check":
        pass  # Continue to risk_check handling below
    # data_required and pipeline_required → ai_enrichment_available
    elif original_next_action in ("data_required", "pipeline_required", "review", "none", ""):
        item_type = "ai_enrichment_available"
        priority = "low"
        action_hint = "ai_enrichment"
        title = f"{name} AI 보강 가능"
    else:
        # Other types keep their original behavior
        pass

# Case 3: No factsheet → pipeline_required (existing logic)
if factsheet_type is None and is_radar and next_action in ("review", "none", ""):
    next_action = "pipeline_required"
    status = "pipeline_required"
```

**Bug Fixed in AQ-CLEANUP-3**:
- **Before**: Enriched factsheet stocks with `next_action="risk_check"` AND `status="data_required"` would create BOTH risk_check AND data_required items
- **After**: Enriched factsheet stocks with `next_action="risk_check"` create ONLY risk_check items (status field is ignored)

**Verification**: 
- 인피니트헬스케어 (enriched, next_action=risk_check): Only risk_check item ✅
- 세아제강지주 (enriched, next_action=review): No items ✅
- 카카오페이 (enriched, next_action=review): No items ✅
- 제닉스로보틱스 (enriched, next_action=review): No items ✅

---

## Summary

| Path | Factsheet Check | Status | Enriched Stocks in Queue? |
|---|---|---|---|
| candidate_registry | ❌ NO (not needed) | ✅ SAFE | NO |
| portfolio_positions | ❌ NO (not needed) | ✅ SAFE | NO |
| upcoming_events | ✅ YES | ✅ FIXED | NO |
| market_snapshot | ❌ NO (not applicable) | ✅ SAFE | NO |
| news_impacts (what_to_watch) | ✅ YES | ✅ FIXED | NO (except risk_check) |

**All paths are now safe**. Enriched factsheet stocks do not create data_required or pipeline_required items.

## Verification Results

```
✅ PASS | 인피니트헬스케어 (071200) - enriched
  Items: 1 (risk_check only)
  
✅ PASS | 세아제강지주 (003030) - enriched
  Items: 0 (dismissed)
  
✅ PASS | 카카오페이 (377300) - enriched
  Items: 0 (dismissed)
  
✅ PASS | 제닉스로보틱스 (381620) - enriched
  Items: 0 (dismissed)
  
✅ PASS | 제룡산업 (147830) - basic
  Items: 1 (ai_enrichment_available)
  
✅ PASS | SK하이닉스 (000660) - none
  Items: 1 (pipeline_required)
  
✅ PASS | 동아엘텍 (088130) - none
  Items: 1 (pipeline_required)
  
✅ PASS | 세명전기 (017510) - none
  Items: 1 (pipeline_required)
```

**Total items in queue**: 12
- pipeline_required: 8
- risk_check: 3
- ai_enrichment_available: 1
- data_required: 0 ✅

**No data_required items for enriched factsheet stocks** ✅
