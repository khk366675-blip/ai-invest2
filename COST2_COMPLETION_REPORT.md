# COST-2 Implementation Completion Report

**Date**: 2026-05-10  
**Feature**: AI Enrichment UI with User Approval  
**Status**: ✅ Complete

---

## Overview

COST-2 adds a user-facing UI for AI enrichment of Basic Factsheets with explicit cost estimation and user approval before any paid API calls. This ensures users have full control over when and how paid AI services are used.

---

## Implementation Summary

### 1. Backend Module (`stock_db/ai_enrichment.py`)

**Functions**:
- `get_enrichment_status(code, factsheet_path)` - Free status check
  - Returns: factsheet type, cache status, cost estimate, enrichment targets
  - No paid API calls
  
- `run_ai_enrichment(code, factsheet_path, confirm, force, model)` - Paid execution
  - Requires: `confirm=true` (user approval)
  - Guards: FACTSHEET_AI_ENRICHMENT_ENABLED, ANTHROPIC_API_KEY, source_hash check
  - Returns: enriched factsheet with AI sections
  
- `_generate_enrichment_sections(metadata, model)` - Minimal AI enrichment
  - Business summary (2-3 sentences)
  - Investment points (3 items)
  - Risk points (3 items)
  - Questions (5 items)
  - Uses Anthropic Claude API

**Model Pricing Table**:
```python
MODEL_PRICING = {
    "claude-haiku-4-5-20251001": {"input": 0.25, "output": 1.25},
    "claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
}
```

**Cache Policy**:
- `not_enriched`: No AI enrichment yet
- `source_unchanged`: Original data unchanged, re-enrichment blocked unless force=true
- `source_changed`: Original data changed, re-enrichment recommended

---

### 2. Backend API Endpoints (`backend/main.py`)

**GET `/factsheets/{code}/ai-enrichment/status`**:
- Free status check (no paid API calls)
- Returns: cache status, cost estimate, enrichment targets, warnings
- Response structure:
  ```json
  {
    "ok": true,
    "code": "000001",
    "name": "종목명",
    "factsheet_exists": true,
    "factsheet_type": "basic",
    "has_enrichment": false,
    "can_run": true,
    "cache_status": "not_enriched",
    "model": "claude-haiku-4-5-20251001",
    "estimated_input_tokens": 8000,
    "estimated_output_tokens": 1500,
    "estimated_cost": 0.0022,
    "enrichment_targets": ["사업 개요 요약", "..."],
    "warnings": []
  }
  ```

**POST `/factsheets/{code}/ai-enrichment`**:
- Paid execution (requires user approval)
- Request body:
  ```json
  {
    "confirm": true,
    "force": false,
    "model": "claude-haiku-4-5-20251001"
  }
  ```
- Guards:
  - `confirm=true` required
  - `FACTSHEET_AI_ENRICHMENT_ENABLED=true` required
  - `ANTHROPIC_API_KEY` required
  - Factsheet file must exist
  - source_hash unchanged + force=false → blocked
- Response:
  ```json
  {
    "ok": true,
    "code": "000001",
    "message": "AI 기초자료 보강 완료",
    "factsheet_type": "enriched",
    "model": "claude-haiku-4-5-20251001",
    "actual_cost_estimate": 0.0019,
    "sections_added": ["사업 개요", "AI 투자 포인트 후보", "..."],
    "generated_at": "2026-05-10T14:30:00"
  }
  ```

---

### 3. Frontend API Routes

**`frontend/app/api/factsheets/[code]/ai-enrichment/status/route.ts`**:
- Next.js proxy for status endpoint
- Uses `backendHeaders()` to pass token server-side only
- GET handler only

**`frontend/app/api/factsheets/[code]/ai-enrichment/route.ts`**:
- Next.js proxy for execution endpoint
- Uses `backendHeaders()` to pass token server-side only
- POST handler only

**Security**: Backend token never exposed to browser (server-side only via Next.js API routes)

---

### 4. Frontend UI Components

**`AIEnrichmentButton.tsx`**:
- Displays factsheet type badge (basic/enriched)
- Shows cache status and warnings
- "AI로 기초자료 보강" button
- "강제 재보강" option when source_unchanged
- Opens AIEnrichmentModal on click
- Handles success/error messages

**`AIEnrichmentModal.tsx`**:
- Stock info display
- Cost estimate section (model, tokens, cost)
- Enrichment targets list
- Cache status explanation
- Force re-enrichment checkbox (when source_unchanged)
- Warning section (paid API, verify sources, failure handling)
- "승인 후 실행" button (requires user click)
- Disabled when source_unchanged without force

**Integration** (`frontend/app/stocks/[code]/page.tsx`):
- Added after FactsheetQualitySection
- Passes code, name, onEnrichmentComplete callback
- Reloads page after successful enrichment

---

### 5. Security & Safety

**Paid API Call Prevention**:
- ✅ Status check is free (no API calls)
- ✅ POST requires confirm=true
- ✅ FACTSHEET_AI_ENRICHMENT_ENABLED=false blocks execution
- ✅ source_hash unchanged + force=false blocks re-enrichment
- ✅ Backend token server-side only (never exposed to browser)

**User Approval Flow**:
1. User clicks "AI로 기초자료 보강" button
2. Modal shows cost estimate, model, targets, warnings
3. User must click "승인 후 실행" button
4. Only then does paid API call execute

**Failure Handling**:
- Basic Factsheet preserved on failure
- Temporary file used during enrichment
- Original file replaced only on success
- Error messages shown to user

---

### 6. Testing

**Backend Tests** (`backend/tests/test_ai_enrichment.py`):
- ✅ 8 tests passing
- ✅ Status endpoint returns correct cache_status
- ✅ POST without confirm=true is rejected
- ✅ POST with FACTSHEET_AI_ENRICHMENT_ENABLED=false is rejected
- ✅ source_unchanged without force is rejected
- ✅ Successful enrichment updates metadata
- ✅ Missing factsheet handled gracefully
- ✅ Force enrichment works with source_unchanged

**All Backend Tests**:
- ✅ 158 tests passing (including 8 new AI enrichment tests)
- ✅ No regressions

**Frontend Build**:
- ✅ `npm run build` passing
- ✅ TypeScript compilation successful
- ✅ No type errors

---

## Files Changed

### New Files
- `stock_db/ai_enrichment.py` - AI enrichment module
- `backend/tests/test_ai_enrichment.py` - Backend tests
- `frontend/components/AIEnrichmentButton.tsx` - Button component
- `frontend/components/AIEnrichmentModal.tsx` - Modal component
- `frontend/app/api/factsheets/[code]/ai-enrichment/status/route.ts` - Status API route
- `frontend/app/api/factsheets/[code]/ai-enrichment/route.ts` - Execution API route

### Modified Files
- `backend/main.py` - Added AI enrichment endpoints
- `backend/tests/test_stock_detail_api.py` - Added "not_configured" status to test
- `frontend/app/stocks/[code]/page.tsx` - Integrated AIEnrichmentButton
- `AGENTS.md` - Updated with COST-2 documentation

---

## What Was NOT Implemented (As Required)

- ❌ Automatic paid API calls (blocked by design)
- ❌ Report saving feature (forbidden)
- ❌ Debate integration (forbidden)
- ❌ Portfolio auto-inclusion (forbidden)
- ❌ Trading/order features (forbidden)

---

## Usage Instructions

### For Users

1. Navigate to Stock Detail page for a stock with a Basic Factsheet
2. Look for "AI 기초자료 보강" section below Factsheet Quality
3. Click "AI로 기초자료 보강" button
4. Review cost estimate, model, and enrichment targets in modal
5. Read warnings carefully
6. Click "승인 후 실행" to approve and execute
7. Wait for completion message
8. Refresh page to see enriched factsheet

### For Developers

**Enable AI Enrichment**:
```bash
# In .env
FACTSHEET_AI_ENRICHMENT_ENABLED=true
ANTHROPIC_API_KEY=your-api-key-here
```

**Run Backend Tests**:
```bash
.venv\Scripts\python.exe -m pytest backend\tests\test_ai_enrichment.py -v
```

**Run Frontend Build**:
```bash
cd frontend
npm run build
```

---

## Cost Control Verification

✅ **No automatic paid API calls**  
✅ **Status check is free**  
✅ **User must click "승인 후 실행" button**  
✅ **Cost estimate shown before execution**  
✅ **source_hash prevents unnecessary re-enrichment**  
✅ **FACTSHEET_AI_ENRICHMENT_ENABLED gate**  
✅ **Backend token never exposed to browser**  
✅ **Basic Factsheet preserved on failure**  

---

## Next Steps (Optional Future Work)

- Add more enrichment targets (optional)
- Support multiple AI models (optional)
- Add enrichment history tracking (optional)
- Add batch enrichment for multiple stocks (optional)

**Note**: All future work must maintain the same cost control and user approval requirements.

---

## Conclusion

COST-2 implementation is complete and tested. All paid API calls are blocked by default and require explicit user approval with cost estimation. The system maintains backward compatibility with COST-1 Basic Factsheets and preserves existing factsheets on failure.

**Status**: ✅ Ready for production use
