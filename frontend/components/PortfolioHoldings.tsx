'use client'
import { useState, useEffect, useCallback } from 'react'
import Link from 'next/link'
import {
  AlertTriangle, CheckCircle, Plus, Pencil, Trash2,
  RefreshCw, TrendingUp, ChevronDown, ChevronUp, BarChart2,
} from 'lucide-react'
import { labelActionType, labelMarketRegime, labelPriority } from '@/lib/labels'
import {
  normalizePositions,
  normalizeArray,
  safeGetObject,
  formatApiError,
  formatFetchError,
  validatePositionForm,
  normalizeCode,
  safeRenderError,
  calculatePositionWeights,
  validatePositionInput,
  type PortfolioPosition,
  type PortfolioAnalysis,
} from '@/lib/portfolioHelpers'

// ── Types ──────────────────────────────────────────────────────────────────

interface Warning {
  type: string
  severity: 'low' | 'medium' | 'high'
  message: string
}

interface RecommendedAction {
  code: string
  name: string
  action: string
  suggested_weight_pct: number
  reason: string
}

interface RiskCluster {
  cluster_type: string
  name: string
  weight_pct: number
  severity: 'low' | 'medium' | 'high'
  members: string[]
}

interface Scenario {
  name: string
  trigger: string
  actions: string[]
}

interface PortfolioSummary {
  total_weight_pct: number
  cash_weight_pct: number
  position_count: number
  candidate_count: number
  risk_level: 'low' | 'medium' | 'high' | 'unknown'
  new_buy_allowed: boolean
}

// Legacy Position type for backward compatibility
interface Position {
  code?: string
  ticker?: string
  name: string
  status?: string
  current_weight_pct: string
  target_weight_pct: string
  avg_price?: string
  quantity?: string
  current_price?: string
  market_value?: string
  memo?: string
  updated_at: string
  // Legacy fields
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

const EMPTY_FORM: Omit<Position, 'updated_at'> = {
  code: '',
  ticker: '',
  name: '',
  status: 'unknown',
  current_weight_pct: '0.0',
  target_weight_pct: '0.0',
  avg_price: '',
  quantity: '',
  current_price: '',
  market_value: '',
  memo: '',
  asset_type: 'stock',
  sector: '',
  theme: '',
  conviction: '',
  risk_level: '',
  liquidity: '',
  currency: 'KRW',
  entry_reason: '',
  exit_trigger: '',
}

// ── Severity helpers ───────────────────────────────────────────────────────

function severityColor(s: string) {
  if (s === 'high') return 'text-red-700 bg-red-50 border-red-200'
  if (s === 'medium') return 'text-amber-700 bg-amber-50 border-amber-200'
  return 'text-slate-600 bg-slate-100 border-slate-200'
}

function riskLevelBadge(level: string) {
  const map: Record<string, string> = {
    high: 'bg-red-50 text-red-700 border border-red-200',
    medium: 'bg-amber-50 text-amber-700 border border-amber-200',
    low: 'bg-emerald-50 text-emerald-700 border border-emerald-200',
    unknown: 'bg-slate-100 text-slate-600 border border-slate-200',
  }
  return map[level] ?? map.unknown
}

function actionBadge(action: string) {
  const map: Record<string, string> = {
    include: 'bg-emerald-50 text-emerald-700',
    starter: 'bg-blue-50 text-blue-700',
    watchlist: 'bg-amber-50 text-amber-700',
    watch: 'bg-amber-50 text-amber-700',
    data_required: 'bg-orange-50 text-orange-700',
    exclude: 'bg-red-50 text-red-700',
    hold: 'bg-slate-100 text-slate-600',
    review: 'bg-purple-50 text-purple-700',
  }
  return map[action] ?? 'bg-slate-100 text-slate-600'
}

// ── Modal component ────────────────────────────────────────────────────────

interface ModalProps {
  title: string
  form: Omit<Position, 'updated_at'>
  onChange: (f: Omit<Position, 'updated_at'>) => void
  onSave: () => void
  onClose: () => void
  saving: boolean
}

function PositionModal({ title, form, onChange, onSave, onClose, saving }: ModalProps) {
  const field = (
    label: string,
    key: keyof typeof form,
    opts?: { type?: string; required?: boolean; placeholder?: string }
  ) => (
    <div className="flex flex-col gap-1">
      <label className="text-xs text-slate-500">
        {label}{opts?.required && <span className="text-red-600 ml-0.5">*</span>}
      </label>
      <input
        type={opts?.type ?? 'text'}
        value={form[key]}
        placeholder={opts?.placeholder ?? ''}
        onChange={e => onChange({ ...form, [key]: e.target.value })}
        className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder-slate-400 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
      />
    </div>
  )

  const select = (label: string, key: keyof typeof form, options: string[]) => (
    <div className="flex flex-col gap-1">
      <label className="text-xs text-slate-500">{label}</label>
      <select
        value={form[key]}
        onChange={e => onChange({ ...form, [key]: e.target.value })}
        className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 outline-none transition-colors focus:border-blue-400"
      >
        <option value="">선택 안 함</option>
        {options.map(o => <option key={o} value={o}>{o}</option>)}
      </select>
    </div>
  )

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
      <div className="w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-lg">
        <div className="flex items-center justify-between mb-5">
          <p className="text-base font-semibold text-slate-950">{title}</p>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700 text-xl leading-none">×</button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          {field('종목코드', 'code', { required: true, placeholder: '예: 005930 또는 KRW' })}
          {field('종목명', 'name', { required: true, placeholder: '예: 삼성전자' })}
          {select('상태', 'status', ['holding', 'watch', 'candidate', 'excluded', 'cash', 'unknown'])}
          {select('통화', 'currency', ['KRW', 'USD', 'JPY', 'EUR'])}
          {field('평균단가', 'avg_price', { type: 'number', required: true, placeholder: '예: 100000' })}
          {field('수량', 'quantity', { type: 'number', required: true, placeholder: '예: 10' })}
          {field('현재가', 'current_price', { type: 'number', placeholder: '선택 (미입력시 평단가 사용)' })}
          {field('목표 비중 (%)', 'target_weight_pct', { type: 'number', placeholder: '선택' })}
          {field('섹터', 'sector', { placeholder: '예: 반도체' })}
          {field('테마', 'theme', { placeholder: '예: AI인프라' })}
          {select('확신도', 'conviction', ['high', 'medium', 'low', 'none'])}
          {select('리스크 수준', 'risk_level', ['low', 'medium', 'high'])}
          {select('유동성', 'liquidity', ['high', 'medium', 'low'])}
        </div>

        <div className="mt-3 flex flex-col gap-3">
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-500">메모</label>
            <textarea
              value={form.memo || ''}
              onChange={e => onChange({ ...form, memo: e.target.value })}
              rows={2}
              className="resize-none rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder-slate-400 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
              placeholder="포지션 메모 (선택)"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-500">편입 사유 (legacy)</label>
            <textarea
              value={form.entry_reason || ''}
              onChange={e => onChange({ ...form, entry_reason: e.target.value })}
              rows={2}
              className="resize-none rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder-slate-400 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
              placeholder="편입 근거 (선택)"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label className="text-xs text-slate-500">청산 트리거 (legacy)</label>
            <textarea
              value={form.exit_trigger || ''}
              onChange={e => onChange({ ...form, exit_trigger: e.target.value })}
              rows={2}
              className="resize-none rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 placeholder-slate-400 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
              placeholder="청산 조건 (선택)"
            />
          </div>
        </div>

        <div className="flex gap-3 mt-5">
          <button onClick={onClose}
            className="flex-1 rounded-xl border border-slate-200 py-2.5 text-sm text-slate-600 transition-colors hover:bg-slate-50">
            취소
          </button>
          <button onClick={onSave} disabled={!(form.code || form.ticker)?.trim() || saving}
            className="flex-1 rounded-xl bg-blue-600 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-500 disabled:opacity-40">
            {saving ? '저장 중…' : '저장'}
          </button>
        </div>
      </div>
    </div>
  )
}

// ── Main component ─────────────────────────────────────────────────────────

interface PortfolioHoldingsProps {
  positions?: Position[]
  loading?: boolean
  onPositionsChanged?: () => void
}

export default function PortfolioHoldings({ 
  positions: externalPositions, 
  loading: externalLoading,
  onPositionsChanged 
}: PortfolioHoldingsProps = {}) {
  // Use external positions if provided (controlled mode), otherwise manage internally
  const [internalPositions, setInternalPositions] = useState<Position[]>([])
  const [analysis, setAnalysis] = useState<PortfolioAnalysis | null>(null)
  const [internalLoading, setInternalLoading] = useState(true)
  const [analysisLoading, setAnalysisLoading] = useState(false)
  const [error, setError] = useState('')

  const [showModal, setShowModal] = useState(false)
  const [editTicker, setEditTicker] = useState<string | null>(null)
  const [form, setForm] = useState<Omit<Position, 'updated_at'>>(EMPTY_FORM)
  const [saving, setSaving] = useState(false)

  const [showAnalysis, setShowAnalysis] = useState(false)
  const [regime, setRegime] = useState('neutral')

  // Determine which positions and loading state to use
  const positions = externalPositions !== undefined ? externalPositions : internalPositions
  const loading = externalLoading !== undefined ? externalLoading : internalLoading

  const fetchPositions = useCallback(async () => {
    // If using external positions, call the callback instead
    if (onPositionsChanged) {
      onPositionsChanged()
      return
    }

    // Otherwise, fetch internally (backward compatibility)
    try {
      const res = await fetch('/api/portfolio/positions')
      if (res.ok) {
        const data = await res.json()
        // Backend returns { items: [], source_status: {}, warnings: [] }
        // Normalize to array using helper
        const positionsArray = normalizePositions(data)
        // Calculate weights automatically
        const positionsWithWeights = calculatePositionWeights(positionsArray)
        setInternalPositions(positionsWithWeights)
        setError('') // Clear any previous errors
      } else {
        // HTTP error response
        try {
          const errorData = await res.json()
          const errorMsg = formatApiError(errorData)
          setError(`포지션 불러오기 실패: ${errorMsg}`)
        } catch {
          setError(`포지션 불러오기 실패 (HTTP ${res.status})`)
        }
        setInternalPositions([])
      }
    } catch (err) {
      console.error('[Portfolio] Failed to fetch positions:', err)
      const errorMsg = formatFetchError(err)
      setError(`포지션 불러오기 실패: ${errorMsg}`)
      setInternalPositions([])
    }
  }, [onPositionsChanged])

  const fetchAnalysis = useCallback(async () => {
    try {
      const res = await fetch('/api/portfolio')
      if (res.ok) setAnalysis(await res.json())
    } catch {}
  }, [])

  useEffect(() => {
    // Only fetch internally if not using external positions
    if (externalPositions === undefined) {
      const init = async () => {
        setInternalLoading(true)
        await Promise.all([fetchPositions(), fetchAnalysis()])
        setInternalLoading(false)
      }
      init()
    } else {
      // Using external positions, just fetch analysis
      fetchAnalysis()
    }
  }, [externalPositions, fetchPositions, fetchAnalysis])

  const openAdd = () => {
    setEditTicker(null)
    setForm(EMPTY_FORM)
    setShowModal(true)
  }

  const openEdit = (pos: Position) => {
    // Use code first, fallback to ticker for legacy compatibility
    const posCode = pos.code || pos.ticker || ''
    setEditTicker(posCode)
    setForm({
      code: posCode,
      ticker: posCode, // Legacy compatibility
      name: pos.name || '',
      status: pos.status || 'unknown',
      current_weight_pct: pos.current_weight_pct || '0.0',
      target_weight_pct: pos.target_weight_pct || '0.0',
      avg_price: pos.avg_price || '',
      quantity: pos.quantity || '',
      current_price: pos.current_price || '',
      market_value: pos.market_value || '',
      memo: pos.memo || '',
      asset_type: pos.asset_type || 'stock',
      sector: pos.sector || '',
      theme: pos.theme || '',
      conviction: pos.conviction || '',
      risk_level: pos.risk_level || '',
      liquidity: pos.liquidity || '',
      currency: pos.currency || 'KRW',
      entry_reason: pos.entry_reason || '',
      exit_trigger: pos.exit_trigger || '',
    })
    setShowModal(true)
  }

  const handleSave = async () => {
    // Validate form before API call using validatePositionInput
    const validationError = validatePositionInput({
      code: form.code || form.ticker,
      name: form.name,
      quantity: form.quantity,
      avg_price: form.avg_price,
      current_price: form.current_price,
    })

    if (validationError) {
      setError(validationError)
      return
    }

    const code = normalizeCode(form.code || form.ticker || '')
    if (!code) {
      setError('종목코드는 필수입니다.')
      return
    }

    setSaving(true)
    setError('') // Clear previous errors

    try {
      // Prepare payload for P-1 schema
      const payload = {
        code,
        name: form.name || '',
        status: form.status || 'unknown',
        target_weight_pct: parseFloat(form.target_weight_pct) || 0,
        avg_price: form.avg_price ? parseFloat(form.avg_price) : null,
        quantity: form.quantity ? parseInt(form.quantity) : null,
        current_price: form.current_price ? parseFloat(form.current_price) : null,
        memo: form.memo || '',
      }

      let res: Response

      // Handle code change (delete old + create new)
      if (editTicker && editTicker !== code) {
        await fetch(`/api/portfolio/positions/${encodeURIComponent(editTicker)}`, {
          method: 'DELETE',
        })
        res = await fetch('/api/portfolio/positions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        })
      } else if (editTicker) {
        // Update existing
        res = await fetch(`/api/portfolio/positions/${encodeURIComponent(editTicker)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        })
      } else {
        // Create new
        res = await fetch('/api/portfolio/positions', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        })
      }

      if (res.ok) {
        await fetchPositions()
        setShowModal(false)
        setError('') // Clear errors on success
      } else {
        // HTTP error - parse error response
        try {
          const errorData = await res.json()
          const errorMsg = formatApiError(errorData)
          setError(errorMsg)
        } catch {
          setError(`저장 실패 (HTTP ${res.status})`)
        }
      }
    } catch (err) {
      console.error('[Portfolio] Failed to save position:', err)
      const errorMsg = formatFetchError(err)
      setError(`저장 중 오류 발생: ${errorMsg}`)
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (code: string) => {
    if (!confirm(`"${code}" 포지션을 삭제하시겠습니까?`)) return
    
    try {
      const res = await fetch(`/api/portfolio/positions/${encodeURIComponent(code)}`, {
        method: 'DELETE',
      })
      
      if (res.ok) {
        await fetchPositions()
        setError('') // Clear errors on success
      } else {
        // HTTP error - parse error response
        try {
          const errorData = await res.json()
          const errorMsg = formatApiError(errorData)
          setError(`삭제 실패: ${errorMsg}`)
        } catch {
          setError(`삭제 실패 (HTTP ${res.status})`)
        }
      }
    } catch (err) {
      console.error('[Portfolio] Failed to delete position:', err)
      const errorMsg = formatFetchError(err)
      setError(`삭제 중 오류 발생: ${errorMsg}`)
    }
  }

  const handleUpdateAnalysis = async () => {
    setAnalysisLoading(true)
    try {
      const res = await fetch('/api/portfolio/update', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ market_regime: regime }),
      })
      if (res.ok) {
        await fetchAnalysis()
        setShowAnalysis(true)
      }
    } catch {}
    setAnalysisLoading(false)
  }

  const summary = analysis?.summary
  const warnings = normalizeArray<Warning>(analysis?.warnings)
  const highWarnings = warnings.filter(w => w.severity === 'high')
  const otherWarnings = warnings.filter(w => w.severity !== 'high')

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-28 rounded-2xl border border-slate-200 bg-slate-100" />
        <div className="h-48 rounded-2xl border border-slate-200 bg-slate-100" />
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          {safeRenderError(error)}
          <button onClick={() => setError('')} className="ml-2 underline">닫기</button>
        </div>
      )}

      {/* ── Holdings table ── */}
      <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm shadow-slate-200/60">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-slate-200">
          <p className="text-sm font-medium text-slate-950">보유 포지션 ({Array.isArray(positions) ? positions.length : 0})</p>
          <div className="flex items-center gap-2">
            <button
              onClick={fetchPositions}
              className="text-slate-400 hover:text-slate-700 transition-colors p-1.5"
              title="새로고침"
            >
              <RefreshCw size={13} />
            </button>
            <button
              onClick={openAdd}
              className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
            >
              <Plus size={12} /> 추가
            </button>
          </div>
        </div>

        {!Array.isArray(positions) || positions.length === 0 ? (
          <div className="px-5 py-10 text-center text-slate-500 text-sm">
            {!Array.isArray(positions) ? (
              <>
                <p className="text-amber-600 font-medium">포트폴리오 데이터 형식 오류</p>
                <p className="mt-2 text-xs">데이터를 불러올 수 없습니다. 페이지를 새로고침하거나 관리자에게 문의하세요.</p>
              </>
            ) : (
              <>
                <p>포지션이 없습니다.</p>
                <button onClick={openAdd} className="mt-3 text-blue-600 hover:text-blue-700 text-xs underline">
                  첫 포지션 추가하기
                </button>
              </>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-500">
                  {['종목코드', '종목명', '현재비중', '목표비중', '섹터', '테마', '확신도', '리스크', ''].map(h => (
                    <th key={h} className="px-4 py-2.5 text-left font-normal whitespace-nowrap">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {positions.map(pos => {
                  // Use code first, fallback to ticker for legacy compatibility
                  const posCode = pos.code || pos.ticker || ''
                  const isStock = pos.asset_type === 'stock' || pos.asset_type === 'etf'
                  return (
                  <tr key={posCode || `pos-${Math.random()}`} className="hover:bg-slate-50 transition-colors">
                    <td className="px-4 py-3 font-mono text-slate-500">
                      {isStock && posCode ? (
                        <Link href={`/stocks/${encodeURIComponent(posCode)}`} className="text-blue-700 hover:underline">{posCode}</Link>
                      ) : posCode}
                    </td>
                    <td className="px-4 py-3 font-medium text-slate-950">
                      {isStock && posCode ? (
                        <Link href={`/stocks/${encodeURIComponent(posCode)}`} className="text-blue-700 hover:underline">{pos.name || '—'}</Link>
                      ) : (pos.name || '—')}
                    </td>
                    <td className="px-4 py-3 text-slate-950">{pos.current_weight_pct || '0.0'}%</td>
                    <td className="px-4 py-3 text-slate-500">{pos.target_weight_pct || '0.0'}%</td>
                    <td className="px-4 py-3 text-slate-500">{pos.sector || '—'}</td>
                    <td className="px-4 py-3 text-slate-500">{pos.theme || '—'}</td>
                    <td className="px-4 py-3">
                      {pos.conviction ? (
                        <span className={`px-1.5 py-0.5 rounded text-xs ${actionBadge(pos.conviction === 'high' ? 'include' : pos.conviction === 'low' ? 'watchlist' : 'starter')}`}>
                          {labelPriority(pos.conviction)}
                        </span>
                      ) : '—'}
                    </td>
                    <td className="px-4 py-3">
                      {pos.risk_level ? (
                        <span className={`px-1.5 py-0.5 rounded text-xs ${riskLevelBadge(pos.risk_level)}`}>
                          {labelPriority(pos.risk_level)}
                        </span>
                      ) : '—'}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <button onClick={() => openEdit(pos)}
                          className="text-slate-400 hover:text-blue-600 transition-colors">
                          <Pencil size={12} />
                        </button>
                        <button onClick={() => handleDelete(posCode)}
                          className="text-slate-400 hover:text-red-600 transition-colors">
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
                  </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── Portfolio Analysis ── */}
      <div className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm shadow-slate-200/60">
        <button
          onClick={() => setShowAnalysis(v => !v)}
          className="w-full flex items-center justify-between px-5 py-3.5 text-left hover:bg-slate-50 transition-colors"
        >
          <div className="flex items-center gap-2">
            <BarChart2 size={14} className="text-emerald-600" />
            <p className="text-sm font-medium text-slate-950">
              포트폴리오 분석
              {analysis?.generated_at && (
                <span className="ml-2 text-xs text-slate-500 font-normal">
                  {analysis.generated_at.slice(0, 16)}
                </span>
              )}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <select
                value={regime}
                onClick={e => e.stopPropagation()}
                onChange={e => setRegime(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700 outline-none transition-colors focus:border-blue-400"
              >
                <option value="neutral">{labelMarketRegime('neutral')}</option>
                <option value="auto">자동 시장 판단</option>
                <option value="risk_on">{labelMarketRegime('risk_on')}</option>
                <option value="risk_off">{labelMarketRegime('risk_off')}</option>
              </select>
              <button
                onClick={e => { e.stopPropagation(); handleUpdateAnalysis() }}
                disabled={analysisLoading}
                className="flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white text-xs px-3 py-1.5 rounded-lg transition-colors"
              >
                <TrendingUp size={11} />
                {analysisLoading ? '분석 중…' : '분석 업데이트'}
              </button>
            </div>
            {showAnalysis ? <ChevronUp size={14} className="text-slate-400" /> : <ChevronDown size={14} className="text-slate-400" />}
          </div>
        </button>

        {showAnalysis && analysis && (
          <div className="border-t border-slate-200 p-5 space-y-5">
            {/* Review actions */}
            {normalizeArray<RecommendedAction>(analysis.recommended_actions).length > 0 && (
              <div>
                <p className="text-xs font-medium text-slate-500 mb-2">포트폴리오 검토 항목</p>
                <div className="space-y-1.5">
                  {normalizeArray<RecommendedAction>(analysis.recommended_actions).map((a, i) => (
                    <div key={i} className="flex items-start gap-3 text-xs bg-slate-50 rounded-lg px-3 py-2">
                      <span className={`px-1.5 py-0.5 rounded flex-shrink-0 ${actionBadge(a.action)}`}>
                        {labelActionType(a.action)}
                      </span>
                      {a.code ? (
                        <Link href={`/stocks/${encodeURIComponent(a.code)}`} className="font-medium text-blue-700 flex-shrink-0 hover:underline">{a.name || a.code}</Link>
                      ) : (
                        <span className="font-medium text-slate-950 flex-shrink-0">{a.name || a.code}</span>
                      )}
                      <span className="text-slate-500 flex-1">{a.reason}</span>
                      {a.suggested_weight_pct > 0 && (
                        <span className="text-slate-400 flex-shrink-0">{a.suggested_weight_pct.toFixed(1)}% 검토 참고</span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Risk clusters */}
            {normalizeArray<RiskCluster>(analysis.risk_clusters).filter(c => c.severity !== 'low').length > 0 && (
              <div>
                <p className="text-xs font-medium text-slate-500 mb-2">리스크 클러스터</p>
                <div className="space-y-1.5">
                  {normalizeArray<RiskCluster>(analysis.risk_clusters)
                    .filter(c => c.severity !== 'low')
                    .map((c, i) => (
                      <div key={i} className={`text-xs px-3 py-2 rounded-lg border ${severityColor(c.severity)}`}>
                        <span className="font-medium">[{c.cluster_type}] {c.name}</span>
                        {c.weight_pct > 0 && <span className="ml-2">{c.weight_pct.toFixed(1)}%</span>}
                        {normalizeArray<string>(c.members).length > 0 && (
                          <span className="ml-2 text-slate-500">— {normalizeArray<string>(c.members).join(', ')}</span>
                        )}
                      </div>
                    ))}
                </div>
              </div>
            )}

            {/* Scenarios */}
            {normalizeArray<Scenario>(analysis.scenarios).length > 0 && (
              <div>
                <p className="text-xs font-medium text-slate-500 mb-2">시나리오 대응</p>
                <div className="space-y-2">
                  {normalizeArray<Scenario>(analysis.scenarios).map((s, i) => (
                    <div key={i} className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs">
                      <p className="font-medium text-slate-950 mb-0.5">{s.name}</p>
                      <p className="text-slate-500 mb-1.5">{s.trigger}</p>
                      <ul className="space-y-0.5">
                        {normalizeArray<string>(s.actions).map((a, j) => (
                          <li key={j} className="text-slate-700 flex items-start gap-1.5">
                            <span className="text-slate-400 mt-0.5">•</span>{a}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {normalizeArray<RecommendedAction>(analysis.recommended_actions).length === 0 &&
             normalizeArray<RiskCluster>(analysis.risk_clusters).length === 0 &&
             normalizeArray<Scenario>(analysis.scenarios).length === 0 && (
              <p className="text-xs text-slate-500 text-center py-4">분석 데이터가 없습니다. 분석 업데이트를 실행하세요.</p>
            )}
          </div>
        )}
      </div>

      {/* ── Add/Edit Modal ── */}
      {showModal && (
        <PositionModal
          title={editTicker ? '포지션 수정' : '포지션 추가'}
          form={form}
          onChange={setForm}
          onSave={handleSave}
          onClose={() => setShowModal(false)}
          saving={saving}
        />
      )}
    </div>
  )
}
