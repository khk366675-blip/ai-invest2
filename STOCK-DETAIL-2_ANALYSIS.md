# STOCK-DETAIL-2: Quality Check Section Analysis

## Backend Quality Check Data (3 Test Stocks)

| Stock | Status | Score | Conf | Warnings | Missing | hallucination_risk |
|---|---|---|---|---|---|---|
| 동아엘텍 (088130) | warning | 55 | medium | 3 | 3 | **high** |
| 카카오페이 (377300) | warning | 55 | medium | 3 | 3 | **high** |
| 씨케이솔루션 (480370) | warning | 65 | medium | 3 | 3 | **medium** |

### Common Warnings (All 3 Stocks)
1. "필수/권장 섹션 일부가 부족합니다."
2. "강한 판단 표현 포함 - 원문/수치 출처 확인 필요"
3. "추가 확인 필요 항목이 명시적으로 정리되어 있지 않습니다."

### Common Missing Sections (All 3 Stocks)
1. "리스크"
2. "데이터 품질 점검"
3. "확인 필요 항목"

### Common Suggested Actions (All 3 Stocks)
1. "확인 필요 항목 보강"
2. "원문/수치 출처 확인 필요"

## Current Frontend Implementation

### FactsheetQualitySection Component (lines 453-530)

**Current Structure:**
1. Section header: "분석 자료 품질 점검" + icon
2. Status badges row:
   - Main status badge (확인 필요)
   - Confidence badge (자료 신뢰도: 확인 필요)
   - Disclaimer text: "품질 점검은 자료 완성도 확인용이며 투자 판단이 아닙니다."
3. Checks grid (4 columns on desktop, 2 on tablet, 1 on mobile):
   - 7 check cards with colored borders
4. Missing sections (if any):
   - "부족한 섹션" label
   - Amber badges (up to 5)
5. Warnings (if any):
   - "확인할 점" label
   - Amber boxes (up to 5)
6. Suggested actions (if any):
   - "다음 점검 작업" label
   - Gray badges (up to 3)

### Current Color Functions

**qualityTone(status):**
- `ok` → emerald (green)
- `warning` → amber (yellow)
- `poor` → red
- `missing` → slate (gray)
- default → white

**checkTone(value):**
- `ok`, `low` → emerald (green)
- `warning`, `stale`, `medium`, `unknown` → **amber (yellow)**
- `missing`, `poor`, `high` → **red**
- default → slate (gray)

### Current Labels

**qualityValueLabels:**
- `ok` → "양호"
- `warning` → "확인 필요"
- `missing` → "부족"
- `stale` → "재검토 필요"
- `unknown` → "확인 필요"
- `low` → "낮음"
- `medium` → "중간"
- `high` → **"높음"**
- `poor` → "취약"

## Problem Analysis

### Issue 1: Intimidating Colors
- `hallucination_risk: high` → **RED** card with "높음" label
- `hallucination_risk: medium` → **AMBER** card with "중간" label
- All 3 test stocks have `warning` status → **AMBER** main badge
- Multiple amber/red cards create "quality gate" feeling

### Issue 2: Strong Labels
- "높음" (high) sounds like a serious problem
- "확인 필요" (warning) sounds like a blocker
- "취약" (poor) sounds like a failure

### Issue 3: Disclaimer Noise
- "품질 점검은 자료 완성도 확인용이며 투자 판단이 아닙니다." appears in every quality section
- Contradicts AGENTS.md principle: avoid "투자 추천 아님" in every section

### Issue 4: Not Collapsible
- Section always expanded, takes significant vertical space
- No way to hide when user doesn't need it

### Issue 5: Warnings/Actions Always Visible
- "확인할 점" and "다음 점검 작업" shown prominently
- Makes section feel like a task list rather than optional metadata

## AGENTS.md Principles

> Stock Detail은 종목 상황판이지 진단판/품질 게이트가 아니다
> "투자 추천 아님" 면책 문구가 곳곳에 깔리지 않도록 절제
> 매일 보는 화면은 짧고 단순해야 한다
> Quality checks should feel like "자료 완성도 / 확인 메모", not pass/fail gates

## Recommendation: Option A (Color Softening) + Collapsible

### Why Option A over Option B?
- **Option A (color softening)**: Keeps existing structure, just softens presentation
- **Option B (card consolidation)**: Requires major restructuring, may lose useful detail
- AGENTS.md says "not a quality gate" → softening colors is more direct fix
- Collapsible section addresses "매일 보는 화면은 짧고 단순해야 한다"

### Proposed Changes

#### 1. Make Section Collapsible (Default Collapsed)
- Use `<details>` element with `open={false}` default
- Summary line when collapsed: "자료 완성도: [상태] · 확인 항목 N건"
- Clicking expands to show full detail

#### 2. Remove Disclaimer Text
- Delete: "품질 점검은 자료 완성도 확인용이며 투자 판단이 아닙니다."
- Follows AGENTS.md: disclaimer once at page top, not in every section

#### 3. Soften checkTone() Colors
**Current:**
```typescript
function checkTone(value?: string) {
  if (value === 'ok' || value === 'low') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (value === 'warning' || value === 'stale' || value === 'medium' || value === 'unknown') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (value === 'missing' || value === 'poor' || value === 'high') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}
```

**Proposed:**
```typescript
function checkTone(value?: string) {
  if (value === 'ok' || value === 'low') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  // Soften: warning/medium/unknown → light yellow instead of amber
  if (value === 'warning' || value === 'stale' || value === 'medium' || value === 'unknown') return 'border-yellow-100 bg-yellow-50 text-yellow-700'
  // Soften: high → light yellow instead of red (poor/missing stay red)
  if (value === 'high') return 'border-yellow-100 bg-yellow-50 text-yellow-700'
  if (value === 'missing' || value === 'poor') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}
```

#### 4. Soften qualityValueLabels
**Current:**
```typescript
const qualityValueLabels: Record<string, string> = {
  // ...
  high: '높음',
  medium: '중간',
  // ...
}
```

**Proposed:**
```typescript
const qualityValueLabels: Record<string, string> = {
  // ...
  high: '확인 권장',  // was: 높음
  medium: '참고',     // was: 중간
  // ...
}
```

#### 5. Move Warnings/Actions Inside Expanded Section
- Keep "부족한 섹션" visible (actionable info)
- Move "확인할 점" and "다음 점검 작업" inside `<details>` (only visible when expanded)

### Expected Result

**Collapsed state (default):**
```
분석 자료 품질 점검 ▶
자료 완성도: 확인 필요 · 확인 항목 3건
```

**Expanded state:**
```
분석 자료 품질 점검 ▼

[확인 필요] [자료 신뢰도: 확인 필요]

[출처/식별자: 양호] [최신성: 양호] [섹션 완성도: 확인 필요] [수치 출처: 양호]
[강한 판단 표현: 확인 권장] [확인 항목: 확인 필요] [문서 가독성: 양호]

부족한 섹션:
[리스크] [데이터 품질 점검] [확인 필요 항목]

확인할 점:
- 필수/권장 섹션 일부가 부족합니다.
- 강한 판단 표현 포함 - 원문/수치 출처 확인 필요
- 추가 확인 필요 항목이 명시적으로 정리되어 있지 않습니다.

다음 점검 작업:
[확인 필요 항목 보강] [원문/수치 출처 확인 필요]
```

### Color Changes Summary

| Check Value | Current Color | Proposed Color | Rationale |
|---|---|---|---|
| `high` (hallucination_risk) | **RED** | **Light Yellow** | "확인 권장" not a blocker |
| `medium` (hallucination_risk) | **Amber** | **Light Yellow** | "참고" is softer |
| `warning` | **Amber** | **Light Yellow** | Less intimidating |
| `unknown` | **Amber** | **Light Yellow** | Unknown ≠ problem |
| `poor`, `missing` | **RED** | **RED** (unchanged) | Real problems stay red |

### Space Saved
- Collapsed state: ~40px (1 line summary)
- Expanded state: ~300px (current size)
- **Savings: ~260px when collapsed (default)**

## Next Steps

1. Implement collapsible `<details>` wrapper
2. Create one-line summary for collapsed state
3. Remove disclaimer text
4. Update `checkTone()` function (soften yellow, move high to yellow)
5. Update `qualityValueLabels` (높음 → 확인 권장, 중간 → 참고)
6. Move "확인할 점" and "다음 점검 작업" inside expanded section
7. Keep "부족한 섹션" visible (actionable)
8. Test with 3 stocks (동아엘텍, 카카오페이, 씨케이솔루션)
9. Run `npm run build`
10. Document changes in STOCK-DETAIL-2_COMPLETED.md
