'use client'

import { useState } from 'react'
import { X, AlertTriangle, Sparkles, DollarSign } from 'lucide-react'

interface AIEnrichmentStatus {
  ok: boolean
  code: string
  name?: string
  factsheet_exists: boolean
  factsheet_type?: string
  has_enrichment?: boolean
  is_enriched?: boolean
  status_label?: string
  can_run: boolean
  cache_status: string
  source_hash?: string
  previous_enrichment_source_hash?: string
  model?: string
  estimated_input_tokens?: number
  estimated_output_tokens?: number
  estimated_cost?: number
  enrichment_targets?: string[]
  warnings?: string[]
}

interface AIEnrichmentModalProps {
  status: AIEnrichmentStatus
  onClose: () => void
  onComplete: () => void
}

export default function AIEnrichmentModal({ status, onClose, onComplete }: AIEnrichmentModalProps) {
  const [running, setRunning] = useState(false)
  const [force, setForce] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const isSourceUnchanged = status.cache_status === 'source_unchanged'
  const targets = status.enrichment_targets || []
  const estimatedCost = status.estimated_cost || 0

  const handleRun = async () => {
    setRunning(true)
    setError(null)
    try {
      const res = await fetch(`/api/factsheets/${status.code}/ai-enrichment`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          confirm: true,
          force: isSourceUnchanged ? force : false,
          model: status.model || null,
        }),
      })
      
      const result = await res.json()
      
      if (res.ok && result.ok) {
        onComplete()
      } else {
        setError(result.error || 'AI 보강 실행 실패')
      }
    } catch (err) {
      setError('Network error')
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="w-full max-w-2xl rounded-xl border border-slate-200 bg-white shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <Sparkles size={20} className="text-violet-600" />
            <h2 className="text-lg font-semibold text-slate-900">AI 기초자료 보강</h2>
          </div>
          <button
            onClick={onClose}
            disabled={running}
            className="rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 disabled:opacity-50"
          >
            <X size={20} />
          </button>
        </div>

        {/* Body */}
        <div className="max-h-[70vh] space-y-3 overflow-y-auto px-6 py-4">
          {/* Stock Info */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  {status.name || '종목명 확인 필요'} ({status.code})
                </p>
                <p className="text-xs text-slate-600">
                  현재 상태: {status.status_label || (status.is_enriched || status.factsheet_type === 'enriched' ? 'AI 보강 완료' : '기초자료만 있음')}
                </p>
              </div>
            </div>
          </div>

          {/* Cost Estimate */}
          <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5">
            <div className="flex items-start gap-3">
              <DollarSign size={18} className="mt-0.5 flex-shrink-0 text-blue-600" />
              <div className="flex-1 space-y-1">
                <p className="text-sm font-semibold text-blue-900">예상 비용</p>
                <div className="grid grid-cols-2 gap-2 text-xs text-blue-800">
                  <div>
                    <span className="font-medium">모델:</span> {status.model || 'unknown'}
                  </div>
                  <div>
                    <span className="font-medium">예상 비용:</span> ${estimatedCost.toFixed(4)}
                  </div>
                  <div>
                    <span className="font-medium">입력 토큰:</span> {(status.estimated_input_tokens || 0).toLocaleString()}
                  </div>
                  <div>
                    <span className="font-medium">출력 토큰:</span> {(status.estimated_output_tokens || 0).toLocaleString()}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Enrichment Targets */}
          {targets.length > 0 && (
            <div className="rounded-lg border border-slate-200 bg-white px-4 py-2.5">
              <p className="mb-1.5 text-sm font-semibold text-slate-900">보강 항목</p>
              <ul className="space-y-0.5">
                {targets.map((target, index) => (
                  <li key={index} className="flex items-start gap-2 text-xs text-slate-700">
                    <span className="mt-0.5 text-violet-600">•</span>
                    <span>{target}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Cache Status */}
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2.5">
            <p className="mb-1 text-sm font-semibold text-slate-900">캐시 상태</p>
            <p className="text-xs text-slate-700">
              {status.cache_status === 'not_enriched' && 'AI 보강이 아직 실행되지 않았습니다.'}
              {status.cache_status === 'source_unchanged' && '원자료 변경이 없습니다. 강제 재보강을 선택할 수 있습니다.'}
              {status.cache_status === 'source_changed' && '원자료가 변경되었습니다. 재보강을 권장합니다.'}
              {status.cache_status === 'enriched_unknown_source' && 'AI 보강은 완료됐지만 source_hash 비교 정보가 부족합니다.'}
            </p>
            {status.source_hash && (
              <p className="mt-1 text-[10px] text-slate-500">
                현재 source_hash: {status.source_hash.slice(0, 12)}...
              </p>
            )}
          </div>

          {/* Force Option (only if source unchanged) */}
          {isSourceUnchanged && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-2.5">
              <label className="flex items-start gap-3">
                <input
                  type="checkbox"
                  checked={force}
                  onChange={(e) => setForce(e.target.checked)}
                  disabled={running}
                  className="mt-0.5 h-4 w-4 rounded border-amber-300 text-amber-600 focus:ring-amber-500 disabled:opacity-50"
                />
                <div className="flex-1">
                  <p className="text-sm font-semibold text-amber-900">강제 재보강</p>
                  <p className="text-xs text-amber-800">
                    원자료 변경이 없어도 AI 보강을 다시 실행합니다. 비용이 발생합니다.
                  </p>
                </div>
              </label>
            </div>
          )}

          {/* Warning */}
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5">
            <div className="flex items-start gap-3">
              <AlertTriangle size={18} className="mt-0.5 flex-shrink-0 text-red-600" />
              <div className="flex-1">
                <p className="text-sm font-semibold text-red-900">주의사항</p>
                <ul className="mt-1 space-y-0.5 text-xs text-red-800">
                  <li>• 유료 API 호출이 발생합니다 (예상 비용: ${estimatedCost.toFixed(4)})</li>
                  <li>• AI 생성 내용은 참고 자료이며 반드시 원문을 확인하세요</li>
                  <li>• 실패 시 기존 Factsheet는 보존됩니다</li>
                  {isSourceUnchanged && !force && (
                    <li>• 원자료 변경이 없어 재보강이 차단됩니다. 강제 재보강을 선택하세요.</li>
                  )}
                </ul>
              </div>
            </div>
          </div>

          {/* Error Message */}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5">
              <p className="text-sm font-semibold text-red-900">오류</p>
              <p className="text-xs text-red-800">{error}</p>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 border-t border-slate-200 px-6 py-4">
          <button
            onClick={onClose}
            disabled={running}
            className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
          >
            취소
          </button>
          <button
            onClick={handleRun}
            disabled={running || (isSourceUnchanged && !force)}
            className="inline-flex items-center gap-2 rounded-lg border border-violet-200 bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {running ? (
              <>
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                실행 중...
              </>
            ) : (
              <>
                <Sparkles size={16} />
                승인 후 실행
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
