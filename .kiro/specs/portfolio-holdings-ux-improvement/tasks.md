# Tasks: Portfolio Holdings UX Improvement

## Task 1: Add DELETE method to frontend API route
**References:** REQ-1 (Position deletion), Design Section 1
**Description:** Add DELETE method handler to the frontend API route to fix HTTP 405 error when deleting positions. The backend DELETE endpoint already exists at `/portfolio/positions/{code}`.

**Implementation:**
- File: `frontend/app/api/portfolio/positions/[code]/route.ts`
- Add DELETE function that proxies to backend
- Use `backendHeaders()` for authentication
- Return JSON response with appropriate status codes
- Handle errors using try-catch and return 500 on failure

**Acceptance Criteria:**
- DELETE method exists in the API route file
- Calls backend DELETE endpoint with correct URL format
- Returns backend response with matching status code
- Handles network errors gracefully
- No HTTP 405 errors when deleting positions

---

## Task 2: Add weight calculation and validation helpers
**References:** REQ-2 (Weight calculation), REQ-6 (Error handling), Design Section 2
**Description:** Add helper functions for automatic weight calculation and input validation to `portfolioHelpers.ts`.

**Implementation:**
- File: `frontend/lib/portfolioHelpers.ts`
- Add `calculatePositionWeights(positions)` function
  - Calculate market_value = current_price × quantity (or avg_price × quantity if current_price missing)
  - Calculate total_market_value = sum of all market_values
  - Calculate current_weight_pct = (market_value / total_market_value) × 100
  - Handle edge cases: zero total, missing prices, non-numeric values
- Add `validatePositionInput(form)` function
  - Validate code and name are non-empty
  - Validate quantity > 0
  - Validate avg_price > 0
  - Validate current_price >= 0 if provided
  - Return error message string or null

**Acceptance Criteria:**
- `calculatePositionWeights()` correctly calculates weights for all positions
- Weights sum to 100% (or 0% if total is zero)
- Handles missing current_price by using avg_price
- `validatePositionInput()` catches all invalid inputs
- Returns Korean error messages
- No crashes on edge cases (empty array, zero values, missing fields)

---

## Task 3: Update PortfolioHoldings form and remove UI clutter
**References:** REQ-2 (Weight calculation), REQ-4 (UI simplification), REQ-5 (Form enhancement), Design Section 3
**Description:** Update the PortfolioHoldings component to use automatic weight calculation, improve the form, and remove unnecessary UI elements.

**Implementation:**
- File: `frontend/components/PortfolioHoldings.tsx`
- Remove UI elements:
  - Summary cards section (양 비중, 현금 비중, 보유 종목, 후보 종목, 리스크, 신규 검토 여지)
  - "신규 검토 여지는 …" explanatory text
  - "현재 주요 경고 없음" warnings box
- Update add/edit form:
  - Remove or make read-only: `current_weight_pct` input field
  - Keep as optional: `target_weight_pct` input field
  - Add optional: `current_price` input field
  - Add validation before save using `validatePositionInput()`
  - Display calculated weight in form preview (read-only)
- Update position handling:
  - Call `calculatePositionWeights()` after fetching positions
  - Recalculate weights after add/edit/delete operations
  - Display calculated weight in table (read-only column)
- Error handling:
  - Use `formatApiError()` for API errors
  - Use `safeRenderError()` for display
  - Show validation errors in form

**Acceptance Criteria:**
- Summary cards section removed
- Warnings box removed
- Form no longer requires manual weight input
- Form includes current_price field (optional)
- Form validates input before save
- Validation errors display in Korean
- Calculated weights display in table
- Weights recalculate after any position change
- No crashes on invalid input or API errors

---

## Task 4: Lift positions state to page level
**References:** REQ-3 (Tracker integration), Design Section 4
**Description:** Move positions state management to the page level so both PortfolioHoldings and PortfolioManager can share the same data source.

**Implementation:**
- File: `frontend/app/portfolio/page.tsx`
- Add positions state at page level
- Fetch positions from `/api/portfolio/positions` on mount
- Normalize positions using `normalizePositions()`
- Calculate weights using `calculatePositionWeights()`
- Pass positions and update handler to PortfolioHoldings
- Pass positions to PortfolioManager

**Acceptance Criteria:**
- Positions fetched at page level
- State shared between PortfolioHoldings and PortfolioManager
- Weights calculated after fetch
- Both components receive same data
- No duplicate API calls

---

## Task 5: Update PortfolioManager to use server positions
**References:** REQ-3 (Tracker integration), Design Section 4
**Description:** Update PortfolioManager component to derive tracker data from server positions instead of localStorage.

**Implementation:**
- File: `frontend/components/PortfolioManager.tsx`
- Accept `positions` prop from parent
- Convert positions to tracker format:
  - id = position.code
  - name = position.name
  - ticker = position.code
  - weight = parsed current_weight_pct
  - entryPrice = parsed avg_price
  - entryDate = extracted from updated_at
- Use converted tracker data for visualization
- Keep localStorage read for backward compatibility (read-only)
- Remove localStorage write operations

**Acceptance Criteria:**
- Component accepts positions prop
- Converts positions to tracker format correctly
- Visualization displays server position data
- Changes to positions reflect in tracker immediately
- No localStorage writes (read-only for legacy support)
- Backward compatible with existing tracker format

---

## Task 6: Build verification
**References:** REQ-7 (Build verification)
**Description:** Verify that all changes build successfully without errors.

**Implementation:**
- Run `npm run build` command
- Check for TypeScript errors
- Check for ESLint warnings
- Verify all pages generate successfully

**Acceptance Criteria:**
- Build completes successfully
- Zero TypeScript errors
- Zero ESLint errors
- All pages generated
- No build warnings

---

## Task 7: Manual testing
**References:** REQ-8 (Manual testing)
**Description:** Perform manual testing to verify all functionality works as expected.

**Test Scenarios:**

**Scenario 1: Add positions and verify weight calculation**
- Add LG전자 066570 (평단가: 100000, 수량: 10)
- Verify weight is calculated automatically
- Add SK하이닉스 000660 (평단가: 1900000, 수량: 1)
- Verify both weights are calculated correctly
- Verify weights sum to approximately 100%

**Scenario 2: Delete position**
- Delete one of the added positions
- Verify HTTP 405 error does not occur
- Verify remaining position weight recalculates to 100%
- Refresh page
- Verify deletion persisted to server

**Scenario 3: Tracker synchronization**
- Add a new position
- Verify PortfolioManager tracker shows the new position
- Edit a position
- Verify tracker updates immediately
- Delete a position
- Verify tracker removes the position

**Scenario 4: Error handling**
- Try to add position with empty code → see validation error
- Try to add position with quantity = 0 → see validation error
- Try to add position with negative avg_price → see validation error
- Verify all errors display in Korean
- Verify no crashes occur

**Scenario 5: UI verification**
- Verify summary cards are removed
- Verify warnings box is removed
- Verify page starts with position table
- Verify form does not require manual weight input
- Verify calculated weights display in table

**Acceptance Criteria:**
- All test scenarios pass
- No HTTP 405 errors
- Weights calculate correctly
- Tracker syncs with positions
- Validation works correctly
- UI changes are visible
- No crashes or errors
