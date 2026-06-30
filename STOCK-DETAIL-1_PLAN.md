# STOCK-DETAIL-1: Remove Debate Traces - Implementation Plan

## Files to Modify

### Backend
1. `backend/stock_detail.py` - Remove debate loading and fields from response

### Frontend
2. `frontend/app/stocks/[code]/page.tsx` - Main Stock Detail page
   - Remove FactsheetDebateSection component
   - Remove debate from NextReviewSummary
   - Remove debate from FreshnessSection
   - Remove debate from type definitions
   - Remove debate from actionLabels
   - Remove debate from sourceLabels

3. `frontend/lib/labels.ts` - Check for debate_rerun type mapping

4. `frontend/components/ActionQueueCard.tsx` - Check for debate_rerun count

## Changes by Section

### 1. Factsheet / Debate 2-Column Layout
- Remove entire `FactsheetDebateSection` component
- Replace with single-column Factsheet section
- Remove debate column with all 7 cards

### 2. "이 종목에서 다음에 할 일" Section
- Remove "심층 검토 재확인 필요" row from NextReviewSummary
- Reduce from 8 rows to 7 rows

### 3. "최신성 점검" Section
- Remove "Debate 상태" card from FreshnessSection
- Remove debate_updated_at, debate_status from display
- Remove debate-related freshness reasons
- Keep only 2 cards: 최신 원천 시각, Factsheet 상태

### 4. "운영 상태" Section
- Remove "debate_note" from source_status display
- Remove "debate_note" from missing_sections display
- Keep other source status cards intact

### 5. Backend API Response
- Comment out _load_debate() call
- Remove debate field from response
- Remove has_debate_note from summary
- Remove needs_debate_refresh from summary/freshness
- Remove debate_updated_at, debate_status from freshness
- Remove debate_note from source_status
- Remove debate_note from missing_sections
- Keep debate_note_path in links for backward compatibility (set to null)

### 6. Type Definitions
- Keep debate type definitions but mark as deprecated
- Remove debate from active rendering

## Verification Plan

### Test Stocks
1. 동아엘텍 (088130) - Has Basic Factsheet
2. 카카오페이 (377300) - Has Basic Factsheet
3. 씨케이솔루션 (480370) - Has Basic Factsheet

### Verification Checklist
- [ ] Factsheet section is full-width, no debate column
- [ ] "심층 검토 재확인 필요" card removed from next actions
- [ ] "Debate 상태" card removed from freshness section
- [ ] "Debate note" card removed from source status
- [ ] No debate-related warnings in freshness reasons
- [ ] AI Enrichment button still works
- [ ] Report prompt button still works
- [ ] Focused toggle still works
- [ ] All other sections intact
- [ ] No console errors
- [ ] Dashboard not affected
- [ ] Action Queue not affected

## Implementation Order
1. Backend changes first (stock_detail.py)
2. Frontend type definitions
3. Frontend component removals
4. Build and verify
5. Test with 3 stocks
6. Check Dashboard and Action Queue
