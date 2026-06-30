'use client'

import { useState, useEffect } from 'react'
import { Sparkles, AlertTriangle } from 'lucide-react'
import AIEnrichmentModal from './AIEnrichmentModal'

interface AIEnrichmentStatus {
  ok: boolean
  code: string
  name?: string
  factsheet_exists: boolean
  factsheet_type?: string
  has_enrichment?: boolean
  is_enriched?: boolean
  ai_enrichment_used?: boolean
  can_run: boolean
  cache_status: string
  source_hash?: string
  data_source_hash?: string
  previous_enrichment_source_hash?: string
  ai_source_hash?: string
  generated_at?: string
  needs_rerun?: boolean | null
  status_label?: string
  model?: string
  estimated_input_tokens?: number
  estimated_output_tokens?: number
  estimated_cost?: number
  enrichment_targets?: string[]
  warnings?: string[]
}

interface AIEnrichmentButtonProps {
  code: string
  name?: string
  onEnrichmentComplete?: () => void
}

const factsheetTypeLabels: Record<string, string> = {
  basic: '기초자료 (무료)',
  enriched: '기초자료 (AI 보강됨)',
  unknown: '확인 필요',
}

const cacheStatusLabels: Record<string, string> = {
  not_enriched: 'AI 보강 안 됨',
  source_unchanged: '원자료 변경 없음',
  source_changed: '원자료 변경됨',
  enriched_unknown_source: 'AI 보강 완료',
  factsheet_missing: 'Factsheet 없음',
  disabled: '비활성화',
}

function factsheetTypeTone(type?: string) {
  if (type === 'enriched') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (type === 'basic') return 'border-blue-200 bg-blue-50 text-blue-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

export default function AIEnrichmentButton({ code, name, onEnrichmentComplete }: AIEnrichmentButtonProps) {
  const [status, setStatus] = useState<AIEnrichmentStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [showModal, setShowModal] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  useEffect(() => {
    loadStatus()
  }, [code])

  const loadStatus = async () => {
    setLoading(true)
    try {
      const res = await fetch(`/api/factsheets/${code}/ai-enrichment/status`, { cache: 'no-store' })
      if (res.ok) {
        const data = await res.json()
        setStatus(data)
      } else {
        const error = await res.json().catch(() => ({ detail: 'Status load failed' }))
        setStatus({
          ok: false,
          code,
          factsheet_exists: false,
          can_run: false,
          cache_status: 'error',
          warnings: [error.detail || 'Status load failed'],
        })
      }
    } catch (error) {
      setStatus({
        ok: false,
        code,
        factsheet_exists: false,
        can_run: false,
        cache_status: 'error',
        warnings: ['Network error'],
      })
    } finally {
      setLoading(false)
    }
  }

  const handleEnrichmentComplete = () => {
    setShowModal(false)
    setMessage({ type: 'success', text: 'AI 기초자료 보강이 완료되었습니다. 상태를 다시 확인했습니다.' })
    setTimeout(() => setMessage(null), 5000)
    loadStatus()
    if (onEnrichmentComplete) {
      onEnrichmentComplete()
    }
  }

  if (loading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <p className="text-sm text-slate-600">AI 보강 상태 확인 중...</p>
      </div>
    )
  }

  if (!status) {
    return null
  }

  const warnings = status.warnings || []
  const hasWarnings = warnings.length > 0
  const canRun = status.can_run && status.ok
  const isDisabled = status.cache_status === 'disabled' || !status.factsheet_exists
  const requiresForce = status.cache_status === 'source_unchanged'

  return (
    <>
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 space-y-3">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-semibold text-slate-900">AI 기초자료 보강</h3>
              {status.factsheet_type && (
                <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${factsheetTypeTone(status.factsheet_type)}`}>
                  {factsheetTypeLabels[status.factsheet_type] || status.factsheet_type}
                </span>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center gap-2 text-xs text-slate-600">
                <span className="font-medium">상태:</span>
                <span>{status.status_label || cacheStatusLabels[status.cache_status] || status.cache_status}</span>
              </div>
              {(status.is_enriched || status.has_enrichment) && (
                <div className="flex items-center gap-2 text-xs text-slate-600">
                  <span className="font-medium">보강 정보:</span>
                  <span>
                    {status.generated_at ? `${status.generated_at} · ` : ''}
                    모델: {status.model || 'unknown'}
                  </span>
                </div>
              )}
              {status.cache_status === 'source_changed' && (
                <div className="flex items-center gap-2 text-xs text-amber-700">
                  <span className="font-medium">확인:</span>
                  <span>기초 데이터가 바뀌어 재보강 가능성이 있습니다.</span>
                </div>
              )}
            </div>

            {hasWarnings && (
              <div className="space-y-1">
                {warnings.slice(0, 2).map((warning, index) => (
                  <div key={index} className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5">
                    <AlertTriangle size={14} className="mt-0.5 flex-shrink-0 text-amber-600" />
                    <p className="text-xs text-amber-800">{warning}</p>
                  </div>
                ))}
              </div>
            )}

            {isDisabled && (
              <p className="text-xs text-slate-500">
                {status.cache_status === 'disabled' 
                  ? 'AI 보강 기능이 비활성화되어 있습니다. .env에서 FACTSHEET_AI_ENRICHMENT_ENABLED=true로 설정하세요.'
                  : 'Factsheet 파일이 없습니다. 먼저 Basic Factsheet를 생성하세요.'}
              </p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <button
              onClick={() => setShowModal(true)}
              disabled={!canRun || isDisabled || requiresForce}
              className="inline-flex items-center gap-1.5 rounded-lg border border-violet-200 bg-violet-50 px-3 py-2 text-sm font-semibold text-violet-700 transition-colors hover:bg-violet-100 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Sparkles size={14} />
              AI로 기초자료 보강
            </button>
            {requiresForce && canRun && (
              <button
                onClick={() => setShowModal(true)}
                className="text-xs text-slate-500 hover:text-slate-700"
              >
                강제 재보강
              </button>
            )}
          </div>
        </div>

        {message && (
          <div
            className={`mt-3 rounded-md p-3 text-sm ${
              message.type === 'success'
                ? 'bg-green-50 text-green-800'
                : 'bg-red-50 text-red-800'
            }`}
          >
            {message.text}
          </div>
        )}
      </div>

      {showModal && status && (
        <AIEnrichmentModal
          status={status}
          onClose={() => setShowModal(false)}
          onComplete={handleEnrichmentComplete}
        />
      )}
    </>
  )
}
