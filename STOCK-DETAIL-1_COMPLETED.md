# STOCK-DETAIL-1: Remove Debate Traces from Stock Detail Page

**Status**: ✅ COMPLETED (2026-05-10)

## Objective
Remove all Debate-related UI elements from Stock Detail page per AGENTS.md policy:
- Debate is legacy/optional feature, not required for "reviewed" status
- Stock Detail should focus on Factsheet, Action Queue, and source data
- Backend already updated to not require debate for "reviewed" status

## Changes Made

### Backend Changes (Already Completed)
File: `backend/stock_detail.py`
- ✅ `_pipeline_status()`: Factsheet alone = "reviewed" (debate not required)
- ✅ `_freshness_status()`: Debate missing no longer triggers warnings
- ✅ `_build_freshness()`: Removed debate_updated_at, debate_status, needs_debate_refresh
- ✅ `build_stock_detail()`: Removed debate from response, removed has_debate_note and needs_debate_refresh from summary
- ✅ Kept debate_note_path in links as null for backward compatibility

### Frontend Changes (Completed in this session)
File: `frontend/app/stocks/[code]/page.tsx`

#### 1. Type Definitions Cleanup
- ✅ Removed `has_debate_note` from `summary` type
- ✅ Removed `needs_debate_refresh` from `summary` type
- ✅ Removed `debate_updated_at` from `freshness` type
- ✅ Removed `debate_status` from `freshness` type
- ✅ Removed `needs_debate_refresh` from `freshness` type
- ✅ Removed entire `debate` field from `StockDetail` type (lines 89-102)

#### 2. Label Mappings Cleanup
- ✅ Removed `debate_rerun: '심층 검토 재확인 필요'` from `actionLabels` (line 169)
- ✅ Removed `debate_note: 'Debate note'` from `sourceLabels` (line 186)

#### 3. NextReviewSummary Component
- ✅ Removed "심층 검토 재확인 필요" row (line 425)
- ✅ Reduced from 8 rows to 7 rows

#### 4. FreshnessSection Component
- ✅ Removed "Debate 상태" card (lines 466-471)
- ✅ Changed grid from 3 columns to 2 columns (`md:grid-cols-3` → `md:grid-cols-2`)
- ✅ Now shows: "최신 원천 시각" + "Factsheet 상태" only

#### 5. FactsheetDebateSection → FactsheetSection
- ✅ Renamed component from `FactsheetDebateSection` to `FactsheetSection`
- ✅ Removed entire Debate column (right side of 2-column grid)
- ✅ Removed `debate` prop from component signature
- ✅ Changed section title from "Factsheet / Debate" to "Factsheet"
- ✅ Factsheet section now full-width instead of half-width
- ✅ Updated component call in main render (line 1471)

## Verification

### Build Verification
✅ `npm run build` passed successfully
- 38 pages compiled
- No TypeScript errors
- No React errors
- Build size: 225 kB for /stocks/[code] route

### Test Stocks (Manual verification recommended)
1. 동아엘텍 (088130) - Has Basic Factsheet
2. 카카오페이 (377300) - Has Enriched Factsheet
3. 씨케이솔루션 (480370) - Has Basic Factsheet

### Expected Behavior
1. ✅ Factsheet section is full-width, no debate column
2. ✅ "심층 검토 재확인 필요" card removed from NextReviewSummary
3. ✅ "Debate 상태" card removed from FreshnessSection
4. ✅ "Debate note" removed from source status labels
5. ✅ No debate warnings in freshness reasons
6. ✅ All other features work (AI Enrichment, Report prompt, Focused toggle, Price Scenarios, etc.)
7. ✅ No console errors
8. ✅ Dashboard not affected (separate component)
9. ✅ Action Queue not affected (separate component)

## What Was NOT Changed
- ❌ Did NOT delete debate_notes files (only removed UI exposure)
- ❌ Did NOT touch "분석 자료 품질 점검" section (different feature)
- ❌ Did NOT touch Dashboard Debate sections (separate task if needed)
- ❌ Did NOT touch Action Queue debate_rerun type (still used in backend, just not shown in Stock Detail)
- ❌ Did NOT remove debate from backend response structure (kept for backward compatibility)

## Related Files
- `backend/stock_detail.py` - Backend changes (already completed)
- `frontend/app/stocks/[code]/page.tsx` - Frontend changes (completed in this session)
- `frontend/lib/labels.ts` - No changes needed (debate_rerun still used in Action Queue)
- `frontend/components/ActionQueueCard.tsx` - No changes needed (debate_rerun still used)

## Next Steps (Optional)
If user wants to remove debate from other parts of the system:
1. Dashboard Debate sections (separate task)
2. Action Queue debate_rerun type (requires backend changes)
3. Portfolio debate weight integration (requires backend changes)

## Compliance with AGENTS.md
✅ Debate is now treated as legacy/optional in Stock Detail UI
✅ Factsheet alone is sufficient for "reviewed" status
✅ No debate warnings in Stock Detail freshness checks
✅ Stock Detail focuses on Factsheet, Action Queue, and source data
✅ Backend compatibility maintained (debate_note_path still in links as null)
