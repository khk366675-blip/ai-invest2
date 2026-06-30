/**
 * AI Price Scenario Response Mapping
 * 
 * Maps backend AI suggestion response to PriceScenarioDraft format.
 * Uses existing schema fields only - no new fields created.
 */

import type { PriceScenarioDraft } from './priceScenarioTypes'
import { roundKoreanPrice } from './priceScenarioAutoDraft'

/**
 * Backend AI response structure (actual from backend)
 */
export interface AiPriceScenarioResponse {
  status: 'ok' | 'error' | 'unavailable' | 'confirm_required'
  message?: string
  suggestion?: {
    code?: string
    name?: string
    ai_scenario?: {
      entry_prices?: Array<{ 
        label?: string
        price: number
        price_range_low?: number
        price_range_high?: number
        basis?: string
        adjustment_type?: string
        confidence?: string
        note?: string
      }>
      target_prices?: Array<{ 
        label?: string
        price: number
        price_range_low?: number
        price_range_high?: number
        basis?: string
        adjustment_type?: string
        confidence?: string
        note?: string
      }>
      stop_loss?: { 
        price: number
        risk_warning_price?: number
        basis?: string
        adjustment_type?: string
        confidence?: string
        note?: string
      }
      market_phase?: string
      risk_level?: string
      positioning_note?: string
      invalidation_conditions?: string[] | string
      adjustment_summary?: string
      event_impact_note?: string
      event_sensitive_conditions?: string[] | string
      data_limitations?: string[] | string
    }

    model?: string
    estimated_cost_usd?: number
    generated_at?: string
  }
  warnings?: string[]
  estimated_cost_usd?: number
  model?: string
  saved?: boolean
}

/**
 * Extracts AI scenario from response (handles nested structure)
 */
function extractAiScenario(response: AiPriceScenarioResponse): any | null {
  if (!response.suggestion) return null
  return response.suggestion.ai_scenario || null
}

/**
 * Validates that a value is a positive number
 */
function isValidPrice(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

/**
 * Safely extracts price from array at index
 */
function extractPrice(prices: Array<{ price: number }> | undefined, index: number): number | null {
  const item = prices?.[index]
  if (!item) return null
  return isValidPrice(item.price) ? item.price : null
}

const BREAKOUT_KEYWORDS = ['돌파', '확인', '반등', '상단 기준']

interface AiEntry {
  label?: string
  price: number
  price_range_low?: number
  price_range_high?: number
  basis?: string
  adjustment_type?: string
  confidence?: string
  note?: string
}

/**
 * Splits AI entries into general entries (<= current_price) and breakout/confirmation
 * levels (> current_price OR adjustment_type === 'breakout_confirmation' OR label contains
 * 돌파/확인/반등/상단 기준).
 *
 * If currentPrice is null/undefined, all entries are treated as general entries (no
 * normalization is applied — preserves existing behavior when current price is unavailable).
 */
function splitEntriesByCurrentPrice(
  entries: AiEntry[] | undefined,
  currentPrice: number | null | undefined,
): { general: AiEntry[]; breakout: AiEntry[]; reclassifiedAny: boolean } {
  if (!entries || entries.length === 0) {
    return { general: [], breakout: [], reclassifiedAny: false }
  }

  const general: AiEntry[] = []
  const breakout: AiEntry[] = []
  let reclassifiedAny = false

  for (const entry of entries) {
    if (!isValidPrice(entry.price)) {
      general.push(entry)
      continue
    }
    const adjustment = (entry.adjustment_type || '').toLowerCase()
    const label = entry.label || ''
    const labelIsBreakout = BREAKOUT_KEYWORDS.some((k) => label.includes(k))
    const explicitBreakout = adjustment === 'breakout_confirmation' || labelIsBreakout

    if (explicitBreakout) {
      breakout.push(entry)
      continue
    }

    if (isValidPrice(currentPrice) && entry.price > (currentPrice as number)) {
      breakout.push(entry)
      reclassifiedAny = true
      continue
    }

    general.push(entry)
  }

  return { general, breakout, reclassifiedAny }
}

function formatBreakoutNote(breakout: AiEntry[]): string {
  if (breakout.length === 0) return ''
  const parts = breakout.map((b) => {
    const labelOrBasis = b.label || b.basis || '돌파/반등 확인선'
    const priceStr = new Intl.NumberFormat('ko-KR').format(b.price) + '원'
    return `${labelOrBasis}: ${priceStr}`
  })
  return `돌파/반등 확인선(현재가 위, 일반 매수 진입가 아님) — ${parts.join(' · ')}`
}

/**
 * Concatenates non-empty strings with separator
 */
function concatenateNotes(...notes: (string | string[] | undefined)[]): string {
  const parts: string[] = []
  for (const note of notes) {
    if (!note) continue
    if (Array.isArray(note)) {
      parts.push(...note.filter((n) => n && n.trim().length > 0))
    } else if (typeof note === 'string' && note.trim().length > 0) {
      parts.push(note)
    }
  }
  return parts.join('\n\n')
}

/**
 * Maps AI response to PriceScenarioDraft format
 *
 * Applies PRICE-SCENARIO-FIX-001 entry normalization when currentPrice is provided:
 * AI entries with price > currentPrice (and not marked as breakout_confirmation) are
 * moved out of entry_price_1/2/3 and into the technical_note as 돌파/반등 확인선.
 *
 * @param code - Stock code (6 digits)
 * @param name - Stock name
 * @param aiResponse - Backend AI response
 * @param currentPrice - Current market price (optional). If provided, normalization is applied.
 * @returns PriceScenarioDraft or null if mapping fails
 */
export function mapAiResponseToDraft(
  code: string,
  name: string,
  aiResponse: AiPriceScenarioResponse,
  currentPrice?: number | null
): PriceScenarioDraft | null {
  // Validate response status
  if (aiResponse.status !== 'ok') {
    console.warn('[AI Mapping] Response status is not ok:', aiResponse.status, aiResponse)
    return null
  }

  // Extract AI scenario
  const aiScenario = extractAiScenario(aiResponse)
  if (!aiScenario) {
    console.warn('[AI Mapping] AI scenario not found in response. Full response:', JSON.stringify(aiResponse, null, 2))
    return null
  }

  console.log('[AI Mapping] Successfully extracted AI scenario:', {
    hasEntryPrices: !!aiScenario.entry_prices,
    hasTargetPrices: !!aiScenario.target_prices,
    hasStopLoss: !!aiScenario.stop_loss,
    marketPhase: aiScenario.market_phase,
    currentPriceProvided: isValidPrice(currentPrice),
  })

  const now = new Date().toISOString()

  // PRICE-SCENARIO-FIX-001: Split entries into general (<= current_price) and breakout
  const { general: generalEntries, breakout: breakoutEntries, reclassifiedAny } =
    splitEntriesByCurrentPrice(aiScenario.entry_prices, currentPrice)

  // PRICE-SCENARIO-FIX-001 fallback: if normalization left no eligible general entries
  // (e.g. AI returned every entry above current_price), synthesize a current_price-based
  // fallback so the user never sees an empty entry field. Without this, low-price stocks
  // where AI echoes MA20/MA60 anchors above current_price would produce a draft with no
  // 매수 관심가 at all.
  let fallbackApplied = false
  if (generalEntries.length === 0 && isValidPrice(currentPrice)) {
    const baseCp = currentPrice as number
    const candidateFallbacks = [baseCp, baseCp * 0.97, baseCp * 0.94]
      .map(roundKoreanPrice)
      .filter((value): value is number => isValidPrice(value))

    const seen = new Set<number>()
    for (const price of candidateFallbacks) {
      if (seen.has(price)) continue
      seen.add(price)
      generalEntries.push({
        price,
        label:
          generalEntries.length === 0
            ? '1차 관심가 (현재가 보정)'
            : `${generalEntries.length + 1}차 관심가 (현재가 보정)`,
        basis: 'current_price_adjusted',
        adjustment_type: 'current_price_adjusted',
        note:
          'AI가 제시한 진입가가 모두 현재가보다 높아 현재가 기준으로 보정한 진입가입니다. ' +
          '직접 검토하여 추가 하락 리스크 확인 후 비중을 조정하세요.',
      })
    }
    fallbackApplied = generalEntries.length > 0
  }

  // Extract entry prices from general entries only (분할매수 진입가)
  const entry1 = extractPrice(generalEntries, 0)
  const entry2 = extractPrice(generalEntries, 1)
  const entry3 = extractPrice(generalEntries, 2)

  // Extract target prices (목표가)
  const target1 = extractPrice(aiScenario.target_prices, 0)
  const target2 = extractPrice(aiScenario.target_prices, 1)
  const target3 = extractPrice(aiScenario.target_prices, 2)

  // Extract stop loss (손절가)
  const stopLoss = aiScenario.stop_loss?.price
  const validStopLoss = isValidPrice(stopLoss) ? stopLoss : null

  // Legacy compatibility fields
  // buy_zone_low: 3rd entry (most conservative)
  // buy_zone_high: 1st entry (most aggressive)
  // target_price: 2nd target (middle target)
  const buyZoneLow = entry3
  const buyZoneHigh = entry1
  const targetPrice = target2

  // Use today's date as analysis_date (AI doesn't provide this field)
  const analysisDate = new Date().toISOString().split('T')[0]

  // Build normalization note for scenario/technical fields
  const breakoutNote = formatBreakoutNote(breakoutEntries)
  const normalizationNote = fallbackApplied
    ? 'AI가 제시한 모든 진입가가 현재가보다 높아 현재가 기준으로 보정된 진입가를 사용했습니다. ' +
      '원래 AI 제시 가격들은 돌파/반등 확인선으로 분리되었습니다. 직접 검토 후 수정하세요.'
    : reclassifiedAny
      ? '일부 AI 제시 가격이 현재가보다 높아 일반 매수 진입가에서 제외되고 돌파/반등 확인선으로 재분류되었습니다.'
      : ''

  // Concatenate notes into existing memo fields
  const scenarioNote = concatenateNotes(
    aiScenario.positioning_note,
    aiScenario.adjustment_summary,
    aiScenario.event_impact_note ? `[이벤트 영향 참고]\n${aiScenario.event_impact_note}` : undefined,
    normalizationNote,
    aiScenario.data_limitations
  )

  const eventConditionsFormatted = aiScenario.event_sensitive_conditions && aiScenario.event_sensitive_conditions.length > 0
    ? `[주요 이벤트 변수]\n- ${(Array.isArray(aiScenario.event_sensitive_conditions) ? aiScenario.event_sensitive_conditions : [aiScenario.event_sensitive_conditions]).join('\n- ')}`
    : undefined

  const riskManagementNote = concatenateNotes(
    aiScenario.invalidation_conditions,
    eventConditionsFormatted
  ) || ''


  // Technical note from stop loss note + breakout note
  const technicalNote = concatenateNotes(
    aiScenario.stop_loss?.note,
    breakoutNote
  )

  // Build draft
  const draft: PriceScenarioDraft = {
    code,
    name,
    analysis_date: analysisDate,
    
    // Entry prices (분할매수)
    entry_price_1: entry1,
    entry_price_2: entry2,
    entry_price_3: entry3,
    
    // Target prices (목표가)
    target_price_1: target1,
    target_price_2: target2,
    target_price_3: target3,
    
    // Stop loss (손절가)
    stop_loss: validStopLoss,
    
    // Legacy compatibility
    buy_zone_low: buyZoneLow,
    buy_zone_high: buyZoneHigh,
    target_price: targetPrice,
    
    // Market phase
    market_phase: aiScenario.market_phase || '',
    
    // Auto-draft metadata
    auto_draft_used: true,
    auto_draft_generated_at: now,
    auto_draft_basis: `AI 제안 (${aiResponse.suggestion?.model || aiResponse.model || 'Claude Sonnet'} 기반)\n생성 시각: ${now}`,
    
    // Notes (concatenated from AI response)
    scenario_note: scenarioNote,
    risk_management_note: riskManagementNote,
    technical_note: technicalNote,
    current_price_note: '',
  }

  console.log('[AI Mapping] Successfully created draft:', {
    code: draft.code,
    hasEntry1: !!draft.entry_price_1,
    hasTarget1: !!draft.target_price_1,
    hasStopLoss: !!draft.stop_loss,
    breakoutLevelCount: breakoutEntries.length,
    reclassifiedAny,
  })

  return draft
}

/**
 * Extracts user-friendly error message from AI response
 */
export function extractAiErrorMessage(aiResponse: AiPriceScenarioResponse): string {
  switch (aiResponse.status) {
    case 'confirm_required':
      return '확인 필요 - 다시 시도해주세요'
    
    case 'unavailable':
      return 'AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다.'
    
    case 'error':
      return aiResponse.message || 'AI 제안 생성 중 오류가 발생했습니다'
    
    default:
      return 'AI 응답을 폼에 반영하지 못했습니다. 응답 형식을 확인하세요.'
  }
}

/**
 * Validates AI response structure
 */
export function isValidAiResponse(response: unknown): response is AiPriceScenarioResponse {
  if (!response || typeof response !== 'object') {
    console.warn('AI response is not an object:', response)
    return false
  }
  
  const r = response as Partial<AiPriceScenarioResponse>
  
  // Must have status field
  if (!r.status || typeof r.status !== 'string') {
    console.warn('AI response missing status field:', r)
    return false
  }
  
  // If status is ok, must have suggestion with ai_scenario
  if (r.status === 'ok') {
    if (!r.suggestion) {
      console.warn('AI response status=ok but missing suggestion:', r)
      return false
    }
    if (!r.suggestion.ai_scenario) {
      console.warn('AI response status=ok but missing ai_scenario:', r.suggestion)
      return false
    }
  }
  
  return true
}
