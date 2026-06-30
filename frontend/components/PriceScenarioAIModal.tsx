'use client'

import { X, AlertTriangle, Sparkles, DollarSign } from 'lucide-react'

interface PriceScenarioAIModalProps {
  open: boolean
  code: string
  name?: string
  modelLabel?: string
  estimatedCostUsd?: number
  loading?: boolean
  error?: string | null
  onConfirm: () => void
  onCancel: () => void
}

export default function PriceScenarioAIModal({
  open,
  code,
  name,
  modelLabel = 'Claude Sonnet',
  estimatedCostUsd = 0.08,
  loading = false,
  error = null,
  onConfirm,
  onCancel,
}: PriceScenarioAIModalProps) {
  // Don't render if not open
  if (!open) return null

  // Handle Escape key
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape' && !loading) {
      onCancel()
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onKeyDown={handleKeyDown}
      role="dialog"
      aria-modal="true"
      aria-labelledby="ai-modal-title"
    >
      <div className="w-full max-w-2xl rounded-xl border border-slate-200 bg-white shadow-xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <Sparkles size={20} className="text-violet-600" />
            <h2 id="ai-modal-title" className="text-lg font-semibold text-slate-900">
              AI 가격 시나리오 제안
            </h2>
          </div>
          <button
            onClick={onCancel}
            disabled={loading}
            className="rounded-lg p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 disabled:opacity-50"
            aria-label="닫기"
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
                  {name || '종목명 확인 필요'} ({code})
                </p>
                <p className="text-xs text-slate-600">
                  AI가 기술적 후보 가격을 바탕으로 진입가/목표가/손절가 초안을 제안합니다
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
                    <span className="font-medium">모델:</span> {modelLabel}
                  </div>
                  <div>
                    <span className="font-medium">예상 비용:</span> ${estimatedCostUsd.toFixed(2)}
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Description */}
          <div className="rounded-lg border border-slate-200 bg-white px-4 py-2.5">
            <p className="mb-1.5 text-sm font-semibold text-slate-900">제안 내용</p>
            <ul className="space-y-0.5">
              <li className="flex items-start gap-2 text-xs text-slate-700">
                <span className="mt-0.5 text-violet-600">•</span>
                <span>AI가 기술적 후보 가격을 바탕으로 진입가/목표가/손절가 초안을 제안합니다.</span>
              </li>
              <li className="flex items-start gap-2 text-xs text-slate-700">
                <span className="mt-0.5 text-violet-600">•</span>
                <span>Report/Debate/시장상황/Risk 점수가 있으면 함께 반영합니다.</span>
              </li>
            </ul>
          </div>

          {/* Disclaimers */}
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5">
            <div className="flex items-start gap-3">
              <AlertTriangle size={18} className="mt-0.5 flex-shrink-0 text-red-600" />
              <div className="flex-1">
                <p className="text-sm font-semibold text-red-900">주의사항</p>
                <ul className="mt-1 space-y-0.5 text-xs text-red-800">
                  <li>• 결과는 자동 저장되지 않습니다.</li>
                  <li>• 검토/수정 후 직접 저장해야 합니다.</li>
                  <li>• 투자 추천이나 자동매매가 아닙니다.</li>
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

          {/* Loading State */}
          {loading && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2.5">
              <div className="flex items-center gap-3">
                <div className="h-4 w-4 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
                <p className="text-sm text-blue-900">AI 제안 생성 중...</p>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-3 border-t border-slate-200 px-6 py-4">
          <button
            onClick={onCancel}
            disabled={loading}
            className="rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-50"
          >
            취소
          </button>
          <button
            onClick={onConfirm}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-violet-200 bg-violet-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? (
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
