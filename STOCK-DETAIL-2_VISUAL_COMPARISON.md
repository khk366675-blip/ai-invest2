# STOCK-DETAIL-2: Visual Comparison

## Before vs After - 동아엘텍 (088130)

### BEFORE (Always Expanded)

```
┌─────────────────────────────────────────────────────────────┐
│ 분석 자료 품질 점검 🛡️                                        │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│ [확인 필요] [자료 신뢰도: 확인 필요]                           │
│ 품질 점검은 자료 완성도 확인용이며 투자 판단이 아닙니다.         │
│                                                             │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌─────┐│
│ │출처/식별자    │ │최신성        │ │섹션 완성도    │ │수치 ││
│ │양호 (green)  │ │양호 (green)  │ │확인 필요      │ │출처 ││
│ └──────────────┘ └──────────────┘ │(amber)       │ │양호 ││
│                                   └──────────────┘ └─────┘│
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐        │
│ │강한 판단 표현 │ │확인 항목     │ │문서 가독성    │        │
│ │높음 (RED)    │ │확인 필요     │ │양호 (green)  │        │
│ └──────────────┘ │(amber)       │ └──────────────┘        │
│                  └──────────────┘                          │
│                                                             │
│ 부족한 섹션:                                                 │
│ [리스크] [데이터 품질 점검] [확인 필요 항목]                   │
│                                                             │
│ 확인할 점:                                                   │
│ ┌─────────────────────────────────────────────────────────┐│
│ │필수/권장 섹션 일부가 부족합니다.                           ││
│ └─────────────────────────────────────────────────────────┘│
│ ┌─────────────────────────────────────────────────────────┐│
│ │강한 판단 표현 포함 - 원문/수치 출처 확인 필요              ││
│ └─────────────────────────────────────────────────────────┘│
│ ┌─────────────────────────────────────────────────────────┐│
│ │추가 확인 필요 항목이 명시적으로 정리되어 있지 않습니다.     ││
│ └─────────────────────────────────────────────────────────┘│
│                                                             │
│ 다음 점검 작업:                                              │
│ [확인 필요 항목 보강] [원문/수치 출처 확인 필요]              │
│                                                             │
└─────────────────────────────────────────────────────────────┘
Height: ~300px
```

### AFTER (Default Collapsed)

```
┌─────────────────────────────────────────────────────────────┐
│ 분석 자료 품질 점검 🛡️                                        │
├─────────────────────────────────────────────────────────────┤
│ ▶ 자료 완성도: 확인 필요 · 확인 항목 3건                      │
└─────────────────────────────────────────────────────────────┘
Height: ~40px
```

### AFTER (Expanded - User Clicks)

```
┌─────────────────────────────────────────────────────────────┐
│ 분석 자료 품질 점검 🛡️                                        │
├─────────────────────────────────────────────────────────────┤
│ ▼ 자료 완성도: 확인 필요 · 확인 항목 3건                      │
│                                                             │
│ [확인 필요] [자료 신뢰도: 확인 필요]                           │
│                                                             │
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌─────┐│
│ │출처/식별자    │ │최신성        │ │섹션 완성도    │ │수치 ││
│ │양호 (green)  │ │양호 (green)  │ │확인 필요      │ │출처 ││
│ └──────────────┘ └──────────────┘ │(lt yellow)   │ │양호 ││
│                                   └──────────────┘ └─────┘│
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐        │
│ │강한 판단 표현 │ │확인 항목     │ │문서 가독성    │        │
│ │확인 권장     │ │확인 필요     │ │양호 (green)  │        │
│ │(lt yellow)   │ │(lt yellow)   │ └──────────────┘        │
│ └──────────────┘ └──────────────┘                          │
│                                                             │
│ 부족한 섹션:                                                 │
│ [리스크] [데이터 품질 점검] [확인 필요 항목]                   │
│                                                             │
│ 확인할 점:                                                   │
│ ┌─────────────────────────────────────────────────────────┐│
│ │필수/권장 섹션 일부가 부족합니다.                           ││
│ └─────────────────────────────────────────────────────────┘│
│ ┌─────────────────────────────────────────────────────────┐│
│ │강한 판단 표현 포함 - 원문/수치 출처 확인 필요              ││
│ └─────────────────────────────────────────────────────────┘│
│ ┌─────────────────────────────────────────────────────────┐│
│ │추가 확인 필요 항목이 명시적으로 정리되어 있지 않습니다.     ││
│ └─────────────────────────────────────────────────────────┘│
│                                                             │
│ 다음 점검 작업:                                              │
│ [확인 필요 항목 보강] [원문/수치 출처 확인 필요]              │
│                                                             │
└─────────────────────────────────────────────────────────────┘
Height: ~300px
```

## Color Changes Detail

### hallucination_risk Card

**Before:**
```
┌──────────────────┐
│ 강한 판단 표현    │
│ 높음             │  ← RED background (border-red-200 bg-red-50 text-red-700)
└──────────────────┘
```

**After:**
```
┌──────────────────┐
│ 강한 판단 표현    │
│ 확인 권장        │  ← Light Yellow background (border-yellow-100 bg-yellow-50 text-yellow-700)
└──────────────────┘
```

### section_completeness Card

**Before:**
```
┌──────────────────┐
│ 섹션 완성도       │
│ 확인 필요        │  ← Amber background (border-amber-200 bg-amber-50 text-amber-700)
└──────────────────┘
```

**After:**
```
┌──────────────────┐
│ 섹션 완성도       │
│ 확인 필요        │  ← Light Yellow background (border-yellow-100 bg-yellow-50 text-yellow-700)
└──────────────────┘
```

### actionability Card

**Before:**
```
┌──────────────────┐
│ 확인 항목        │
│ 확인 필요        │  ← Amber background (border-amber-200 bg-amber-50 text-amber-700)
└──────────────────┘
```

**After:**
```
┌──────────────────┐
│ 확인 항목        │
│ 확인 필요        │  ← Light Yellow background (border-yellow-100 bg-yellow-50 text-yellow-700)
└──────────────────┘
```

## Color Palette Comparison

| Color Name | Before | After | Tailwind Classes |
|---|---|---|---|
| **Red** (serious problems) | Used for `high`, `poor`, `missing` | Used for `poor`, `missing` only | `border-red-200 bg-red-50 text-red-700` |
| **Amber** (warnings) | Used for `warning`, `medium`, `unknown` | Not used in checks | `border-amber-200 bg-amber-50 text-amber-700` |
| **Light Yellow** (suggestions) | Not used | Used for `warning`, `medium`, `high`, `unknown` | `border-yellow-100 bg-yellow-50 text-yellow-700` |
| **Green** (good) | Used for `ok`, `low` | Used for `ok`, `low` (unchanged) | `border-emerald-200 bg-emerald-50 text-emerald-700` |

## Label Changes

| Check Value | Before Label | After Label | Tone Change |
|---|---|---|---|
| `high` | 높음 | 확인 권장 | Prescriptive → Suggestive |
| `medium` | 중간 | 참고 | Neutral → Optional |
| `warning` | 확인 필요 | 확인 필요 | (unchanged) |
| `ok` | 양호 | 양호 | (unchanged) |
| `low` | 낮음 | 낮음 | (unchanged) |

## Space Savings

| State | Height | User Action |
|---|---|---|
| **Before** (always expanded) | ~300px | None - always visible |
| **After** (collapsed) | ~40px | Default state |
| **After** (expanded) | ~300px | User clicks to expand |

**Default Space Saved:** ~260px (87% reduction)

## User Experience Flow

### Before
1. User scrolls to quality section
2. Sees large expanded section with red/amber cards
3. Feels intimidated by "높음" (high) in red
4. Reads disclaimer text
5. Scrolls past ~300px of content

### After
1. User scrolls to quality section
2. Sees one-line summary: "자료 완성도: 확인 필요 · 확인 항목 3건"
3. **Choice:** Skip (collapsed) or expand for detail
4. If expanded:
   - Sees softer light yellow cards
   - Reads "확인 권장" (suggestion) instead of "높음" (high)
   - No disclaimer text
5. Scrolls past ~40px (collapsed) or ~300px (expanded)

## Test Cases for Manual Verification

### Test 1: 동아엘텍 (088130) - hallucination_risk: high

**Expected:**
- [ ] Collapsed by default
- [ ] Summary: "자료 완성도: 확인 필요 · 확인 항목 3건"
- [ ] Arrow (▶) visible, rotates to (▼) when clicked
- [ ] When expanded:
  - [ ] "강한 판단 표현" card is **light yellow** (not red)
  - [ ] Label shows "확인 권장" (not "높음")
  - [ ] No disclaimer text
  - [ ] All 7 check cards visible
  - [ ] "부족한 섹션" visible
  - [ ] "확인할 점" visible (3 items)
  - [ ] "다음 점검 작업" visible (2 items)

### Test 2: 카카오페이 (377300) - hallucination_risk: high

**Expected:**
- [ ] Same as Test 1 (hallucination_risk: high)

### Test 3: 씨케이솔루션 (480370) - hallucination_risk: medium

**Expected:**
- [ ] Collapsed by default
- [ ] Summary: "자료 완성도: 확인 필요 · 확인 항목 3건"
- [ ] When expanded:
  - [ ] "강한 판단 표현" card is **light yellow** (not amber)
  - [ ] Label shows "참고" (not "중간")
  - [ ] No disclaimer text

### Test 4: Regression - Other Sections

**Expected:**
- [ ] Freshness section unchanged
- [ ] Source Status section unchanged
- [ ] Factsheet section unchanged
- [ ] AI Enrichment button unchanged
- [ ] Focused toggle unchanged
- [ ] Price scenario card unchanged

## Implementation Notes

- Used native HTML `<details>` element (no JavaScript state management needed)
- CSS `group` class for arrow rotation animation
- `group-open:rotate-90` applies 90° rotation when details is open
- Tailwind classes: `border-yellow-100 bg-yellow-50 text-yellow-700` for light yellow
- No backend changes required
- No API changes required
- Build size unchanged (225 kB for /stocks/[code] page)
