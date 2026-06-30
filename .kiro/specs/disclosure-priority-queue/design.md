# Design: Disclosure Priority Queue Redesign

## Overview

공시/뉴스 검토 힌트 페이지를 priority queue 기반 구조로 재설계한다. 기존 flat list 구조를 5개의 우선순위 큐로 분류하고, 기본 화면에서는 핵심 항목만 노출하여 사용자가 오늘 확인해야 할 항목을 명확히 파악할 수 있도록 한다.

이 설계는 frontend-only 변경이며, backend API 응답 구조는 변경하지 않는다.

## Architecture

### Component Hierarchy

```
NewsImpactsPage (page.tsx)
├── Header
│   ├── Title & Description
│   └── Refresh Button
├── SummaryCards (updated)
│   ├── 긴급 리스크 카드
│   ├── Thesis 영향 카드
│   ├── 관심/보유/Radar 카드
│   ├── 데이터/원문 확인 카드
│   ├── 전체 원문 후보 카드
│   └── 확인 대상 카드
├── Warnings Section
├── QuickFilterTabs
├── FilterPanel
├── ErrorSection
├── PriorityQueueSection (new)
│   ├── UrgentRiskQueue
│   │   ├── QueueHeader (collapsible)
│   │   ├── ImpactCard[] (Top 5 default)
│   │   └── ShowMoreButton
│   ├── ThesisImpactQueue
│   │   ├── QueueHeader (collapsible)
│   │   ├── ImpactCard[] (Top 5 default)
│   │   └── ShowMoreButton
│   ├── RelatedHoldingsQueue
│   │   ├── QueueHeader (collapsible)
│   │   ├── ImpactCard[] (Top 10 default)
│   │   └── ShowMoreButton
│   ├── DataCheckQueue
│   │   ├── QueueHeader (collapsed by default)
│   │   ├── ImpactCard[] (Top 5 when expanded)
│   │   └── ShowMoreButton
│   └── AllCandidatesQueue
│       ├── QueueHeader (collapsed by default)
│       └── ImpactCard[] (all items)
├── WhatToWatchSection (existing)
└── SourceStatusPanel (existing)
```

### Data Flow

```
1. Load data from /api/news-impacts
   ↓
2. Apply filters/search (existing logic)
   ↓
3. Classify items into queues (new)
   ↓
4. Apply deduplication (new)
   ↓
5. Render priority queue sections (new)
```

## Key Design Decisions

### 1. Classification Logic

각 항목은 여러 큐에 동시에 해당될 수 있다. 분류는 다음 함수들로 구현:

```typescript
function isUrgentRisk(item: NewsImpactItem): boolean {
  const importanceHint = item.metadata?.importance_hint
  const riskHints = ['legal_risk', 'trading_halt', 'disclosure_risk', 'dilution_risk']
  
  if (importanceHint && riskHints.includes(importanceHint)) return true
  if ((item.action_hints ?? []).includes('risk_check')) return true
  if ((item.impact_score ?? 0) >= 75 && item.direction === 'bearish') return true
  
  return false
}

function isThesisImpact(item: NewsImpactItem): boolean {
  const importanceHint = item.metadata?.importance_hint
  const thesisHints = ['positive_contract', 'capex', 'earnings', 'buyback']
  
  if (importanceHint && thesisHints.includes(importanceHint)) return true
  if ((item.impact_score ?? 0) >= 50 && item.direction === 'bullish') return true
  if (item.source_type === 'filing' && 
      ['bullish', 'mixed'].includes(item.direction ?? '') && 
      (item.impact_score ?? 0) >= 50) return true
  
  return false
}

function isRelatedHoldings(item: NewsImpactItem): boolean {
  if ((item.related_portfolio ?? []).length > 0) return true
  if ((item.related_candidates ?? []).some(c => c?.status === 'portfolio_holding')) return true
  if ((item.related_candidates ?? []).length > 0) return true
  
  return false
}

function isDataCheck(item: NewsImpactItem): boolean {
  if ((item.action_hints ?? []).includes('pipeline_required')) return true
  if ((item.related_candidates ?? []).some(c => c?.status === 'data_required')) return true
  
  const warnings = (item.warnings ?? []).join(' ').toLowerCase()
  const keywords = ['source', 'data', 'factsheet', 'check']
  if (keywords.some(kw => warnings.includes(kw))) return true
  
  return false
}
```

### 2. Deduplication Strategy

```typescript
interface QueueAssignment {
  urgentRisk: NewsImpactItem[]
  thesisImpact: NewsImpactItem[]
  relatedHoldings: NewsImpactItem[]
  dataCheck: NewsImpactItem[]
  allCandidates: NewsImpactItem[]
}

function classifyAndDeduplicate(items: NewsImpactItem[]): QueueAssignment {
  const assignment: QueueAssignment = {
    urgentRisk: [],
    thesisImpact: [],
    relatedHoldings: [],
    dataCheck: [],
    allCandidates: items, // All items always included
  }
  
  const assigned = new Set<string>() // Track assigned items by ID
  
  // Priority order: urgentRisk → thesisImpact → relatedHoldings → dataCheck
  for (const item of items) {
    const itemId = item.id || `${item.source_title}-${item.source_date}`
    
    if (!assigned.has(itemId) && isUrgentRisk(item)) {
      assignment.urgentRisk.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isThesisImpact(item)) {
      assignment.thesisImpact.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isRelatedHoldings(item)) {
      assignment.relatedHoldings.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isDataCheck(item)) {
      assignment.dataCheck.push(item)
      assigned.add(itemId)
    }
  }
  
  return assignment
}
```

### 3. Queue Section Component

각 큐는 독립적인 collapsible 섹션으로 구현:

```typescript
interface QueueSectionProps {
  title: string
  items: NewsImpactItem[]
  defaultExpanded: boolean
  defaultVisibleCount: number
  emptyMessage: string
  queueType: QueueType
  badgeColor: string
  getWhyImportant: (item: NewsImpactItem) => string
  getWhatToDo: (item: NewsImpactItem) => string
}

function QueueSection({
  title,
  items,
  defaultExpanded,
  defaultVisibleCount,
  emptyMessage,
  queueType,
  badgeColor,
  getWhyImportant,
  getWhatToDo,
}: QueueSectionProps) {
  const [expanded, setExpanded] = useState(defaultExpanded)
  const [showAll, setShowAll] = useState(false)
  
  const visibleItems = showAll ? items : items.slice(0, defaultVisibleCount)
  const hasMore = items.length > defaultVisibleCount
  
  return (
    <section className="space-y-2.5">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between px-0.5"
      >
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {title}
        </h2>
        <div className="flex items-center gap-2">
          <p className="text-[11px] text-slate-400">{items.length}</p>
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </div>
      </button>
      
      {expanded && (
        <>
          {items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center">
              <p className="text-sm text-slate-500">{emptyMessage}</p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-2.5">
                {visibleItems.map((item, index) => (
                  <EnhancedImpactCard
                    key={item.id || `${queueType}-${index}-${item.source_title}`}
                    item={item}
                    queueType={queueType}
                    badgeColor={badgeColor}
                    whyImportant={getWhyImportant(item)}
                    whatToDo={getWhatToDo(item)}
                  />
                ))}
              </div>
              
              {hasMore && !showAll && (
                <button
                  onClick={() => setShowAll(true)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  더 보기 ({items.length - defaultVisibleCount}개 더)
                </button>
              )}
            </>
          )}
        </>
      )}
    </section>
  )
}
```

### 4. Enhanced Impact Card

기존 ImpactCard를 확장하여 queue-specific 정보 추가:

```typescript
interface EnhancedImpactCardProps {
  item: NewsImpactItem
  queueType: QueueType
  badgeColor: string
  whyImportant: string
  whatToDo: string
}

function EnhancedImpactCard({
  item,
  queueType,
  badgeColor,
  whyImportant,
  whatToDo,
}: EnhancedImpactCardProps) {
  // Render existing ImpactCard content
  // + Queue type badge
  // + "왜 중요한가" section
  // + "무엇을 해야 하나" section
  // + Tooltip on score badge
}
```

### 5. Summary Cards Update

```typescript
function SummaryCards({ queues, whatToWatch }: SummaryCardsProps) {
  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
      <SummaryCard label="긴급 리스크" value={queues.urgentRisk.length} color="red" />
      <SummaryCard label="Thesis 영향" value={queues.thesisImpact.length} color="blue" />
      <SummaryCard label="관심/보유/Radar" value={queues.relatedHoldings.length} color="purple" />
      <SummaryCard label="데이터/원문 확인" value={queues.dataCheck.length} color="yellow" />
      <SummaryCard label="전체 원문 후보" value={queues.allCandidates.length} color="slate" />
      <SummaryCard label="확인 대상" value={whatToWatch.length} color="slate" />
    </div>
  )
}
```

## UI/UX Specifications

### Color Scheme

| Queue Type | Badge Color | Background | Border |
|---|---|---|---|
| 긴급 리스크 | `bg-red-50 text-red-700` | `bg-red-50` | `border-red-200` |
| Thesis 영향 | `bg-blue-50 text-blue-700` | `bg-blue-50` | `border-blue-200` |
| 관심/보유/Radar | `bg-purple-50 text-purple-700` | `bg-purple-50` | `border-purple-200` |
| 데이터/원문 확인 | `bg-yellow-50 text-yellow-700` | `bg-yellow-50` | `border-yellow-200` |

### Typography

- Section title: `text-xs font-semibold uppercase tracking-wider text-slate-500`
- Queue badge: `text-[11px] font-medium`
- "왜 중요한가": `text-xs font-medium text-slate-700`
- "무엇을 해야 하나": `text-xs text-slate-600`
- Empty state: `text-sm text-slate-500`

### Spacing

- Section gap: `space-y-4`
- Card gap: `gap-2.5`
- Queue section internal: `space-y-2.5`

### Interactions

1. **Section Collapse/Expand**:
   - Click header to toggle
   - Smooth transition (CSS `transition-all`)
   - Icon rotation animation

2. **Show More Button**:
   - Click to reveal all items in queue
   - Button disappears after click
   - No "Show Less" button (user can collapse section)

3. **Tooltip on Score Badge**:
   - Hover to show tooltip
   - Tooltip text: "이 점수는 원문을 먼저 확인해야 하는 우선도이며, 투자 판단 점수가 아닙니다."
   - Position: top center
   - Delay: 200ms

## State Management

```typescript
// Page-level state
const [data, setData] = useState<NewsImpactsData | null>(null)
const [loading, setLoading] = useState(true)
const [refreshing, setRefreshing] = useState(false)
const [error, setError] = useState('')

// Filter state (existing)
const [sourceTypeFilter, setSourceTypeFilter] = useState<SourceTypeFilter>('all')
const [directionFilter, setDirectionFilter] = useState<DirectionFilter>('all')
const [actionFilter, setActionFilter] = useState<ActionFilter>('all')
const [scoreFilter, setScoreFilter] = useState<ScoreFilter>('all')
const [quickFilter, setQuickFilter] = useState<QuickFilter>('all')
const [search, setSearch] = useState('')

// Queue-specific state (new)
const [urgentRiskExpanded, setUrgentRiskExpanded] = useState(true)
const [urgentRiskShowAll, setUrgentRiskShowAll] = useState(false)
const [thesisImpactExpanded, setThesisImpactExpanded] = useState(true)
const [thesisImpactShowAll, setThesisImpactShowAll] = useState(false)
const [relatedHoldingsExpanded, setRelatedHoldingsExpanded] = useState(true)
const [relatedHoldingsShowAll, setRelatedHoldingsShowAll] = useState(false)
const [dataCheckExpanded, setDataCheckExpanded] = useState(false)
const [dataCheckShowAll, setDataCheckShowAll] = useState(false)
const [allCandidatesExpanded, setAllCandidatesExpanded] = useState(false)
```

## Performance Considerations

### 1. Memoization

```typescript
// Memoize filtered impacts
const filteredImpacts = useMemo(() => {
  // Apply filters/search
  return applyFilters(impacts, filters)
}, [impacts, sourceTypeFilter, directionFilter, actionFilter, scoreFilter, quickFilter, search])

// Memoize queue classification
const queues = useMemo(() => {
  return classifyAndDeduplicate(filteredImpacts)
}, [filteredImpacts])
```

### 2. Lazy Rendering

- "더 보기" 버튼으로 점진적 렌더링
- 접힌 섹션은 렌더링하지 않음 (conditional rendering)

### 3. Virtual Scrolling

- 이번 작업에서는 제외 (항목 수가 충분히 적음)
- 향후 필요 시 react-window 또는 react-virtualized 도입 검토

## Error Handling

### 1. Missing Fields

```typescript
// Safe field access with defaults
const importanceHint = item.metadata?.importance_hint ?? ''
const actionHints = item.action_hints ?? []
const relatedPortfolio = item.related_portfolio ?? []
const relatedCandidates = item.related_candidates ?? []
const warnings = item.warnings ?? []
const impactScore = item.impact_score ?? 0
```

### 2. Empty Queues

각 큐가 비어있을 때 빈 상태 메시지 표시:

```typescript
{items.length === 0 ? (
  <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center">
    <p className="text-sm text-slate-500">{emptyMessage}</p>
  </div>
) : (
  // Render items
)}
```

### 3. Data Loading Errors

기존 에러 처리 로직 유지:

```typescript
{error && (
  <section className="rounded-2xl border border-red-200 bg-red-50 p-3">
    <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
      <p className="text-sm text-red-700">{error}</p>
      <button type="button" onClick={loadNewsImpacts}>
        다시 시도
      </button>
    </div>
  </section>
)}
```

## Accessibility

### 1. Keyboard Navigation

- Section headers are focusable buttons
- Tab order: Header → Cards → Show More button
- Enter/Space to toggle section

### 2. Screen Reader Support

```typescript
<button
  onClick={() => setExpanded(!expanded)}
  aria-expanded={expanded}
  aria-controls={`queue-${queueType}`}
  className="..."
>
  <h2>{title}</h2>
  <div className="flex items-center gap-2">
    <p className="text-[11px] text-slate-400">{items.length}</p>
    {expanded ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
  </div>
</button>

<div id={`queue-${queueType}`} role="region" aria-labelledby={`queue-${queueType}-header`}>
  {/* Queue content */}
</div>
```

### 3. Color Contrast

모든 텍스트는 WCAG AA 기준 충족:
- 배지 텍스트: 4.5:1 이상
- 본문 텍스트: 4.5:1 이상
- 링크 텍스트: 4.5:1 이상

## Testing Strategy

### 1. Unit Tests (Optional)

```typescript
describe('classifyAndDeduplicate', () => {
  it('should classify urgent risk items correctly', () => {
    const item = { impact_score: 80, direction: 'bearish', ... }
    const result = classifyAndDeduplicate([item])
    expect(result.urgentRisk).toContain(item)
  })
  
  it('should deduplicate items across queues', () => {
    const item = { 
      impact_score: 80, 
      direction: 'bearish',
      related_portfolio: [{ code: '005930' }],
      ...
    }
    const result = classifyAndDeduplicate([item])
    expect(result.urgentRisk).toContain(item)
    expect(result.relatedHoldings).not.toContain(item)
  })
})
```

### 2. Integration Tests (Manual)

1. **Empty State Test**:
   - Load page with no data
   - Verify all queues show empty state messages

2. **Filter Test**:
   - Apply each filter
   - Verify queue counts update correctly
   - Verify deduplication still works

3. **Search Test**:
   - Enter search query
   - Verify items are filtered across all queues
   - Verify empty queues show empty state

4. **Collapse/Expand Test**:
   - Click each section header
   - Verify section toggles correctly
   - Verify state persists during filter changes

5. **Show More Test**:
   - Click "더 보기" button
   - Verify all items are shown
   - Verify button disappears

### 3. Visual Regression Tests (Optional)

- Screenshot comparison for each queue state
- Empty state screenshots
- Collapsed/expanded state screenshots

## Migration Plan

### Phase 1: Preparation (Day 1)

1. Create classification functions
2. Create deduplication logic
3. Update types if needed

### Phase 2: Component Development (Day 2-3)

1. Create QueueSection component
2. Create EnhancedImpactCard component
3. Update SummaryCards component

### Phase 3: Integration (Day 4)

1. Replace existing sections with priority queues
2. Update state management
3. Update memoization

### Phase 4: Testing & Polish (Day 5)

1. Manual testing all scenarios
2. Fix bugs
3. Polish UI/UX
4. Run `npm run build`

## Rollback Plan

If critical issues are found:

1. Revert to previous commit
2. Keep classification logic for future use
3. Document issues for next iteration

## Future Enhancements (Out of Scope)

1. **State Management** (DISCLOSURE-QUEUE-2):
   - 확인 완료 표시
   - 항목 숨김
   - 중복 숨김
   - 관심종목 아님 표시

2. **AI Features**:
   - AI 요약 생성
   - AI 분석 추가

3. **Performance**:
   - Virtual scrolling for large lists
   - Server-side classification

4. **Analytics**:
   - Track which queues users interact with most
   - Track "더 보기" click rates

5. **Customization**:
   - User-defined queue priorities
   - Custom queue creation
   - Queue visibility preferences
