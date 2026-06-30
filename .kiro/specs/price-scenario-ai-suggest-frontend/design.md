# Design: Price Scenario AI Suggest Frontend

## Overview

**Purpose**: Add frontend UI for AI-powered price scenario suggestions. Backend AI endpoint is already complete and verified (TASK 12A). This design covers frontend integration only: API proxy, approval modal, button integration, and draft mapping.

**Key Principles**:
- AI results are NOT automatically saved - user must manually review and save
- No hardcoding of specific stock codes/names/prices (works for all Korean stocks)
- Backend token stays server-side only (never exposed to browser)
- Existing features (free auto-draft, save logic) must not be modified

---

## Data Flow

```
User clicks "AI 가격 시나리오 제안" button
  ↓
PriceScenarioAIModal opens (approval required)
  ↓
User clicks "승인 후 실행" with confirm=true
  ↓
Frontend: POST /api/price-scenarios/{code}/ai-suggest
  ↓
Next.js API Route: forwards to backend with backendHeaders()
  ↓
FastAPI Backend: POST /price-scenarios/{code}/ai-suggest
  ↓
Backend returns: { status, scenario, warnings, ... }
  ↓
Frontend: maps scenario to form draft state (setAutoDraft)
  ↓
User reviews and edits draft in form
  ↓
User clicks "이 값으로 저장" (existing save button)
  ↓
Existing save logic: PUT /api/price-scenarios/{code}
  ↓
Saved to price_scenarios.json
```

**Critical**: No automatic save. Draft state only until user clicks existing save button.

---

## Files to Create/Modify

| File | Action | Role |
|---|---|---|
| `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts` | CREATE | Next.js API proxy - forwards POST to backend with token |
| `frontend/components/PriceScenarioAIModal.tsx` | CREATE | Approval modal - shows cost, disclaimers, confirm/cancel |
| `frontend/components/PriceScenarioCard.tsx` | MODIFY | Add AI button, modal state, API call, draft update |
| `frontend/lib/priceScenarioTypes.ts` | MODIFY (optional) | Add AI response types if needed |

**No changes**: `PriceScenarioForm.tsx` (reuses existing draft logic)

---

## API Proxy Design

**File**: `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts`

**Implementation**:
- Export `POST` handler
- Extract `code` from URL params, validate 6-digit format
- Parse request body `{ confirm: boolean }`
- Forward to backend: `${BACKEND_URL}/price-scenarios/${code}/ai-suggest`
- Use `backendHeaders()` to include `X-Backend-Token` (server-side only)
- Return backend response as-is (status + JSON body)
- Handle errors: 503 (BACKEND_URL missing), 502 (connection failed), 401 (auth failed)
- Add `cache: 'no-store'` to prevent Next.js caching

**Pattern**: Follow existing `frontend/app/api/price-scenarios/[code]/route.ts` structure

---

## Component Design

### PriceScenarioAIModal

**File**: `frontend/components/PriceScenarioAIModal.tsx`

**Props**:
```typescript
interface PriceScenarioAIModalProps {
  isOpen: boolean
  onClose: () => void
  onConfirm: () => void
  code: string
  name: string
  estimatedCostUsd: number
  modelLabel: string
}
```

**Content**:
- Title: "AI 가격 시나리오 제안"
- Target: `{code} {name}` (from props, no hardcoding)
- Model: `{modelLabel}` (e.g., "Claude Sonnet 4.5")
- Cost: `약 ${estimatedCostUsd}` (e.g., "약 $0.08")
- Disclaimers:
  - "이 제안은 투자 추천이 아닙니다"
  - "결과는 자동 저장되지 않습니다"
  - "반드시 검토 후 수동으로 저장하세요"
- Buttons: "취소" (onClose), "승인 후 실행" (onConfirm)

**Pattern**: Follow `AIEnrichmentModal.tsx` structure (modal overlay, backdrop, responsive)

---

### PriceScenarioCard Integration

**File**: `frontend/components/PriceScenarioCard.tsx`

**New State**:
```typescript
const [aiSuggestLoading, setAiSuggestLoading] = useState(false)
const [aiSuggestError, setAiSuggestError] = useState<string | null>(null)
const [showAiConfirmModal, setShowAiConfirmModal] = useState(false)
const [aiDraftSource, setAiDraftSource] = useState<'free' | 'ai' | null>(null)
```

**AI Button**:
- Location: Near existing "초안 다시 계산" / "초안 지우기" buttons
- Visibility: Only when `isFocused === true`
- Text: "AI 가격 시나리오 제안"
- Subtext: "예상 비용 약 $0.08 · 자동 저장 안 됨"
- Click: Opens modal (`setShowAiConfirmModal(true)`)

**API Call Flow**:
1. User clicks button → modal opens
2. User clicks "승인 후 실행" → modal closes, `setAiSuggestLoading(true)`
3. Call `POST /api/price-scenarios/${code}/ai-suggest` with `{ confirm: true }`
4. On success: map response to draft, `setAutoDraft(mappedDraft)`, `setAiDraftSource('ai')`
5. On error: `setAiSuggestError(message)`, form NOT modified
6. `setAiSuggestLoading(false)`

**Draft Update**:
- Reuse existing `autoDraft` state (same as free auto-draft)
- Set `auto_draft_basis: 'AI 제안 (Claude Sonnet 기반)'`
- Form shows "AI 제안이 생성되었습니다. 아직 저장되지 않았습니다." message

---

## AI Response Mapping

**Backend Response Structure**:
```typescript
{
  status: "success",
  scenario: {
    analysis_date: "2026-05-14",
    entry_prices: [{ price: 70000, note: "..." }, ...],
    target_prices: [{ price: 85000, note: "..." }, ...],
    stop_loss: { price: 63000, note: "..." },
    market_phase: "추세 진행 중 눌림목",
    positioning_note: "...",
    adjustment_summary: "...",
    invalidation_conditions: "...",
    data_limitations: "...",
    technical_summary: "..."
  }
}
```

**Mapping to PriceScenarioDraft**:

| Backend Field | Frontend Field | Notes |
|---|---|---|
| `entry_prices[0].price` | `entry_price_1` | 1st entry |
| `entry_prices[1].price` | `entry_price_2` | 2nd entry |
| `entry_prices[2].price` | `entry_price_3` | 3rd entry |
| `target_prices[0].price` | `target_price_1` | 1st target |
| `target_prices[1].price` | `target_price_2` | 2nd target |
| `target_prices[2].price` | `target_price_3` | 3rd target |
| `stop_loss.price` | `stop_loss` | Stop loss |
| `entry_prices[2].price` | `buy_zone_low` | Legacy compat (3rd entry as low) |
| `entry_prices[0].price` | `buy_zone_high` | Legacy compat (1st entry as high) |
| `target_prices[1].price` | `target_price` | Legacy compat (2nd target as main) |
| `market_phase` | `market_phase` | Market phase |
| `analysis_date` | `analysis_date` | Analysis date |
| `positioning_note` + `adjustment_summary` + `data_limitations` | `scenario_note` | Concatenate with "\n\n" |
| `invalidation_conditions` | `risk_management_note` | Risk management |
| `technical_summary` | `technical_note` | Technical analysis |

**Schema Constraints**:
- Do NOT create new fields in `price_scenarios.json`
- Use existing memo/note fields for AI content
- Missing fields → skip (set to null)
- Invalid values → skip (set to null)

---

## State Flow

| State | Description | UI Behavior |
|---|---|---|
| `idle` | Initial state | AI button enabled, no modal |
| `modal_open` | User clicked AI button | Modal visible, no API call yet |
| `loading` | User confirmed in modal | Button shows spinner "AI 제안 생성 중...", modal closed |
| `success_applied_to_draft` | API returned success | Form populated with AI draft, success message shown |
| `error` | API returned error | Error message shown, form NOT modified |
| `unavailable` | AI unavailable (no API key) | "AI 기능을 사용할 수 없습니다" message, form NOT modified |
| `confirm_required` | Backend needs confirm | Should not happen (frontend always sends confirm=true) |

---

## Error Handling

| Error Type | User Message | Form Modified? | Save Allowed? |
|---|---|---|---|
| `confirm_required` | "확인 필요 - 다시 시도해주세요" | NO | NO |
| `unavailable` | "AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다." | NO | NO |
| Backend error | Backend `message` field | NO | NO |
| Network error | "네트워크 오류 - 다시 시도해주세요" | NO | NO |
| 401 Unauthorized | "인증 오류 - 관리자에게 문의하세요" | NO | NO |
| Invalid response | "AI 응답 형식 오류" | NO | NO |
| Missing fields | No error (skip invalid fields) | PARTIAL | YES (after user review) |

**Critical**: On ANY error, form is NOT automatically modified. User must retry or use free auto-draft.

---

## Security

**Backend Token**:
- `BACKEND_API_TOKEN` stored in `frontend/.env.local` (NOT `.env`)
- Accessed via `process.env.BACKEND_API_TOKEN` (server-side only)
- NEVER use `NEXT_PUBLIC_*` prefix
- Passed in `X-Backend-Token` header via `backendHeaders()`
- NEVER sent to browser (no client-side access)

**API Route Security**:
- API route is server-side only (Next.js API route)
- Validates request before forwarding
- Handles auth errors gracefully (401 → user-friendly message)
- Does not log sensitive data (tokens, full responses)

**No Investment Advice**:
- All UI text clarifies AI suggest is NOT investment advice
- Modal disclaimer: "이 제안은 투자 추천이 아닙니다"
- Success message: "아직 저장되지 않았습니다"
- No "buy", "sell", "order", "trade" language

---

## Universal Applicability

**No Hardcoding**:
- Stock code/name come from component props (e.g., `code`, `name` props)
- No hardcoded values: "005930", "삼성전자", specific prices
- Code normalized to 6 digits with leading zeros (e.g., "660" → "000660")

**Dynamic Data**:
- Stock code/name from Stock Detail page props
- Current price from price API or chart data
- Technical candidates from AI input pack (backend)
- Market context from AI input pack (backend)

**Verification**:
- Feature works for large-cap (005930 삼성전자)
- Feature works for mid-cap (003030 세아제강지주)
- Feature works for small-cap (any valid 6-digit code)
- Feature works for codes with leading zeros (000660 SK하이닉스)

---

## Validation Plan

**Build Verification**:
- `npm run build` completes successfully
- No TypeScript errors
- No ESLint warnings

**Manual Testing - Happy Path**:
1. Navigate to focused stock's price scenario page
2. AI button visible
3. Click button → modal opens
4. Click "승인 후 실행" → loading state
5. Success → form populated with AI draft
6. Edit form fields
7. Click "이 값으로 저장" → saves correctly

**Manual Testing - Error Cases**:
- `ANTHROPIC_API_KEY` unset → unavailable message
- Invalid backend token → 401 error message
- Backend down → network error message
- Non-focused stock → button not visible

**Manual Testing - Edge Cases**:
- Click "취소" in modal → no API call
- AI suggest twice → second call works
- Free auto-draft after AI suggest → both work independently

**Regression Testing**:
- Free auto-draft still works
- Manual form input still works
- Save button still works
- Price history chart still works

---

## Out of Scope

**Explicitly NOT included**:
- Backend AI prompt modifications
- `price_scenarios.json` schema changes
- Automatic saving of AI results
- Automatic portfolio updates
- New required fields in schema
- Changes to Radar/Action Queue/Portfolio/Factsheet/Report/Debate
- AI model selection UI
- AI result history/comparison
- AI result export

---

## Implementation Checklist

**Before starting**:
- [ ] Verify backend endpoint is running and accessible
- [ ] Verify `BACKEND_API_TOKEN` is set in `frontend/.env.local`
- [ ] Verify `ANTHROPIC_API_KEY` is set in backend `.env`

**During implementation**:
- [ ] Create API proxy route
- [ ] Create modal component
- [ ] Add AI button to PriceScenarioCard
- [ ] Add modal state management
- [ ] Implement API call logic
- [ ] Implement response mapping
- [ ] Add error handling for all cases
- [ ] Test with multiple stock codes

**After implementation**:
- [ ] Run `npm run build` - must pass
- [ ] Test happy path end-to-end
- [ ] Test all error cases
- [ ] Test with non-focused stock (button hidden)
- [ ] Verify no automatic save
- [ ] Verify free auto-draft still works
- [ ] Verify backend token not exposed to browser

---

## Notes for Implementer

1. **Reuse existing patterns**: Follow `AIEnrichmentModal.tsx` for modal, `[code]/route.ts` for API proxy
2. **Minimal changes**: Only add new files + minimal changes to `PriceScenarioCard.tsx`
3. **No schema changes**: Use existing fields, concatenate into memo fields if needed
4. **Error-first**: Handle all error cases before success case
5. **Security-first**: Verify token never reaches browser (check DevTools Network tab)
6. **Test with real data**: Use actual stock codes (005930, 000660, 003030) during testing
7. **No automatic actions**: Triple-check no automatic save, no automatic portfolio update

---

## Document History

- **2026-05-14**: Initial design document created
- **Version**: 1.0
- **Status**: Ready for implementation
