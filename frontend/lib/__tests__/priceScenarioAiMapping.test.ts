/**
 * Tests for AI Price Scenario Response Mapping
 */

import {
  mapAiResponseToDraft,
  extractAiErrorMessage,
  isValidAiResponse,
  type AiPriceScenarioResponse,
} from '../priceScenarioAiMapping'

describe('mapAiResponseToDraft', () => {
  const mockSuccessResponse: AiPriceScenarioResponse = {
    status: 'ok',
    suggestion: {
      code: '005930',
      name: '삼성전자',
      ai_scenario: {
        entry_prices: [
          { label: '1차 진입', price: 75000, note: '1차 진입' },
          { label: '2차 진입', price: 72000, note: '2차 진입' },
          { label: '3차 진입', price: 70000, note: '3차 진입' },
        ],
        target_prices: [
          { label: '1차 목표', price: 85000, note: '1차 목표' },
          { label: '2차 목표', price: 90000, note: '2차 목표' },
          { label: '3차 목표', price: 95000, note: '3차 목표' },
        ],
        stop_loss: { price: 65000, note: '손절가' },
        market_phase: '추세 진행 중 눌림목',
        positioning_note: '현재 MA20 지지 확인',
        adjustment_summary: '거래량 증가 시 비중 확대',
        invalidation_conditions: ['MA60 이탈 시 손절'],
        data_limitations: ['최근 3개월 데이터 기준'],
      },
      model: 'Claude Sonnet 4.5',
    },
  }

  it('should map complete AI response to draft', () => {
    const draft = mapAiResponseToDraft('005930', '삼성전자', mockSuccessResponse)

    expect(draft).not.toBeNull()
    expect(draft?.code).toBe('005930')
    expect(draft?.name).toBe('삼성전자')
    expect(draft?.analysis_date).toBeDefined()

    // Entry prices
    expect(draft?.entry_price_1).toBe(75000)
    expect(draft?.entry_price_2).toBe(72000)
    expect(draft?.entry_price_3).toBe(70000)

    // Target prices
    expect(draft?.target_price_1).toBe(85000)
    expect(draft?.target_price_2).toBe(90000)
    expect(draft?.target_price_3).toBe(95000)

    // Stop loss
    expect(draft?.stop_loss).toBe(65000)

    // Legacy compatibility
    expect(draft?.buy_zone_low).toBe(70000) // entry_price_3
    expect(draft?.buy_zone_high).toBe(75000) // entry_price_1
    expect(draft?.target_price).toBe(90000) // target_price_2

    // Market phase
    expect(draft?.market_phase).toBe('추세 진행 중 눌림목')

    // Auto-draft metadata
    expect(draft?.auto_draft_used).toBe(true)
    expect(draft?.auto_draft_generated_at).toBeDefined()
    expect(draft?.auto_draft_basis).toContain('Claude Sonnet 4.5')

    // Notes
    expect(draft?.scenario_note).toContain('현재 MA20 지지 확인')
    expect(draft?.scenario_note).toContain('거래량 증가 시 비중 확대')
    expect(draft?.risk_management_note).toContain('MA60 이탈 시 손절')
  })

  it('should handle missing optional fields', () => {
    const minimalResponse: AiPriceScenarioResponse = {
      status: 'ok',
      suggestion: {
        ai_scenario: {
          entry_prices: [{ price: 70000 }],
          target_prices: [{ price: 85000 }],
          stop_loss: { price: 65000 },
        },
      },
    }

    const draft = mapAiResponseToDraft('000660', 'SK하이닉스', minimalResponse)

    expect(draft).not.toBeNull()
    expect(draft?.entry_price_1).toBe(70000)
    expect(draft?.entry_price_2).toBeNull()
    expect(draft?.entry_price_3).toBeNull()
    expect(draft?.target_price_1).toBe(85000)
    expect(draft?.target_price_2).toBeNull()
    expect(draft?.scenario_note).toBe('')
    expect(draft?.risk_management_note).toBe('')
  })

  it('should return null for non-ok status', () => {
    const errorResponse: AiPriceScenarioResponse = {
      status: 'error',
      message: 'AI generation failed',
    }

    const draft = mapAiResponseToDraft('005930', '삼성전자', errorResponse)
    expect(draft).toBeNull()
  })

  it('should return null for missing ai_scenario', () => {
    const invalidResponse: AiPriceScenarioResponse = {
      status: 'ok',
      suggestion: {
        // ai_scenario is missing
      },
    }

    const draft = mapAiResponseToDraft('005930', '삼성전자', invalidResponse)
    expect(draft).toBeNull()
  })

  it('should filter out invalid prices', () => {
    const invalidPriceResponse: AiPriceScenarioResponse = {
      status: 'ok',
      suggestion: {
        ai_scenario: {
          entry_prices: [
            { price: -1000 }, // negative
            { price: NaN }, // NaN
            { price: 70000 }, // valid
          ],
          target_prices: [{ price: 85000 }],
          stop_loss: { price: 0 }, // zero
        },
      },
    }

    const draft = mapAiResponseToDraft('005930', '삼성전자', invalidPriceResponse)

    expect(draft).not.toBeNull()
    expect(draft?.entry_price_1).toBeNull() // negative filtered
    expect(draft?.entry_price_2).toBeNull() // NaN filtered
    expect(draft?.entry_price_3).toBe(70000) // valid
    expect(draft?.stop_loss).toBeNull() // zero filtered
  })

  it('should work with stock codes having leading zeros', () => {
    const draft = mapAiResponseToDraft('000660', 'SK하이닉스', mockSuccessResponse)

    expect(draft).not.toBeNull()
    expect(draft?.code).toBe('000660')
    expect(draft?.name).toBe('SK하이닉스')
  })
})

describe('extractAiErrorMessage', () => {
  it('should extract confirm_required message', () => {
    const response: AiPriceScenarioResponse = {
      status: 'confirm_required',
    }
    expect(extractAiErrorMessage(response)).toBe('확인 필요 - 다시 시도해주세요')
  })

  it('should extract unavailable message', () => {
    const response: AiPriceScenarioResponse = {
      status: 'unavailable',
    }
    expect(extractAiErrorMessage(response)).toBe(
      'AI 기능을 사용할 수 없습니다. ANTHROPIC_API_KEY가 설정되지 않았습니다.'
    )
  })

  it('should extract error message from backend', () => {
    const response: AiPriceScenarioResponse = {
      status: 'error',
      message: 'Custom error message',
    }
    expect(extractAiErrorMessage(response)).toBe('Custom error message')
  })

  it('should provide default error message', () => {
    const response: AiPriceScenarioResponse = {
      status: 'error',
    }
    expect(extractAiErrorMessage(response)).toBe('AI 제안 생성 중 오류가 발생했습니다')
  })
})

describe('isValidAiResponse', () => {
  it('should validate correct ok response with ai_scenario', () => {
    const response: AiPriceScenarioResponse = {
      status: 'ok',
      suggestion: {
        ai_scenario: {
          entry_prices: [{ price: 70000 }],
          target_prices: [{ price: 85000 }],
          stop_loss: { price: 65000 },
        },
      },
    }
    expect(isValidAiResponse(response)).toBe(true)
  })

  it('should reject response without status', () => {
    const response = {
      suggestion: {},
    }
    expect(isValidAiResponse(response)).toBe(false)
  })

  it('should reject ok response without suggestion', () => {
    const response = {
      status: 'ok',
    }
    expect(isValidAiResponse(response)).toBe(false)
  })

  it('should reject ok response without ai_scenario', () => {
    const response = {
      status: 'ok',
      suggestion: {
        code: '005930',
      },
    }
    expect(isValidAiResponse(response)).toBe(false)
  })

  it('should accept error response without suggestion', () => {
    const response: AiPriceScenarioResponse = {
      status: 'error',
      message: 'Error',
    }
    expect(isValidAiResponse(response)).toBe(true)
  })

  it('should accept unavailable response without suggestion', () => {
    const response: AiPriceScenarioResponse = {
      status: 'unavailable',
      message: 'API key not set',
    }
    expect(isValidAiResponse(response)).toBe(true)
  })

  it('should accept confirm_required response without suggestion', () => {
    const response: AiPriceScenarioResponse = {
      status: 'confirm_required',
      message: 'Confirmation required',
    }
    expect(isValidAiResponse(response)).toBe(true)
  })

  it('should reject null or undefined', () => {
    expect(isValidAiResponse(null)).toBe(false)
    expect(isValidAiResponse(undefined)).toBe(false)
  })

  it('should reject non-object', () => {
    expect(isValidAiResponse('string')).toBe(false)
    expect(isValidAiResponse(123)).toBe(false)
  })
})
