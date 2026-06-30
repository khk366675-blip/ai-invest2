# TASK-007: Manual Testing Checklist
## Price Scenario AI Suggest Frontend Integration

**Date**: 2024-05-14  
**Feature**: AI Price Scenario Suggestion with User Approval  
**Build Status**: ✅ PASSED (36 pages, no errors)

---

## 📋 Pre-Testing Setup

### Required Environment
- [ ] Frontend dev server running: `npm run dev` in `frontend/` folder
- [ ] Backend server running with `ANTHROPIC_API_KEY` set (for success tests)
- [ ] Backend server running WITHOUT `ANTHROPIC_API_KEY` (for unavailable tests)
- [ ] Browser DevTools open (Network tab for security verification)

### Test Stock Codes
- **005930** - 삼성전자 (standard code)
- **000660** - SK하이닉스 (leading zeros)
- **003030** - 세아제강지주 (or another focused stock)

---

## 1️⃣ Focused Stock - AI Button Visibility

### Test: AI Button Appears on Focused Stock
**Stock**: 005930 (삼성전자)

- [ ] Navigate to `/stocks/005930`
- [ ] Mark as focused stock (if not already)
- [ ] Scroll to "가격 시나리오" card
- [ ] **VERIFY**: "AI 가격 시나리오 제안" button is visible
- [ ] **VERIFY**: Button shows violet/purple styling
- [ ] **VERIFY**: Disclaimer text visible: "AI 제안: 예상 비용 약 $0.08 · 자동 저장 안 됨 · 투자 추천 아님"
- [ ] **VERIFY**: Button is enabled (not disabled)

**Expected Result**: ✅ AI button visible with correct styling and disclaimer

---

## 2️⃣ Non-Focused Stock - AI Button Hidden

### Test: AI Button Hidden on Non-Focused Stock
**Stock**: Any non-focused stock

- [ ] Navigate to a non-focused stock page
- [ ] Scroll to "가격 시나리오" section
- [ ] **VERIFY**: Message shown: "집중 검토 종목으로 표시하면 가격 시나리오를 기록할 수 있습니다."
- [ ] **VERIFY**: AI button is NOT visible
- [ ] **VERIFY**: No AI-related UI elements shown

**Expected Result**: ✅ AI button hidden, standard message shown

---

## 3️⃣ Modal Flow - Cancel

### Test: Modal Opens and Closes Correctly
**Stock**: 005930 (삼성전자)

- [ ] Click "AI 가격 시나리오 제안" button
- [ ] **VERIFY**: Modal opens with backdrop overlay
- [ ] **VERIFY**: Modal title: "AI 가격 시나리오 제안"
- [ ] **VERIFY**: Target stock shown: "삼성전자 (005930)" (dynamic, not hardcoded)
- [ ] **VERIFY**: Model shown: "Claude Sonnet"
- [ ] **VERIFY**: Cost shown: "약 $0.08"
- [ ] **VERIFY**: Disclaimers visible:
  - "투자 추천 아님"
  - "자동 저장 안 됨"
  - "검토 후 수동 저장 필요"
- [ ] **VERIFY**: Two buttons: "취소" and "승인 후 실행"
- [ ] Click "취소" button
- [ ] **VERIFY**: Modal closes
- [ ] Open DevTools Network tab
- [ ] Click AI button again → Click "취소"
- [ ] **VERIFY**: NO API call to `/api/price-scenarios/*/ai-suggest` in Network tab

**Expected Result**: ✅ Modal opens/closes correctly, no API call on cancel

---

## 4️⃣ Modal Flow - Approval (Unavailable)

### Test: Unavailable Error Handling
**Stock**: 005930 (삼성전자)  
**Setup**: Backend WITHOUT `ANTHROPIC_API_KEY`

- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Modal opens
- [ ] Click "승인 후 실행" button
- [ ] **VERIFY**: Modal closes
- [ ] **VERIFY**: Button shows "AI 제안 생성 중..." (loading state)
- [ ] **VERIFY**: Button is disabled during loading
- [ ] Wait for response
- [ ] **VERIFY**: Error message appears (red background):
  - "AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다."
- [ ] **VERIFY**: Form is NOT modified (no draft applied)
- [ ] **VERIFY**: Button returns to normal state (enabled)
- [ ] **VERIFY**: User can click button again to retry

**Expected Result**: ✅ Unavailable error shown, form not modified, retry possible

---

## 5️⃣ Modal Flow - Approval (Success)

### Test: Success Flow with AI Draft
**Stock**: 005930 (삼성전자)  
**Setup**: Backend WITH valid `ANTHROPIC_API_KEY`

- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Modal opens
- [ ] Click "승인 후 실행" button
- [ ] **VERIFY**: Modal closes
- [ ] **VERIFY**: Button shows "AI 제안 생성 중..." (loading state)
- [ ] **VERIFY**: Button is disabled during loading
- [ ] Open DevTools Network tab
- [ ] **VERIFY**: Request to `/api/price-scenarios/005930/ai-suggest`
- [ ] **VERIFY**: Request method: POST
- [ ] **VERIFY**: Request body: `{"confirm": true}`
- [ ] **VERIFY**: Request headers do NOT show `X-Backend-Token` (server-side only)
- [ ] Wait for response (may take 10-30 seconds)
- [ ] **VERIFY**: Success message appears (green background, 5 seconds):
  - "AI 제안이 입력 폼에 반영되었습니다. 아직 저장되지 않았습니다. 검토/수정 후 저장 버튼을 눌러야 반영됩니다."
- [ ] **VERIFY**: Form fields populated with AI draft:
  - 분석 기준일
  - 분할매수 진입가 (1차, 2차, 3차)
  - 목표가 (1차, 2차, 3차)
  - 손절가
  - 시장 국면
  - 메모 필드들
- [ ] **VERIFY**: Form shows amber notice: "차트 데이터 기반 가격 시나리오 초안이 자동 입력되었습니다..."
- [ ] **VERIFY**: Button returns to normal state (enabled)

**Expected Result**: ✅ AI draft applied to form, success message shown, no automatic save

---

## 6️⃣ Form Interaction - Edit AI Draft

### Test: User Can Edit AI Draft Values
**Stock**: 005930 (삼성전자)  
**Prerequisite**: AI draft loaded from previous test

- [ ] Edit "분석 기준일" field
- [ ] **VERIFY**: Value changes in form
- [ ] Edit "1차 진입가" field
- [ ] **VERIFY**: Value changes in form
- [ ] Edit "목표가" field
- [ ] **VERIFY**: Value changes in form
- [ ] Edit memo fields
- [ ] **VERIFY**: Changes reflected
- [ ] **VERIFY**: NO automatic save occurs
- [ ] Check `data/price_scenarios.json` file
- [ ] **VERIFY**: File NOT modified (or doesn't exist yet)

**Expected Result**: ✅ All fields editable, no automatic save

---

## 7️⃣ Form Interaction - Manual Save

### Test: User Must Manually Save AI Draft
**Stock**: 005930 (삼성전자)  
**Prerequisite**: AI draft loaded and optionally edited

- [ ] Scroll to bottom of form
- [ ] **VERIFY**: "이 값으로 저장" button visible
- [ ] Click "이 값으로 저장" button
- [ ] **VERIFY**: Loading state shows
- [ ] Wait for save to complete
- [ ] **VERIFY**: Success message: "가격 시나리오를 저장했습니다."
- [ ] **VERIFY**: Form collapses (if configured)
- [ ] Check `data/price_scenarios.json` file
- [ ] **VERIFY**: File now contains saved scenario for 005930
- [ ] **VERIFY**: Saved data matches form values

**Expected Result**: ✅ Manual save works, data persisted to JSON file

---

## 8️⃣ Free Auto-Draft Compatibility

### Test: Free Auto-Draft Still Works
**Stock**: 003030 (세아제강지주) - use a different stock  
**Setup**: No saved scenario for this stock

- [ ] Navigate to `/stocks/003030`
- [ ] Mark as focused stock
- [ ] Wait for page to load
- [ ] **VERIFY**: Free auto-draft generates automatically (if chart data available)
- [ ] **VERIFY**: Form populated with free draft values
- [ ] **VERIFY**: Amber notice: "차트 데이터 기반 가격 시나리오 초안이 자동 입력되었습니다..."
- [ ] Click "초안 지우기" button
- [ ] **VERIFY**: Form clears
- [ ] Click "초안 다시 계산" button
- [ ] **VERIFY**: Free draft regenerates
- [ ] Now click "AI 가격 시나리오 제안" button
- [ ] Approve and wait for AI draft
- [ ] **VERIFY**: AI draft replaces free draft (no conflict)
- [ ] Click "초안 다시 계산" button again
- [ ] **VERIFY**: Free draft replaces AI draft (no conflict)

**Expected Result**: ✅ Free auto-draft and AI draft coexist without conflicts

---

## 9️⃣ Error Handling - Network Error

### Test: Network Error Handling
**Stock**: 005930 (삼성전자)  
**Setup**: Stop backend server temporarily

- [ ] Stop backend server
- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Click "승인 후 실행"
- [ ] Wait for timeout
- [ ] **VERIFY**: Error message appears:
  - "서버 연결 실패 - 잠시 후 다시 시도해주세요" OR
  - "네트워크 오류 - 다시 시도해주세요"
- [ ] **VERIFY**: Form is NOT modified
- [ ] Restart backend server
- [ ] Click AI button again
- [ ] **VERIFY**: Can retry successfully

**Expected Result**: ✅ Network error handled gracefully, retry works

---

## 🔟 Error Handling - 401 Unauthorized

### Test: Auth Error Handling
**Stock**: 005930 (삼성전자)  
**Setup**: Backend with WRONG `BACKEND_API_TOKEN` in frontend `.env.local`

- [ ] Temporarily change `BACKEND_API_TOKEN` in `frontend/.env.local` to wrong value
- [ ] Restart frontend dev server
- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Click "승인 후 실행"
- [ ] **VERIFY**: Error message appears:
  - "인증 오류 - 관리자에게 문의하세요"
- [ ] **VERIFY**: Form is NOT modified
- [ ] Restore correct `BACKEND_API_TOKEN`
- [ ] Restart frontend dev server

**Expected Result**: ✅ Auth error handled gracefully

---

## 1️⃣1️⃣ Security Verification

### Test: Backend Token Not Exposed
**Stock**: 005930 (삼성전자)

- [ ] Open DevTools → Network tab
- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Click "승인 후 실행"
- [ ] Find request to `/api/price-scenarios/005930/ai-suggest` in Network tab
- [ ] Click on request → Headers tab
- [ ] **VERIFY**: Request URL is `/api/price-scenarios/005930/ai-suggest` (Next.js proxy)
- [ ] **VERIFY**: Request URL is NOT `http://localhost:8000/...` (backend direct)
- [ ] **VERIFY**: `X-Backend-Token` header is NOT visible in browser request
- [ ] **VERIFY**: Only standard headers visible (Content-Type, etc.)
- [ ] Check Response tab
- [ ] **VERIFY**: Response does not contain backend token

**Expected Result**: ✅ Backend token stays server-side only, never exposed to browser

---

## 1️⃣2️⃣ Universal Applicability

### Test: Works with Multiple Stock Codes
**Stocks**: 005930, 000660, 003030

#### Test with 005930 (삼성전자)
- [ ] Navigate to `/stocks/005930`
- [ ] Click AI button
- [ ] **VERIFY**: Modal shows "삼성전자 (005930)"
- [ ] Approve and wait
- [ ] **VERIFY**: Draft applied correctly

#### Test with 000660 (SK하이닉스) - Leading Zeros
- [ ] Navigate to `/stocks/000660`
- [ ] Click AI button
- [ ] **VERIFY**: Modal shows "SK하이닉스 (000660)"
- [ ] **VERIFY**: Code preserved with leading zeros
- [ ] Approve and wait
- [ ] **VERIFY**: Draft applied correctly
- [ ] Save scenario
- [ ] Check `data/price_scenarios.json`
- [ ] **VERIFY**: Code saved as "000660" (not "660")

#### Test with 003030 (세아제강지주)
- [ ] Navigate to `/stocks/003030`
- [ ] Click AI button
- [ ] **VERIFY**: Modal shows correct name and code
- [ ] Approve and wait
- [ ] **VERIFY**: Draft applied correctly

**Expected Result**: ✅ Works for all Korean stock codes, no hardcoding detected

---

## 1️⃣3️⃣ Regression Tests - Existing Features

### Test: Current Price Loading
**Stock**: 005930 (삼성전자)

- [ ] Navigate to `/stocks/005930`
- [ ] **VERIFY**: Current price loads in summary section
- [ ] **VERIFY**: Price source badge shows (FDR or pykrx)
- [ ] **VERIFY**: No errors in console

### Test: Price Chart Loading
**Stock**: 005930 (삼성전자)

- [ ] Scroll to price chart section
- [ ] **VERIFY**: Chart loads with price data
- [ ] **VERIFY**: Moving averages displayed
- [ ] **VERIFY**: Volume bars displayed
- [ ] **VERIFY**: Period selector works (3m, 6m, 1y, 3y)

### Test: Manual Input
**Stock**: Any focused stock without saved scenario

- [ ] Navigate to focused stock
- [ ] Clear any draft (if present)
- [ ] Manually enter values in form:
  - 분석 기준일: 2026-05-14
  - 1차 진입가: 70000
  - 목표가: 90000
  - 손절가: 65000
- [ ] **VERIFY**: All fields accept input
- [ ] Click "이 값으로 저장"
- [ ] **VERIFY**: Saves successfully

### Test: Delete Scenario
**Stock**: Stock with saved scenario

- [ ] Navigate to stock with saved scenario
- [ ] Click "시나리오 수정" (if collapsed)
- [ ] Scroll to bottom
- [ ] Click "삭제" button
- [ ] **VERIFY**: Confirmation dialog appears
- [ ] Confirm deletion
- [ ] **VERIFY**: Success message: "가격 시나리오를 삭제했습니다."
- [ ] **VERIFY**: Form resets to empty/draft state

### Test: Form Validation
**Stock**: Any focused stock

- [ ] Try to save with empty "분석 기준일"
- [ ] **VERIFY**: Validation error shown
- [ ] Try to save with invalid date format
- [ ] **VERIFY**: Validation error shown
- [ ] Try to save with negative price
- [ ] **VERIFY**: Validation error or value normalized to null

**Expected Result**: ✅ All existing features work without regression

---

## 1️⃣4️⃣ No Automatic Save Verification

### Test: AI Draft Does Not Auto-Save
**Stock**: 005930 (삼성전자)

- [ ] Delete existing scenario (if any)
- [ ] Click "AI 가격 시나리오 제안" button
- [ ] Approve and wait for AI draft
- [ ] **VERIFY**: Success message shows
- [ ] **VERIFY**: Form populated with AI draft
- [ ] **DO NOT** click save button
- [ ] Check `data/price_scenarios.json` file
- [ ] **VERIFY**: File does NOT contain entry for 005930 (or file doesn't exist)
- [ ] Refresh page (F5)
- [ ] **VERIFY**: AI draft is gone (not persisted)
- [ ] **VERIFY**: Form is empty or shows free auto-draft

**Expected Result**: ✅ AI draft NOT automatically saved, requires manual save

---

## 📊 Test Results Summary

### Build Verification
- [x] `npm run build` passed
- [x] No TypeScript errors
- [x] No ESLint warnings
- [x] 36 pages generated
- [x] `/stocks/[code]` route: 48.9 kB

### File Changes
**Created Files**:
- [x] `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts`
- [x] `frontend/components/PriceScenarioAIModal.tsx`
- [x] `frontend/lib/priceScenarioAiMapping.ts`
- [x] `frontend/lib/__tests__/priceScenarioAiMapping.test.ts`

**Modified Files**:
- [x] `frontend/components/PriceScenarioCard.tsx`

**Spec Files**:
- [x] `.kiro/specs/price-scenario-ai-suggest-frontend/.config.kiro`
- [x] `.kiro/specs/price-scenario-ai-suggest-frontend/requirements.md`
- [x] `.kiro/specs/price-scenario-ai-suggest-frontend/design.md`
- [x] `.kiro/specs/price-scenario-ai-suggest-frontend/tasks.md`

### Manual Tests (To Be Completed by User)
- [ ] 1. Focused stock - AI button visibility
- [ ] 2. Non-focused stock - AI button hidden
- [ ] 3. Modal flow - cancel
- [ ] 4. Modal flow - approval (unavailable)
- [ ] 5. Modal flow - approval (success)
- [ ] 6. Form interaction - edit AI draft
- [ ] 7. Form interaction - manual save
- [ ] 8. Free auto-draft compatibility
- [ ] 9. Error handling - network error
- [ ] 10. Error handling - 401 unauthorized
- [ ] 11. Security verification
- [ ] 12. Universal applicability (3 stocks)
- [ ] 13. Regression tests (5 sub-tests)
- [ ] 14. No automatic save verification

---

## ✅ Completion Criteria

**Feature is complete when**:
- [x] Build passes with no errors
- [x] All expected files created/modified
- [ ] All 14 manual test sections pass
- [ ] No regressions in existing features
- [ ] Security verified (backend token not exposed)
- [ ] Universal applicability verified (multiple stock codes)
- [ ] No automatic save confirmed

**Optional Next Step**:
- [ ] TASK-OPT-001: UI Polish and Accessibility (requires user approval)

---

## 🚨 Known Limitations

1. **AI Response Time**: May take 10-30 seconds depending on backend/API
2. **Cost**: Each AI suggestion costs approximately $0.08 (user must approve)
3. **No Automatic Save**: User must manually review and save AI suggestions
4. **Backend Dependency**: Requires backend server with `ANTHROPIC_API_KEY` for success tests
5. **Not Investment Advice**: AI suggestions are for reference only, not recommendations

---

## 📝 Notes for User

- **Test Environment**: Use development environment, not production
- **Backend Setup**: Ensure backend server is running on `http://localhost:8000`
- **API Key**: Test both with and without `ANTHROPIC_API_KEY` to verify error handling
- **Data Persistence**: Check `data/price_scenarios.json` file to verify save behavior
- **Browser DevTools**: Keep Network tab open for security verification
- **Multiple Stocks**: Test with at least 3 different stock codes
- **Regression Testing**: Verify existing features still work after integration

---

**End of Manual Testing Checklist**
