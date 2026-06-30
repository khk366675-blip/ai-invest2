# Tasks: Disclosure Priority Queue Redesign

## Task Dependency Graph

```mermaid
graph TD
    T1[Task 1: Classification Functions] --> T3[Task 3: Queue Section Component]
    T2[Task 2: Deduplication Logic] --> T3
    T3 --> T4[Task 4: Enhanced Impact Card]
    T4 --> T5[Task 5: Page Integration]
    T5 --> T6[Task 6: Summary Cards Update]
    T6 --> T7[Task 7: Testing & Verification]
```

---

## Task 1: Create Classification Functions

**Metadata**:
```yaml
id: TASK-001
title: Create Classification Functions
status: not_started
dependencies: []
estimated_effort: M
priority: high
```

**Description**: Implement classification functions to categorize review hints into priority queues.

**Dependencies**: None

**Estimated Effort**: 2 hours

### Sub-tasks

1.1. Create `isUrgentRisk()` function
- Check `metadata.importance_hint` for risk keywords
- Check `action_hints` for "risk_check"
- Check `impact_score >= 75` AND `direction === "bearish"`
- Return boolean

1.2. Create `isThesisImpact()` function
- Check `metadata.importance_hint` for thesis keywords
- Check `impact_score >= 50` AND `direction === "bullish"`
- Check filing + bullish/mixed + high score
- Return boolean

1.3. Create `isRelatedHoldings()` function
- Check `related_portfolio` array length
- Check `related_candidates` for portfolio_holding status
- Check `related_candidates` array length
- Return boolean

1.4. Create `isDataCheck()` function
- Check `action_hints` for "pipeline_required"
- Check `related_candidates` for data_required status
- Check `warnings` for data-related keywords
- Return boolean

1.5. Add unit tests for classification functions (optional)
- Test each function with various input scenarios
- Test edge cases (missing fields, null values)

**Acceptance Criteria**:
- All 4 classification functions implemented (`isUrgentRisk`, `isThesisImpact`, `isRelatedHoldings`, `isDataCheck`)
- Functions use optional chaining (`?.`) for safe field access
- Functions return boolean
- No TypeScript errors
- Functions handle missing/null fields gracefully with default values

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx` (add functions at top of file)

---

## Task 2: Implement Deduplication Logic

**Metadata**:
```yaml
id: TASK-002
title: Implement Deduplication Logic
status: not_started
dependencies: [TASK-001]
estimated_effort: M
priority: high
```

**Description**: Create logic to assign items to queues and prevent duplicates in default view.

**Dependencies**: Task 1

**Estimated Effort**: 2 hours

### Sub-tasks

2.1. Define `QueueAssignment` interface
```typescript
interface QueueAssignment {
  urgentRisk: NewsImpactItem[]
  thesisImpact: NewsImpactItem[]
  relatedHoldings: NewsImpactItem[]
  dataCheck: NewsImpactItem[]
  allCandidates: NewsImpactItem[]
}
```

2.2. Create `classifyAndDeduplicate()` function
- Initialize empty queues
- Create Set to track assigned items
- Iterate through items in priority order
- Assign each item to highest priority queue only
- Add all items to allCandidates queue
- Return QueueAssignment

2.3. Create `getItemId()` helper function
- Return `item.id` if exists
- Otherwise return `${item.source_title}-${item.source_date}`

2.4. Add unit tests for deduplication (optional)
- Test single queue assignment
- Test multi-queue item goes to highest priority
- Test allCandidates includes all items

**Acceptance Criteria**:
- `classifyAndDeduplicate()` function implemented
- Items assigned to highest priority queue only (urgentRisk > thesisImpact > relatedHoldings > dataCheck)
- allCandidates queue includes all items (no deduplication)
- `getItemId()` helper function handles missing `item.id` gracefully
- No TypeScript errors
- Deduplication logic works correctly with filtered items

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx`

---

## Task 3: Create Queue Section Component

**Metadata**:
```yaml
id: TASK-003
title: Create Queue Section Component
status: not_started
dependencies: [TASK-001, TASK-002]
estimated_effort: L
priority: high
```

**Description**: Build reusable collapsible queue section component.

**Dependencies**: Task 1, Task 2

**Estimated Effort**: 3 hours

### Sub-tasks

3.1. Define `QueueSectionProps` interface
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
```

3.2. Create `QueueSection` component
- Add state for expanded/collapsed
- Add state for showAll
- Render collapsible header with count
- Render items (limited by defaultVisibleCount)
- Render "더 보기" button if hasMore
- Render empty state if no items

3.3. Add collapse/expand animation
- Use CSS transitions
- Rotate chevron icon

3.4. Add "더 보기" button logic
- Show button only if items.length > defaultVisibleCount
- Hide button after click
- Update visibleItems when clicked

**Acceptance Criteria**:
- QueueSection component renders correctly with all props
- Collapse/expand works smoothly with CSS transitions
- "더 보기" button shows only when items.length > defaultVisibleCount
- "더 보기" button hides after click and shows all items
- Empty state displays when no items with appropriate message
- Section header shows item count
- Chevron icon rotates on expand/collapse
- No TypeScript errors
- Component is reusable for all queue types

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx` (add component)

---

## Task 4: Create Enhanced Impact Card

**Metadata**:
```yaml
id: TASK-004
title: Create Enhanced Impact Card
status: not_started
dependencies: [TASK-003]
estimated_effort: M
priority: high
```

**Description**: Extend existing ImpactCard to show queue-specific information.

**Dependencies**: Task 3

**Estimated Effort**: 2 hours

### Sub-tasks

4.1. Define `EnhancedImpactCardProps` interface
```typescript
interface EnhancedImpactCardProps {
  item: NewsImpactItem
  queueType: QueueType
  badgeColor: string
  whyImportant: string
  whatToDo: string
}
```

4.2. Create `EnhancedImpactCard` component
- Render existing ImpactCard content
- Add queue type badge at top
- Add "왜 중요한가" section
- Add "무엇을 해야 하나" section
- Add tooltip to score badge

4.3. Implement tooltip for score badge
- Use title attribute or tooltip library
- Text: "이 점수는 원문을 먼저 확인해야 하는 우선도이며, 투자 판단 점수가 아닙니다."

4.4. Style queue-specific badges
- Urgent Risk: red
- Thesis Impact: blue
- Related Holdings: purple
- Data Check: yellow

**Acceptance Criteria**:
- EnhancedImpactCard renders all sections (existing content + queue badge + why/what sections)
- Queue badge displays with correct color (red/blue/purple/yellow)
- Tooltip shows on score badge hover with correct text
- "왜 중요한가" section displays with appropriate text based on queue type
- "무엇을 해야 하나" section displays with appropriate text
- Existing ImpactCard functionality preserved (links, badges, etc.)
- No TypeScript errors
- Component handles missing fields gracefully

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx` (add component)

---

## Task 5: Integrate Priority Queues into Page

**Metadata**:
```yaml
id: TASK-005
title: Integrate Priority Queues into Page
status: not_started
dependencies: [TASK-004]
estimated_effort: L
priority: high
```

**Description**: Replace existing sections with priority queue sections.

**Dependencies**: Task 4

**Estimated Effort**: 4 hours

### Sub-tasks

5.1. Update page state
- Add expanded state for each queue
- Add showAll state for each queue

5.2. Create memoized queue classification
```typescript
const queues = useMemo(() => {
  return classifyAndDeduplicate(visibleImpacts)
}, [visibleImpacts])
```

5.3. Create helper functions for each queue
- `getUrgentRiskWhyImportant(item)`
- `getUrgentRiskWhatToDo(item)`
- `getThesisImpactWhyImportant(item)`
- `getThesisImpactWhatToDo(item)`
- `getRelatedHoldingsWhyImportant(item)`
- `getRelatedHoldingsWhatToDo(item)`
- `getDataCheckWhyImportant(item)`
- `getDataCheckWhatToDo(item)`

5.4. Remove old sections
- Remove "중요 리스크/고우선 검토" section
- Remove "DART 공시 검토 우선도" section
- Remove "전체 검토 힌트" section

5.5. Add new priority queue sections
- Add UrgentRiskQueue section (defaultExpanded: true, defaultVisibleCount: 5)
- Add ThesisImpactQueue section (defaultExpanded: true, defaultVisibleCount: 5)
- Add RelatedHoldingsQueue section (defaultExpanded: true, defaultVisibleCount: 10)
- Add DataCheckQueue section (defaultExpanded: false, defaultVisibleCount: 5)
- Add AllCandidatesQueue section (defaultExpanded: false, no limit)

5.6. Keep existing sections
- Keep "확인할 대상" (What to Watch) section
- Keep "데이터 상태" (Source Status) section

**Acceptance Criteria**:
- Old sections removed ("중요 리스크/고우선 검토", "DART 공시 검토 우선도", "전체 검토 힌트")
- New priority queue sections added with correct default visibility:
  - UrgentRiskQueue: defaultExpanded=true, defaultVisibleCount=5
  - ThesisImpactQueue: defaultExpanded=true, defaultVisibleCount=5
  - RelatedHoldingsQueue: defaultExpanded=true, defaultVisibleCount=10
  - DataCheckQueue: defaultExpanded=false, defaultVisibleCount=5
  - AllCandidatesQueue: defaultExpanded=false, no limit
- Existing sections preserved ("확인할 대상", "데이터 상태")
- Filters/search still work correctly with priority queues
- Queue classification is memoized with useMemo
- Helper functions for each queue implemented (getWhyImportant, getWhatToDo)
- Page state updated with expanded/showAll state for each queue
- No TypeScript errors
- Default view shows approximately 20-25 items (down from 115+)

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx`

---

## Task 6: Update Summary Cards

**Metadata**:
```yaml
id: TASK-006
title: Update Summary Cards
status: not_started
dependencies: [TASK-005]
estimated_effort: S
priority: medium
```

**Description**: Replace summary cards with priority queue counts.

**Dependencies**: Task 5

**Estimated Effort**: 1 hour

### Sub-tasks

6.1. Remove old summary cards
- Remove "검토 힌트" card
- Remove "보유종목 연관" card
- Remove "후보 연관" card
- Remove "분석 자료 필요" card
- Remove "데이터 보강 필요" card

6.2. Add new summary cards
- Add "긴급 리스크" card (red theme)
- Add "Thesis 영향" card (blue theme)
- Add "관심/보유/Radar" card (purple theme)
- Add "데이터/원문 확인" card (yellow theme)
- Add "전체 원문 후보" card (slate theme)

6.3. Keep existing cards
- Keep "확인 대상" card
- Keep "DART 공시" card (move to secondary row)
- Keep "고우선 공시" card (move to secondary row)
- Keep "리스크 공시" card (move to secondary row)
- Keep "Naver 뉴스" card (move to secondary row)

6.4. Update grid layout
- Primary row: 6 cards (priority queues + 확인 대상)
- Secondary row: 4 cards (DART/고우선/리스크/Naver)

**Acceptance Criteria**:
- Old summary cards removed ("검토 힌트", "보유종목 연관", "후보 연관", "분석 자료 필요", "데이터 보강 필요")
- New summary cards added with correct colors:
  - "긴급 리스크" (red theme)
  - "Thesis 영향" (blue theme)
  - "관심/보유/Radar" (purple theme)
  - "데이터/원문 확인" (yellow theme)
  - "전체 원문 후보" (slate theme)
- Existing cards preserved ("확인 대상", "DART 공시", "고우선 공시", "리스크 공시", "Naver 뉴스")
- Grid layout updated (primary row: 6 cards, secondary row: 4 cards)
- Summary cards show correct counts from queue classification
- Grid layout is responsive
- No TypeScript errors

**Files to Modify**:
- `frontend/app/news-impacts/page.tsx`

---

## Task 7: Testing & Verification

**Metadata**:
```yaml
id: TASK-007
title: Testing & Verification
status: not_started
dependencies: [TASK-006]
estimated_effort: L
priority: high
```

**Description**: Test all scenarios and verify build passes.

**Dependencies**: Task 6

**Estimated Effort**: 3 hours

### Sub-tasks

7.1. Manual testing - Empty states
- Load page with no data
- Verify all queues show empty messages
- Verify no crashes

7.2. Manual testing - Filter scenarios
- Apply each quick filter
- Apply each detailed filter
- Apply search
- Verify queue counts update
- Verify deduplication works
- Verify no crashes

7.3. Manual testing - Interaction scenarios
- Click each section header (collapse/expand)
- Click "더 보기" buttons
- Verify state persists during filter changes
- Verify no crashes

7.4. Manual testing - Edge cases
- Items with missing fields
- Items with null values
- Items matching multiple queues
- Very long titles/descriptions

7.5. Build verification
- Run `npm run build`
- Fix any TypeScript errors
- Fix any build warnings

7.6. Visual verification
- Check responsive layout (mobile/tablet/desktop)
- Check color contrast
- Check spacing/alignment
- Check tooltip display

**Acceptance Criteria**:
- All manual tests pass:
  - Empty states display correctly
  - All filters work correctly with priority queues
  - Search works correctly
  - Collapse/expand works smoothly
  - "더 보기" buttons work correctly
  - State persists during filter changes
- Edge cases handled:
  - Items with missing fields
  - Items with null values
  - Items matching multiple queues
  - Very long titles/descriptions
- `npm run build` passes without errors
- No TypeScript errors
- Visual appearance matches design:
  - Responsive layout (mobile/tablet/desktop)
  - Color contrast meets WCAG AA
  - Spacing/alignment correct
  - Tooltip displays correctly
- No crashes on any scenario
- Default view shows 20-25 items (down from 115+)
- Deduplication works correctly
- Accessibility requirements met (keyboard navigation, screen reader support)

**Files to Verify**:
- `frontend/app/news-impacts/page.tsx`

---

## Optional Tasks (Nice to Have)

### Optional Task 1: Add Scroll-to-Section

**Metadata**:
```yaml
id: TASK-OPT-001
title: Add Scroll-to-Section
status: not_started
dependencies: [TASK-007]
estimated_effort: S
priority: low
optional: true
```

**Description**: Add click handler to summary cards to scroll to corresponding section.

**Acceptance Criteria**:
- Summary cards are clickable
- Clicking a card scrolls to the corresponding queue section
- Smooth scroll behavior
- Section IDs added to each queue section
- No TypeScript errors

**Estimated Effort**: 1 hour

**Implementation**:
```typescript
<SummaryCard 
  label="긴급 리스크" 
  value={queues.urgentRisk.length}
  onClick={() => document.getElementById('urgent-risk-section')?.scrollIntoView({ behavior: 'smooth' })}
/>
```

---

### Optional Task 2: Add Keyboard Shortcuts

**Metadata**:
```yaml
id: TASK-OPT-002
title: Add Keyboard Shortcuts
status: not_started
dependencies: [TASK-007]
estimated_effort: M
priority: low
optional: true
```

**Description**: Add keyboard shortcuts for common actions.

**Acceptance Criteria**:
- Keyboard shortcuts work correctly:
  - `1-5`: Jump to queue sections
  - `e`: Expand all sections
  - `c`: Collapse all sections
  - `/`: Focus search input
- Shortcuts don't interfere with normal typing
- Visual indicator for available shortcuts (optional)
- No TypeScript errors

**Estimated Effort**: 2 hours

**Shortcuts**:
- `1-5`: Jump to queue sections
- `e`: Expand all sections
- `c`: Collapse all sections
- `/`: Focus search input

---

### Optional Task 3: Add Loading Skeletons

**Metadata**:
```yaml
id: TASK-OPT-003
title: Add Loading Skeletons
status: not_started
dependencies: [TASK-007]
estimated_effort: S
priority: low
optional: true
```

**Description**: Add skeleton loaders for better perceived performance.

**Acceptance Criteria**:
- Skeleton cards display while loading
- Skeleton dimensions match actual card dimensions
- Shimmer animation effect
- Skeletons replace actual content during loading
- No TypeScript errors

**Estimated Effort**: 1 hour

**Implementation**:
- Show skeleton cards while loading
- Match card dimensions
- Animate shimmer effect

--- Total Estimated Effort

- Task 1: 2 hours
- Task 2: 2 hours
- Task 3: 3 hours
- Task 4: 2 hours
- Task 5: 4 hours
- Task 6: 1 hour
- Task 7: 3 hours

**Total: 17 hours (~2-3 days)**

## Risk Mitigation

### Risk 1: Classification Logic Complexity

**Mitigation**: 
- Start with simple classification rules
- Add unit tests for edge cases
- Iterate based on real data

### Risk 2: Performance Issues

**Mitigation**:
- Use memoization for expensive operations
- Limit default visible items
- Monitor render performance

### Risk 3: UI/UX Confusion

**Mitigation**:
- Clear section titles
- Helpful empty state messages
- Consistent badge colors
- Tooltip explanations

### Risk 4: Filter/Search Interaction

**Mitigation**:
- Test filter combinations thoroughly
- Ensure deduplication works with filters
- Verify queue counts update correctly

## Success Criteria

1. ✅ All 7 tasks completed
2. ✅ `npm run build` passes
3. ✅ No TypeScript errors
4. ✅ Manual testing scenarios pass
5. ✅ Default view shows 20-25 items (down from 115+)
6. ✅ Deduplication works correctly
7. ✅ Filters/search work with priority queues
8. ✅ No crashes on edge cases
9. ✅ Visual appearance matches design
10. ✅ Accessibility requirements met
