/**
 * Portfolio data normalization and error formatting helpers
 * 
 * Purpose: Prevent runtime crashes from unexpected API responses
 * - Normalize array responses from various backend formats
 * - Format API errors (FastAPI/Pydantic validation errors) to user-friendly strings
 * - Provide type-safe data access
 */

// ── Types ──────────────────────────────────────────────────────────────────

export interface PortfolioPosition {
  code: string
  name: string
  status: string
  current_weight_pct: string
  target_weight_pct: string
  avg_price?: string
  quantity?: string
  current_price?: string
  market_value?: string
  memo?: string
  updated_at: string
  // Legacy fields (backward compatibility)
  ticker?: string
  asset_type?: string
  sector?: string
  theme?: string
  conviction?: string
  risk_level?: string
  liquidity?: string
  currency?: string
  entry_reason?: string
  exit_trigger?: string
}

export interface PortfolioSummary {
  total_weight_pct: number
  cash_weight_pct: number
  position_count: number
  candidate_count: number
  risk_level: 'low' | 'medium' | 'high' | 'unknown'
  new_buy_allowed: boolean
}

export interface PortfolioAnalysis {
  generated_at: string | null
  market_regime: string
  summary: PortfolioSummary
  warnings: Array<{
    type: string
    severity: 'low' | 'medium' | 'high'
    message: string
  }>
  recommended_actions: Array<{
    code: string
    name: string
    action: string
    suggested_weight_pct: number
    reason: string
  }>
  risk_clusters: Array<{
    cluster_type: string
    name: string
    weight_pct: number
    severity: 'low' | 'medium' | 'high'
    members: string[]
  }>
  scenarios: Array<{
    name: string
    trigger: string
    actions: string[]
  }>
}

// ── Normalization Helpers ──────────────────────────────────────────────────

/**
 * Normalize positions response to array
 * 
 * Handles:
 * - Plain array: Position[]
 * - Object with items: { items: Position[] }
 * - Object with positions: { positions: Position[] }
 * - Object with data: { data: Position[] }
 * - null/undefined: []
 * - Invalid types: []
 */
export function normalizePositions(input: unknown): PortfolioPosition[] {
  // Plain array
  if (Array.isArray(input)) {
    return input as PortfolioPosition[]
  }

  // Object with nested array
  if (input && typeof input === 'object') {
    const obj = input as Record<string, unknown>
    
    if (Array.isArray(obj.items)) {
      return obj.items as PortfolioPosition[]
    }
    
    if (Array.isArray(obj.positions)) {
      return obj.positions as PortfolioPosition[]
    }
    
    if (Array.isArray(obj.data)) {
      return obj.data as PortfolioPosition[]
    }
  }

  // Fallback: empty array
  return []
}

/**
 * Normalize array field from any response
 * 
 * Generic helper for any array field (warnings, actions, clusters, etc.)
 */
export function normalizeArray<T = unknown>(input: unknown): T[] {
  if (Array.isArray(input)) {
    return input as T[]
  }
  return []
}

/**
 * Safely get nested object property
 * 
 * Returns null if path doesn't exist or value is not an object
 */
export function safeGetObject<T = Record<string, unknown>>(
  obj: unknown,
  key: string
): T | null {
  if (!obj || typeof obj !== 'object') {
    return null
  }
  const value = (obj as Record<string, unknown>)[key]
  if (!value || typeof value !== 'object') {
    return null
  }
  return value as T
}

// ── Error Formatting ───────────────────────────────────────────────────────

/**
 * Format API error to user-friendly string
 * 
 * Handles:
 * - String errors
 * - Error objects
 * - FastAPI/Pydantic validation errors (422)
 * - Nested error structures
 * - Unknown error types
 */
export function formatApiError(error: unknown): string {
  // Null/undefined
  if (!error) {
    return '알 수 없는 오류가 발생했습니다.'
  }

  // Already a string
  if (typeof error === 'string') {
    return error
  }

  // Error instance
  if (error instanceof Error) {
    return error.message
  }

  // Object with error fields
  if (typeof error === 'object') {
    const obj = error as Record<string, unknown>

    // Direct message field
    if (typeof obj.message === 'string') {
      return obj.message
    }

    // Direct error field
    if (typeof obj.error === 'string') {
      return obj.error
    }

    // FastAPI/Pydantic validation error array
    // Format: { detail: [{ loc: ["body", "field"], msg: "...", type: "..." }] }
    if (Array.isArray(obj.detail)) {
      const messages = obj.detail
        .map((d: unknown) => {
          // String detail item
          if (typeof d === 'string') {
            return d
          }

          // Object detail item with msg
          if (d && typeof d === 'object') {
            const detail = d as Record<string, unknown>
            
            if (typeof detail.msg === 'string') {
              // Include location if available
              if (Array.isArray(detail.loc) && detail.loc.length > 0) {
                const loc = detail.loc
                  .filter(l => typeof l === 'string' || typeof l === 'number')
                  .join('.')
                return loc ? `${loc}: ${detail.msg}` : detail.msg
              }
              return detail.msg
            }
          }

          // Fallback: stringify
          try {
            return JSON.stringify(d)
          } catch {
            return '알 수 없는 상세 오류'
          }
        })
        .filter(Boolean)

      if (messages.length > 0) {
        return messages.join('\n')
      }
    }

    // String detail field
    if (typeof obj.detail === 'string') {
      return obj.detail
    }

    // Nested detail object
    if (obj.detail && typeof obj.detail === 'object') {
      return formatApiError(obj.detail)
    }

    // Fallback: stringify entire object
    try {
      return JSON.stringify(obj)
    } catch {
      return '오류 내용을 표시할 수 없습니다.'
    }
  }

  // Last resort: convert to string
  return String(error)
}

/**
 * Format fetch error to user-friendly string
 * 
 * Handles network errors, timeouts, etc.
 */
export function formatFetchError(error: unknown): string {
  if (error instanceof TypeError) {
    return '네트워크 오류 - 서버에 연결할 수 없습니다.'
  }
  
  if (error instanceof Error) {
    if (error.message.includes('fetch')) {
      return '네트워크 오류 - 다시 시도해주세요.'
    }
    return error.message
  }

  return formatApiError(error)
}

// ── Validation Helpers ─────────────────────────────────────────────────────

/**
 * Validate position form data before API call
 * 
 * Returns error message if invalid, null if valid
 */
export function validatePositionForm(form: {
  code?: string
  name?: string
  current_weight_pct?: string | number
  target_weight_pct?: string | number
  avg_price?: string | number
  quantity?: string | number
  market_value?: string | number
}): string | null {
  // Code is required
  const code = String(form.code || '').trim()
  if (!code) {
    return '종목코드는 필수입니다.'
  }

  // Code must be 6 digits or special codes (KRW, etc.)
  if (code !== 'KRW' && code !== 'CASH') {
    if (!/^\d{6}$/.test(code)) {
      return '종목코드는 6자리 숫자여야 합니다. (예: 005930)'
    }
  }

  // Name is recommended but not required
  const name = String(form.name || '').trim()
  if (!name) {
    // Warning only, not blocking
    console.warn('[Portfolio] Position name is empty')
  }

  // Validate numeric fields if provided
  const numericFields = [
    { key: 'current_weight_pct', label: '현재 비중', min: 0, max: 100 },
    { key: 'target_weight_pct', label: '목표 비중', min: 0, max: 100 },
    { key: 'avg_price', label: '평균단가', min: 0 },
    { key: 'quantity', label: '수량', min: 0, integer: true },
    { key: 'market_value', label: '시장가치', min: 0 },
  ]

  for (const field of numericFields) {
    const value = form[field.key as keyof typeof form]
    if (value === undefined || value === null || value === '') {
      continue // Optional field
    }

    const num = typeof value === 'number' ? value : parseFloat(String(value))
    
    if (isNaN(num)) {
      return `${field.label}은(는) 숫자여야 합니다.`
    }

    if (field.integer && !Number.isInteger(num)) {
      return `${field.label}은(는) 정수여야 합니다.`
    }

    if (field.min !== undefined && num < field.min) {
      return `${field.label}은(는) ${field.min} 이상이어야 합니다.`
    }

    if (field.max !== undefined && num > field.max) {
      return `${field.label}은(는) ${field.max} 이하여야 합니다.`
    }
  }

  return null // Valid
}

/**
 * Normalize code to 6 digits with leading zeros
 */
export function normalizeCode(code: string): string {
  const trimmed = code.trim()
  
  // Special codes
  if (trimmed === 'KRW' || trimmed === 'CASH') {
    return trimmed
  }

  // Numeric code - pad to 6 digits
  if (/^\d+$/.test(trimmed)) {
    return trimmed.padStart(6, '0')
  }

  return trimmed
}

// ── Safe Rendering Helpers ─────────────────────────────────────────────────

/**
 * Safely render value as string (prevent "Objects are not valid as a React child")
 * 
 * Use this for any value that might be an object but needs to be displayed as text
 */
export function safeRenderValue(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }

  if (typeof value === 'string') {
    return value
  }

  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value)
  }

  if (typeof value === 'object') {
    try {
      return JSON.stringify(value)
    } catch {
      return '[Object]'
    }
  }

  return String(value)
}

/**
 * Safely render error message (never render raw object)
 */
export function safeRenderError(error: unknown): string {
  return formatApiError(error)
}

// ── Weight Calculation ─────────────────────────────────────────────────────

/**
 * Calculate position weights based on price and quantity
 * 
 * Algorithm:
 * - market_value = current_price × quantity (or avg_price × quantity if current_price missing)
 * - total_market_value = sum of all market_values
 * - current_weight_pct = (market_value / total_market_value) × 100
 * 
 * Edge cases:
 * - Zero total: All weights = 0
 * - Missing current_price: Use avg_price
 * - Missing avg_price or quantity: Weight = 0
 * - Non-numeric values: Treat as 0
 */
export function calculatePositionWeights(
  positions: PortfolioPosition[]
): PortfolioPosition[] {
  // Calculate total market value
  let totalMarketValue = 0
  const marketValues: number[] = []

  for (const position of positions) {
    // Parse numeric values safely
    const quantity = parseFloat(String(position.quantity || '0'))
    const avgPrice = parseFloat(String(position.avg_price || '0'))
    const currentPrice = parseFloat(String(position.current_price || '0'))

    // Skip if any value is NaN or Infinity
    if (!isFinite(quantity) || !isFinite(avgPrice)) {
      marketValues.push(0)
      continue
    }

    // Calculate market value: use current_price if available, otherwise avg_price
    const priceToUse = isFinite(currentPrice) && currentPrice > 0 ? currentPrice : avgPrice
    const marketValue = priceToUse * quantity

    // Skip if market value is not finite
    if (!isFinite(marketValue)) {
      marketValues.push(0)
      continue
    }

    marketValues.push(marketValue)
    totalMarketValue += marketValue
  }

  // Calculate weight for each position
  return positions.map((position, index) => {
    const marketValue = marketValues[index]
    const weight = totalMarketValue > 0 ? (marketValue / totalMarketValue) * 100 : 0

    return {
      ...position,
      current_weight_pct: weight.toFixed(1),
      market_value: marketValue.toFixed(0),
    }
  })
}

/**
 * Validate position input form data before API call
 * 
 * Returns error message if invalid, null if valid
 * 
 * Validation rules:
 * - code and name are non-empty
 * - quantity > 0
 * - avg_price > 0
 * - current_price >= 0 if provided
 */
export function validatePositionInput(form: {
  code?: string
  name?: string
  quantity?: string | number
  avg_price?: string | number
  current_price?: string | number
  average_price?: string | number  // Field name compatibility
  shares?: string | number         // Field name compatibility
}): string | null {
  // Code is required
  const code = String(form.code || '').trim()
  if (!code) {
    return '종목코드는 필수입니다.'
  }

  // Name is required
  const name = String(form.name || '').trim()
  if (!name) {
    return '종목명은 필수입니다.'
  }

  // Quantity validation (support both 'quantity' and 'shares' field names)
  const quantityValue = form.quantity !== undefined ? form.quantity : form.shares
  if (quantityValue === undefined || quantityValue === null || quantityValue === '') {
    return '수량은 필수입니다.'
  }

  const quantity = typeof quantityValue === 'number' ? quantityValue : parseFloat(String(quantityValue))
  if (isNaN(quantity) || !isFinite(quantity)) {
    return '수량은 유효한 숫자여야 합니다.'
  }

  if (quantity <= 0) {
    return '수량은 0보다 커야 합니다.'
  }

  // Average price validation (support both 'avg_price' and 'average_price' field names)
  const avgPriceValue = form.avg_price !== undefined ? form.avg_price : form.average_price
  if (avgPriceValue === undefined || avgPriceValue === null || avgPriceValue === '') {
    return '평단가는 필수입니다.'
  }

  const avgPrice = typeof avgPriceValue === 'number' ? avgPriceValue : parseFloat(String(avgPriceValue))
  if (isNaN(avgPrice) || !isFinite(avgPrice)) {
    return '평단가는 유효한 숫자여야 합니다.'
  }

  if (avgPrice <= 0) {
    return '평단가는 0보다 커야 합니다.'
  }

  // Current price validation (optional)
  if (form.current_price !== undefined && form.current_price !== null && form.current_price !== '') {
    const currentPrice = typeof form.current_price === 'number' 
      ? form.current_price 
      : parseFloat(String(form.current_price))
    
    if (isNaN(currentPrice) || !isFinite(currentPrice)) {
      return '현재가는 유효한 숫자여야 합니다.'
    }

    if (currentPrice < 0) {
      return '현재가는 0 이상이어야 합니다.'
    }
  }

  return null // Valid
}
