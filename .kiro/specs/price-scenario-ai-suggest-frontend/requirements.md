# Requirements: Price Scenario AI Suggest Frontend

## Introduction

This feature adds a frontend UI for the AI-powered price scenario suggestion capability. The backend AI suggest endpoint (`POST /price-scenarios/{code}/ai-suggest`) has been implemented and verified. This spec covers the frontend integration: API proxy, approval modal, button integration, and draft mapping.

**Key Principles:**
- AI suggestions are NOT investment recommendations, buy/sell signals, or trading advice
- AI results are NEVER automatically saved - user must review and manually save
- This feature applies to ALL Korean stock codes (not just specific examples)
- No hardcoding of specific stock codes, names, or prices
- Backend token must remain server-side only (never exposed to browser)
- Existing features (free auto-draft, save logic, other modules) must not be modified

## Glossary

- **AI Suggest**: Claude Sonnet-based price scenario suggestion using technical analysis and market context
- **Approval Modal**: User confirmation dialog showing cost, model, and disclaimers before AI execution
- **Draft**: Temporary form values that are NOT saved until user clicks the existing save button
- **Focused Stock**: Stock marked by user for deeper review (prerequisite for price scenario features)
- **Backend Token**: `BACKEND_API_TOKEN` environment variable used for server-to-server authentication
- **Free Auto-Draft**: Existing free chart-based price scenario draft feature (must not be modified)

---

## Requirement 1: Frontend API Proxy

**User Story:** As a developer, I need a secure API proxy so that the frontend can call the backend AI suggest endpoint without exposing the backend token to the browser.

### Acceptance Criteria

1. **File Creation**
   - New file created at `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts`
   - File exports a `POST` handler function

2. **Request Handling**
   - Handler accepts POST requests with JSON body containing `confirm: boolean`
   - Handler extracts `code` parameter from URL path
   - Handler validates that `code` is a 6-digit string (with leading zeros if needed)
   - Handler forwards request to backend `POST /price-scenarios/{code}/ai-suggest`

3. **Backend Token Security**
   - Handler uses `backendHeaders()` from `frontend/lib/backend.ts` to include backend token
   - Backend token is passed in `X-Backend-Token` header
   - Backend token is NEVER exposed to browser (server-side only)
   - No `NEXT_PUBLIC_*` environment variables are used for backend token

4. **Response Handling**
   - Handler returns backend response as-is (status code + JSON body)
   - Handler preserves all response fields: `status`, `message`, `scenario`, `warnings`, `source_status`, `estimated_cost_usd`, `model_used`, `saved`
   - Handler handles backend errors gracefully (network errors, 401, 500, etc.)

5. **Error Cases**
   - Missing `code` parameter → 400 Bad Request
   - Invalid `code` format → 400 Bad Request
   - Backend unavailable → 503 Service Unavailable with error message
   - Backend 401 → 401 Unauthorized (token issue)

6. **No Caching**
   - Response includes `cache: 'no-store'` to prevent Next.js caching
   - Each request goes to backend (AI results should not be cached)

---

## Requirement 2: AI Approval Modal Component

**User Story:** As a user, I need to see cost, model, and disclaimers before running AI suggest so that I can make an informed decision about using a paid API.

### Acceptance Criteria

1. **Component Creation**
   - New component file created at `frontend/components/PriceScenarioAIModal.tsx`
   - Component is a modal dialog overlay

2. **Modal Content**
   - Modal displays the following information:
     - **Title**: "AI 가격 시나리오 제안"
     - **Target Stock**: `{code} {name}` (from props, no hardcoding)
     - **Model**: "Claude Sonnet 4.5" (from config constant)
     - **Estimated Cost**: "약 $0.08" (from config constant)
     - **Description**: Brief explanation of what AI suggest does (technical analysis + market context)
     - **Disclaimers**:
       - "이 제안은 투자 추천이 아닙니다"
       - "결과는 자동 저장되지 않습니다"
       - "반드시 검토 후 수동으로 저장하세요"
       - "모든 한국 주식 종목에 적용 가능합니다"

3. **Modal Actions**
   - **Cancel Button**: "취소"
     - Closes modal without any API call
     - No state changes
   - **Confirm Button**: "승인 후 실행"
     - Closes modal
     - Triggers AI suggest API call with `confirm: true`
     - Shows loading state in parent component

4. **Props Interface**
   ```typescript
   interface PriceScenarioAIModalProps {
     isOpen: boolean
     onClose: () => void
     onConfirm: () => void
     code: string
     name: string
     estimatedCostUsd: number
     model: string
   }
   ```

5. **Styling**
   - Modal uses consistent styling with existing modals (e.g., `AIEnrichmentModal.tsx`)
   - Backdrop overlay with semi-transparent background
   - Modal is centered on screen
   - Responsive design (works on mobile and desktop)

6. **Accessibility**
   - Modal can be closed with Escape key
   - Focus trap within modal when open
   - Proper ARIA labels for screen readers

---

## Requirement 3: AI Suggest Button Integration

**User Story:** As a user viewing a focused stock's price scenario, I want to see an AI suggest button so that I can request AI-powered price scenario suggestions.

### Acceptance Criteria

1. **Button Placement**
   - Button is added to `PriceScenarioCard.tsx` component
   - Button appears in the price scenario section (near existing auto-draft controls)
   - Button is visually distinct from the free auto-draft button

2. **Button Visibility Rules**
   - Button is ONLY shown when `focused.is_focused === true`
   - Button is NOT shown for non-focused stocks
   - Button respects existing price scenario card visibility rules

3. **Button Text and Styling**
   - Primary text: "AI 가격 시나리오 제안"
   - Secondary text: "예상 비용 약 $0.08 · 자동 저장 안 됨"
   - Button uses a distinct color (e.g., purple/violet) to differentiate from free features
   - Button includes an icon (e.g., sparkles or AI icon)

4. **Button States**
   - **Default**: Enabled, clickable
   - **Loading**: Disabled with spinner, text changes to "AI 제안 생성 중..."
   - **Error**: Shows error message below button
   - **Success**: Shows success message with "아직 저장되지 않았습니다" reminder

5. **Button Click Behavior**
   - Click opens the approval modal (Requirement 2)
   - Does NOT immediately call API
   - Does NOT modify form state until after API success

6. **No Hardcoding**
   - Stock code and name come from component props/state
   - No hardcoded values like "005930", "삼성전자", or specific prices
   - Cost and model come from config constants or API response

---

## Requirement 4: AI Response to Form Draft Mapping

**User Story:** As a user who approved an AI suggest request, I want the AI results to populate the price scenario form so that I can review and adjust the suggestions before saving.

### Acceptance Criteria

1. **Response Handling**
   - On successful API response (`status: "success"`), extract `scenario` object
   - Map AI response fields to form draft state
   - Do NOT automatically save to `price_scenarios.json`
   - Do NOT call the save API endpoint

2. **Field Mapping**
   - `scenario.entry_prices[0].price` → `entry_price_1`
   - `scenario.entry_prices[1].price` → `entry_price_2`
   - `scenario.entry_prices[2].price` → `entry_price_3`
   - `scenario.target_prices[0].price` → `target_price_1`
   - `scenario.target_prices[1].price` → `target_price_2`
   - `scenario.target_prices[2].price` → `target_price_3`
   - `scenario.stop_loss.price` → `stop_loss`
   - `scenario.market_phase` → `market_phase`
   - `scenario.analysis_date` → `analysis_date`

3. **Note Field Composition**
   - `scenario_note` = `scenario.positioning_note` + "\n\n" + `scenario.adjustment_summary` + "\n\n데이터 제약: " + `scenario.data_limitations`
   - `risk_management_note` = `scenario.invalidation_conditions`
   - `technical_note` = `scenario.technical_summary` (if available)

4. **Draft State Management**
   - AI results populate the same `autoDraft` state used by free auto-draft
   - Reuse existing draft display logic (no duplication)
   - Form shows "AI 제안 기준" indicator when draft is from AI
   - Form shows "아직 저장되지 않았습니다" warning

5. **Validation**
   - All price values are validated (must be positive numbers)
   - Invalid values are skipped (not populated)
   - Missing fields are left empty (no forced defaults)

6. **User Actions After Draft**
   - User can edit any field in the form
   - User can clear the draft
   - User can regenerate AI suggest (opens modal again)
   - User must click existing "이 값으로 저장" button to save
   - Saving uses existing save logic (no modifications)

---

## Requirement 5: State Management and Error Handling

**User Story:** As a user, I need clear feedback on AI suggest status so that I understand what's happening and can handle errors appropriately.

### Acceptance Criteria

1. **State Variables in PriceScenarioCard**
   - `aiSuggestLoading: boolean` - tracks API call in progress
   - `aiSuggestError: string | null` - stores error message
   - `showAiConfirmModal: boolean` - controls modal visibility
   - `aiDraftSource: 'free' | 'ai' | null` - tracks draft origin

2. **Loading State**
   - Button shows spinner and "AI 제안 생성 중..." text
   - Button is disabled during loading
   - Form is not modified during loading
   - Loading state is cleared on success or error

3. **Error Handling - confirm_required**
   - Backend returns `status: "confirm_required"`
   - This should NOT happen (frontend always sends `confirm: true` after modal approval)
   - If it happens, show error: "확인 필요 - 다시 시도해주세요"

4. **Error Handling - unavailable**
   - Backend returns `status: "unavailable"`
   - Show message: "AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다."
   - Do not modify form
   - Do not show modal again

5. **Error Handling - error**
   - Backend returns `status: "error"` with `message`
   - Show error message from backend
   - Do not modify form
   - Allow user to retry

6. **Error Handling - Network/API Errors**
   - Network timeout → "네트워크 오류 - 다시 시도해주세요"
   - 401 Unauthorized → "인증 오류 - 관리자에게 문의하세요"
   - 500 Server Error → "서버 오류 - 잠시 후 다시 시도해주세요"
   - Unknown error → "알 수 없는 오류가 발생했습니다"

7. **Success State**
   - Backend returns `status: "success"` with `scenario`
   - Show success message: "AI 제안이 생성되었습니다. 아직 저장되지 않았습니다."
   - Populate form draft with AI results
   - Clear loading state
   - Set `aiDraftSource = 'ai'`

8. **Warnings Display**
   - If `warnings` array is present in response, display warnings below success message
   - Warnings are informational only (do not block draft population)

---

## Requirement 6: Preservation of Existing Features

**User Story:** As a developer, I need to ensure that existing features continue to work so that this new feature does not break the application.

### Acceptance Criteria

1. **Free Auto-Draft Logic**
   - `generatePriceScenarioDraft()` function in `PriceScenarioCard.tsx` is NOT modified
   - Free auto-draft button continues to work
   - Free auto-draft can coexist with AI suggest (user can choose either)
   - Free auto-draft state management is NOT changed

2. **Save Logic**
   - Existing save button behavior is NOT modified
   - Save API endpoint (`PUT /price-scenarios/{code}`) is NOT called automatically
   - Save validation logic is NOT changed
   - `price_scenarios.json` schema is NOT modified

3. **Price Scenario Schema**
   - No new required fields are added to `price_scenarios.json`
   - Existing fields are used for AI results
   - If AI provides data that doesn't fit existing fields, it goes into memo fields
   - No breaking changes to schema

4. **Other Modules**
   - `Radar` logic is NOT modified
   - `Action Queue` logic is NOT modified
   - `Portfolio` logic is NOT modified
   - `Factsheet` logic is NOT modified
   - `Report` logic is NOT modified
   - `Debate` logic is NOT modified

5. **Build Verification**
   - `npm run build` completes successfully
   - No TypeScript errors
   - No ESLint errors
   - No runtime errors in browser console

---

## Requirement 7: Universal Applicability

**User Story:** As a user, I want AI suggest to work for any Korean stock code so that I'm not limited to specific examples.

### Acceptance Criteria

1. **No Hardcoded Stock Codes**
   - No hardcoded values like "005930", "000660", "035420" in logic code
   - Stock code comes from component props/state (e.g., `code` prop)
   - Code is normalized to 6 digits with leading zeros (e.g., "660" → "000660")

2. **No Hardcoded Stock Names**
   - No hardcoded values like "삼성전자", "SK하이닉스", "NAVER" in logic code
   - Stock name comes from component props/state (e.g., `name` prop)
   - Name is displayed as-is from data source

3. **No Hardcoded Prices**
   - No hardcoded price values in validation or calculation logic
   - All price validation is relative (e.g., `target > entry`, `stop < entry`)
   - Price ranges come from API response or current market data

4. **Dynamic Data Sources**
   - Stock code/name come from Stock Detail page props
   - Current price comes from price API or chart data
   - Technical candidates come from AI input pack (backend)
   - Market context comes from AI input pack (backend)

5. **Examples in Documentation Only**
   - "005930", "삼성전자" can appear in:
     - Code comments as examples
     - README documentation
     - Test descriptions
     - User-facing help text
   - But NOT in:
     - Function default parameters
     - Validation logic
     - API request bodies
     - Component state initialization

6. **Verification**
   - Feature works for large-cap stocks (e.g., 005930 삼성전자)
   - Feature works for mid-cap stocks (e.g., 003030 세아제강지주)
   - Feature works for small-cap stocks (e.g., any valid 6-digit code)
   - Feature works for codes with leading zeros (e.g., 000660 SK하이닉스)

---

## Requirement 8: Security and Compliance

**User Story:** As a system administrator, I need the feature to follow security best practices so that sensitive credentials are not exposed.

### Acceptance Criteria

1. **Backend Token Security**
   - `BACKEND_API_TOKEN` is stored in `frontend/.env.local` (NOT `.env`)
   - Token is accessed via `process.env.BACKEND_API_TOKEN` (server-side only)
   - Token is NEVER prefixed with `NEXT_PUBLIC_`
   - Token is passed in `X-Backend-Token` header via `backendHeaders()`
   - Token is NEVER sent to browser (no client-side access)

2. **API Route Security**
   - API route is server-side only (Next.js API route)
   - API route validates request before forwarding to backend
   - API route handles authentication errors gracefully
   - API route does not log sensitive data (tokens, full responses)

3. **No Investment Advice**
   - All UI text clarifies that AI suggest is NOT investment advice
   - Modal includes disclaimer: "이 제안은 투자 추천이 아닙니다"
   - Success message reminds user to review: "아직 저장되지 않았습니다"
   - No "buy", "sell", "order", "trade" language in UI

4. **No Automatic Actions**
   - AI results are NEVER automatically saved
   - No automatic portfolio updates
   - No automatic order placement
   - No automatic trading actions
   - User must manually review and save

5. **Data Privacy**
   - No user data is sent to AI beyond stock code and public market data
   - No personal information in API requests
   - No tracking of user AI usage (beyond backend logs)

---

## Requirement 9: User Experience and Feedback

**User Story:** As a user, I want clear feedback and guidance so that I understand how to use AI suggest effectively.

### Acceptance Criteria

1. **Button Discoverability**
   - AI suggest button is visually distinct from free auto-draft
   - Button includes cost information upfront ("약 $0.08")
   - Button includes "자동 저장 안 됨" reminder
   - Button is placed logically near other scenario controls

2. **Modal Clarity**
   - Modal clearly explains what AI suggest does
   - Modal shows exact cost and model
   - Modal includes all necessary disclaimers
   - Modal buttons are clearly labeled ("취소" vs "승인 후 실행")

3. **Loading Feedback**
   - Button shows spinner during API call
   - Button text changes to "AI 제안 생성 중..."
   - User cannot click button multiple times (disabled during loading)
   - Loading typically takes 5-15 seconds (set user expectations)

4. **Success Feedback**
   - Success message confirms AI suggest completed
   - Success message reminds user to review: "아직 저장되지 않았습니다"
   - Form is populated with AI results
   - Form shows "AI 제안 기준" indicator

5. **Error Feedback**
   - Error messages are user-friendly (not technical jargon)
   - Error messages suggest next steps (e.g., "다시 시도해주세요")
   - Errors do not crash the page
   - User can retry after error

6. **Draft Indicators**
   - Form clearly shows when draft is from AI vs free auto-draft
   - Form shows "아직 저장되지 않았습니다" warning
   - User can clear draft and start over
   - User can switch between AI and free auto-draft

---

## Requirement 10: Testing and Validation

**User Story:** As a developer, I need to verify that the feature works correctly so that I can confidently deploy it.

### Acceptance Criteria

1. **Build Verification**
   - `npm run build` completes without errors
   - No TypeScript compilation errors
   - No ESLint warnings in new code
   - All imports resolve correctly

2. **Manual Testing - Happy Path**
   - Navigate to focused stock's price scenario page
   - AI suggest button is visible
   - Click button → modal opens
   - Click "승인 후 실행" → API call starts
   - Loading state shows
   - Success message appears
   - Form is populated with AI results
   - Edit form fields
   - Click "이 값으로 저장" → data saves correctly

3. **Manual Testing - Error Cases**
   - Test with `ANTHROPIC_API_KEY` unset → unavailable message
   - Test with invalid backend token → 401 error message
   - Test with backend down → network error message
   - Test with non-focused stock → button not visible

4. **Manual Testing - Edge Cases**
   - Test with stock code "000660" (leading zeros)
   - Test with very long stock name
   - Test with AI response missing optional fields
   - Test clicking "취소" in modal → no API call
   - Test clicking AI suggest twice → second call works

5. **Regression Testing**
   - Free auto-draft still works
   - Manual form input still works
   - Save button still works
   - Price history chart still works
   - Other stock detail sections still work

6. **Cross-Browser Testing**
   - Feature works in Chrome
   - Feature works in Edge
   - Feature works in Firefox
   - Modal displays correctly on mobile

---

## Non-Functional Requirements

### Performance
- API call completes within 30 seconds (typical: 5-15 seconds)
- Modal opens instantly (no lag)
- Form population is instant after API response
- No memory leaks from repeated AI suggest calls

### Accessibility
- Modal is keyboard navigable
- Modal can be closed with Escape key
- Button has proper ARIA labels
- Error messages are announced to screen readers

### Maintainability
- Code follows existing project conventions
- Components are properly typed (TypeScript)
- Functions have clear single responsibilities
- No duplicate code (reuse existing logic where possible)

### Compatibility
- Works with existing Next.js 14+ setup
- Works with existing React 18+ setup
- Works with existing TypeScript configuration
- No new dependencies required (use existing libraries)

---

## Success Metrics

1. **Functional Completeness**
   - All 10 requirements have passing acceptance criteria
   - No critical bugs in production
   - Feature works for all Korean stock codes

2. **User Adoption**
   - Users can successfully generate AI suggestions
   - Users understand the cost and disclaimers
   - Users manually save after reviewing AI results

3. **System Stability**
   - No increase in error rates
   - No performance degradation
   - No security vulnerabilities introduced

4. **Code Quality**
   - TypeScript strict mode passes
   - ESLint passes with no warnings
   - Code review approval from team

---

## Out of Scope

The following are explicitly OUT OF SCOPE for this feature:

1. **Backend Changes**
   - No modifications to `stock_db/price_scenario_ai.py`
   - No modifications to `stock_db/price_scenario_ai_input.py`
   - No modifications to backend API endpoints

2. **Schema Changes**
   - No changes to `price_scenarios.json` structure
   - No new required fields
   - No breaking changes to existing fields

3. **Automatic Actions**
   - No automatic saving of AI results
   - No automatic portfolio updates
   - No automatic order placement
   - No automatic trading

4. **New Features**
   - No AI model selection (uses default Sonnet)
   - No cost customization
   - No AI result history/comparison
   - No AI result export

5. **Other Modules**
   - No changes to Radar
   - No changes to Action Queue
   - No changes to Portfolio
   - No changes to Factsheet/Report/Debate

---

## Dependencies

### External Dependencies
- Backend AI suggest endpoint must be running and accessible
- `BACKEND_API_TOKEN` must be configured in `frontend/.env.local`
- `ANTHROPIC_API_KEY` must be configured in backend `.env` (for AI to work)

### Internal Dependencies
- `frontend/lib/backend.ts` - `backendHeaders()` function
- `frontend/components/PriceScenarioCard.tsx` - main integration point
- `frontend/components/PriceScenarioForm.tsx` - form component
- `frontend/lib/priceScenarioTypes.ts` - TypeScript types
- Existing price scenario save logic
- Existing free auto-draft logic

### Data Dependencies
- Stock code and name from Stock Detail page
- Current price from price API or chart data
- Focused stock status from `focused_stocks.json`
- Price scenario schema from `price_scenarios.json`

---

## Risks and Mitigations

### Risk 1: Backend Token Exposure
**Risk:** Backend token accidentally exposed to browser
**Mitigation:** 
- Use server-side API routes only
- Never use `NEXT_PUBLIC_` prefix
- Code review to verify token handling
- Test in browser DevTools to confirm token not visible

### Risk 2: Automatic Saving
**Risk:** AI results accidentally saved without user review
**Mitigation:**
- Explicit "no auto-save" checks in code
- Success message reminds user to save manually
- Draft state is separate from saved state
- Code review to verify no automatic save calls

### Risk 3: Hardcoded Values
**Risk:** Feature only works for specific stock codes
**Mitigation:**
- Code review to find hardcoded values
- Test with multiple stock codes (large/mid/small cap)
- Test with codes having leading zeros
- Verification report (like TASK 12A)

### Risk 4: Breaking Existing Features
**Risk:** New code breaks free auto-draft or save logic
**Mitigation:**
- Regression testing of existing features
- Reuse existing state management patterns
- Minimal changes to existing components
- Thorough manual testing before deployment

### Risk 5: Poor Error Handling
**Risk:** Errors crash the page or confuse users
**Mitigation:**
- Comprehensive error handling for all API states
- User-friendly error messages
- Graceful degradation (feature unavailable → show message, don't crash)
- Test all error scenarios manually

---

## Appendix: API Contract

### Request: POST /api/price-scenarios/[code]/ai-suggest

**URL Parameters:**
- `code`: 6-digit stock code (e.g., "005930", "000660")

**Request Body:**
```json
{
  "confirm": true
}
```

**Response - Success:**
```json
{
  "status": "success",
  "message": "AI price scenario generated successfully",
  "scenario": {
    "analysis_date": "2026-05-14",
    "entry_prices": [
      {"price": 70000, "note": "..."},
      {"price": 68000, "note": "..."},
      {"price": 66000, "note": "..."}
    ],
    "target_prices": [
      {"price": 85000, "note": "..."},
      {"price": 90000, "note": "..."},
      {"price": 95000, "note": "..."}
    ],
    "stop_loss": {"price": 63000, "note": "..."},
    "market_phase": "추세 진행 중 눌림목",
    "positioning_note": "...",
    "adjustment_summary": "...",
    "invalidation_conditions": "...",
    "data_limitations": "...",
    "technical_summary": "..."
  },
  "warnings": ["..."],
  "source_status": {...},
  "estimated_cost_usd": 0.08,
  "model_used": "claude-sonnet-4-20250514",
  "saved": false
}
```

**Response - Confirm Required:**
```json
{
  "status": "confirm_required",
  "message": "User confirmation required before running AI suggest",
  "estimated_cost_usd": 0.08,
  "model_used": "claude-sonnet-4-20250514"
}
```

**Response - Unavailable:**
```json
{
  "status": "unavailable",
  "message": "AI suggest unavailable: ANTHROPIC_API_KEY not configured"
}
```

**Response - Error:**
```json
{
  "status": "error",
  "message": "Error message here",
  "warnings": ["..."]
}
```

---

## Appendix: Component Structure

```
PriceScenarioCard.tsx (modified)
├── State Management
│   ├── aiSuggestLoading
│   ├── aiSuggestError
│   ├── showAiConfirmModal
│   └── aiDraftSource
├── AI Suggest Button
│   ├── Visibility: focused stocks only
│   ├── Click: opens modal
│   └── States: default, loading, error, success
├── PriceScenarioAIModal (new)
│   ├── Props: isOpen, onClose, onConfirm, code, name, cost, model
│   ├── Content: disclaimers, cost, model
│   └── Actions: cancel, confirm
└── API Integration
    ├── Call: POST /api/price-scenarios/[code]/ai-suggest
    ├── Response: map to form draft
    └── Error: display user-friendly message

PriceScenarioForm.tsx (no changes)
└── Displays draft from AI or free auto-draft

API Route: /api/price-scenarios/[code]/ai-suggest/route.ts (new)
├── Extract code from URL
├── Validate code format
├── Forward to backend with backendHeaders()
└── Return response to frontend
```

---

## Appendix: State Flow Diagram

```
User clicks "AI 가격 시나리오 제안" button
  ↓
Modal opens (showAiConfirmModal = true)
  ↓
User clicks "취소" → Modal closes, no API call
  OR
User clicks "승인 후 실행"
  ↓
Modal closes, aiSuggestLoading = true
  ↓
API call: POST /api/price-scenarios/[code]/ai-suggest with confirm=true
  ↓
Backend processes request (5-15 seconds)
  ↓
Response received
  ↓
  ├─ status: "success"
  │    ↓
  │    Map scenario to form draft
  │    aiDraftSource = 'ai'
  │    Show success message
  │    aiSuggestLoading = false
  │
  ├─ status: "unavailable"
  │    ↓
  │    Show unavailable message
  │    aiSuggestLoading = false
  │
  ├─ status: "error"
  │    ↓
  │    Show error message
  │    aiSuggestError = message
  │    aiSuggestLoading = false
  │
  └─ Network error
       ↓
       Show network error message
       aiSuggestError = "네트워크 오류"
       aiSuggestLoading = false

User reviews draft in form
  ↓
User edits fields (optional)
  ↓
User clicks "이 값으로 저장" (existing button)
  ↓
Existing save logic runs
  ↓
Data saved to price_scenarios.json
```

---

## Document History

- **2026-05-14**: Initial requirements document created
- **Version**: 1.0
- **Status**: Ready for review
