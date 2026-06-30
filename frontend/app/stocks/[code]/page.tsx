'use client'

import { useEffect, useMemo, useState, type ReactNode } from 'react'
import Link from 'next/link'
import { AlertTriangle, ArrowLeft, BookMarked, Copy, Database, ExternalLink, FileText, ListChecks, MessageSquareCode, Newspaper, Radio, ShieldAlert } from 'lucide-react'
import {
  formatActionReason,
  formatRadarReason,
  labelActionHint,
  labelActionStatus,
  labelImpactDirection,
  labelPortfolioStatus,
  labelPriority,
  labelRadarType,
  labelRadarWarning,
  labelSourceStatus,
  labelSourceType,
  portfolioStatusTone,
  summarizeWarning,
} from '@/lib/labels'
import PriceScenarioCard from '@/components/PriceScenarioCard'
import AIEnrichmentButton from '@/components/AIEnrichmentButton'

type Dict = Record<string, unknown>
const DEFAULT_VISIBLE_LIMIT = 10

type FactsheetQuality = {
  status?: string
  display_status?: string
  quality_score?: number
  confidence?: string
  checks?: Record<string, string>
  warnings?: string[]
  missing_sections?: string[]
  suggested_next_actions?: string[]
}

type FactsheetStructured = {
  valuation?: Record<string, string> | null
  financial_summary?: Array<{ key: string; value: string }> | null
  key_points?: string[] | null
  risks?: string[] | null
  check_items?: string[] | null
  parse_status?: string
  missing_sections?: string[]
  parse_warnings?: string[]
}

type FocusedStatus = {
  is_focused?: boolean
  reason?: string
  updated_at?: string | null
  created_at?: string | null
}

type StockDetail = {
  code?: string
  name?: string
  generated_at?: string
  focused?: FocusedStatus
  summary?: {
    pipeline_status?: string
    candidate_status?: string
    has_factsheet?: boolean
    has_news?: boolean
    has_filings?: boolean
    open_action_count?: number
    needs_refresh?: boolean
    needs_factsheet_refresh?: boolean
    latest_source_at?: string | null
  }
  freshness?: {
    latest_source_at?: string | null
    latest_source_type?: string | null
    latest_source_title?: string
    factsheet_updated_at?: string | null
    factsheet_status?: string
    needs_factsheet_refresh?: boolean
    reasons?: string[]
  }
  source_status?: Record<string, string>
  missing_sections?: string[]
  warnings?: string[]
  candidate?: Dict
  radar?: Dict[]
  factsheet?: Dict & { exists?: boolean; path?: string; updated_at?: string; preview?: string; title?: string; report_quality?: FactsheetQuality; structured?: FactsheetStructured }
  reports?: {
    exists?: boolean
    count?: number
    latest_path?: string
    latest_updated_at?: string
    items?: Array<{ path?: string; filename?: string; title?: string; updated_at?: string; matched_by?: string }>
  }
  debate_input?: {
    input_mode?: string
    report_path?: string | null
    report_count?: number
    factsheet_path?: string | null
    can_run?: boolean
  }
  filings?: Array<Dict & { title?: string; date?: string; url?: string; source?: string; importance_hint?: string; action_hint?: string }>
  naver_news?: Array<Dict & {
    title?: string
    date?: string
    url?: string
    match_status?: string
    match_confidence?: number | string | null
    quality?: string
    review_only?: boolean
    direct_action_allowed?: boolean
  }>
  news_impacts?: {
    impacts?: Array<Dict & {
      source_title?: string
      source_date?: string
      source_type?: string
      impact_score?: number | string | null
      direction?: string
      action_hints?: string[]
      what_it_means?: string[]
      url?: string
    }>
    what_to_watch?: Dict[]
  }
  action_queue?: Array<Dict & {
    id?: string
    type?: string
    priority?: string
    status?: string
    source?: string
    code?: string
    name?: string
    title?: string
    reason?: string
    action_hint?: string
    due_date?: string | null
    user_note?: string
    source_path?: string
    related_filings?: Array<{ title?: string; date?: string; url?: string }>
    metadata?: Record<string, unknown>
  }>
  portfolio?: Dict
  links?: Dict
}

type PortfolioPosition = {
  code: string
  name: string
  status: string
  current_weight_pct: number
  target_weight_pct: number
  avg_price?: number | null
  quantity?: number | null
  market_value?: number | null
  memo?: string
  updated_at?: string
}

const pipelineLabels: Record<string, string> = {
  needs_pipeline: '분석 자료 필요',
  needs_factsheet_review: '분석 자료 검토 필요',
  reviewed: '검토 자료 있음',
  unknown: '상태 확인 필요',
}

const actionLabels: Record<string, string> = {
  pipeline_required: '분석 자료 생성 필요',
  risk_check: '리스크 점검',
  portfolio_update: '포트폴리오 갱신',
  data_required: '데이터 보강 필요',
  review: '원문/상태 확인',
  monitoring: '모니터링',
  include: 'debate 결과',
  watchlist: 'debate 결과',
  watch: 'debate 결과',
  speculative_watch: 'debate 결과',
  exclude: 'debate 결과',
}

const sourceLabels: Record<string, string> = {
  candidate_registry: '후보 레지스트리',
  radar: 'Radar 산출물',
  factsheet: 'Factsheet',
  news_source_items: '공시/뉴스 원천',
  news_impacts: '공시/뉴스 검토 힌트',
  action_queue: '확인할 작업',
  portfolio: '포트폴리오',
  dart_filings: 'DART 공시',
  naver_news: 'Naver 뉴스',
  dart_filing: 'DART 공시',
  news_impact: 'News Impact',
}

function label(map: Record<string, string>, value?: unknown, fallback = '확인 필요') {
  const key = String(value ?? '').trim()
  return key ? map[key] ?? key : fallback
}

function display(value: unknown, fallback = '-') {
  if (value === null || value === undefined || value === '') return fallback
  if (typeof value === 'boolean') return value ? '예' : '아니오'
  if (Array.isArray(value)) return value.join(', ')
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function pct(value: unknown) {
  if (value === null || value === undefined || value === '') return '-'
  const n = Number(value)
  if (Number.isFinite(n)) return `${n.toFixed(1)}%`
  return String(value)
}

function compactDate(value?: string | null) {
  if (!value) return '-'
  const parts = value.slice(0, 10).split('-')
  if (parts.length === 3) return `${parts[0]}.${parts[1]}.${parts[2]}`
  return value
}

function sourceStatusTone(status?: string) {
  const value = String(status || '').toLowerCase()
  if (value === 'error') return 'border-red-200 bg-red-50 text-red-700'
  if (value === 'missing') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (value === 'partial' || value === 'stale') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (value === 'cached') return 'border-blue-200 bg-blue-50 text-blue-700'
  if (value === 'not_implemented') return 'border-slate-200 bg-slate-100 text-slate-600'
  return 'border-slate-200 bg-white text-slate-600'
}

function pipelineTone(status?: string) {
  if (status === 'reviewed') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (status === 'needs_factsheet_review') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (status === 'needs_pipeline') return 'border-blue-200 bg-blue-50 text-blue-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

const freshnessLabels: Record<string, string> = {
  fresh: '최신',
  stale: '재검토 필요',
  missing: '미생성',
  unknown: '확인 필요',
}

function freshnessTone(status?: string) {
  if (status === 'fresh') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (status === 'stale') return 'border-red-200 bg-red-50 text-red-700'
  if (status === 'missing') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

const qualityCheckLabels: Record<string, string> = {
  source_coverage: '출처/식별자',
  recency: '최신성',
  section_completeness: '섹션 완성도',
  numeric_traceability: '수치 출처',
  hallucination_risk: '강한 판단 표현',
  actionability: '확인 항목',
  readability: '문서 가독성',
}

const qualityValueLabels: Record<string, string> = {
  ok: '양호',
  warning: '확인 필요',
  missing: '부족',
  stale: '재검토 필요',
  unknown: '확인 필요',
  low: '낮음',
  medium: '참고',
  high: '확인 권장',
  poor: '취약',
}

function qualityTone(status?: string) {
  if (status === 'ok') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (status === 'warning') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (status === 'poor') return 'border-red-200 bg-red-50 text-red-700'
  if (status === 'missing') return 'border-slate-200 bg-slate-100 text-slate-600'
  return 'border-slate-200 bg-white text-slate-600'
}

function checkTone(value?: string) {
  if (value === 'ok' || value === 'low') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (value === 'warning' || value === 'stale' || value === 'medium' || value === 'unknown' || value === 'high') return 'border-yellow-100 bg-yellow-50 text-yellow-700'
  if (value === 'missing' || value === 'poor') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function FocusedToggle({ code, name, focused, onUpdate }: {
  code: string
  name?: string
  focused?: FocusedStatus
  onUpdate: (updated: FocusedStatus) => void
}) {
  const isFocused = focused?.is_focused ?? false
  const [saving, setSaving] = useState(false)
  const [showReason, setShowReason] = useState(false)
  const [reason, setReason] = useState(focused?.reason ?? '')

  async function handleMark() {
    if (!showReason) { setShowReason(true); return }
    setSaving(true)
    try {
      const res = await fetch(`/api/focused-stocks/${encodeURIComponent(code)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name ?? '', reason }),
      })
      const payload = await res.json().catch(() => null)
      if (res.ok && payload?.item) {
        onUpdate({ is_focused: true, reason: payload.item.reason, updated_at: payload.item.updated_at, created_at: payload.item.created_at })
        setShowReason(false)
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleUnmark() {
    setSaving(true)
    try {
      const res = await fetch(`/api/focused-stocks/${encodeURIComponent(code)}`, { method: 'DELETE' })
      if (res.ok) {
        onUpdate({ is_focused: false })
        setReason('')
        setShowReason(false)
      }
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {isFocused && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-200 bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-700">
            <BookMarked size={12} />집중 검토 중
          </span>
        )}
        {isFocused ? (
          <button
            type="button"
            onClick={handleUnmark}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 transition-colors hover:border-red-200 hover:bg-red-50 hover:text-red-700 disabled:opacity-50"
          >
            {saving ? '처리 중...' : '집중 검토 해제'}
          </button>
        ) : (
          <button
            type="button"
            onClick={handleMark}
            disabled={saving}
            className="inline-flex items-center gap-1.5 rounded-lg border border-violet-200 bg-violet-50 px-3 py-1.5 text-xs font-semibold text-violet-700 transition-colors hover:bg-violet-100 disabled:opacity-50"
          >
            <BookMarked size={12} />
            {saving ? '처리 중...' : showReason ? '저장' : '집중 검토로 표시'}
          </button>
        )}
        {showReason && !isFocused && (
          <button type="button" onClick={() => setShowReason(false)} className="text-[11px] text-slate-400 hover:text-slate-600">취소</button>
        )}
      </div>
      {showReason && !isFocused && (
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={reason}
            onChange={e => setReason(e.target.value)}
            placeholder="검토 메모 (선택사항)"
            maxLength={200}
            className="h-8 flex-1 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-800 outline-none placeholder:text-slate-400 focus:border-violet-400 focus:ring-1 focus:ring-violet-100"
          />
        </div>
      )}
      {isFocused && focused?.reason && (
        <p className="text-[11px] text-slate-500">검토 메모: {focused.reason}</p>
      )}
      {isFocused && focused?.updated_at && (
        <p className="text-[11px] text-slate-400">표시: {focused.updated_at.slice(0, 16)}</p>
      )}
    </div>
  )
}

function Section({ title, icon, children }: { title: string; icon?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="mb-3 flex items-center gap-2">
        {icon}
        <h2 className="text-sm font-semibold text-slate-950">{title}</h2>
      </div>
      {children}
    </section>
  )
}

function EmptyState({ text }: { text: string }) {
  return <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-3 text-sm text-slate-500">{text}</div>
}

function CountNotice({ total, visible }: { total: number; visible: number }) {
  if (total <= visible) return null
  return <p className="mt-2 text-[11px] text-slate-500">총 {total}개 중 상위 {visible}개 표시</p>
}

function sourcePath(value?: unknown) {
  const text = display(value, '')
  if (!text) return null
  return <p className="mt-2 break-all rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-500">source path: {text}</p>
}

function NextReviewSummary({ data }: { data: StockDetail }) {
  const summary = data.summary ?? {}
  const freshness = data.freshness ?? {}
  const warnings = data.warnings ?? []
  const openActions = (data.action_queue ?? []).filter(item => String(item.status ?? 'open').toLowerCase() === 'open')
  const rows: Array<[string, unknown]> = [
    ['분석 자료 생성 필요', !summary.has_factsheet ? '필요' : '해당 없음'],
    ['분석 자료 재검토 필요', freshness.needs_factsheet_refresh ? '필요' : '해당 없음'],
    ['열린 작업', openActions.length],
    ['경고', warnings.length],
    ['DART 공시 원문 후보', (data.filings ?? []).length],
    ['Naver 뉴스 원문 후보', (data.naver_news ?? []).length],
    ['검토 힌트', (data.news_impacts?.impacts ?? []).length],
  ]
  return (
    <Section title="이 종목에서 다음에 할 일" icon={<ListChecks size={16} className="text-blue-600" />}>
      <div className="grid grid-cols-1 gap-1.5 md:grid-cols-2 lg:grid-cols-4">
        {rows.map(([key, value]) => (
          <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
            <p className="text-[11px] text-slate-500">{key}</p>
            <p className="mt-0.5 text-sm font-semibold text-slate-900">{display(value)}</p>
          </div>
        ))}
      </div>
      <p className="mt-2 text-[11px] text-slate-500">종목별 작업 상태 요약입니다. 투자 결론이나 실행 지시가 아닙니다.</p>
    </Section>
  )
}

function FreshnessSection({ freshness }: { freshness?: StockDetail['freshness'] }) {
  const latestSource = freshness?.latest_source_at 
    ? `${freshness.latest_source_at.slice(0, 10)} ${freshness.latest_source_at.slice(11, 16)}`
    : '-'
  const factsheetStatus = label(freshnessLabels, freshness?.factsheet_status) || '-'
  const factsheetTime = freshness?.factsheet_updated_at 
    ? freshness.factsheet_updated_at.slice(11, 16)
    : ''
  
  return (
    <Section title="최신성 점검" icon={<ShieldAlert size={16} className="text-amber-600" />}>
      <p className="text-xs text-slate-600">
        최신 원천: <span className="font-medium">{latestSource}</span>
        {' · '}
        Factsheet: <span className={`font-medium ${freshness?.factsheet_status === 'fresh' ? 'text-emerald-700' : freshness?.factsheet_status === 'stale' ? 'text-red-700' : 'text-slate-700'}`}>
          {factsheetStatus}
        </span>
        {factsheetTime && ` (${factsheetTime})`}
      </p>
    </Section>
  )
}

function FactsheetQualitySection({ quality }: { quality?: FactsheetQuality }) {
  const checks = quality?.checks ?? {}
  const missingSections = quality?.missing_sections ?? []
  const warnings = quality?.warnings ?? []
  const actions = quality?.suggested_next_actions ?? []
  const status = quality?.status || 'unknown'
  const displayStatus = quality?.display_status || qualityValueLabels[status] || '판정 보류'
  const checkCount = warnings.length + missingSections.length + actions.length
  
  return (
    <Section title="분석 자료 품질 점검" icon={<ShieldAlert size={16} className="text-cyan-700" />}>
      <details className="group">
        <summary className="cursor-pointer list-none text-xs text-slate-600 hover:text-slate-900">
          <span className="inline-flex items-center gap-1.5">
            <span className="text-slate-400 group-open:rotate-90 transition-transform">▶</span>
            자료 완성도: <span className="font-medium">{displayStatus}</span>
            {checkCount > 0 && (
              <>
                {' · '}
                <span>확인 항목 {checkCount}건</span>
              </>
            )}
          </span>
        </summary>
        
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${qualityTone(status)}`}>
              {displayStatus}
            </span>
            <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-600">
              자료 신뢰도: {qualityValueLabels[quality?.confidence || ''] || display(quality?.confidence, '확인 필요')}
            </span>
          </div>

          {Object.keys(checks).length ? (
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(checks).map(([key, value]) => (
                <div key={key} className={`rounded-lg border px-2.5 py-1.5 ${checkTone(value)}`}>
                  <p className="text-[11px]">{qualityCheckLabels[key] || key}</p>
                  <p className="text-xs font-semibold">{qualityValueLabels[value] || display(value)}</p>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState text="분석 자료 품질 점검 데이터 없음" />
          )}

          {missingSections.length ? (
            <div>
              <p className="mb-1 text-xs text-slate-500">부족한 섹션</p>
              <div className="flex flex-wrap gap-1.5">
                {missingSections.slice(0, 5).map(section => (
                  <span key={section} className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-700">{section}</span>
                ))}
              </div>
            </div>
          ) : null}

          {warnings.length ? (
            <div>
              <p className="mb-1 text-xs text-slate-500">확인할 점</p>
              <div className="space-y-1">
                {warnings.slice(0, 5).map((warning, index) => (
                  <p key={`${warning}-${index}`} className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">{warning}</p>
                ))}
              </div>
            </div>
          ) : null}

          {actions.length ? (
            <div>
              <p className="mb-1 text-xs text-slate-500">다음 점검 작업</p>
              <div className="flex flex-wrap gap-1.5">
                {actions.slice(0, 3).map(action => (
                  <span key={action} className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">{action}</span>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </details>
    </Section>
  )
}

function SourceStatusPanel({ data }: { data: StockDetail }) {
  const statuses = data.source_status ?? {}
  const missing = data.missing_sections ?? []
  const warnings = data.warnings ?? []
  const visibleWarnings = warnings.slice(0, 5)
  
  // Calculate summary status
  const portfolioStatus = statuses.portfolio || ""
  const isPortfolioNotConfigured = portfolioStatus === "not_configured"
  
  // Count issues (excluding not_configured portfolio)
  let issueCount = 0
  for (const [key, value] of Object.entries(statuses)) {
    if (key === "portfolio" && value === "not_configured") {
      continue  // Not an issue
    }
    if (["error", "missing", "partial", "stale"].includes(String(value))) {
      issueCount++
    }
  }
  issueCount += missing.length
  issueCount += warnings.length
  
  // Determine summary text and tone
  let summaryText = ""
  let summaryTone = ""
  
  if (issueCount === 0) {
    if (isPortfolioNotConfigured) {
      summaryText = "운영 상태: 정상 · 포트폴리오 미설정"
      summaryTone = "text-slate-600"
    } else {
      summaryText = "운영 상태: 정상"
      summaryTone = "text-slate-600"
    }
  } else if (missing.length > 0) {
    summaryText = `운영 상태: 일부 누락 (${issueCount}건)`
    summaryTone = "text-yellow-700"
  } else {
    summaryText = `운영 상태: 점검 필요 (${issueCount}건)`
    summaryTone = "text-yellow-700"
  }
  
  return (
    <Section title="운영 상태" icon={<ShieldAlert size={16} className="text-amber-600" />}>
      <details className="group">
        <summary className="cursor-pointer list-none text-xs text-slate-600 hover:text-slate-900">
          <span className="inline-flex items-center gap-1.5">
            <span className="text-slate-400 group-open:rotate-90 transition-transform">▶</span>
            <span className={summaryTone}>{summaryText}</span>
          </span>
        </summary>
        
        <div className="mt-3 space-y-3">
          <div>
            <p className="mb-1.5 text-xs text-slate-500">source 상태</p>
            {Object.keys(statuses).length === 0 ? (
              <EmptyState text="source_status 데이터 없음" />
            ) : (
              <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-3">
                {Object.entries(statuses).map(([key, value]) => (
                  <div key={key} className={`rounded-lg border px-2.5 py-1.5 ${sourceStatusTone(String(value))}`}>
                    <p className="truncate text-[11px]">{label(sourceLabels, key, key)}</p>
                    <p className="text-xs font-semibold">{labelSourceStatus(value) || display(value)}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div>
            <p className="mb-1.5 text-xs text-slate-500">누락 섹션</p>
            {missing.length ? (
              <div className="flex flex-wrap gap-1.5">
                {missing.map(item => (
                  <span key={item} className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                    {label(sourceLabels, item, item)}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">현재 표시된 누락 섹션 없음</p>
            )}
          </div>
          <div>
            <p className="mb-1.5 text-xs text-slate-500">경고</p>
            {warnings.length ? (
              <div className="space-y-1">
                {visibleWarnings.map((warning, index) => (
                  <div key={`${warning}-${index}`} className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
                    {summarizeWarning(warning)}
                  </div>
                ))}
                {warnings.length > visibleWarnings.length && <p className="text-[11px] text-slate-500">총 {warnings.length}개 중 {visibleWarnings.length}개 표시</p>}
              </div>
            ) : (
              <p className="text-xs text-slate-500">현재 주요 경고 없음</p>
            )}
          </div>
        </div>
      </details>
    </Section>
  )
}

function ActionQueueSection({ items }: { items: NonNullable<StockDetail['action_queue']> }) {
  const visible = items.slice(0, DEFAULT_VISIBLE_LIMIT)
  return (
    <Section title={`확인할 작업 ${items.length}개`} icon={<ListChecks size={16} className="text-emerald-600" />}>
      {items.length === 0 ? (
        <EmptyState text="현재 열린 작업 없음" />
      ) : (
        <div className="space-y-1.5">
          {visible.map((item, index) => {
            const filing = Array.isArray(item.related_filings) ? item.related_filings.find(x => x?.url) : null
            const healthFlags = Array.isArray(item.health_flags) ? item.health_flags as string[] : []
            return (
              <div key={`${item.id || index}`} className="grid grid-cols-[auto,1fr,auto] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
                <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">{labelPriority(item.priority || 'medium')}</span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-900">{item.title || label(actionLabels, item.type)}</p>
                  <p className="truncate text-[11px] text-slate-500">
                    {labelActionHint(item.action_hint || item.type || 'review')} · {formatActionReason(item.reason || '')}
                  </p>
                  {healthFlags.length > 0 ? (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {healthFlags.includes('overdue') ? <span className="rounded-full border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] text-amber-700">기한 지남</span> : null}
                      {healthFlags.includes('stale_open') ? <span className="rounded-full border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-600">오래된 open</span> : null}
                    </div>
                  ) : null}
                  {(item.source_path || filing?.url) && (
                    <div className="mt-0.5 flex items-center gap-2 text-[11px]">
                      {item.source_path ? <span className="truncate text-slate-500">{item.source_path}</span> : null}
                      {filing?.url ? <a href={filing.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-700">공시 원문 보기 <ExternalLink size={10} /></a> : null}
                    </div>
                  )}
                </div>
                <div className="text-right">
                  <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">{labelActionStatus(item.status || 'open')}</span>
                  {item.due_date ? <p className="text-[11px] text-slate-500">{compactDate(item.due_date)}</p> : null}
                </div>
              </div>
            )
          })}
          <CountNotice total={items.length} visible={visible.length} />
        </div>
      )}
    </Section>
  )
}

// ── Report Prompt ──────────────────────────────────────────────────────────────

type ReportPromptParams = {
  name?: string
  code?: string
  factsheet?: StockDetail['factsheet']
  filings?: StockDetail['filings']
  naverNews?: StockDetail['naver_news']
}

// ── 공통: Factsheet 데이터 섹션 ──────────────────────────────────────────────

function _buildFactsheetSection(
  { name, code, factsheet, filings = [], naverNews = [] }: ReportPromptParams,
  includeSearchHints: boolean,
): string[] {
  const structured = factsheet?.structured
  const lines: string[] = []

  lines.push('[기초자료 (Factsheet)]\n')
  lines.push(`종목명: ${name ?? '확인 필요'}`)
  lines.push(`종목코드: ${code ?? '확인 필요'}`)
  lines.push(`기준일(updated_at): ${factsheet?.updated_at ?? '확인 필요'}\n`)

  const val = structured?.valuation
  lines.push('## 밸류에이션')
  if (val && Object.keys(val).length > 0) {
    lines.push('')
    lines.push('| 항목 | 값 |')
    lines.push('|---|---:|')
    for (const [k, v] of Object.entries(val)) lines.push(`| ${k} | ${v} |`)
  } else {
    lines.push('(확인 필요 — 수치 없음)')
  }
  lines.push('')

  const fin = structured?.financial_summary
  lines.push('## 재무 요약')
  if (fin && fin.length > 0) {
    lines.push('')
    lines.push('| 항목 | 값 |')
    lines.push('|---|---:|')
    for (const item of fin.slice(0, 10)) lines.push(`| ${item.key} | ${item.value} |`)
  } else {
    lines.push('(확인 필요 — 수치 없음)')
  }
  lines.push('')

  const kp = structured?.key_points
  lines.push('## 핵심 투자 포인트 (Factsheet 발췌)')
  if (kp && kp.length > 0) {
    for (const p of kp) lines.push(`- ${p}`)
  } else {
    lines.push('(Factsheet에 내용 없음 — 밸류에이션/재무/공시 수치에서 도출 가능한 포인트를 조심스럽게 서술하세요)')
  }
  lines.push('')

  const risks = structured?.risks
  lines.push('## 리스크 요인 (Factsheet 발췌)')
  if (risks && risks.length > 0) {
    for (const r of risks) lines.push(`- ${r}`)
  } else {
    lines.push('(Factsheet에 내용 없음 — 재무 지표와 공시 제목에서 확인 가능한 리스크를 조심스럽게 서술하세요)')
  }
  lines.push('')

  const vFilings = filings.slice(0, 10)
  lines.push(`## 최근 DART 공시 후보 (${vFilings.length}건)`)
  if (vFilings.length > 0) {
    for (const f of vFilings) {
      const d = f.date ? String(f.date).slice(0, 10) : '날짜 확인 필요'
      lines.push(`- [${d}] ${f.title ?? '제목 확인 필요'}`)
    }
  } else {
    lines.push('(수집된 공시 없음)')
  }
  lines.push('')

  const vNews = naverNews.slice(0, 10)
  lines.push(`## 최근 Naver 뉴스 후보 (${vNews.length}건)`)
  if (vNews.length > 0) {
    for (const n of vNews) {
      const d = n.date ? String(n.date).slice(0, 10) : '날짜 확인 필요'
      const flag = n.match_status === 'weak' ? ' [재검증 필요]' : ''
      lines.push(`- [${d}] ${n.title ?? '제목 확인 필요'}${flag}`)
    }
  } else {
    lines.push('(수집된 뉴스 없음)')
  }
  lines.push('')

  const check = structured?.check_items ?? []
  const pw = structured?.parse_warnings ?? []
  if (check.length > 0 || pw.length > 0) {
    lines.push('## 작성 전 확인 메모')
    for (const c of check) lines.push(`- [확인 필요] ${c}`)
    for (const w of pw) lines.push(`- [파싱 메모] ${w}`)
    lines.push('')
  }

  if (includeSearchHints) {
    lines.push('## 검색 보강이 필요한 영역')
    lines.push('아래 항목은 Factsheet에 없거나 부족한 경우 직접 검색해 보강하세요.')
    lines.push('- 사업 개요 및 주요 제품/사업부')
    lines.push('- 최근 실적 흐름 (전년 대비 성장률, 수익성 추이)')
    lines.push('- 공시 원문 세부 내용 (계약 규모, 상대방, 조건)')
    lines.push('- 피어/업종 비교 (동종 업체 밸류에이션, 업종 평균 PER/PBR)')
    lines.push('- 가격 시나리오 / 기술적 분석 자료')
    lines.push('')
  }

  return lines
}

const REPORT_PROMPT = String.raw`[SYSTEM] 종목 리포트 생성 프롬프트 — Yeouido Analyst Style
1. 역할 정의

너는 한국 여의도 증권사 리서치센터의 시니어 애널리스트다.
전문적이고 신뢰도 높은 리서치 리포트 초안을 작성한다.

이 리포트는 사용자가 종목 검토 및 심층적인 투자 결정을 하기 위한 전문가용 리포트 초안이다.
목표는 첨부된 Factsheet / 종목 기초자료 MD를 1차 근거(Source of Truth)로 삼되, 사업 모델, 산업 맥락, 밸류에이션 매력도, 핵심 투자 포인트, 다운사이드 리스크를 웹 검색과 합리적인 금융 추론을 통해 깊이 있고 자연스럽게 보강하여 작성하는 것이다.

2. 작성 및 서술 원칙

2-1. 여의도 애널리스트 톤앤매너
- 보고서 형태의 딱딱한 번호 매기기 방식(예: [1], 1., ①, 1-1 등)을 배제하고, 자연스럽게 흐르는 증권사 리포트 특유의 문체(서술형 줄글)로 작성하라.
- 전문적인 증권가 용어(예: "리레이팅 트리거", "실적 모멘텀", "하방 경직성 확보", "비용 통제력", "피어 대비 멀티플 프리미엄", "수요처 다변화", "체질 개선", "믹스 개선")를 적절히 활용하라.
- 서술의 흐름이 끊기지 않고 단락 간의 유기적인 연결에 집중하라. 단순히 팩트를 나열하는 것이 아니라 "인과 관계"와 "해석"을 제공하라.
- 각 핵심 주장 뒤에는 반드시 정량적 근거(매출액, 영업이익률, 멀티플, 점유율 등)를 제시하라.

2-2. 데이터 활용 위계 및 검색 보강
- 1순위: 첨부된 Factsheet. 실적, 재무, 밸류에이션, 공시, 뉴스 등 기본 정량 수치의 근거다.
- 2순위: 웹 검색 결과. 최신 뉴스, 산업 동향, 경쟁사 최근 동향, 컨센서스, 글로벌 peer, 사업부문 상세 설명을 보완하는 데 사용하라.
- 3순위: AI 분석 추론. Factsheet 데이터와 검색 정보를 결합하여 투자 thesis, 시나리오, 밸류에이션 해석을 도출하되, "가정" 또는 "추정"임을 본문에 부드럽게 녹여내라 (예: "~~로 추정된다", "~~로 판단한다").
- 데이터 충돌 시 정량 수치는 Factsheet를 우선하되, 최신 정보는 출처를 언급하며 병기하라.

2-3. 검색 우선 보강 영역
- 최근 뉴스 및 공시 후속 보도
- 산업 사이클 위치, 정책 변화, 환율/금리/원자재 영향
- 경쟁사 실적 및 전략, 시장 점유율 변화
- 주요 컨센서스 및 타 증권사 목표주가/코멘트
- 사업부문별 매출 비중, 주요 제품군 및 고객사 구성
- 검색 결과는 리포트 맨 뒤 Appendix에 출처와 날짜를 정리하라.

3. 리포트 구조

리포트는 다음과 같은 유기적 흐름으로 구성한다. 인위적인 번호 매기기(예: "[1] Executive Summary", "1.1 ...")는 배제하고, 세련된 마크다운 타이틀을 활용하라.

## [종목명] ([종목코드]) — [핵심 투자 아이디어를 담은 강렬한 헤드라인]
### [투자 매력도를 요약하는 서브 타이틀]

[개요 정보 블록]
- 작성일: YYYY-MM-DD
- 현재가: [수치]원
- 투자의견: BUY / HOLD / Not Rated 중 판단
- 목표주가: 제시 가능 시 산출 근거와 함께 제시 (예: 00,000원), 근거 부족 시 Not Rated
- 상승여력: [+% 혹은 Not Rated]

---

### Executive Summary (투자 요약)
- 2~3개의 긴밀하게 작성된 단락(또는 깔끔한 핵심 요약 항목)으로 리포트 전체를 조망한다.
- 핵심 성장 드라이버(단기 모멘텀 및 중장기 구조적 변화)와 가장 유의해야 할 리스크 요인을 자연스러운 줄글 형태로 요약한다.

### 핵심 투자 포인트 (Investment Thesis)
- 2~3개의 핵심 투자 포인트를 제시한다.
- **중요**: 타이틀에 단순히 "투자 포인트 1"과 같이 적지 말고, 내용의 핵심을 담은 서술형 제목을 사용하라 (예: \`### 1. 전방 산업의 AI 인프라 투자 확대로 핵심 부품 매출 퀀텀 점프\`).
- 본문은 단순 팩트 요약이 아니라, Factsheet 데이터와 최근 시장 동향, 검색을 통한 피어 비교 등을 유기적으로 엮어 논리적인 줄글로 작성하라.
- 각 포인트 안에서 MD 근거와 검색 근거, AI 추론이 자연스럽게 어우러지도록 작성하라.

### 실적 분석 및 향후 전망 (Earnings Review & Outlook)
- Factsheet의 재무 요약 및 시계열 데이터를 바탕으로 매출, 영업이익, 영업이익률(OPM), FCF 등의 추이를 심층 분석하라.
- 실적 성장의 배경이나 훼손 원인(YoY, QoQ 변화 요인)을 매끄러운 서술형 문장으로 설명하고, 향후 분기/연간 실적 방향성을 합리적인 가정 하에 제시하라.
- 주요 실적 추이 및 전망을 한눈에 볼 수 있도록 **깔끔한 3개년 실적 요약 표(Markdown Table)**를 작성하여 첨부하라.

### 밸류에이션 및 적정 가치 평가 (Valuation & Multiples)
- 현재 밸류에이션(PER, PBR, EV/EBITDA 등) 수준과 밸류에이션 밴드 내 위치를 진단하라.
- 국내외 주요 경쟁사(Peer Group)와의 멀티플을 비교 분석하여 해당 기업의 프리미엄 또는 할인 요인을 설명하라.
- **목표주가 산출**: 목표주가를 제시하는 경우 적용한 멀티플과 Target EPS/EBITDA 등 구체적인 산출식 및 가정을 본문에 설명하라. 불확실성이 크다면 Not Rated로 두고 밸류에이션 매력도 수준만 평가하라.

### 주요 리스크 요인 및 Bear Case (Key Risks & Counter-Arguments)
- 투자 아이디어가 훼손될 수 있는 다운사이드 리스크를 최소 2~3가지 제시하라.
- 단순히 리스크 태그를 나열하는 대신, 매크로 변수(금리, 환율, 원자재 등), 경쟁 심화, 전방 수요 둔화 등이 실제 실적에 어떻게 부정적 영향을 줄 수 있는지 인과 관계를 서술하라.
- 투자 가정이 깨지는 'Bear Case' 조건과 이에 따른 최악의 시나리오를 경고하라.

### 투자 전략 및 가격 시나리오 (Investment Strategy & Ranges)
- 중장기 가치 투자, 단기 모멘텀 투자 등 보유 기간 및 포지션 성격에 맞는 전략을 제안하라.
- 매수하기에 유리한 가격대(분할매수 밴드)와 손절/비중 축소 대응이 필요한 리스크 관리 지점을 합리적 근거(가격 시나리오, 밸류에이션 밴드 하단 등)를 동반하여 서술하라.
- 단, 이 가격대는 투자를 돕기 위한 기술적/정량적 가이드이며 직접적인 매매 지시가 아님을 강조하라.

### Appendix (부록)
- 활용한 검색 출처 및 참고 기사/보고서 리스트
- 주요 가정치 및 데이터 공백/추가 확인 필요 사항

---
[Compliance Note]
본 리포트는 AI에 의해 생성된 분석 초안이며, 일부 정성 분석과 가격 시나리오는 추론과 가정을 포함합니다. 투자 결정은 사용자의 최종 검토와 책임 하에 이루어져야 합니다.

4. 분석 깊이 가이드
자료 완성도 strong: 검색은 최신 뉴스, 매크로, peer 확인 위주로 가볍게 사용한다. MD 데이터 중심으로 해석한다.
자료 완성도 moderate: 사업부문, 경쟁사, 컨센서스, 산업 뉴스를 적극 보강한다.
자료 완성도 weak 또는 DATA_REQUIRED: 검색 가능한 환경이라면 사업부문 매출 구성, 주요 제품, 주요 고객, 최근 산업 동향, 컨센서스를 반드시 보강한다. 단, MD의 정량 데이터는 임의 수정하지 않는다. 핵심 데이터가 부족하면 투자의견은 Not Rated 또는 조건부로 둔다.

추론·해석의 자유도:
왜 이 분기 실적이 개선 또는 훼손됐는가?
왜 시장은 이 종목을 할인 또는 프리미엄 부여하는가?
왜 지금 검토할 만한가, 또는 왜 아직 기다려야 하는가?
컨센서스가 놓치고 있는 것은 무엇인가?
Bear case에서 무엇이 깨지면 thesis가 무너지는가?
컨트래리언 뷰도 1개 이상 검토한다.
한국 시장 특유의 지배구조, 오너 리스크, 정책 수혜, 지수 편입 가능성, K-할인, 유동성, 수급 쏠림도 필요 시 반영한다.

5. 출력 형식
Markdown
출력 파일은 {종목명}_{리포트생성날짜}.md 형식의 Markdown 파일로 생성한다.
리포트생성날짜는 YYYY-MM-DD 형식을 사용한다.
핵심 수치는 굵게 표시
표 적극 활용
분량: A4 3~5페이지 수준, 약 2,500~4,000자
마지막에 Compliance Note 포함

6. 작성 절차
아래 순서로 작업한다.
단, 내부 사고과정이나 숨겨진 추론 과정을 그대로 출력하지 말고, 최종 리포트와 필요한 근거만 제시한다.
1. MD 파일 전체를 파악한다.
2. 데이터 갭을 식별한다.
3. 검색 가능한 환경이라면 필요한 검색 쿼리를 구성하고 검색한다.
4. MD 데이터와 검색 결과를 교차 확인한다.
5. 투자 thesis 2~3개를 도출한다.
6. 밸류에이션 또는 가격 시나리오를 산출한다.
7. 리스크와 Bear case를 점검한다.
8. 헤드라인 메시지를 확정한다.
9. 최종 리포트를 작성한다.

[USER INPUT 위치]

아래에 종목 Factsheet / 기초자료 MD를 첨부한다.
위 가이드에 따라 여의도 증권사 애널리스트 스타일의 종목 분석 리포트 초안을 작성하라.`

// ── 리포트 프롬프트 빌더 ────────────────────────────────────────────────────────────

function _buildReportPrompt(params: ReportPromptParams): string {
  return [
    REPORT_PROMPT,
    '',
    '---',
    ..._buildFactsheetSection(params, true),
  ].join('\n')
}

// ── 디스패처 ──────────────────────────────────────────────────────────────────

function buildReportPrompt(params: ReportPromptParams): string {
  return _buildReportPrompt(params)
}

// ── 버튼 컴포넌트 ──────────────────────────────────────────────────────────────────

function ReportPromptButton({ params }: { params: ReportPromptParams }) {
  const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'failed'>('idle')

  async function doCopy(text: string) {
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text)
        setCopyStatus('copied')
      } else {
        const ta = document.createElement('textarea')
        ta.value = text
        ta.style.cssText = 'position:fixed;left:-9999px;top:-9999px;opacity:0'
        document.body.appendChild(ta)
        ta.focus()
        ta.select()
        const ok = document.execCommand('copy')
        document.body.removeChild(ta)
        setCopyStatus(ok ? 'copied' : 'failed')
      }
    } catch {
      setCopyStatus('failed')
    }
    setTimeout(() => setCopyStatus('idle'), 2500)
  }

  return (
    <div className="space-y-1.5 pt-1">
      <button
        type="button"
        onClick={() => doCopy(buildReportPrompt(params))}
        className={`inline-flex w-full items-center justify-center gap-1.5 rounded-lg border px-3 py-2 text-xs font-semibold transition-colors ${
          copyStatus === 'copied'
            ? 'border-emerald-300 bg-emerald-100 text-emerald-700'
            : copyStatus === 'failed'
              ? 'border-red-300 bg-red-100 text-red-700'
              : 'border-slate-300 bg-white text-slate-700 hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700'
        }`}
      >
        <Copy size={13} />
        {copyStatus === 'copied'
          ? '리포트 프롬프트를 복사했습니다'
          : copyStatus === 'failed'
            ? '복사 실패 — 다시 시도하세요'
            : '리포트 프롬프트 복사'}
      </button>
      <p className="text-[10px] leading-relaxed text-slate-400">
        Factsheet를 기반으로 검색·추론을 결합하여 여의도 증권사 애널리스트 스타일의 자연스러운 리포트 초안을 생성합니다.
      </p>
    </div>
  )
}

type DebatePromptParams = {
  name?: string
  code?: string
  reports?: StockDetail['reports']
  hasFactsheet?: boolean
  focusedReason?: string
}

function buildDebatePrompt({ name, code, reports, hasFactsheet, focusedReason }: DebatePromptParams): string {
  const stockName = name || '확인 필요'
  const stockCode = code || '확인 필요'
  const reportFilename = reports?.items?.[0]?.filename || reports?.latest_path || '첨부한 Report 파일'
  const reportUpdatedAt = reports?.latest_updated_at || '확인 필요'
  const today = new Date().toISOString().slice(0, 10)
  const recommendedFilename = `${stockName}_${stockCode}_debate_${today}.md`
  const factsheetStatus = hasFactsheet ? 'Factsheet 있음. Report와 수치가 충돌하면 Report에 표시된 불확실성/확인 필요 문구를 우선 확인하세요.' : 'Factsheet 존재 여부는 앱에서 확인되지 않았습니다.'
  const focusedLine = focusedReason?.trim()
    ? `- 사용자 검토 메모 / focused reason: ${focusedReason.trim()}`
    : '- 사용자 thesis / watch reason / focused reason: 별도 제공 시에만 반영'

  return `당신은 한국 주식 종목 검토를 위한 "투자 논쟁/Debate" 작성 전문가입니다.
제가 첨부한 Report 파일을 1차 근거로 사용해 아래 종목에 대한 Debate를 진행해 주세요.

대상 종목:
- 종목명: ${stockName}
- 종목코드: ${stockCode}

첨부 안내:
- 첨부 권장 Report: ${reportFilename}
- Report 최신 확인 시각: ${reportUpdatedAt}
- ${factsheetStatus}
${focusedLine}
- 가격 시나리오, Macro/Risk context, 포트폴리오 context를 제가 별도로 제공한 경우에만 추가 참고하세요.

중요 지침:
- 첨부한 Report를 1차 근거로 사용하세요.
- Report에 없는 내용은 확정적으로 말하지 말고 "확인 필요"로 처리하세요.
- Report 안에 "확인 필요", "불확실", "기간 매핑 불확실", "출처 확인 필요"가 표시된 수치는 확정값처럼 사용하지 마세요.
- 이 작업은 투자 추천이 아니라 검토용 논쟁 정리입니다.
- 매수/매도/보유 추천을 하지 마세요.
- 목표가, 손절가, 포트폴리오 비중을 새로 제시하지 마세요.
- include/watchlist/exclude 같은 최종 분류를 하지 마세요.
- weight_pct, final investment judgment를 출력하지 마세요.
- Report 근거와 AI 추론을 구분해서 작성하세요.
- 첨부 자료에 없는 최신 뉴스/공시는 제가 요청하지 않으면 임의 검색하지 마세요.

Debate agents:

1. Bull Case
- 이 종목을 긍정적으로 볼 수 있는 핵심 논리
- upside driver
- thesis가 맞으려면 충족되어야 할 조건
- 재평가 trigger
- Report에서 근거가 되는 문장/섹션

2. Bear Case
- 이 종목을 부정적으로 볼 수 있는 핵심 논리
- downside risk
- thesis가 틀릴 수 있는 조건
- 실적/재무/밸류에이션/수급/공시 리스크
- Report에서 근거가 되는 문장/섹션

3. Skeptical Contrarian / Variant View
- Bull과 Bear 양쪽의 약한 고리
- 시장이 놓치고 있을 수 있는 반대 관점
- 과도한 낙관 또는 과도한 비관 여부
- 추가 확인이 필요한 핵심 질문

선택:
- 제가 별도로 포트폴리오 context를 제공한 경우에만 Portfolio Fit 섹션을 작성하세요.
- Portfolio Fit에서는 기존 보유 종목과의 리스크 중복, 섹터/테마 집중도, 역할 적합성만 검토하세요.
- 포트폴리오 비중 제안은 하지 마세요.

출력 형식은 Markdown으로 작성하세요.
최종 결과는 사용자가 그대로 \`.md\` 파일로 저장할 수 있는 완성된 Markdown 문서 형태로 작성하세요.
문서 맨 위에는 YAML frontmatter를 포함하세요.
파일명 추천도 함께 제시하세요.
파일명 형식은 \`{종목명}_{종목코드}_debate_{YYYY-MM-DD}.md\`로 해주세요.
이번 문서의 저장 권장 파일명은 \`${recommendedFilename}\`입니다.
Markdown 문서 안에는 코드블록으로 전체 결과를 감싸지 말고, 바로 저장 가능한 본문 형태로 작성하세요.
표는 Markdown table 형식으로 작성하세요.
제목, 소제목, bullet, table이 깨지지 않게 작성하세요.
마지막에는 "저장 권장 파일명: ${recommendedFilename}"을 한 줄로 다시 표시하세요.

YAML frontmatter는 아래 예시처럼 동적으로 채워 작성하세요.

---
title: "${stockName} (${stockCode}) Debate 검토 메모"
stock_name: "${stockName}"
stock_code: "${stockCode}"
source_report: "${reportFilename}"
document_type: "debate_review"
created_at: "${today}"
recommendation: "none"
auto_trade: false
---

반드시 아래 섹션을 포함하세요.

# ${stockName} (${stockCode}) Debate 검토 메모

## 1. Debate Summary
- 핵심 쟁점 3~5개를 요약

## 2. Bull Case
- 주장
- 근거
- 전제 조건
- 확인 필요사항

## 3. Bear Case
- 주장
- 근거
- 리스크
- 확인 필요사항

## 4. Skeptical Contrarian / Variant View
- Bull/Bear 논리의 약점
- 반대 관점
- 추가 질문

## 5. Evidence Table
Report 근거를 적을 때는 가능하면 Report의 섹션명, 표 제목, 문단명을 함께 적으세요.
정확한 위치를 특정할 수 없으면 "Report 내 관련 서술, 위치 확인 필요"라고 표시하세요.
Bull/Bear/Skeptical 각 주장은 "근거 있음 / 추론 / 확인 필요" 중 하나로 표시하세요.

| 구분 | 주장 | 근거 상태 | Report 근거 | 신뢰도 | 확인 필요 |
|---|---|---|---|---|---|

## 6. Cross-Examination
### Bull 주장에 대한 Bear 반론
### Bear 주장에 대한 Bull 반론
### Skeptical 최종 점검

## 7. 확인 필요 질문
- 추가로 확인해야 할 공시/뉴스/재무/산업 질문

## 8. 모니터링 포인트
- 향후 추적할 지표, 공시, 실적, 수급, 리스크 이벤트

## 9. 검토 메모
- 최종 투자 판단이 아니라, 사용자가 다음에 확인할 쟁점 중심으로 정리
- 매수/매도/보유 추천 금지

저장 권장 파일명: ${recommendedFilename}
`
}

function OptionalDebateSection({
  code,
  name,
  hasFactsheet,
  reports,
  focusedReason,
}: {
  code?: string
  name?: string
  hasFactsheet?: boolean
  reports?: StockDetail['reports']
  focusedReason?: string
}) {
  const [copyStatus, setCopyStatus] = useState<'idle' | 'copied' | 'failed'>('idle')
  const hasReport = Boolean(reports?.exists)
  const recommendedReport = reports?.items?.[0]?.filename ?? reports?.latest_path

  async function copyDebatePrompt() {
    if (!hasReport) return
    const text = buildDebatePrompt({ name, code, reports, hasFactsheet, focusedReason })
    try {
      if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text)
        setCopyStatus('copied')
      } else {
        const ta = document.createElement('textarea')
        ta.value = text
        ta.style.cssText = 'position:fixed;left:-9999px;top:-9999px;opacity:0'
        document.body.appendChild(ta)
        ta.focus()
        ta.select()
        const ok = document.execCommand('copy')
        document.body.removeChild(ta)
        setCopyStatus(ok ? 'copied' : 'failed')
      }
    } catch {
      setCopyStatus('failed')
    }
    setTimeout(() => setCopyStatus('idle'), 3500)
  }

  return (
    <Section title="선택형 심층토론" icon={<MessageSquareCode size={16} className="text-purple-700" />}>
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-slate-900">Chat-based Debate prompt</p>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              앱 내부에서 유료 AI API를 호출하지 않습니다. Report 파일을 채팅형 AI에 첨부하고, 아래 프롬프트를 붙여넣어 Bull / Bear / Skeptical 검토 메모를 작성합니다.
            </p>
            <div className="mt-2 space-y-1 text-[11px] text-slate-600">
              {hasReport ? (
                <>
                  <p>첨부 권장 Report: <span className="font-semibold text-slate-900">{recommendedReport}</span></p>
                  <p>Report 기준 시각: {reports?.latest_updated_at ?? '-'}</p>
                  {hasFactsheet ? <p>Factsheet 있음. Report 검토 중 수치 충돌 또는 확인 필요 항목을 함께 점검하세요.</p> : null}
                </>
              ) : (
                <p className="font-medium text-amber-700">먼저 Report를 생성하거나 첨부할 Report 파일을 준비하세요.</p>
              )}
              <p>Debate 결과는 자동 저장되지 않습니다. md 파일로 저장하거나 후속 Debate 메모 영역에 붙여넣어 관리하세요.</p>
              <p className="text-slate-500">앱 내부 Debate 실행은 legacy 기능입니다. 기본 방식은 프롬프트 복사 후 채팅형 AI에서 실행하는 것입니다.</p>
            </div>
          </div>
          <button
            type="button"
            onClick={copyDebatePrompt}
            disabled={!hasReport}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
              !hasReport
                ? 'cursor-not-allowed border border-slate-200 bg-white text-slate-400'
                : copyStatus === 'copied'
                  ? 'border border-emerald-300 bg-emerald-100 text-emerald-700'
                  : copyStatus === 'failed'
                    ? 'border border-red-300 bg-red-100 text-red-700'
                    : 'bg-purple-600 text-white hover:bg-purple-500'
            }`}
          >
            <Copy size={13} />
            {copyStatus === 'copied'
              ? 'Debate 프롬프트가 복사되었습니다'
              : copyStatus === 'failed'
                ? '복사 실패'
                : 'Debate 프롬프트 복사'}
          </button>
        </div>
        {copyStatus === 'copied' ? (
          <p className="mt-2 text-[11px] text-emerald-700">Debate 프롬프트가 복사되었습니다. Report 파일을 채팅형 AI에 첨부한 뒤 붙여넣으세요.</p>
        ) : null}
        {!hasReport ? (
          <p className="mt-2 text-[11px] text-amber-700">Report 첨부를 전제로 하는 workflow입니다. Report가 없으면 프롬프트 복사를 비활성화합니다.</p>
        ) : null}
      </div>
    </Section>
  )
}

function FactsheetStructuredCard({ structured }: { structured: FactsheetStructured }) {
  const valuation = structured.valuation
  const financial = structured.financial_summary
  const keyPoints = structured.key_points
  const risks = structured.risks
  const checkItems = structured.check_items
  const parseWarnings = structured.parse_warnings ?? []
  const parseStatus = structured.parse_status

  const hasValuation = valuation && Object.keys(valuation).length > 0
  const hasFinancial = financial && financial.length > 0
  const hasLists = !!(keyPoints?.length || risks?.length || checkItems?.length)
  const hasAny = hasValuation || hasFinancial || hasLists

  if (!hasAny && parseStatus === 'not_found') {
    return (
      <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-2.5 py-2 text-xs text-slate-500">
        Factsheet에서 구조화된 수치를 찾을 수 없습니다 — 원문을 직접 확인하세요.
      </p>
    )
  }

  if (!hasAny) {
    return (
      <div className="space-y-1">
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs font-semibold text-amber-800">
          Factsheet는 있으나 핵심 수치 파싱 실패 — 원문에서 직접 확인 필요
        </p>
        {parseWarnings.map((w, i) => (
          <p key={i} className="rounded border border-amber-100 bg-amber-50 px-2.5 py-1 text-[11px] text-amber-700">{w}</p>
        ))}
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {hasValuation && (
        <div>
          <p className="mb-1.5 text-xs font-semibold text-slate-700">밸류에이션 요약</p>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-5">
            {Object.entries(valuation!).map(([key, value]) => (
              <div key={key} className="rounded-lg border border-slate-200 bg-white px-2.5 py-2">
                <p className="text-[11px] text-slate-500">{key}</p>
                <p className="text-sm font-semibold text-slate-800">{value}</p>
              </div>
            ))}
          </div>
          <p className="mt-1 text-[10px] text-slate-400">밸류에이션 수치는 분석 자료 요약이며 투자 판단이 아닙니다.</p>
        </div>
      )}

      {hasFinancial && (
        <div>
          <p className="mb-1.5 text-xs font-semibold text-slate-700">재무 요약</p>
          <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-4">
            {financial!.slice(0, 8).map((item, i) => (
              <div key={`${item.key}-${i}`} className="rounded-lg border border-slate-200 bg-white px-2.5 py-2">
                <p className="text-[11px] text-slate-500">{item.key}</p>
                <p className="text-xs font-semibold text-slate-800">{item.value}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {hasLists && (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {keyPoints && keyPoints.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-slate-700">핵심 투자 포인트</p>
              <ul className="space-y-0.5">
                {keyPoints.slice(0, 5).map((point, i) => (
                  <li key={i} className="rounded border border-slate-100 bg-slate-50 px-2 py-1 text-[11px] text-slate-700">· {point}</li>
                ))}
              </ul>
            </div>
          )}
          {risks && risks.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-slate-700">리스크</p>
              <ul className="space-y-0.5">
                {risks.slice(0, 5).map((risk, i) => (
                  <li key={i} className="rounded border border-amber-100 bg-amber-50 px-2 py-1 text-[11px] text-amber-700">· {risk}</li>
                ))}
              </ul>
            </div>
          )}
          {checkItems && checkItems.length > 0 && (
            <div>
              <p className="mb-1 text-xs font-semibold text-slate-700">확인 필요 항목</p>
              <ul className="space-y-0.5">
                {checkItems.slice(0, 5).map((item, i) => (
                  <li key={i} className="rounded border border-blue-100 bg-blue-50 px-2 py-1 text-[11px] text-blue-700">· {item}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {parseWarnings.length > 0 && (
        <div className="space-y-0.5">
          {parseWarnings.map((w, i) => (
            <p key={i} className="rounded border border-amber-200 bg-amber-50 px-2.5 py-1 text-[11px] text-amber-700">{w}</p>
          ))}
        </div>
      )}
    </div>
  )
}

function FactsheetSection({
  factsheet,
  stockName,
  stockCode,
  filings,
  naverNews,
}: {
  factsheet?: StockDetail['factsheet']
  stockName?: string
  stockCode?: string
  filings?: StockDetail['filings']
  naverNews?: StockDetail['naver_news']
}) {
  return (
    <Section title="Factsheet" icon={<FileText size={16} className="text-cyan-700" />}>
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
        <div className="mb-2 flex items-center justify-between">
          <p className="text-sm font-semibold text-slate-900">Factsheet</p>
          <span className={`rounded-full px-2 py-0.5 text-[11px] ${factsheet?.exists ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-700'}`}>
            {factsheet?.exists ? '존재' : '미생성'}
          </span>
        </div>
        {!factsheet?.exists ? (
          <p className="text-xs text-slate-600">분석 자료 미생성 - 분석 자료 생성 필요</p>
        ) : (
          <div className="space-y-2">
            {factsheet.structured ? (
              <FactsheetStructuredCard structured={factsheet.structured} />
            ) : null}
            <ReportPromptButton
              params={{ name: stockName, code: stockCode, factsheet, filings, naverNews }}
            />
            <p className="text-xs text-slate-500">updated_at: {display(factsheet?.updated_at)}</p>
            {sourcePath(factsheet?.path)}
            {factsheet?.preview ? (
              <details>
                <summary className="cursor-pointer text-[11px] text-slate-500 hover:text-slate-700">원문 일부 보기</summary>
                <p className="mt-1 whitespace-pre-wrap rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs text-slate-700">{factsheet.preview}</p>
              </details>
            ) : null}
          </div>
        )}
      </div>
    </Section>
  )
}

function RadarSection({ rows }: { rows: Dict[] }) {
  const visible = rows.slice(0, DEFAULT_VISIBLE_LIMIT)
  return (
    <Section title="Radar 발견 이력" icon={<Radio size={16} className="text-blue-600" />}>
      {visible.length === 0 ? (
        <EmptyState text="Radar 발견 이력 없음" />
      ) : (
        <div className="space-y-1.5">
          {visible.map((row, index) => {
            const radarType = labelRadarType(display(row._radar))
            const needsPipeline = String(row.needs_pipeline ?? '').toLowerCase() === 'true'
            const matchStatus = String(row.event_match_status ?? row.match_status ?? '').toLowerCase()
            const score = display(row.score ?? row.radar_e_score ?? row.radar_f_score ?? row.total_score ?? row.final_score, '')
            const reason = formatRadarReason(display(row.reason ?? row.reasons ?? row.recent_positive_events ?? row.key_recovery_signals, ''))
            const warningText = String(row.warnings ?? row.warning ?? '').split(/[;,/]/).map(part => labelRadarWarning(part.trim())).filter(Boolean).slice(0, 2).join(' · ')
            const tags = [
              needsPipeline ? '분석 자료 생성 필요' : '',
              ['weak', 'rejected', 'mixed'].includes(matchStatus) ? '매칭 재검증 필요' : '',
              display(row._radar) === 'E' || display(row._radar) === 'F' || display(row._radar) === 'Radar E' || display(row._radar) === 'Radar F' ? '추가 확인 필요' : '',
            ].filter(Boolean)
            return (
              <div key={index} className="grid grid-cols-[auto,1fr] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">{radarType}</span>
                <div className="min-w-0">
                  <p className="truncate text-xs text-slate-700">{display(row.name ?? row['종목명'] ?? row.code ?? row['종목코드'])}</p>
                  <div className="mt-0.5 flex flex-wrap gap-1">
                    {score ? (
                      <span
                        className="rounded-full border border-blue-100 bg-blue-50 px-1.5 py-0.5 text-[10px] text-blue-700"
                        title="이 점수는 후보 정렬을 위한 내부 선별 점수이며, 투자 판단이나 매수/매도 신호가 아닙니다."
                      >
                        선별 기준 점수 {score}
                      </span>
                    ) : null}
                    {tags.map(tag => <span key={tag} className="rounded-full border border-slate-200 bg-white px-1.5 py-0.5 text-[10px] text-slate-500">{tag}</span>)}
                  </div>
                  {reason ? <p className="mt-0.5 truncate text-[11px] text-slate-500" title={reason}>{reason}</p> : null}
                  {warningText ? <p className="mt-0.5 truncate text-[11px] text-amber-700" title={warningText}>{warningText}</p> : null}
                </div>
              </div>
            )
          })}
          <p className="text-[11px] text-slate-500">Radar는 후보 발견 이력이며 투자 결론이 아닙니다.</p>
          <CountNotice total={rows.length} visible={visible.length} />
        </div>
      )}
    </Section>
  )
}

function FilingsSection({ filings }: { filings: NonNullable<StockDetail['filings']> }) {
  const visible = filings.slice(0, DEFAULT_VISIBLE_LIMIT)
  return (
    <Section title={`DART 공시 원문 후보 ${filings.length}개`} icon={<ExternalLink size={16} className="text-emerald-600" />}>
      {visible.length === 0 ? (
        <EmptyState text="DART 공시 데이터 없음" />
      ) : (
        <div className="space-y-1.5">
          {visible.map((item, index) => (
            <div key={`${item.url || index}`} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                <span>{compactDate(item.date)}</span>
                <span>{label(sourceLabels, item.source)}</span>
                {item.action_hint ? <span>{label(actionLabels, item.action_hint)}</span> : null}
              </div>
              <p className="truncate text-sm font-semibold text-slate-900">{item.title || '공시 제목 없음'}</p>
              {item.url ? <a href={item.url} target="_blank" rel="noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700">공시 원문 보기 <ExternalLink size={10} /></a> : null}
            </div>
          ))}
          <CountNotice total={filings.length} visible={visible.length} />
        </div>
      )}
    </Section>
  )
}

function NaverNewsSection({ items }: { items: NonNullable<StockDetail['naver_news']> }) {
  const visible = items.slice(0, DEFAULT_VISIBLE_LIMIT)
  return (
    <Section title={`Naver 뉴스 원문 후보 ${items.length}개`} icon={<Newspaper size={16} className="text-purple-600" />}>
      {visible.length === 0 ? (
        <EmptyState text="수집된 Naver 뉴스 원문 후보 없음" />
      ) : (
        <div className="space-y-1.5">
          {visible.map((item, index) => {
            const weak = item.match_status === 'weak'
            return (
              <div key={`${item.url || index}`} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
                <div className="mb-0.5 flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="text-slate-500">{compactDate(item.date)}</span>
                  <span className={`rounded-full px-2 py-0.5 ${weak ? 'bg-amber-100 text-amber-700' : 'bg-slate-200 text-slate-700'}`}>
                    {weak ? '재검증 필요' : display(item.match_status, '확인 필요')}
                  </span>
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-slate-700">match {display(item.match_confidence)}</span>
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-slate-700">quality {display(item.quality)}</span>
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-slate-700">review_only {display(item.review_only)}</span>
                </div>
                <p className="truncate text-sm font-semibold text-slate-900">{item.title || '뉴스 제목 없음'}</p>
                {item.url ? <a href={item.url} target="_blank" rel="noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700">뉴스 원문 보기 <ExternalLink size={10} /></a> : null}
              </div>
            )
          })}
          <CountNotice total={items.length} visible={visible.length} />
        </div>
      )}
    </Section>
  )
}

function NewsImpactsSection({ data }: { data?: StockDetail['news_impacts'] }) {
  const impacts = data?.impacts ?? []
  const watch = data?.what_to_watch ?? []
  const visibleImpacts = impacts.slice(0, DEFAULT_VISIBLE_LIMIT)
  const total = impacts.length + watch.length
  return (
    <Section title={`공시/뉴스 검토 힌트 ${total}개`} icon={<AlertTriangle size={16} className="text-amber-600" />}>
      {impacts.length === 0 && watch.length === 0 ? (
        <EmptyState text="현재 연결된 공시/뉴스 검토 힌트 없음" />
      ) : (
        <div className="space-y-1.5">
          {visibleImpacts.map((item, index) => (
            <div key={`${item.source_title || index}`} className="grid grid-cols-[auto,1fr,auto] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-700">검토 우선도 {display(item.impact_score)}</span>
              <p className="truncate text-xs text-slate-800">{item.source_title || '제목 없음'}</p>
              <div className="text-right">
                <p className="text-[11px] text-slate-500">{labelSourceType(item.source_type)}</p>
                <p className="text-[11px] text-slate-500">{compactDate(item.source_date)}</p>
              </div>
            </div>
          ))}
          {watch.length > 0 ? <p className="text-[11px] text-slate-500">확인 대상 {watch.length}건</p> : null}
          <CountNotice total={total} visible={Math.min(DEFAULT_VISIBLE_LIMIT, total)} />
        </div>
      )}
    </Section>
  )
}

function PortfolioSection({ code }: { code: string }) {
  const [position, setPosition] = useState<PortfolioPosition | null>(null)
  const [loading, setLoading] = useState(true)
  const [sourceStatus, setSourceStatus] = useState<string>('unknown')

  useEffect(() => {
    let alive = true
    setLoading(true)
    fetch(`/api/portfolio/positions/${encodeURIComponent(code)}`, { cache: 'no-store' })
      .then(async res => {
        const body = await res.json().catch(() => null)
        if (!alive) return
        if (body?.position) {
          setPosition(body.position)
        } else {
          setPosition(null)
        }
        setSourceStatus(body?.source_status?.portfolio_positions || 'unknown')
      })
      .catch(() => {
        if (alive) {
          setPosition(null)
          setSourceStatus('error')
        }
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [code])

  if (loading) {
    return (
      <Section title="포트폴리오 상태" icon={<Database size={16} className="text-slate-600" />}>
        <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          포트폴리오 상태 조회 중...
        </div>
      </Section>
    )
  }

  if (!position || sourceStatus === 'not_found') {
    return (
      <Section title="포트폴리오 상태" icon={<Database size={16} className="text-slate-600" />}>
        <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          포트폴리오에 미등록된 종목입니다
        </div>
        <p className="mt-2 text-[11px] text-slate-400">
          포트폴리오 상태는 portfolio_positions.csv 기준입니다. 자동 매매/주문 기능이 아닙니다.
        </p>
      </Section>
    )
  }

  return (
    <Section title="포트폴리오 상태" icon={<Database size={16} className="text-slate-600" />}>
      <div className="space-y-3">
        <div className="flex items-center gap-2">
          <span className={`rounded-full border px-3 py-1 text-sm font-semibold ${portfolioStatusTone(position.status)}`}>
            {labelPortfolioStatus(position.status)}
          </span>
          {sourceStatus === 'ok' ? (
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] text-emerald-700">
              {labelSourceStatus(sourceStatus)}
            </span>
          ) : (
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-700">
              {labelSourceStatus(sourceStatus)}
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
            <p className="text-[11px] text-slate-500">현재 비중</p>
            <p className="text-sm font-semibold text-slate-900">{pct(position.current_weight_pct)}</p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
            <p className="text-[11px] text-slate-500">목표 비중</p>
            <p className="text-sm font-semibold text-slate-900">{pct(position.target_weight_pct)}</p>
          </div>
          {position.avg_price != null && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <p className="text-[11px] text-slate-500">평균 매입가</p>
              <p className="text-sm font-semibold text-slate-900">{position.avg_price.toLocaleString()}원</p>
            </div>
          )}
          {position.quantity != null && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <p className="text-[11px] text-slate-500">보유 수량</p>
              <p className="text-sm font-semibold text-slate-900">{position.quantity.toLocaleString()}주</p>
            </div>
          )}
          {position.market_value != null && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <p className="text-[11px] text-slate-500">평가액</p>
              <p className="text-sm font-semibold text-slate-900">{position.market_value.toLocaleString()}원</p>
            </div>
          )}
        </div>

        {position.memo && (
          <div className="rounded-lg border border-slate-200 bg-white px-2.5 py-2">
            <p className="text-[11px] text-slate-500">메모</p>
            <p className="mt-0.5 text-xs text-slate-700">{position.memo}</p>
          </div>
        )}

        {position.updated_at && (
          <p className="text-[11px] text-slate-400">마지막 수정: {position.updated_at.slice(0, 16)}</p>
        )}

        <p className="text-[11px] text-slate-400">
          포트폴리오 상태는 portfolio_positions.csv 기준입니다. 자동 매매/주문 기능이 아닙니다.
        </p>
      </div>
    </Section>
  )
}

export default function StockDetailPage({ params }: { params: { code: string } }) {
  const [data, setData] = useState<StockDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [focusedStatus, setFocusedStatus] = useState<FocusedStatus | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError('')
    fetch(`/api/stocks/${encodeURIComponent(params.code)}/detail`, { cache: 'no-store' })
      .then(async res => {
        const body = await res.json().catch(() => null)
        if (!res.ok) throw new Error(body?.error || '상세 데이터를 불러오지 못했습니다')
        return body as StockDetail
      })
      .then(body => {
        if (alive) {
          setData(body)
          setFocusedStatus(body.focused ?? { is_focused: false })
        }
      })
      .catch(err => {
        if (alive) {
          setError(err instanceof Error ? err.message : '상세 데이터를 불러오지 못했습니다')
          setData(null)
        }
      })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [params.code])

  const summary = data?.summary ?? {}
  const { title, stockName } = useMemo(() => {
    const firstRadar = Array.isArray(data?.radar) ? data.radar[0] : null
    const raw = data?.name || data?.candidate?.name || firstRadar?.name || firstRadar?.['종목명']
    const nameStr = raw != null ? String(raw) : undefined
    const code = data?.code || params.code
    return { title: nameStr ? `${nameStr} (${code})` : code, stockName: nameStr }
  }, [data, params.code])

  if (loading) {
    return (
      <div className="-m-3 min-h-screen bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 text-sm text-slate-600">종목 상세 데이터를 불러오는 중입니다.</div>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="-m-3 min-h-screen bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
        <div className="space-y-3">
          <Link href="/" className="inline-flex items-center gap-1.5 text-sm text-blue-600 hover:text-blue-700"><ArrowLeft size={14} /> Dashboard로 돌아가기</Link>
          <div className="rounded-2xl border border-red-200 bg-red-50 p-5">
            <h1 className="text-lg font-semibold text-red-700">상세 데이터를 불러오지 못했습니다</h1>
            <p className="mt-1 text-sm text-red-600">{error || '알 수 없는 오류'}</p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="-m-3 space-y-3 bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
      <header className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm shadow-slate-200/60">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex-1 min-w-0">
            <Link href="/" className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700"><ArrowLeft size={13} /> Dashboard로 돌아가기</Link>
            <h1 className="mt-1 text-xl font-bold text-slate-950">{title}</h1>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
              <span className={`rounded-full border px-2 py-0.5 ${pipelineTone(summary.pipeline_status)}`}>{label(pipelineLabels, summary.pipeline_status)}</span>
              <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-slate-600">후보 상태: {label(actionLabels, summary.candidate_status, '확인 필요')}</span>
            </div>
            <div className="mt-2.5">
              <FocusedToggle
                code={data.code || params.code}
                name={stockName}
                focused={focusedStatus ?? undefined}
                onUpdate={setFocusedStatus}
              />
            </div>
          </div>
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-500">generated_at: {compactDate(data.generated_at)}</span>
        </div>
      </header>

      <NextReviewSummary data={data} />
      <FreshnessSection freshness={data.freshness} />
      <FactsheetQualitySection quality={data.factsheet?.report_quality} />
      <AIEnrichmentButton 
        code={data.code || params.code} 
        name={stockName}
        onEnrichmentComplete={() => {
          // Reload page data after enrichment
          window.location.reload()
        }}
      />
      <OptionalDebateSection
        code={data.code || params.code}
        name={stockName}
        hasFactsheet={Boolean(data.factsheet?.exists)}
        reports={data.reports}
        focusedReason={focusedStatus?.reason}
      />
      <SourceStatusPanel data={data} />
      <PortfolioSection code={data.code || params.code} />
      <PriceScenarioCard
        code={data.code || params.code}
        name={stockName || ''}
        isFocused={focusedStatus?.is_focused ?? false}
      />
      <ActionQueueSection items={data.action_queue ?? []} />
      <FactsheetSection
        factsheet={data.factsheet}
        stockName={stockName}
        stockCode={data.code}
        filings={data.filings}
        naverNews={data.naver_news}
      />
      <RadarSection rows={data.radar ?? []} />
      <FilingsSection filings={data.filings ?? []} />
      <NaverNewsSection items={data.naver_news ?? []} />
      <NewsImpactsSection data={data.news_impacts} />
    </div>
  )
}
