# STOCK-DETAIL-1: Visual Changes Summary

## Before vs After Comparison

### 1. NextReviewSummary Section (이 종목에서 다음에 할 일)

**BEFORE (8 rows):**
```
┌─────────────────────────────────────────────────────────────┐
│ 분석 자료 생성 필요        │ 분석 자료 재검토 필요        │
│ 심층 검토 재확인 필요      │ 열린 작업                    │
│ 경고                       │ DART 공시 원문 후보          │
│ Naver 뉴스 원문 후보       │ 검토 힌트                    │
└─────────────────────────────────────────────────────────────┘
```

**AFTER (7 rows):**
```
┌─────────────────────────────────────────────────────────────┐
│ 분석 자료 생성 필요        │ 분석 자료 재검토 필요        │
│ 열린 작업                  │ 경고                         │
│ DART 공시 원문 후보        │ Naver 뉴스 원문 후보         │
│ 검토 힌트                  │                              │
└─────────────────────────────────────────────────────────────┘
```

**Change:** ❌ Removed "심층 검토 재확인 필요" row

---

### 2. FreshnessSection (최신성 점검)

**BEFORE (3 cards):**
```
┌──────────────────────────────────────────────────────────────────────┐
│ 최신성 점검                                                          │
├──────────────────────────────────────────────────────────────────────┤
│ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐                 │
│ │ 최신 원천 시각│ │Factsheet 상태│ │ Debate 상태  │                 │
│ │              │ │              │ │              │                 │
│ └──────────────┘ └──────────────┘ └──────────────┘                 │
│                                                                      │
│ [Freshness reasons...]                                               │
└──────────────────────────────────────────────────────────────────────┘
```

**AFTER (2 cards):**
```
┌──────────────────────────────────────────────────────────────────────┐
│ 최신성 점검                                                          │
├──────────────────────────────────────────────────────────────────────┤
│ ┌──────────────────────────┐ ┌──────────────────────────┐           │
│ │ 최신 원천 시각            │ │ Factsheet 상태           │           │
│ │                          │ │                          │           │
│ └──────────────────────────┘ └──────────────────────────┘           │
│                                                                      │
│ [Freshness reasons...]                                               │
└──────────────────────────────────────────────────────────────────────┘
```

**Change:** ❌ Removed "Debate 상태" card, grid changed from 3 columns to 2 columns

---

### 3. FactsheetDebateSection → FactsheetSection

**BEFORE (2-column layout):**
```
┌──────────────────────────────────────────────────────────────────────┐
│ Factsheet / Debate                                                   │
├──────────────────────────────────────────────────────────────────────┤
│ ┌────────────────────────────┐ ┌────────────────────────────┐       │
│ │ Factsheet                  │ │ Debate                     │       │
│ │ [존재/미생성]              │ │ [존재/미생성]              │       │
│ │                            │ │                            │       │
│ │ - Structured data          │ │ - action                   │       │
│ │ - Report prompt button     │ │ - conviction               │       │
│ │ - updated_at               │ │ - weight_pct               │       │
│ │ - source path              │ │ - watch_weight_pct         │       │
│ │ - preview                  │ │ - quality_score            │       │
│ │                            │ │ - investment_score         │       │
│ │                            │ │ - risk_score               │       │
│ │                            │ │ - updated_at               │       │
│ │                            │ │ - source path              │       │
│ │                            │ │ - preview                  │       │
│ └────────────────────────────┘ └────────────────────────────┘       │
└──────────────────────────────────────────────────────────────────────┘
```

**AFTER (full-width layout):**
```
┌──────────────────────────────────────────────────────────────────────┐
│ Factsheet                                                            │
├──────────────────────────────────────────────────────────────────────┤
│ ┌──────────────────────────────────────────────────────────────────┐ │
│ │ Factsheet                                                        │ │
│ │ [존재/미생성]                                                    │ │
│ │                                                                  │ │
│ │ - Structured data (full width)                                  │ │
│ │ - Report prompt button                                          │ │
│ │ - updated_at                                                    │ │
│ │ - source path                                                   │ │
│ │ - preview                                                       │ │
│ │                                                                  │ │
│ └──────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────┘
```

**Changes:**
- ❌ Removed entire Debate column (right side)
- ✅ Factsheet section now full-width
- ✅ Section title changed from "Factsheet / Debate" to "Factsheet"
- ✅ More space for Factsheet structured data display

---

## Page Layout Changes

**BEFORE:**
```
Stock Detail Page
├── Header (code, name, back button)
├── FocusedToggle
├── Pipeline Status
├── NextReviewSummary (8 rows)
├── FreshnessSection (3 cards)
├── FactsheetQualitySection
├── AIEnrichmentButton
├── SourceStatusPanel
├── PriceScenarioCard
├── ActionQueueSection
├── FactsheetDebateSection (2 columns)  ← CHANGED
├── RadarSection
├── FilingsSection
├── NaverNewsSection
└── NewsImpactsSection
```

**AFTER:**
```
Stock Detail Page
├── Header (code, name, back button)
├── FocusedToggle
├── Pipeline Status
├── NextReviewSummary (7 rows)          ← CHANGED
├── FreshnessSection (2 cards)          ← CHANGED
├── FactsheetQualitySection
├── AIEnrichmentButton
├── SourceStatusPanel
├── PriceScenarioCard
├── ActionQueueSection
├── FactsheetSection (full width)       ← CHANGED
├── RadarSection
├── FilingsSection
├── NaverNewsSection
└── NewsImpactsSection
```

---

## Type Definition Changes

**BEFORE:**
```typescript
type StockDetail = {
  summary?: {
    has_debate_note?: boolean           // ← REMOVED
    needs_debate_refresh?: boolean      // ← REMOVED
  }
  freshness?: {
    debate_updated_at?: string | null   // ← REMOVED
    debate_status?: string              // ← REMOVED
    needs_debate_refresh?: boolean      // ← REMOVED
  }
  debate?: Dict & {                     // ← REMOVED ENTIRE FIELD
    exists?: boolean
    path?: string
    action?: string
    conviction?: string
    weight_pct?: number | string | null
    watch_weight_pct?: number | string | null
    quality_score?: number | string | null
    investment_score?: number | string | null
    risk_score?: number | string | null
    updated_at?: string | null
    preview?: string
  }
}
```

**AFTER:**
```typescript
type StockDetail = {
  summary?: {
    // has_debate_note removed
    // needs_debate_refresh removed
  }
  freshness?: {
    // debate_updated_at removed
    // debate_status removed
    // needs_debate_refresh removed
  }
  // debate field completely removed
}
```

---

## Label Mapping Changes

**BEFORE:**
```typescript
const actionLabels: Record<string, string> = {
  pipeline_required: '분석 자료 생성 필요',
  debate_rerun: '심층 검토 재확인 필요',  // ← REMOVED
  risk_check: '리스크 점검',
  // ...
}

const sourceLabels: Record<string, string> = {
  candidate_registry: '후보 레지스트리',
  radar: 'Radar 산출물',
  factsheet: 'Factsheet',
  debate_note: 'Debate note',            // ← REMOVED
  // ...
}
```

**AFTER:**
```typescript
const actionLabels: Record<string, string> = {
  pipeline_required: '분석 자료 생성 필요',
  // debate_rerun removed
  risk_check: '리스크 점검',
  // ...
}

const sourceLabels: Record<string, string> = {
  candidate_registry: '후보 레지스트리',
  radar: 'Radar 산출물',
  factsheet: 'Factsheet',
  // debate_note removed
  // ...
}
```

---

## Impact Summary

### Removed Elements
1. ❌ "심층 검토 재확인 필요" row in NextReviewSummary
2. ❌ "Debate 상태" card in FreshnessSection
3. ❌ Entire Debate column in FactsheetDebateSection
4. ❌ `debate` field from StockDetail type
5. ❌ `has_debate_note`, `needs_debate_refresh` from summary type
6. ❌ `debate_updated_at`, `debate_status`, `needs_debate_refresh` from freshness type
7. ❌ `debate_rerun` from actionLabels
8. ❌ `debate_note` from sourceLabels

### Preserved Elements
✅ All other Stock Detail features work normally:
- Factsheet display and structured data
- AI Enrichment button
- Report prompt copy
- Focused toggle
- Price scenarios
- Action Queue
- Radar history
- Filings
- Naver news
- News impacts
- Source status
- Freshness checks (for Factsheet only)

### Not Affected
✅ Dashboard (separate component)
✅ Action Queue page (separate component, still uses debate_rerun internally)
✅ Backend debate_rerun generation (still works, just not shown in Stock Detail)
✅ Debate notes files (not deleted, just not displayed)
