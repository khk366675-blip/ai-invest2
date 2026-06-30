# STOCK-DETAIL-2: Quality Check Section Softening - COMPLETED

## Summary

Successfully softened the "분석 자료 품질 점검" section to make it less intimidating and more aligned with AGENTS.md principles. The section is now collapsible (default collapsed), uses softer colors, and removes the disclaimer text.

## Changes Made

### 1. Made Section Collapsible (Default Collapsed)

**Implementation:**
- Wrapped content in `<details>` element with default closed state
- Added `<summary>` with one-line collapsed view
- Used CSS `group` class for arrow rotation animation

**Collapsed State:**
```
분석 자료 품질 점검 ▶
자료 완성도: 확인 필요 · 확인 항목 3건
```

**Expanded State:**
- Shows all badges, checks grid, missing sections, warnings, and actions
- Arrow rotates 90° when expanded

**Space Saved:**
- Collapsed: ~40px (1 line)
- Expanded: ~300px (full detail)
- **Default savings: ~260px**

### 2. Removed Disclaimer Text

**Deleted:**
```typescript
<span className="text-[11px] text-slate-500">품질 점검은 자료 완성도 확인용이며 투자 판단이 아닙니다.</span>
```

**Rationale:**
- AGENTS.md: "투자 추천 아님" 면책 문구가 곳곳에 깔리지 않도록 절제
- Disclaimer should appear once at page top or Dashboard, not in every section

### 3. Softened checkTone() Colors

**Before:**
```typescript
function checkTone(value?: string) {
  if (value === 'ok' || value === 'low') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (value === 'warning' || value === 'stale' || value === 'medium' || value === 'unknown') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (value === 'missing' || value === 'poor' || value === 'high') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}
```

**After:**
```typescript
function checkTone(value?: string) {
  if (value === 'ok' || value === 'low') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (value === 'warning' || value === 'stale' || value === 'medium' || value === 'unknown' || value === 'high') return 'border-yellow-100 bg-yellow-50 text-yellow-700'
  if (value === 'missing' || value === 'poor') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}
```

**Color Changes:**
| Check Value | Before | After | Rationale |
|---|---|---|---|
| `high` (hallucination_risk) | **RED** | **Light Yellow** | "확인 권장" not a blocker |
| `medium` (hallucination_risk) | **Amber** | **Light Yellow** | "참고" is softer |
| `warning` | **Amber** | **Light Yellow** | Less intimidating |
| `unknown` | **Amber** | **Light Yellow** | Unknown ≠ problem |
| `poor`, `missing` | **RED** | **RED** (unchanged) | Real problems stay red |

### 4. Softened qualityValueLabels

**Before:**
```typescript
const qualityValueLabels: Record<string, string> = {
  // ...
  medium: '중간',
  high: '높음',
  // ...
}
```

**After:**
```typescript
const qualityValueLabels: Record<string, string> = {
  // ...
  medium: '참고',
  high: '확인 권장',
  // ...
}
```

**Label Changes:**
| Value | Before | After | Rationale |
|---|---|---|---|
| `high` | 높음 | 확인 권장 | Less alarming, more actionable |
| `medium` | 중간 | 참고 | Softer, optional tone |

### 5. Kept Structure Intact

**What Stayed the Same:**
- All 7 check cards (source_coverage, recency, section_completeness, numeric_traceability, hallucination_risk, actionability, readability)
- "부족한 섹션" visible in expanded state (actionable info)
- "확인할 점" and "다음 점검 작업" in expanded state
- Grid layout (4 columns desktop, 2 tablet, 1 mobile)
- Status badges (main status + confidence)

**What Moved:**
- All detail content moved inside `<details>` element
- Only one-line summary visible when collapsed

## Test Results

### Backend Quality Data (3 Test Stocks)

| Stock | Status | Score | Conf | hallucination_risk | Color Before | Color After |
|---|---|---|---|---|---|---|
| 동아엘텍 (088130) | warning | 55 | medium | **high** | **RED** | **Light Yellow** |
| 카카오페이 (377300) | warning | 55 | medium | **high** | **RED** | **Light Yellow** |
| 씨케이솔루션 (480370) | warning | 65 | medium | **medium** | **Amber** | **Light Yellow** |

### Visual Changes

**Before (동아엘텍 example):**
- Section always expanded (~300px height)
- Main status badge: **Amber** "확인 필요"
- hallucination_risk card: **RED** "높음"
- Disclaimer text visible
- All warnings/actions always visible

**After (동아엘텍 example):**
- Section collapsed by default (~40px height)
- Summary: "자료 완성도: 확인 필요 · 확인 항목 3건"
- When expanded:
  - Main status badge: **Amber** "확인 필요" (unchanged)
  - hallucination_risk card: **Light Yellow** "확인 권장"
  - No disclaimer text
  - Warnings/actions visible only when expanded

### Build Verification

```bash
npm run build
```

**Result:** ✅ **PASSED**
- 38 pages compiled successfully
- No TypeScript errors
- No linting errors
- Build size: 225 kB for /stocks/[code] page (unchanged)

## Files Changed

1. **frontend/app/stocks/[code]/page.tsx**
   - Updated `qualityValueLabels`: `medium: '참고'`, `high: '확인 권장'`
   - Updated `checkTone()`: moved `high` from red to light yellow
   - Updated `FactsheetQualitySection`: added `<details>` wrapper, removed disclaimer

## Verification Steps

### Manual Testing Required (User)

Test with 3 stocks to verify UI changes:

1. **동아엘텍 (088130)** - Basic Factsheet, hallucination_risk: high
   - [ ] Section collapsed by default
   - [ ] Summary shows "자료 완성도: 확인 필요 · 확인 항목 3건"
   - [ ] Click to expand shows all detail
   - [ ] "강한 판단 표현" card is **Light Yellow** (not red)
   - [ ] Label shows "확인 권장" (not "높음")
   - [ ] No disclaimer text visible

2. **카카오페이 (377300)** - Enriched Factsheet, hallucination_risk: high
   - [ ] Same checks as above

3. **씨케이솔루션 (480370)** - Basic Factsheet, hallucination_risk: medium
   - [ ] Section collapsed by default
   - [ ] "강한 판단 표현" card is **Light Yellow** (not amber)
   - [ ] Label shows "참고" (not "중간")

### Regression Testing

- [ ] Factsheet card still works
- [ ] AI Enrichment button still works
- [ ] Report prompt copy still works
- [ ] Focused toggle still works
- [ ] Price scenario card still works
- [ ] Other sections (Freshness, Source Status, etc.) unchanged

## AGENTS.md Compliance

✅ **"Stock Detail은 종목 상황판이지 진단판/품질 게이트가 아니다"**
- Collapsible section reduces "quality gate" feeling
- Softer colors (light yellow instead of red/amber) reduce intimidation

✅ **"투자 추천 아님" 면책 문구가 곳곳에 깔리지 않도록 절제**
- Removed disclaimer text from quality section

✅ **"매일 보는 화면은 짧고 단순해야 한다"**
- Default collapsed state saves ~260px vertical space
- One-line summary provides quick overview

✅ **"Quality checks should feel like '자료 완성도 / 확인 메모', not pass/fail gates"**
- "확인 권장" (was "높음") is more suggestive than prescriptive
- "참고" (was "중간") is optional/informational
- Light yellow (was red) is less alarming

## Next Steps

1. User manually tests UI with 3 stocks (동아엘텍, 카카오페이, 씨케이솔루션)
2. User verifies no regressions in other sections
3. If approved, consider similar softening for other sections (e.g., Source Status)
4. Consider adding page-level disclaimer at top instead of per-section

## Notes

- Backend quality check logic unchanged (no changes to `backend/report_quality.py`)
- Quality scoring unchanged (scores 55, 55, 65 remain the same)
- Only frontend presentation changed (colors, labels, collapsibility)
- `poor` and `missing` still use red (real problems should stay red)
- Option A (color softening) chosen over Option B (card consolidation) for simplicity
