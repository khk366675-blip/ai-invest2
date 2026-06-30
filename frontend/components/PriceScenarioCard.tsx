'use client'

import { useEffect, useMemo, useState } from 'react'
import PriceHistoryChart from './PriceHistoryChart'
import PriceScenarioForm from './PriceScenarioForm'
import PriceScenarioSummary from './PriceScenarioSummary'
import PriceScenarioAIModal from './PriceScenarioAIModal'
import { generatePriceScenarioDraft } from '@/lib/priceScenarioAutoDraft'
import {
  mapAiResponseToDraft,
  extractAiErrorMessage,
  isValidAiResponse,
  type AiPriceScenarioResponse,
} from '@/lib/priceScenarioAiMapping'
import type { PriceHistoryData, PriceScenario, PriceScenarioDraft } from '@/lib/priceScenarioTypes'

interface PriceScenarioCardProps {
  code: string
  name: string
  isFocused: boolean
}

interface PriceData {
  price: number | null
  source: string | null
  error: string | null
}

function latestHistoryClose(historyData: PriceHistoryData | null): number | null {
  if (!historyData || historyData.series.length === 0) return null
  for (let idx = historyData.series.length - 1; idx >= 0; idx -= 1) {
    const close = historyData.series[idx]?.close
    if (typeof close === 'number' && Number.isFinite(close) && close > 0) return close
  }
  return null
}

function draftToScenario(code: string, name: string, draft: PriceScenarioDraft): PriceScenario {
  return {
    code,
    name,
    analysis_date: draft.analysis_date,
    buy_zone_low: draft.buy_zone_low,
    buy_zone_high: draft.buy_zone_high,
    target_price: draft.target_price,
    stop_loss: draft.stop_loss,
    entry_price_1: draft.entry_price_1 ?? null,
    entry_price_2: draft.entry_price_2 ?? null,
    entry_price_3: draft.entry_price_3 ?? null,
    target_price_1: draft.target_price_1 ?? null,
    target_price_2: draft.target_price_2 ?? null,
    target_price_3: draft.target_price_3 ?? null,
    market_phase: draft.market_phase || '',
    auto_draft_used: draft.auto_draft_used,
    auto_draft_generated_at: draft.auto_draft_generated_at,
    auto_draft_basis: draft.auto_draft_basis,
    risk_management_note: draft.risk_management_note || '',
    current_price_note: draft.current_price_note || '',
    technical_note: draft.technical_note || '',
    scenario_note: draft.scenario_note || '',
  }
}

export default function PriceScenarioCard({ code, name, isFocused }: PriceScenarioCardProps) {
  const [scenario, setScenario] = useState<PriceScenario | null>(null)
  const [historyData, setHistoryData] = useState<PriceHistoryData | null>(null)
  const [autoDraft, setAutoDraft] = useState<PriceScenarioDraft | null>(null)
  const [autoDraftGenerated, setAutoDraftGenerated] = useState(false)
  const [draftNotice, setDraftNotice] = useState<string | null>(null)
  const [formResetSignal, setFormResetSignal] = useState(0)
  const [formDirty, setFormDirty] = useState(false)
  const [priceData, setPriceData] = useState<PriceData>({ price: null, source: null, error: null })
  const [loading, setLoading] = useState(true)
  const [loadingPrice, setLoadingPrice] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [isFormExpanded, setIsFormExpanded] = useState(false)

  // AI Suggest state
  const [showAiModal, setShowAiModal] = useState(false)
  const [aiSuggestLoading, setAiSuggestLoading] = useState(false)
  const [aiSuggestError, setAiSuggestError] = useState<string | null>(null)

  useEffect(() => {
    setScenario(null)
    setHistoryData(null)
    setAutoDraft(null)
    setAutoDraftGenerated(false)
    setDraftNotice(null)
    setFormDirty(false)
    setPriceData({ price: null, source: null, error: null })
    setFormResetSignal((prev) => prev + 1)
  }, [code])

  useEffect(() => {
    if (!isFocused) {
      setLoading(false)
      return
    }
    loadScenario()
  }, [code, isFocused])

  useEffect(() => {
    if (isFocused && (scenario || autoDraft)) {
      loadCurrentPrice()
    }
  }, [code, isFocused, scenario, autoDraft])

  useEffect(() => {
    if (!isFocused || scenario || !historyData || autoDraftGenerated || formDirty) return

    const result = generatePriceScenarioDraft({
      code,
      name,
      priceHistory: historyData,
      currentPrice: priceData.price ?? null,
    })
    setAutoDraftGenerated(true)

    if (!result.ok || !result.draft) {
      setAutoDraft(null)
      setDraftNotice(result.reason || '가격 데이터 부족으로 자동 초안을 계산하지 못했습니다.')
      return
    }

    setAutoDraft(result.draft)
    setDraftNotice(null)
    setIsFormExpanded(true)
    setFormDirty(false)
  }, [autoDraftGenerated, code, formDirty, historyData, isFocused, name, scenario])

  const loadScenario = async () => {
    setLoading(true)
    try {
      const res = await fetch(`/api/price-scenarios/${code}`, { cache: 'no-store' })
      if (res.ok) {
        const data = await res.json()
        setScenario(data)
        setAutoDraft(null)
        setAutoDraftGenerated(true)
        setIsFormExpanded(false)
      } else if (res.status === 404) {
        setScenario(null)
        setIsFormExpanded(true)
      } else {
        setScenario(null)
        setIsFormExpanded(true)
      }
    } catch (error) {
      console.error('Failed to load price scenario:', error)
      setScenario(null)
      setIsFormExpanded(true)
    } finally {
      setLoading(false)
    }
  }

  const loadCurrentPrice = async () => {
    setLoadingPrice(true)
    try {
      const res = await fetch(`/api/prices?tickers=${code}`, { cache: 'no-store' })
      if (res.ok) {
        const data = await res.json()
        const price = data.prices?.[code]
        const sourceStatus = data.source_status?.[code]

        if (price != null && !Number.isNaN(price)) {
          let source = 'Unknown'
          if (sourceStatus) {
            if (sourceStatus.includes('fdr')) source = 'FDR'
            else if (sourceStatus.includes('pykrx')) source = 'pykrx'
          }
          setPriceData({ price, source, error: null })
        } else {
          setPriceData({ price: null, source: null, error: '현재가 확인 실패 - 수동으로 확인 필요' })
        }
      } else {
        setPriceData({ price: null, source: null, error: '현재가 확인 실패 - 수동으로 확인 필요' })
      }
    } catch (error) {
      setPriceData({ price: null, source: null, error: '현재가 확인 실패 - 수동으로 확인 필요' })
    } finally {
      setLoadingPrice(false)
    }
  }

  const handleSave = async (data: Partial<PriceScenario>) => {
    setSaving(true)
    setMessage(null)
    try {
      const res = await fetch(`/api/price-scenarios/${code}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...data, name }),
      })
      if (res.ok) {
        const result = await res.json()
        setScenario(result.item)
        setAutoDraft(null)
        setAutoDraftGenerated(true)
        setFormDirty(false)
        setIsFormExpanded(false)
        setMessage({ type: 'success', text: '가격 시나리오를 저장했습니다.' })
        setTimeout(() => setMessage(null), 3000)
        loadCurrentPrice()
      } else {
        const error = await res.json()
        setMessage({ type: 'error', text: error.detail || '가격 시나리오 저장 실패' })
      }
    } catch (error) {
      setMessage({ type: 'error', text: '가격 시나리오 저장 실패' })
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!window.confirm('가격 시나리오를 삭제하시겠습니까?')) return
    setSaving(true)
    setMessage(null)
    try {
      const res = await fetch(`/api/price-scenarios/${code}`, {
        method: 'DELETE',
      })
      if (res.ok) {
        setScenario(null)
        setPriceData({ price: null, source: null, error: null })
        setAutoDraft(null)
        setAutoDraftGenerated(false)
        setFormDirty(false)
        setIsFormExpanded(true)
        setFormResetSignal((prev) => prev + 1)
        setMessage({ type: 'success', text: '가격 시나리오를 삭제했습니다.' })
        setTimeout(() => setMessage(null), 3000)
      } else {
        setMessage({ type: 'error', text: '가격 시나리오 삭제 실패' })
      }
    } catch (error) {
      setMessage({ type: 'error', text: '가격 시나리오 삭제 실패' })
    } finally {
      setSaving(false)
    }
  }

  const handleRecalculateDraft = () => {
    if (scenario) return
    if (!historyData) {
      setDraftNotice('가격 차트 데이터가 없어 초안을 다시 계산할 수 없습니다.')
      return
    }
    if (formDirty && !window.confirm('현재 입력 중인 값이 있습니다. 자동 초안으로 다시 채울까요?')) {
      return
    }

    const result = generatePriceScenarioDraft({
      code,
      name,
      priceHistory: historyData,
      currentPrice: priceData.price ?? null,
    })
    setAutoDraftGenerated(true)
    if (!result.ok || !result.draft) {
      setAutoDraft(null)
      setDraftNotice(result.reason || '가격 데이터 부족으로 자동 초안을 계산하지 못했습니다.')
      return
    }

    setAutoDraft(result.draft)
    setDraftNotice(null)
    setFormDirty(false)
    setFormResetSignal((prev) => prev + 1)
    setIsFormExpanded(true)
  }

  const handleClearDraft = () => {
    setAutoDraft(null)
    setAutoDraftGenerated(true)
    setDraftNotice(null)
    setFormDirty(false)
    setFormResetSignal((prev) => prev + 1)
  }

  const handleAiSuggestClick = () => {
    setShowAiModal(true)
    setAiSuggestError(null)
  }

  const handleAiModalClose = () => {
    setShowAiModal(false)
  }

  const handleAiModalConfirm = async () => {
    setShowAiModal(false)
    setAiSuggestLoading(true)
    setAiSuggestError(null)
    setMessage(null)

    try {
      const res = await fetch(`/api/price-scenarios/${code}/ai-suggest`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirm: true }),
        cache: 'no-store',
      })

      if (!res.ok) {
        if (res.status === 401) {
          setAiSuggestError('인증 오류 - 관리자에게 문의하세요')
          return
        }
        if (res.status === 503) {
          setAiSuggestError('서버 연결 실패 - 잠시 후 다시 시도해주세요')
          return
        }
        const errorData = await res.json().catch(() => ({}))
        setAiSuggestError(errorData.detail || '네트워크 오류 - 다시 시도해주세요')
        return
      }

      const data = await res.json()

      // Validate response structure
      if (!isValidAiResponse(data)) {
        console.error('Invalid AI response structure:', data)
        setAiSuggestError('AI 응답을 폼에 반영하지 못했습니다. 응답 형식을 확인하세요.')
        return
      }

      const aiResponse = data as AiPriceScenarioResponse

      // Handle non-ok status
      if (aiResponse.status !== 'ok') {
        setAiSuggestError(extractAiErrorMessage(aiResponse))
        return
      }

      // Map AI response to draft. Pass current_price so entries above current_price are
      // reclassified as breakout/confirmation levels (PRICE-SCENARIO-FIX-001).
      const currentPriceForNorm = priceData.price ?? latestHistoryClose(historyData)
      const draft = mapAiResponseToDraft(code, name, aiResponse, currentPriceForNorm)

      if (!draft) {
        setAiSuggestError('AI 응답을 폼 형식으로 변환하지 못했습니다')
        return
      }

      // Apply draft to form (same as free auto-draft)
      setAutoDraft(draft)
      setAutoDraftGenerated(true)
      setDraftNotice(null)
      setFormDirty(false)
      setFormResetSignal((prev) => prev + 1)
      setIsFormExpanded(true)

      // Show success message
      setMessage({
        type: 'success',
        text: 'AI 제안이 입력 폼에 반영되었습니다. 아직 저장되지 않았습니다. 검토/수정 후 저장 버튼을 눌러야 반영됩니다.',
      })
      setTimeout(() => setMessage(null), 5000)
    } catch (error) {
      console.error('AI suggest error:', error)
      setAiSuggestError('네트워크 오류 - 다시 시도해주세요')
    } finally {
      setAiSuggestLoading(false)
    }
  }

  const summaryScenario = useMemo(() => {
    if (scenario) return scenario
    if (autoDraft) return draftToScenario(code, name, autoDraft)
    return null
  }, [autoDraft, code, name, scenario])

  const summaryCurrentPrice = priceData.price || latestHistoryClose(historyData)
  const summaryPriceSource = priceData.price ? priceData.source : historyData ? `${historyData.source.toUpperCase()} 종가` : null

  if (!isFocused) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">가격 시나리오</h2>
        <p className="text-sm text-gray-600">집중 검토 종목으로 표시하면 가격 시나리오를 기록할 수 있습니다.</p>
      </div>
    )
  }

  if (loading) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">가격 시나리오</h2>
        <p className="text-sm text-gray-600">로딩 중...</p>
      </div>
    )
  }

  return (
    <>
      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h2 className="mb-4 text-lg font-semibold text-gray-900">가격 시나리오</h2>

        {message && (
          <div
            className={`mb-4 rounded-md p-3 text-sm ${
              message.type === 'success' ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'
            }`}
          >
            {message.text}
          </div>
        )}

        {draftNotice && !scenario && (
          <div className="mb-4 rounded-md bg-amber-50 p-3 text-sm text-amber-900">{draftNotice}</div>
        )}

        {summaryScenario && (
          <div className="mb-4">
            <PriceScenarioSummary
              scenario={summaryScenario}
              currentPrice={summaryCurrentPrice}
              priceSource={summaryPriceSource}
              priceError={priceData.error}
              loadingPrice={loadingPrice}
              isDraft={!scenario && !!autoDraft}
            />
          </div>
        )}
      </div>

      <PriceHistoryChart
        code={code}
        isFocused={isFocused}
        priceScenario={scenario}
        onDataLoaded={setHistoryData}
      />

      {scenario &&
        (scenario.current_price_note ||
          scenario.technical_note ||
          scenario.scenario_note ||
          scenario.risk_management_note ||
          scenario.auto_draft_basis) && (
          <div className="mt-6 rounded-lg border border-gray-200 bg-white p-6">
            <h3 className="mb-3 text-base font-semibold text-gray-900">검토 메모</h3>
            <div className="space-y-3 text-sm">
              {scenario.current_price_note && (
                <div>
                  <span className="font-medium text-gray-700">현재가 메모:</span>{' '}
                  <span className="text-gray-600">{scenario.current_price_note}</span>
                </div>
              )}
              {scenario.technical_note && (
                <div>
                  <span className="font-medium text-gray-700">기술적 분석:</span>{' '}
                  <span className="text-gray-600">{scenario.technical_note}</span>
                </div>
              )}
              {scenario.risk_management_note && (
                <div>
                  <span className="font-medium text-gray-700">리스크 관리:</span>{' '}
                  <span className="text-gray-600">{scenario.risk_management_note}</span>
                </div>
              )}
              {scenario.scenario_note && (
                <div>
                  <span className="font-medium text-gray-700">시나리오:</span>{' '}
                  <span className="text-gray-600">{scenario.scenario_note}</span>
                </div>
              )}
              {scenario.auto_draft_basis && (
                <details className="text-gray-600">
                  <summary className="cursor-pointer font-medium text-gray-700">자동 계산 근거</summary>
                  <pre className="mt-2 whitespace-pre-wrap rounded-md bg-gray-50 p-3 text-xs text-gray-700">
                    {scenario.auto_draft_basis}
                  </pre>
                </details>
              )}
            </div>
          </div>
        )}

      <div className="mt-6 rounded-lg border border-gray-200 bg-white p-6">
        {scenario && !isFormExpanded && (
          <div className="space-y-2">
            <button
              onClick={() => setIsFormExpanded(true)}
              className="w-full rounded-md bg-gray-100 px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-200 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2"
            >
              시나리오 수정
            </button>
            {scenario.updated_at && (
              <div className="text-center text-xs text-gray-500">
                마지막 수정:{' '}
                {new Date(scenario.updated_at).toLocaleString('ko-KR', {
                  year: 'numeric',
                  month: '2-digit',
                  day: '2-digit',
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </div>
            )}
          </div>
        )}

        {isFormExpanded && (
          <>
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-base font-semibold text-gray-900">{scenario ? '시나리오 수정' : '시나리오 입력'}</h3>
                {!scenario && autoDraft && (
                  <p className="mt-1 text-sm text-gray-600">
                    무료 차트 데이터로 계산한 초안입니다. 저장 전까지 확정되지 않습니다.
                  </p>
                )}
                {!scenario && !autoDraft && (
                  <p className="mt-1 text-xs text-gray-500">
                    AI 제안: 예상 비용 약 $0.08 · 자동 저장 안 됨 · 투자 추천 아님
                  </p>
                )}
              </div>
              <div className="flex flex-wrap gap-2">
                {!scenario && (
                  <>
                    <button
                      type="button"
                      onClick={handleAiSuggestClick}
                      disabled={saving || aiSuggestLoading}
                      className="rounded-md border border-violet-200 bg-violet-50 px-3 py-1.5 text-sm font-medium text-violet-700 hover:bg-violet-100 disabled:opacity-50"
                    >
                      {aiSuggestLoading ? 'AI 제안 생성 중...' : 'AI 가격 시나리오 제안'}
                    </button>
                    <button
                      type="button"
                      onClick={handleRecalculateDraft}
                      disabled={saving || aiSuggestLoading}
                      className="rounded-md border border-blue-200 bg-blue-50 px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50"
                    >
                      초안 다시 계산
                    </button>
                    {autoDraft && (
                      <button
                        type="button"
                        onClick={handleClearDraft}
                        disabled={saving || aiSuggestLoading}
                        className="rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
                      >
                        초안 지우기
                      </button>
                    )}
                  </>
                )}
                {scenario && (
                  <button
                    type="button"
                    onClick={() => setIsFormExpanded(false)}
                    className="text-sm text-gray-500 hover:text-gray-700"
                  >
                    닫기
                  </button>
                )}
              </div>
            </div>

            {!scenario && autoDraft && (
              <div className="mb-4 rounded-md bg-amber-50 p-3 text-sm text-amber-900">
                차트 데이터 기반 가격 시나리오 초안이 자동 입력되었습니다. 투자 포인트와 리스크를 반영해 직접 수정한 뒤 저장하세요.
              </div>
            )}

            {aiSuggestError && (
              <div className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-800">{aiSuggestError}</div>
            )}

            <PriceScenarioForm
              scenario={scenario}
              draftScenario={autoDraft}
              onSave={handleSave}
              onDelete={scenario ? handleDelete : undefined}
              onDirtyChange={setFormDirty}
              saving={saving}
              resetSignal={formResetSignal}
            />
          </>
        )}
      </div>

      <PriceScenarioAIModal
        open={showAiModal}
        onCancel={handleAiModalClose}
        onConfirm={handleAiModalConfirm}
        code={code}
        name={name}
        estimatedCostUsd={0.08}
        modelLabel="Claude Sonnet"
        loading={aiSuggestLoading}
        error={aiSuggestError}
      />
    </>
  )
}

