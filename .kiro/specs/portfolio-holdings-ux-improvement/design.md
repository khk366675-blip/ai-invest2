# Design Document: Portfolio Holdings UX Improvement

## Overview

This design implements improvements to the Portfolio Holdings UX by fixing the DELETE functionality, adding automatic weight calculation, integrating visualization tracker with server data, and simplifying the UI. The implementation focuses on making the portfolio management practically usable without requiring manual weight calculations.

**Key Changes:**
- Add DELETE method to frontend API route (backend already exists)
- Implement automatic weight calculation based on price × quantity
- Derive visualization tracker from server positions (single source of truth)
- Remove summary cards and warnings box from UI
- Update form to use price/quantity instead of manual weight input

## Architecture

### Current Structure

```
/portfolio page
├── PortfolioHoldings (server-backed, portfolio_positions.csv)
│   ├── Position table with edit/delete buttons
│   ├── Summary cards (TO BE REMOVED)
│   ├── Warnings box (TO BE REMOVED)
│   └── Add/Edit modal
├── PortfolioManager (legacy client-side, localStorage)
└── PortfolioReport (trigger)
```

### Data Flow

```
User Action → Frontend Component → Frontend API Route → Backend API → portfolio_positions.csv
                                                                              ↓
                                                                    Weight Calculation
                                                                              ↓
                                                                    Visualization Tracker
```

### Backend API (Already Exists)

| Method | Endpoint | Status |
|--------|----------|--------|
| GET | `/portfolio/positions` | ✅ Exists |
| GET | `/portfolio/positions/{code}` | ✅ Exists |
| POST | `/portfolio/positions` | ✅ Exists |
| PUT | `/portfolio/positions/{code}` | ✅ Exists |
| DELETE | `/portfolio/positions/{code}` | ✅ Exists |

### Frontend API Routes

| Method | Route | Status |
|--------|-------|--------|
| GET | `/api/portfolio/positions/[code]` | ✅ Exists |
| DELETE | `/api/portfolio/positions/[code]` | ❌ Missing (TO BE ADDED) |

## Components and Interfaces

### 1. Frontend API Route: DELETE Method

**File:** `frontend/app/api/portfolio/positions/[code]/route.ts`

**Implementation:**
```typescript
export async function DELETE(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const code = params.code
    const res = await fetch(`${BACKEND_URL}/portfolio/positions/${code}`, {
      method: 'DELETE',
      headers: backendHeaders(),
    })
    const data = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch (error) {
    return NextResponse.json(
      { ok: false, error: String(error) },
      { status: 500 }
    )
  }
}
```

**Error Handling:**
- HTTP 404: Position not found
- HTTP 500: Server error
- Network error: Connection failed
- All errors formatted using `formatApiError()` helper

### 2. Weight Calculation Helper

**File:** `frontend/lib/portfolioHelpers.ts`

**Function:** `calculatePositionWeights(positions: Position[]): Position[]`

**Algorithm:**
```typescript
For each position:
  cost_amount = avg_price × quantity
  market_value = current_price ? (current_price × quantity) : cost_amount

total_market_value = sum(all positions' market_value)

For each position:
  current_weight = (market_value / total_market_value) × 100
```

**Edge Cases:**
- Zero total: All weights = 0
- Missing current_price: Use avg_price
- Missing avg_price or quantity: Weight = 0
- Non-numeric values: Treat as 0

**Implementation:**
```typescript
export function calculatePositionWeights(positions: Position[]): Position[] {
  // Calculate total market value
  const total = positions.reduce((sum, p) => {
    const qty = parseFloat(p.quantity || '0')
    const avgPrice = parseFloat(p.avg_price || '0')
    const currentPrice = parseFloat(p.current_price || '0')
    const marketValue = currentPrice > 0 ? currentPrice * qty : avgPrice * qty
    return sum + marketValue
  }, 0)
  
  // Calculate weight for each position
  return positions.map(p => {
    const qty = parseFloat(p.quantity || '0')
    const avgPrice = parseFloat(p.avg_price || '0')
    const currentPrice = parseFloat(p.current_price || '0')
    const marketValue = currentPrice > 0 ? currentPrice * qty : avgPrice * qty
    const weight = total > 0 ? (marketValue / total) * 100 : 0
    
    return {
      ...p,
      current_weight_pct: weight.toFixed(1)
    }
  })
}
```

### 3. PortfolioHoldings Component Updates

**File:** `frontend/components/PortfolioHoldings.tsx`

**Changes:**

1. **Remove UI Elements:**
   - Summary cards section (lines ~200-220)
   - "신규 검토 여지는 …" text (line ~225)
   - Warnings box (lines ~230-250)

2. **Update Form:**
   - Remove `current_weight_pct` input field (or make read-only)
   - Keep `target_weight_pct` as optional
   - Add `current_price` field (optional)
   - Display calculated weight in form preview

3. **Add Weight Calculation:**
   - Call `calculatePositionWeights()` after fetching positions
   - Recalculate after add/edit/delete operations
   - Display calculated weight in table (read-only)

4. **Update handleDelete:**
   - Already calls DELETE endpoint
   - Error handling already uses `formatApiError()`
   - Refetch positions after successful delete

### 4. Visualization Tracker Integration

**File:** `frontend/app/portfolio/page.tsx`

**Approach:** Derive tracker from server positions (Approach 1 - Recommended)

**Implementation:**
```typescript
export default function PortfolioPage() {
  const [positions, setPositions] = useState<Position[]>([])
  
  useEffect(() => {
    fetch('/api/portfolio/positions')
      .then(res => res.json())
      .then(data => {
        const positionsArray = normalizePositions(data)
        const withWeights = calculatePositionWeights(positionsArray)
        setPositions(withWeights)
      })
  }, [])
  
  return (
    <>
      <PortfolioHoldings 
        positions={positions} 
        onUpdate={setPositions} 
      />
      <PortfolioManager positions={positions} />
    </>
  )
}
```

**File:** `frontend/components/PortfolioManager.tsx`

**Changes:**
```typescript
export default function PortfolioManager({ 
  positions 
}: { 
  positions: Position[] 
}) {
  // Convert positions to tracker format
  const trackerStocks = positions.map(p => ({
    id: p.code,
    name: p.name,
    ticker: p.code,
    weight: parseFloat(p.current_weight_pct || '0'),
    entryPrice: parseFloat(p.avg_price || '0'),
    entryDate: p.updated_at?.slice(0, 10),
  }))
  
  // Use trackerStocks instead of localStorage
  // Keep localStorage for backward compatibility (read-only)
}
```

## Data Models

### Position (P-1 Schema)

```typescript
interface Position {
  code: string              // 6-digit stock code (normalized)
  name: string              // Stock name
  status: string            // holding | watch | candidate | excluded | cash | unknown
  current_weight_pct: string // Calculated automatically
  target_weight_pct: string  // User input (optional)
  avg_price?: string        // Average purchase price
  quantity?: string         // Number of shares
  current_price?: string    // Current market price (optional)
  market_value?: string     // Calculated: price × quantity
  memo?: string             // User notes
  updated_at: string        // ISO timestamp
}
```

### Tracker Stock Format

```typescript
interface TrackerStock {
  id: string           // Same as position.code
  name: string         // Same as position.name
  ticker: string       // Same as position.code
  weight: number       // Parsed from current_weight_pct
  entryPrice: number   // Parsed from avg_price
  entryDate?: string   // Extracted from updated_at
}
```

## Error Handling

### Validation Rules

**Pre-API Validation:**
```typescript
function validatePositionInput(form: PositionForm): string | null {
  if (!form.code?.trim()) return '종목코드는 필수입니다'
  if (!form.name?.trim()) return '종목명은 필수입니다'
  
  const qty = parseFloat(form.quantity || '0')
  if (qty <= 0) return '수량은 0보다 커야 합니다'
  
  const avgPrice = parseFloat(form.avg_price || '0')
  if (avgPrice <= 0) return '평단가는 0보다 커야 합니다'
  
  const currentPrice = parseFloat(form.current_price || '0')
  if (form.current_price && currentPrice < 0) {
    return '현재가는 0 이상이어야 합니다'
  }
  
  return null
}
```

### Error Display

**Error Types:**
- Validation errors: Display in form (red text)
- API errors: Display using `formatApiError()` helper
- Network errors: Display using `formatFetchError()` helper
- Object errors: Use `safeRenderError()` to prevent JSX crashes

**Error Messages (Korean):**
- DELETE 405: "삭제 기능 오류"
- Network failure: "서버 연결 실패"
- Validation: Field-specific messages
- Unknown: "알 수 없는 오류가 발생했습니다"

## Testing Strategy

### Build Verification

```bash
npm run build
```

**Expected:**
- ✅ Build completes successfully
- ✅ Zero TypeScript errors
- ✅ All pages generated
- ✅ No ESLint warnings

### Manual Test Scenarios

**Test 1: Add Positions**
1. Add LG전자 066570 (평단가: 100000, 수량: 10)
2. Verify weight is calculated automatically
3. Add SK하이닉스 000660 (평단가: 1900000, 수량: 1)
4. Verify both weights sum correctly

**Test 2: Delete Position**
1. Delete one position
2. Verify remaining weight recalculates to 100%
3. Refresh page
4. Verify deletion persisted

**Test 3: Tracker Sync**
1. Add/edit/delete positions
2. Verify PortfolioManager shows same data
3. Verify weights match

**Test 4: Error Handling**
1. Try invalid input → see validation error
2. Simulate backend down → see network error
3. Try delete non-existent → see 404 error
4. Verify no crashes

### Edge Cases

- Zero total value: All weights = 0
- Single position: Weight = 100%
- Missing current_price: Use avg_price
- Empty portfolio: No crash
- Malformed API response: Graceful fallback

## Implementation Order

1. **Add DELETE method to frontend API route** (fixes 405 error)
   - File: `frontend/app/api/portfolio/positions/[code]/route.ts`
   - Add DELETE function with error handling

2. **Add weight calculation helper**
   - File: `frontend/lib/portfolioHelpers.ts`
   - Add `calculatePositionWeights()` function
   - Add `validatePositionInput()` function

3. **Update PortfolioHoldings form**
   - Remove/hide `current_weight_pct` input
   - Add `current_price` input (optional)
   - Add validation before save
   - Display calculated weight

4. **Remove UI clutter**
   - Remove summary cards section
   - Remove "신규 검토 여지" text
   - Remove warnings box

5. **Lift positions state to page**
   - File: `frontend/app/portfolio/page.tsx`
   - Fetch positions at page level
   - Calculate weights after fetch
   - Pass to both PortfolioHoldings and PortfolioManager

6. **Update PortfolioManager**
   - Accept `positions` prop
   - Convert to tracker format
   - Remove localStorage write (keep read for backward compat)

7. **Test and verify**
   - Run `npm run build`
   - Manual test scenarios
   - Edge case verification

## File Modification Summary

| File | Purpose | Changes |
|------|---------|---------|
| `frontend/app/api/portfolio/positions/[code]/route.ts` | Add DELETE method | Add DELETE handler, proxy to backend |
| `frontend/lib/portfolioHelpers.ts` | Helper functions | Add `calculatePositionWeights()`, `validatePositionInput()` |
| `frontend/components/PortfolioHoldings.tsx` | Main component | Remove summary/warnings, update form, add weight calc |
| `frontend/app/portfolio/page.tsx` | Page layout | Lift positions state, pass to components |
| `frontend/components/PortfolioManager.tsx` | Tracker component | Accept positions prop, derive tracker data |

## Out of Scope

The following items are explicitly **not** included in this design:

- ❌ 분석 업데이트 버튼 작동 개선
- ❌ 포트폴리오 업데이트 버튼 작동 개선
- ❌ 포트폴리오 리스크 모델 개선
- ❌ 현금 비중 정확 계산
- ❌ 가격 시나리오 연결
- ❌ Risk 점수 연결
- ❌ 포지션 사이징 추천
- ❌ Firebase/Vercel 대응
- ❌ Backend DELETE endpoint (already exists)
- ❌ Backend weight calculation (done in frontend)
- ❌ New backend API endpoints
- ❌ Database schema changes
- ❌ Authentication/authorization changes

## Notes

- Backend DELETE endpoint already exists and works correctly
- Frontend DELETE route is the only missing piece for deletion
- Weight calculation is done client-side for immediate feedback
- Server positions (portfolio_positions.csv) remain source of truth
- Visualization tracker becomes a derived view, not a separate data store
- All error handling uses existing helper functions
- No breaking changes to existing API contracts
- Backward compatible with legacy position fields
