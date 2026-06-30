'use client'

import { useEffect, useState } from 'react'
import type { PriceScenario } from '@/lib/priceScenarioTypes'

interface PriceScenarioFormProps {
  scenario: PriceScenario | null
  draftScenario?: Partial<PriceScenario> | null
  onSave: (data: Partial<PriceScenario>) => void
  onDelete?: () => void
  onDirtyChange?: (dirty: boolean) => void
  saving: boolean
  resetSignal?: number
}

type FormData = {
  analysis_date: string
  market_phase: string
  entry_price_1: string
  entry_price_2: string
  entry_price_3: string
  buy_zone_low: string
  buy_zone_high: string
  target_price_1: string
  target_price_2: string
  target_price_3: string
  target_price: string
  stop_loss: string
  current_price_note: string
  technical_note: string
  scenario_note: string
  risk_management_note: string
  auto_draft_basis: string
  auto_draft_used: boolean
  auto_draft_generated_at: string
}

const EMPTY_FORM: FormData = {
  analysis_date: '',
  market_phase: '',
  entry_price_1: '',
  entry_price_2: '',
  entry_price_3: '',
  buy_zone_low: '',
  buy_zone_high: '',
  target_price_1: '',
  target_price_2: '',
  target_price_3: '',
  target_price: '',
  stop_loss: '',
  current_price_note: '',
  technical_note: '',
  scenario_note: '',
  risk_management_note: '',
  auto_draft_basis: '',
  auto_draft_used: false,
  auto_draft_generated_at: '',
}

function todayLocal(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function toInput(value: number | null | undefined): string {
  return value != null && Number.isFinite(value) ? String(value) : ''
}

function parseOptionalNumber(value: string): number | null {
  if (!value.trim()) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null
}

function buildFormData(source?: Partial<PriceScenario> | null): FormData {
  if (!source) {
    return { ...EMPTY_FORM, analysis_date: todayLocal() }
  }

  return {
    analysis_date: source.analysis_date || todayLocal(),
    market_phase: source.market_phase || '',
    entry_price_1: toInput(source.entry_price_1),
    entry_price_2: toInput(source.entry_price_2),
    entry_price_3: toInput(source.entry_price_3),
    buy_zone_low: toInput(source.buy_zone_low),
    buy_zone_high: toInput(source.buy_zone_high),
    target_price_1: toInput(source.target_price_1),
    target_price_2: toInput(source.target_price_2),
    target_price_3: toInput(source.target_price_3),
    target_price: toInput(source.target_price),
    stop_loss: toInput(source.stop_loss),
    current_price_note: source.current_price_note || '',
    technical_note: source.technical_note || '',
    scenario_note: source.scenario_note || '',
    risk_management_note: source.risk_management_note || '',
    auto_draft_basis: source.auto_draft_basis || '',
    auto_draft_used: source.auto_draft_used || false,
    auto_draft_generated_at: source.auto_draft_generated_at || '',
  }
}

export default function PriceScenarioForm({
  scenario,
  draftScenario,
  onSave,
  onDelete,
  onDirtyChange,
  saving,
  resetSignal = 0,
}: PriceScenarioFormProps) {
  const [formData, setFormData] = useState<FormData>(() => buildFormData(scenario || draftScenario))

  useEffect(() => {
    setFormData(buildFormData(scenario || draftScenario))
    onDirtyChange?.(false)
  }, [scenario, draftScenario, resetSignal, onDirtyChange])

  const updateField = <K extends keyof FormData>(key: K, value: FormData[K]) => {
    setFormData((prev) => ({ ...prev, [key]: value }))
    onDirtyChange?.(true)
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onSave({
      analysis_date: formData.analysis_date,
      market_phase: formData.market_phase,
      entry_price_1: parseOptionalNumber(formData.entry_price_1),
      entry_price_2: parseOptionalNumber(formData.entry_price_2),
      entry_price_3: parseOptionalNumber(formData.entry_price_3),
      buy_zone_low: parseOptionalNumber(formData.buy_zone_low),
      buy_zone_high: parseOptionalNumber(formData.buy_zone_high),
      target_price_1: parseOptionalNumber(formData.target_price_1),
      target_price_2: parseOptionalNumber(formData.target_price_2),
      target_price_3: parseOptionalNumber(formData.target_price_3),
      target_price: parseOptionalNumber(formData.target_price),
      stop_loss: parseOptionalNumber(formData.stop_loss),
      current_price_note: formData.current_price_note,
      technical_note: formData.technical_note,
      scenario_note: formData.scenario_note,
      risk_management_note: formData.risk_management_note,
      auto_draft_basis: formData.auto_draft_basis,
      auto_draft_used: formData.auto_draft_used,
      auto_draft_generated_at: formData.auto_draft_generated_at || null,
    })
  }

  const handleReset = () => {
    setFormData(buildFormData(null))
    onDirtyChange?.(false)
  }

  const renderNumberInput = (
    key: keyof Pick<
      FormData,
      | 'entry_price_1'
      | 'entry_price_2'
      | 'entry_price_3'
      | 'buy_zone_low'
      | 'buy_zone_high'
      | 'target_price_1'
      | 'target_price_2'
      | 'target_price_3'
      | 'target_price'
      | 'stop_loss'
    >,
    label: string,
    placeholder: string,
  ) => (
    <div>
      <label className="mb-1 block text-sm font-medium text-gray-700">{label}</label>
      <input
        type="number"
        min="0"
        value={formData[key]}
        onChange={(e) => updateField(key, e.target.value)}
        placeholder={placeholder}
        className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
      />
    </div>
  )

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      <section className="space-y-3">
        <h4 className="text-sm font-semibold text-gray-900">가격 요약</h4>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">
              분석 기준일 <span className="text-red-500">*</span>
            </label>
            <input
              type="date"
              value={formData.analysis_date}
              onChange={(e) => updateField('analysis_date', e.target.value)}
              required
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-gray-700">현재 국면</label>
            <input
              type="text"
              value={formData.market_phase}
              onChange={(e) => updateField('market_phase', e.target.value)}
              placeholder="예: 추세 진행 중 눌림목"
              className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>
        </div>
      </section>

      <section className="space-y-3 border-t border-gray-100 pt-4">
        <h4 className="text-sm font-semibold text-gray-900">분할매수 진입가</h4>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {renderNumberInput('entry_price_1', '1차 매수 관심가', '예: 75000')}
          {renderNumberInput('entry_price_2', '2차 매수 관심가', '예: 72000')}
          {renderNumberInput('entry_price_3', '3차 매수 관심가', '예: 69000')}
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {renderNumberInput('buy_zone_low', '매수 관심가 하단', '예: 69000')}
          {renderNumberInput('buy_zone_high', '매수 관심가 상단', '예: 75000')}
        </div>
      </section>

      <section className="space-y-3 border-t border-gray-100 pt-4">
        <h4 className="text-sm font-semibold text-gray-900">목표가</h4>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {renderNumberInput('target_price_1', '1차 목표가', '예: 82000')}
          {renderNumberInput('target_price_2', '2차 목표가', '예: 90000')}
          {renderNumberInput('target_price_3', '최종 목표가', '예: 99000')}
        </div>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {renderNumberInput('target_price', '대표 목표가', '예: 90000')}
          {renderNumberInput('stop_loss', '손절가', '예: 65000')}
        </div>
      </section>

      <section className="space-y-3 border-t border-gray-100 pt-4">
        <h4 className="text-sm font-semibold text-gray-900">메모</h4>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-700">현재가 메모</label>
          <textarea
            value={formData.current_price_note}
            onChange={(e) => updateField('current_price_note', e.target.value)}
            placeholder="예: 현재가가 MA20 위에서 유지되는지 확인"
            rows={2}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-700">기술적 분석 메모</label>
          <textarea
            value={formData.technical_note}
            onChange={(e) => updateField('technical_note', e.target.value)}
            placeholder="예: MA60 회귀 시 거래량이 줄어드는지 확인"
            rows={2}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-700">리스크 관리 메모</label>
          <textarea
            value={formData.risk_management_note}
            onChange={(e) => updateField('risk_management_note', e.target.value)}
            placeholder="예: 손절가 이탈 시 시나리오 폐기, 변동성 확대 시 비중 축소"
            rows={2}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-700">시나리오 메모</label>
          <textarea
            value={formData.scenario_note}
            onChange={(e) => updateField('scenario_note', e.target.value)}
            placeholder="예: 실적 개선과 리포트 논리를 확인한 뒤 목표가 조정"
            rows={3}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm font-medium text-gray-700">자동 계산 근거 메모</label>
          <textarea
            value={formData.auto_draft_basis}
            onChange={(e) => updateField('auto_draft_basis', e.target.value)}
            placeholder="차트 데이터 기반 자동 초안의 계산 근거가 여기에 들어갑니다."
            rows={6}
            className="w-full rounded-md border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>
      </section>

      <div className="flex flex-col gap-3 pt-2 sm:flex-row">
        <button
          type="submit"
          disabled={saving}
          className="flex-1 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {saving ? '저장 중...' : '이 값으로 저장'}
        </button>
        {onDelete ? (
          <button
            type="button"
            onClick={onDelete}
            disabled={saving}
            className="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            삭제
          </button>
        ) : (
          <button
            type="button"
            onClick={handleReset}
            disabled={saving}
            className="rounded-md border border-gray-300 bg-white px-4 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
          >
            입력값 초기화
          </button>
        )}
      </div>
    </form>
  )
}

