# Tasks: Price Scenario AI Suggest Frontend

## Task Overview

This task list implements the AI price scenario suggestion frontend integration. Backend is complete (TASK 12A verified). All tasks focus on frontend UI only.

**Critical Rules**:
- No automatic saving of AI results
- No hardcoding of stock codes/names/prices
- Backend token stays server-side only
- Existing features (free auto-draft, save logic) must not break

---

## TASK-001: Create Frontend API Proxy

**ID**: TASK-001  
**Title**: Create Next.js API proxy for AI suggest endpoint  
**Status**: not_started  
**Dependencies**: None  
**Estimated Effort**: S  
**Priority**: high

**Description**:
Create `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts` to proxy POST requests to backend AI suggest endpoint.

**Acceptance Criteria**:
- [ ] File created at `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts`
- [ ] Exports `POST` handler function
- [ ] Extracts `code` from URL params
- [ ] Validates `code` is 6-digit format (with leading zeros)
- [ ] Parses request body `{ confirm: boolean }`
- [ ] Forwards to backend `POST /price-scenarios/{code}/ai-suggest`
- [ ] Uses `backendHeaders()` to include `X-Backend-Token` header
- [ ] Backend token is NEVER exposed to browser (server-side only)
- [ ] Returns backend response as-is (status + JSON body)
- [ ] Handles errors: 503 (BACKEND_URL missing), 502 (connection failed), 401 (auth failed)
- [ ] Includes `cache: 'no-store'` to prevent Next.js caching
- [ ] Follows pattern from existing `frontend/app/api/price-scenarios/[code]/route.ts`

**Files Modified**:
- `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts` (CREATE)

**Verification**:
- Manual test: POST to `/api/price-scenarios/005930/ai-suggest` with `{ confirm: true }`
- Verify backend token not visible in browser DevTools Network tab
- Verify 401 error when backend token is wrong
- Verify 503 error when BACKEND_URL is unset

---

## TASK-002: Create AI Approval Modal Component

**ID**: TASK-002  
**Title**: Create PriceScenarioAIModal component  
**Status**: not_started  
**Dependencies**: None  
**Estimated Effort**: M  
**Priority**: high

**Description**:
Create modal component that shows cost, model, disclaimers, and requires user approval before AI suggest execution.

**Acceptance Criteria**:
- [ ] File created at `frontend/components/PriceScenarioAIModal.tsx`
- [ ] Props interface includes: `isOpen`, `onClose`, `onConfirm`, `code`, `name`, `estimatedCostUsd`, `modelLabel`
- [ ] Modal displays:
  - Title: "AI 가격 시나리오 제안"
  - Target stock: `{code} {name}` (from props, no hardcoding)
  - Model: `{modelLabel}` (e.g., "Claude Sonnet 4.5")
  - Estimated cost: `약 ${estimatedCostUsd}` (e.g., "약 $0.08")
  - Disclaimers: "투자 추천 아님", "자동 저장 안 됨", "검토 후 수동 저장 필요"
- [ ] Buttons: "취소" (calls `onClose`), "승인 후 실행" (calls `onConfirm`)
- [ ] Modal can be closed with Escape key
- [ ] Modal has backdrop overlay (semi-transparent)
- [ ] Modal is centered on screen
- [ ] Responsive design (works on mobile and desktop)
- [ ] Follows pattern from `AIEnrichmentModal.tsx`

**Files Modified**:
- `frontend/components/PriceScenarioAIModal.tsx` (CREATE)

**Verification**:
- Modal opens when `isOpen=true`
- Modal closes when clicking "취소" or Escape key
- Modal calls `onConfirm` when clicking "승인 후 실행"
- Stock code/name displayed correctly (test with 005930, 000660)
- No hardcoded stock codes in component

---

## TASK-003: Implement AI Response to Form Draft Mapping

**ID**: TASK-003  
**Title**: Create mapping function for AI response to form draft  
**Status**: not_started  
**Dependencies**: None  
**Estimated Effort**: M  
**Priority**: high

**Description**:
Create helper function that maps backend AI response to `PriceScenarioDraft` format. Must use existing schema fields only (no new fields).

**Acceptance Criteria**:
- [ ] Function created: `mapAiResponseToDraft(code, name, aiScenario) => PriceScenarioDraft`
- [ ] Maps `entry_prices[0-2].price` → `entry_price_1/2/3`
- [ ] Maps `target_prices[0-2].price` → `target_price_1/2/3`
- [ ] Maps `stop_loss.price` → `stop_loss`
- [ ] Maps `entry_prices[2].price` → `buy_zone_low` (legacy compat)
- [ ] Maps `entry_prices[0].price` → `buy_zone_high` (legacy compat)
- [ ] Maps `target_prices[1].price` → `target_price` (legacy compat)
- [ ] Maps `market_phase` → `market_phase`
- [ ] Maps `analysis_date` → `analysis_date`
- [ ] Concatenates `positioning_note` + `adjustment_summary` + `data_limitations` → `scenario_note`
- [ ] Maps `invalidation_conditions` → `risk_management_note`
- [ ] Maps `technical_summary` → `technical_note`
- [ ] Sets `auto_draft_used: true`, `auto_draft_generated_at: now()`, `auto_draft_basis: 'AI 제안 (Claude Sonnet 기반)'`
- [ ] Handles missing fields gracefully (set to null)
- [ ] Validates all price values are positive numbers
- [ ] Does NOT create new fields in schema
- [ ] Does NOT modify `price_scenarios.json` structure

**Files Modified**:
- `frontend/lib/priceScenarioTypes.ts` (ADD type for AI response, optional)
- `frontend/components/PriceScenarioCard.tsx` (ADD mapping function, or separate file)

**Verification**:
- Test with mock AI response containing all fields
- Test with mock AI response missing optional fields
- Test with invalid price values (negative, NaN)
- Verify output matches `PriceScenarioDraft` type
- Verify no new fields added to schema

---

## TASK-004: Integrate AI Button and State in PriceScenarioCard

**ID**: TASK-004  
**Title**: Add AI suggest button and state management to PriceScenarioCard  
**Status**: not_started  
**Dependencies**: TASK-001, TASK-002, TASK-003  
**Estimated Effort**: L  
**Priority**: high

**Description**:
Add AI suggest button, modal state, API call logic, and draft update to `PriceScenarioCard.tsx`. Button only visible for focused stocks.

**Acceptance Criteria**:
- [ ] New state variables added:
  - `aiSuggestLoading: boolean`
  - `aiSuggestError: string | null`
  - `showAiConfirmModal: boolean`
  - `aiDraftSource: 'free' | 'ai' | null`
- [ ] AI button added near existing "초안 다시 계산" / "초안 지우기" buttons
- [ ] Button text: "AI 가격 시나리오 제안"
- [ ] Button subtext: "예상 비용 약 $0.08 · 자동 저장 안 됨"
- [ ] Button only visible when `isFocused === true`
- [ ] Button click opens modal (`setShowAiConfirmModal(true)`)
- [ ] Modal confirm triggers API call:
  - `POST /api/price-scenarios/${code}/ai-suggest` with `{ confirm: true }`
  - `setAiSuggestLoading(true)` during call
  - On success: map response to draft, `setAutoDraft(mappedDraft)`, `setAiDraftSource('ai')`
  - On error: `setAiSuggestError(message)`, form NOT modified
  - `setAiSuggestLoading(false)` after call
- [ ] Success message: "AI 제안이 생성되었습니다. 아직 저장되지 않았습니다."
- [ ] Error message displayed below button (user-friendly)
- [ ] Loading state shows spinner and "AI 제안 생성 중..." text
- [ ] Button disabled during loading
- [ ] No automatic save (user must click existing "이 값으로 저장" button)
- [ ] Free auto-draft logic NOT modified
- [ ] Existing save logic NOT modified

**Files Modified**:
- `frontend/components/PriceScenarioCard.tsx` (MODIFY)

**Verification**:
- Button visible on focused stock page
- Button NOT visible on non-focused stock page
- Click button → modal opens
- Click "취소" in modal → no API call
- Click "승인 후 실행" → API call starts, loading state shows
- Success → form populated with AI draft
- Error → error message shown, form NOT modified
- Free auto-draft still works independently

---

## TASK-005: Ensure PriceScenarioForm Supports AI Draft

**ID**: TASK-005  
**Title**: Verify PriceScenarioForm handles AI draft correctly  
**Status**: not_started  
**Dependencies**: TASK-003, TASK-004  
**Estimated Effort**: S  
**Priority**: medium

**Description**:
Verify that `PriceScenarioForm.tsx` correctly handles AI draft via existing `draftScenario` prop. No modifications expected, but verify compatibility.

**Acceptance Criteria**:
- [ ] `PriceScenarioForm` accepts `draftScenario` prop (already exists)
- [ ] AI draft populates form fields correctly
- [ ] Form shows "아직 저장되지 않았습니다" warning when draft is present
- [ ] User can edit AI draft values
- [ ] User can save AI draft using existing "이 값으로 저장" button
- [ ] Existing save logic works with AI draft (no modifications needed)
- [ ] Free auto-draft and AI draft use same form state (no conflicts)
- [ ] Form validation works with AI draft values

**Files Modified**:
- `frontend/components/PriceScenarioForm.tsx` (VERIFY ONLY, no changes expected)

**Verification**:
- Load AI draft → form fields populated
- Edit AI draft values → changes reflected
- Save AI draft → saves correctly to `price_scenarios.json`
- Load free auto-draft → form fields populated (no conflict)
- Switch between AI draft and free auto-draft → both work

---

## TASK-006: Implement Comprehensive Error Handling

**ID**: TASK-006  
**Title**: Add error handling for all AI suggest failure cases  
**Status**: not_started  
**Dependencies**: TASK-004  
**Estimated Effort**: M  
**Priority**: high

**Description**:
Implement error handling for all possible AI suggest failure scenarios. Form must NOT be modified on any error.

**Acceptance Criteria**:
- [ ] `confirm_required` error:
  - Message: "확인 필요 - 다시 시도해주세요"
  - Form NOT modified
- [ ] `unavailable` error:
  - Message: "AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다."
  - Form NOT modified
- [ ] Backend error (status: "error"):
  - Message: Backend `message` field
  - Form NOT modified
- [ ] Network error (fetch fails):
  - Message: "네트워크 오류 - 다시 시도해주세요"
  - Form NOT modified
- [ ] 401 Unauthorized:
  - Message: "인증 오류 - 관리자에게 문의하세요"
  - Form NOT modified
- [ ] Invalid AI response (missing `scenario` field):
  - Message: "AI 응답 형식 오류"
  - Form NOT modified
- [ ] Missing fields in AI response:
  - No error message (skip invalid fields)
  - Form modified with valid fields only
- [ ] All error messages are user-friendly (no technical jargon)
- [ ] Errors do not crash the page
- [ ] User can retry after error

**Files Modified**:
- `frontend/components/PriceScenarioCard.tsx` (MODIFY - add error handling)

**Verification**:
- Test with `ANTHROPIC_API_KEY` unset → unavailable message
- Test with invalid backend token → 401 message
- Test with backend down → network error message
- Test with malformed AI response → invalid response message
- Test with missing optional fields → partial draft populated
- Verify form NOT modified on any error (except missing fields case)

---

## TASK-007: Build Verification and Manual Testing

**ID**: TASK-007  
**Title**: Run build and perform manual end-to-end testing  
**Status**: not_started  
**Dependencies**: TASK-001, TASK-002, TASK-003, TASK-004, TASK-005, TASK-006  
**Estimated Effort**: M  
**Priority**: high

**Description**:
Verify that all changes build successfully and perform comprehensive manual testing of the feature.

**Acceptance Criteria**:
- [ ] `npm run build` completes successfully
- [ ] No TypeScript compilation errors
- [ ] No ESLint warnings in new code
- [ ] All imports resolve correctly
- [ ] Manual test: Focused stock shows AI button
- [ ] Manual test: Non-focused stock does NOT show AI button
- [ ] Manual test: Click AI button → modal opens
- [ ] Manual test: Click "취소" → no API call (verify in DevTools Network tab)
- [ ] Manual test: Click "승인 후 실행" → API call with `confirm=true`
- [ ] Manual test: Success → form populated with AI draft
- [ ] Manual test: Success message: "AI 제안이 생성되었습니다. 아직 저장되지 않았습니다."
- [ ] Manual test: Edit AI draft values → changes reflected
- [ ] Manual test: Click "이 값으로 저장" → saves correctly
- [ ] Manual test: Verify NO automatic save before clicking save button
- [ ] Manual test: Free auto-draft still works (no conflicts)
- [ ] Manual test: Test with multiple stock codes (005930, 000660, 003030)
- [ ] Manual test: Test with code having leading zeros (000660)
- [ ] Manual test: Backend token NOT visible in browser DevTools
- [ ] Regression test: Existing features still work (free auto-draft, manual input, save, chart)

**Files Modified**:
- None (verification only)

**Verification**:
- All manual tests pass
- No regressions in existing features
- Feature works for all Korean stock codes
- Backend token remains server-side only

---

## TASK-OPT-001: UI Polish and Accessibility (Optional)

**ID**: TASK-OPT-001  
**Title**: Polish UI and improve accessibility  
**Status**: not_started  
**Dependencies**: TASK-007  
**Estimated Effort**: S  
**Priority**: low

**Description**:
Optional improvements to UI polish and accessibility. Only execute after all required tasks are complete and with user approval.

**Acceptance Criteria**:
- [ ] AI button has distinct visual style (e.g., purple/violet color)
- [ ] AI button includes icon (e.g., Sparkles icon)
- [ ] Cost badge is visually distinct
- [ ] Modal has proper ARIA labels for screen readers
- [ ] Modal focus trap works correctly
- [ ] Button has proper ARIA label
- [ ] Loading spinner is accessible
- [ ] Error messages are announced to screen readers
- [ ] Mobile layout is optimized
- [ ] Button text wraps properly on small screens

**Files Modified**:
- `frontend/components/PriceScenarioAIModal.tsx` (MODIFY - accessibility)
- `frontend/components/PriceScenarioCard.tsx` (MODIFY - UI polish)

**Verification**:
- Test with screen reader (NVDA or JAWS)
- Test on mobile device (or DevTools mobile emulation)
- Verify keyboard navigation works
- Verify focus management in modal

---

## Task Dependency Graph

```
TASK-001 (API Proxy)
  ↓
TASK-004 (Card Integration) ← TASK-002 (Modal) ← TASK-003 (Mapping)
  ↓
TASK-006 (Error Handling)
  ↓
TASK-005 (Form Verification)
  ↓
TASK-007 (Build & Testing)
  ↓
TASK-OPT-001 (Optional Polish)
```

**Parallel Execution Possible**:
- TASK-001, TASK-002, TASK-003 can be executed in parallel (no dependencies)
- TASK-004 requires TASK-001, TASK-002, TASK-003 to be complete
- TASK-005, TASK-006 can be executed in parallel after TASK-004
- TASK-007 requires all previous tasks
- TASK-OPT-001 requires TASK-007 and user approval

---

## Execution Order

**Wave 1** (parallel):
1. TASK-001: API Proxy
2. TASK-002: Modal Component
3. TASK-003: Mapping Function

**Wave 2** (sequential):
4. TASK-004: Card Integration

**Wave 3** (parallel):
5. TASK-005: Form Verification
6. TASK-006: Error Handling

**Wave 4** (sequential):
7. TASK-007: Build & Testing

**Wave 5** (optional, requires approval):
8. TASK-OPT-001: UI Polish

---

## Summary

**Total Tasks**: 7 required + 1 optional  
**Estimated Total Effort**: 2-3 days for experienced developer  
**Critical Path**: TASK-001 → TASK-004 → TASK-006 → TASK-007  
**First Executable Task**: TASK-001, TASK-002, or TASK-003 (any can start first)

**Key Constraints**:
- No automatic saving
- No schema changes
- No hardcoding
- Backend token server-side only
- Existing features must not break

**Ready for Execution**: Yes (all tasks are well-defined and independent)
