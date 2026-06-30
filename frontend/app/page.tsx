'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ListChecks,
  MessageSquareCode,
  PieChart,
  Radio,
  Zap,
} from 'lucide-react'
import { Decision, Factsheet, Portfolio, isDebateV2Decision } from '@/lib/types'
import DecisionCard from '@/components/DecisionCard'
import MarketSnapshotCard, { MarketSnapshot } from '@/components/MarketSnapshotCard'
import UpcomingEventsCard, { UpcomingEventsData } from '@/components/UpcomingEventsCard'
import ActionQueueCard, { ActionQueueData } from '@/components/ActionQueueCard'
import NewsImpactCard from '@/components/NewsImpactCard'
import type { NewsImpactsData } from '@/lib/newsImpactTypes'
import { labelSource, labelSourceStatus, summarizeWarning } from '@/lib/labels'
import DashboardRefreshButton from '@/components/DashboardRefreshButton'

type RefreshStatus = {
  status?: string
  generated_at?: string
  summary?: {
    total_steps?: number
    completed_steps?: number
    failed_steps?: string[]
    warning_count?: number
  }
  dependency_warnings?: string[]
}

type ArtifactFreshnessEntry = { status?: string; age_hours?: number }

type LatestDiff = {
  diff_available?: boolean
  from?: string | null
  to?: string | null
  summary?: {
    new_action_items?: number
    removed_action_items?: number
    action_status_changed?: number
    new_news_impacts?: number
    removed_news_impacts?: number
    market_regime_changed?: boolean
    risk_meter_delta?: number | null
  }
  warnings?: string[]
  error?: string
}

const PIPELINE_STEPS = [
  { href: '/radar', icon: Radio, label: 'Radar 스크리너', desc: '룰 기반 후보 발견 결과를 확인합니다.' },
  { href: '/pipeline', icon: Zap, label: '분석 자료 생성', desc: 'Factsheet 생성과 데이터 보강 흐름을 확인합니다.' },
  { href: '/debate', icon: MessageSquareCode, label: 'Debate 결과', desc: '검토 메모와 debate 결과를 확인합니다.' },
]

const STOCK_COLORS = [
  '#2563EB', '#059669', '#D97706', '#DC2626', '#7C3AED',
  '#0891B2', '#EA580C', '#65A30D', '#DB2777', '#0D9488',
]

function formatKRW(value: number) {
  if (!Number.isFinite(value)) return '-'
  if (value >= 100_000_000) return `${(value / 100_000_000).toFixed(1)}억`
  if (value >= 10_000) return `${Math.round(value / 10_000)}만`
  return Math.round(value).toLocaleString('ko-KR')
}

function normalizedStatus(value?: string) {
  return String(value || 'open').trim().toLowerCase()
}

function normalizedPriority(value?: string) {
  return String(value || '').trim().toLowerCase()
}

function statusTone(status?: string) {
  const value = String(status || '').trim().toLowerCase()
  if (value === 'error' || value === 'expired') return 'border-red-200 bg-red-50 text-red-700'
  if (value === 'missing' || value === 'stale' || value === 'partial') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (value === 'not_implemented') return 'border-slate-200 bg-slate-100 text-slate-600'
  if (value === 'cached' || value === 'fallback') return 'border-blue-200 bg-blue-50 text-blue-700'
  return 'border-emerald-200 bg-emerald-50 text-emerald-700'
}

function flattenSourceStatus(label: string, sourceStatus?: Record<string, string>) {
  return Object.entries(sourceStatus ?? {}).map(([source, status]) => ({ label, source, status }))
}

function isWatchStatus(status?: string) {
  const value = String(status || '').trim().toLowerCase()
  // Exclude "not_configured" - it's not a warning, just means user hasn't set up portfolio yet
  return value && value !== 'ok' && value !== 'fresh' && value !== 'updated' && value !== 'not_configured'
}

function TodayWorkSummary({ 
  data, 
  refreshStatus, 
  artifactFreshness 
}: { 
  data: ActionQueueData | null
  refreshStatus: RefreshStatus | null
  artifactFreshness: Record<string, ArtifactFreshnessEntry>
}) {
  const items = Array.isArray(data?.items) ? data.items : []
  const openItems = items.filter(item => normalizedStatus(item.status) === 'open')
  const doneCount = data?.summary?.done_count ?? items.filter(item => normalizedStatus(item.status) === 'done').length
  const snoozedCount = data?.summary?.snoozed_count ?? items.filter(item => normalizedStatus(item.status) === 'snoozed').length
  const countByType = (type: string) => openItems.filter(item => item.type === type).length
  const highCount = openItems.filter(item => normalizedPriority(item.priority) === 'high').length
  
  // Data health summary
  const sourceStatuses = Object.values(data?.source_status ?? {}).map(value => String(value || '').toLowerCase())
  const hasDataIssues = sourceStatuses.some(value => ['error', 'expired', 'partial'].includes(value))
  const dataStatusLabel = hasDataIssues ? '주의 필요' : '사용 가능'
  
  // Refresh status
  const refreshStatusValue = refreshStatus?.status ?? 'missing'
  const genAt = refreshStatus?.generated_at ?? ''

  const metrics: Array<[string, number]> = [
    ['열린 작업', openItems.length],
    ['우선 확인', highCount],
    ['기초자료 생성 필요', countByType('pipeline_required')],
    ['AI 보강 가능', countByType('ai_enrichment_available')],
    ['리스크 점검', countByType('risk_check')],
  ]

  return (
    <section className="rounded-2xl border border-blue-100 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="mb-3 flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <ListChecks size={16} className="text-blue-600" />
            <h2 className="text-sm font-semibold text-slate-950">오늘 할 일 요약</h2>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-500">오늘 확인할 작업과 데이터 상태를 요약합니다.</p>
        </div>
        <Link href="/action-queue" className="whitespace-nowrap text-xs font-medium text-blue-600 hover:text-blue-700">
          전체 작업 보기
        </Link>
      </div>
      <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
        {metrics.map(([label, value]) => (
          <div key={label} className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2">
            <p className="text-[11px] text-slate-500">{label}</p>
            <p className="mt-0.5 text-lg font-semibold text-slate-950">{value}</p>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-slate-500">
        <span>데이터 상태: <span className={hasDataIssues ? 'font-medium text-amber-700' : 'font-medium text-emerald-700'}>{dataStatusLabel}</span></span>
        <span>마지막 갱신: {genAt || '확인 필요'}</span>
        {(doneCount > 0 || snoozedCount > 0) && (
          <span>완료 {doneCount}개 · 보류 {snoozedCount}개</span>
        )}
      </div>
    </section>
  )
}

function DataHealthDetails({
  marketSnapshot,
  upcomingEvents,
  actionQueue,
  newsImpacts,
}: {
  marketSnapshot: MarketSnapshot | null
  upcomingEvents: UpcomingEventsData | null
  actionQueue: ActionQueueData | null
  newsImpacts: NewsImpactsData | null
}) {
  const marketWarnings = Array.isArray(marketSnapshot?.warnings) ? marketSnapshot.warnings.filter(Boolean) : []
  const eventWarnings = Array.isArray(upcomingEvents?.warnings) ? upcomingEvents.warnings.filter(Boolean) : []
  const queueWarnings = Array.isArray(actionQueue?.warnings) ? actionQueue.warnings.filter(Boolean) : []
  const newsWarnings = Array.isArray(newsImpacts?.warnings) ? newsImpacts.warnings.filter(Boolean) : []
  const allWarnings = [...marketWarnings, ...eventWarnings, ...queueWarnings, ...newsWarnings]
  
  // Filter out informational warnings that are not actionable
  const actionableWarnings = allWarnings.filter(w => {
    const lower = w.toLowerCase()
    return !lower.includes('수동 입력') &&
           !lower.includes('excel 업로드 기준 사용 중') &&
           !lower.includes('excel 업로드 값이') &&
           !lower.includes('excel 업로드 최근') &&
           !lower.includes('포트폴리오 미설정') &&
           !lower.includes('not_configured') &&
           !lower.includes('테마 데이터')
  })
  
  const sourceEntries = [
    ...flattenSourceStatus('시장', marketSnapshot?.source_status),
    ...flattenSourceStatus('일정', upcomingEvents?.source_status),
    ...flattenSourceStatus('작업', actionQueue?.source_status),
    ...flattenSourceStatus('공시/뉴스', newsImpacts?.source_status),
  ]
  const watchSources = sourceEntries.filter(entry => isWatchStatus(entry.status))
  const errorCount = sourceEntries.filter(entry => ['error', 'expired'].includes(String(entry.status).toLowerCase())).length
  const partialCount = sourceEntries.filter(entry => String(entry.status).toLowerCase() === 'partial').length
  const staleCount = sourceEntries.filter(entry => String(entry.status).toLowerCase() === 'stale').length
  const missingCount = sourceEntries.filter(entry => String(entry.status).toLowerCase() === 'missing').length
  const okCount = sourceEntries.filter(entry => ['ok', 'fresh', 'updated'].includes(String(entry.status).toLowerCase())).length
  const cachedCount = sourceEntries.filter(entry => ['cached', 'fallback'].includes(String(entry.status).toLowerCase())).length
  const notImplementedCount = sourceEntries.filter(entry => String(entry.status).toLowerCase() === 'not_implemented').length
  const visibleWarnings = actionableWarnings.slice(0, 2)
  const visibleSources = watchSources.slice(0, 3)

  // Check for Excel-uploaded market data and portfolio status
  const manualMarketDataStatus = marketSnapshot?.source_status?.market_data_manual
  const isExcelMarketData =
    manualMarketDataStatus === 'ok:excel' || manualMarketDataStatus === 'partial:excel'
  const portfolioStatus = actionQueue?.source_status?.portfolio
  const isPortfolioNotConfigured = portfolioStatus === 'not_configured'

  return (
    <details className="group rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
      <summary className="cursor-pointer list-none">
        <div className="flex items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <AlertTriangle size={16} className="text-slate-500" />
              <h2 className="text-sm font-semibold text-slate-950">데이터 상태 상세</h2>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              {actionableWarnings.length > 0 ? `조치 필요 ${actionableWarnings.length}개` : '정상 범위'}
              {isExcelMarketData && ' · 시장 데이터 Excel 업로드 반영 중'}
              {isPortfolioNotConfigured && ' · 포트폴리오 미설정'}
            </p>
          </div>
          <span className="text-xs font-medium text-blue-600 group-open:hidden">펼치기</span>
          <span className="hidden text-xs font-medium text-blue-600 group-open:inline">접기</span>
        </div>
      </summary>

      <div className="mt-4 space-y-4">
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-700">ok {okCount}</span>
          <span className="rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-blue-700">cached {cachedCount}</span>
          {partialCount > 0 && <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-700">partial {partialCount}</span>}
          {staleCount > 0 && <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-700">stale {staleCount}</span>}
          {missingCount > 0 && <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-amber-700">missing {missingCount}</span>}
          {errorCount > 0 && <span className="rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-red-700">error {errorCount}</span>}
          {notImplementedCount > 0 && <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-slate-600">미구현 {notImplementedCount}</span>}
        </div>

        {visibleWarnings.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">조치 필요한 경고</p>
            <div className="space-y-1">
              {visibleWarnings.map((warning, index) => (
                <div key={`${warning}-${index}`} className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-xs text-amber-800">
                  <span title={warning}>{summarizeWarning(warning)}</span>
                </div>
              ))}
              {actionableWarnings.length > visibleWarnings.length && (
                <p className="text-[11px] text-slate-500">외 {actionableWarnings.length - visibleWarnings.length}개</p>
              )}
            </div>
          </div>
        )}

        {visibleSources.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">확인 필요한 source</p>
            <div className="flex flex-wrap gap-1.5">
              {visibleSources.map(entry => (
                <span
                  key={`${entry.label}-${entry.source}-${entry.status}`}
                  className={`rounded-full border px-2 py-0.5 text-[11px] ${statusTone(entry.status)}`}
                  title={`${entry.label}: ${entry.source} = ${entry.status}`}
                >
                  {entry.label} · {labelSource(entry.source)}: {labelSourceStatus(entry.status)}
                </span>
              ))}
              {watchSources.length > visibleSources.length && (
                <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-[11px] text-slate-500">
                  외 {watchSources.length - visibleSources.length}개
                </span>
              )}
            </div>
          </div>
        )}
      </div>
    </details>
  )
}

function SystemStatusCard({
  refreshStatus,
  artifactFreshness,
}: {
  refreshStatus: RefreshStatus | null
  artifactFreshness: Record<string, ArtifactFreshnessEntry>
}) {
  const status = refreshStatus?.status ?? 'missing'
  const genAt = refreshStatus?.generated_at ?? ''
  const warningCount = refreshStatus?.summary?.warning_count ?? 0
  const failedSteps = refreshStatus?.summary?.failed_steps ?? []
  const freshnessVals = Object.values(artifactFreshness)
  const staleCount = freshnessVals.filter(v => v.status === 'stale').length
  const missingCount = freshnessVals.filter(v => v.status === 'missing').length
  const errorCount = freshnessVals.filter(v => v.status === 'error').length

  function statusBadge(s: string) {
    if (s === 'ok') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
    if (s === 'warning' || s === 'partial') return 'border-amber-200 bg-amber-50 text-amber-700'
    if (s === 'error') return 'border-red-200 bg-red-50 text-red-700'
    return 'border-slate-200 bg-slate-100 text-slate-600'
  }

  function statusLabel(s: string) {
    const map: Record<string, string> = {
      ok: '정상', warning: '주의', partial: '일부 실패',
      error: '오류', missing: '상태 확인 필요', stale: '오래됨',
    }
    return map[s] ?? s
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
      <div className="mb-2 flex flex-col gap-1.5 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-2">
          <CheckCircle2 size={15} className="text-slate-600" />
          <h2 className="text-sm font-semibold text-slate-950">오늘 운영 상태</h2>
          <span className={`rounded-full border px-2 py-0.5 text-[11px] ${statusBadge(status)}`}>
            {statusLabel(status)}
          </span>
        </div>
        <p className="text-[11px] text-slate-500">마지막 갱신: {genAt || '확인 필요'}</p>
      </div>
      <div className="grid grid-cols-2 gap-1.5 md:grid-cols-5">
        {([
          ['주의', warningCount, warningCount > 0 ? 'amber' : ''],
          ['실패 단계', failedSteps.length, failedSteps.length > 0 ? 'red' : ''],
          ['오래된 데이터', staleCount, staleCount > 0 ? 'amber' : ''],
          ['미수집/누락', missingCount, missingCount > 0 ? 'amber' : ''],
          ['오류', errorCount, errorCount > 0 ? 'red' : ''],
        ] as [string, number, string][]).map(([label, value, tone]) => (
          <div key={label} className={`rounded-lg border px-2.5 py-1.5 ${tone === 'red' ? 'border-red-200 bg-red-50' : tone === 'amber' ? 'border-amber-200 bg-amber-50' : 'border-slate-200 bg-slate-50'}`}>
            <p className="text-[11px] text-slate-500">{label}</p>
            <p className={`text-sm font-semibold ${tone === 'red' ? 'text-red-700' : tone === 'amber' ? 'text-amber-700' : 'text-slate-900'}`}>{value}개</p>
          </div>
        ))}
      </div>
      {failedSteps.length > 0 && (
        <p className="mt-2 text-[11px] text-red-700">실패 단계: {failedSteps.slice(0, 5).join(', ')}{failedSteps.length > 5 ? ` 외 ${failedSteps.length - 5}개` : ''}</p>
      )}
    </section>
  )
}

function StockWorkConcentration({ data }: { data: ActionQueueData | null }) {
  const stocks = data?.groups?.stocks ?? []
  const sorted = [...stocks]
    .sort((a, b) =>
      (b.open_count ?? 0) - (a.open_count ?? 0) ||
      (b.high_priority_count ?? 0) - (a.high_priority_count ?? 0)
    )
    .slice(0, 5)

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
      <div className="mb-2 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-slate-950">종목별 작업 현황</h2>
          <p className="mt-0.5 text-[11px] text-slate-500">작업이 몰린 종목입니다. 투자 추천이 아닙니다.</p>
        </div>
        <Link href="/action-queue" className="whitespace-nowrap text-[11px] font-medium text-blue-600 hover:text-blue-700">전체 보기</Link>
      </div>
      {sorted.length === 0 ? (
        <p className="text-sm text-slate-500">종목별 열린 작업 없음</p>
      ) : (
        <div className="space-y-1.5">
          {sorted.map((stock, index) => (
            <div key={stock.code ?? `swc-${index}`} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <div className="mb-0.5">
                {stock.code ? (
                  <Link href={`/stocks/${encodeURIComponent(stock.code)}`} className="text-sm font-semibold text-blue-600 hover:text-blue-700">
                    {stock.name ?? stock.code}{stock.name && stock.code ? ` (${stock.code})` : ''}
                  </Link>
                ) : (
                  <p className="text-sm font-semibold text-slate-950">{stock.name ?? '-'}</p>
                )}
              </div>
              <div className="flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-slate-500">
                <span>열림 {stock.open_count ?? 0}</span>
                {(stock.high_priority_count ?? 0) > 0 && <span className="text-red-700">중요 {stock.high_priority_count}</span>}
                {(stock.pipeline_required_count ?? 0) > 0 && <span>분석 자료 {stock.pipeline_required_count}</span>}
                {(stock.risk_check_count ?? 0) > 0 && <span className="text-amber-700">리스크 점검 {stock.risk_check_count}</span>}
                {(stock.overdue_count ?? 0) > 0 && <span className="text-amber-700">기한 지남 {stock.overdue_count}</span>}
                {(stock.stale_open_count ?? 0) > 0 && <span>오래된 open {stock.stale_open_count}</span>}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function LatestChangeSummary({
  diff,
  loading,
  error,
}: {
  diff: LatestDiff | null
  loading: boolean
  error: string
}) {
  if (loading) {
    return (
      <section className="animate-pulse rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="mb-2 h-4 w-32 rounded bg-slate-100" />
        <div className="grid grid-cols-2 gap-1.5 md:grid-cols-4">
          {[1, 2, 3, 4].map(i => <div key={i} className="h-10 rounded-lg bg-slate-100" />)}
        </div>
      </section>
    )
  }
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-950">최근 변화</h2>
        <Link href="/history" className="whitespace-nowrap text-[11px] font-medium text-blue-600 hover:text-blue-700">운영 이력에서 자세히 보기</Link>
      </div>
      {error ? (
        <p className="text-xs text-slate-500">최근 변화 정보를 불러오지 못했습니다.</p>
      ) : !diff?.diff_available ? (
        <p className="text-xs text-slate-500">비교할 이전 snapshot 없음</p>
      ) : (
        <>
          <p className="mb-2 text-[11px] text-slate-500">{diff.from} → {diff.to} snapshot 비교</p>
          <div className="grid grid-cols-2 gap-1.5 md:grid-cols-4">
            {([
              ['새 작업', diff.summary?.new_action_items ?? 0, ''],
              ['사라진 작업', diff.summary?.removed_action_items ?? 0, 'snapshot 비교에서 빠진 작업. 완료 확인 아님'],
              ['새 검토 힌트', diff.summary?.new_news_impacts ?? 0, ''],
              ['시장 맥락 변화', diff.summary?.market_regime_changed ? '있음' : '없음',
                typeof diff.summary?.risk_meter_delta === 'number'
                  ? `delta ${diff.summary.risk_meter_delta > 0 ? '+' : ''}${diff.summary.risk_meter_delta}`
                  : ''],
            ] as [string, string | number, string][]).map(([label, value, note]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                <p className="text-[11px] text-slate-500">{label}</p>
                <p className="text-sm font-semibold text-slate-950">{value}</p>
                {note && <p className="text-[10px] text-slate-400">{note}</p>}
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  )
}

function ReferenceAnalysisSection({
  decisions,
  factsheets,
  loading,
}: {
  decisions: Decision[]
  factsheets: Factsheet[]
  loading: boolean
}) {
  const v2Decisions = decisions.filter(isDebateV2Decision)
  const legacyDecisions = decisions.filter(d => !isDebateV2Decision(d))

  return (
    <details className="group rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <summary className="cursor-pointer list-none">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-slate-950">참고용 기준 분석 영역</p>
            <p className="mt-1 text-xs text-slate-500">
              KPI, 분석 자료 생성 링크, 선택형 심층 검토 결과를 참고 정보로 접어 놓습니다.
            </p>
          </div>
          <span className="text-xs font-medium text-blue-600 group-open:hidden">펼치기</span>
          <span className="hidden text-xs font-medium text-blue-600 group-open:inline">접기</span>
        </div>
      </summary>

      <div className="mt-5 space-y-7">
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
            <p className="mb-2 text-xs text-slate-500">분석 종목</p>
            <p className="text-2xl font-bold text-blue-700">
              {factsheets.length}<span className="ml-1 text-sm font-normal text-slate-500">개</span>
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
            <p className="mb-2 text-xs text-slate-500">Debate v2</p>
            <p className="text-2xl font-bold text-purple-700">
              {v2Decisions.length}<span className="ml-1 text-sm font-normal text-slate-500">건</span>
            </p>
          </div>
          <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
            <p className="mb-2 text-xs text-slate-500">Legacy Debate</p>
            <p className="text-2xl font-bold text-slate-700">
              {legacyDecisions.length}<span className="ml-1 text-sm font-normal text-slate-500">건</span>
            </p>
          </div>
        </div>

        <div>
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">참고용 분석 자료 생성 링크</h2>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {PIPELINE_STEPS.map((step, index) => (
              <Link
                key={step.href}
                href={step.href}
                className="group flex items-start gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-5 transition-colors hover:border-blue-200 hover:bg-blue-50/60"
              >
                <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-blue-50 transition-colors group-hover:bg-blue-100">
                  <step.icon size={17} className="text-blue-600" />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-medium text-slate-500">STEP {index + 1}</p>
                    <ArrowRight size={14} className="text-slate-400 transition-colors group-hover:text-blue-600" />
                  </div>
                  <p className="mt-0.5 text-sm font-semibold text-slate-950">{step.label}</p>
                  <p className="mt-1 text-xs text-slate-500">{step.desc}</p>
                </div>
              </Link>
            ))}
          </div>
        </div>

        <div>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">선택형 심층 검토 결과</h2>
            <Link href="/debate" className="text-xs font-medium text-blue-600 hover:text-blue-700">전체 보기</Link>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {[1, 2].map(index => <div key={index} className="h-56 animate-pulse rounded-2xl border border-slate-200 bg-slate-50" />)}
            </div>
          ) : decisions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-10 text-center">
              <MessageSquareCode size={32} className="mx-auto mb-3 text-slate-400" />
              <p className="text-sm text-slate-500">심층 검토 결과 없음</p>
              <p className="mt-1 text-xs text-slate-400">필요한 경우 debate 화면에서 확인하세요.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {decisions.slice(0, 4).map((decision, index) => <DecisionCard key={index} d={decision} />)}
            </div>
          )}
        </div>
      </div>
    </details>
  )
}

export default function Dashboard() {
  const [decisions, setDecisions] = useState<Decision[]>([])
  const [factsheets, setFactsheets] = useState<Factsheet[]>([])
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null)
  const [marketSnapshot, setMarketSnapshot] = useState<MarketSnapshot | null>(null)
  const [snapshotLoading, setSnapshotLoading] = useState(true)
  const [snapshotRefreshing, setSnapshotRefreshing] = useState(false)
  const [snapshotError, setSnapshotError] = useState('')
  const [upcomingEvents, setUpcomingEvents] = useState<UpcomingEventsData | null>(null)
  const [eventsLoading, setEventsLoading] = useState(true)
  const [eventsRefreshing, setEventsRefreshing] = useState(false)
  const [eventsError, setEventsError] = useState('')
  const [actionQueue, setActionQueue] = useState<ActionQueueData | null>(null)
  const [queueLoading, setQueueLoading] = useState(true)
  const [queueRefreshing, setQueueRefreshing] = useState(false)
  const [queueError, setQueueError] = useState('')
  const [newsImpacts, setNewsImpacts] = useState<NewsImpactsData | null>(null)
  const [newsImpactLoading, setNewsImpactLoading] = useState(true)
  const [newsImpactRefreshing, setNewsImpactRefreshing] = useState(false)
  const [newsImpactError, setNewsImpactError] = useState('')
  const [loading, setLoading] = useState(true)
  const [refreshStatus, setRefreshStatus] = useState<RefreshStatus | null>(null)
  const [artifactFreshness, setArtifactFreshness] = useState<Record<string, ArtifactFreshnessEntry>>({})
  const [latestDiff, setLatestDiff] = useState<LatestDiff | null>(null)
  const [latestDiffLoading, setLatestDiffLoading] = useState(true)
  const [latestDiffError, setLatestDiffError] = useState('')

  const loadDashboardSnapshot = useCallback(async () => {
    setSnapshotLoading(true)
    setSnapshotError('')
    setEventsLoading(true)
    setEventsError('')
    setQueueLoading(true)
    setQueueError('')
    setNewsImpactLoading(true)
    setNewsImpactError('')
    try {
      const res = await fetch('/api/dashboard', { cache: 'no-store' })
      const data = await res.json().catch(() => null)
      if (!res.ok) {
        const message = data?.error ?? 'Dashboard 데이터를 불러오지 못했습니다.'
        setSnapshotError(message)
        setEventsError(message)
        setQueueError(message)
        setNewsImpactError(message)
        setMarketSnapshot(null)
        setUpcomingEvents(null)
        setActionQueue(null)
        setNewsImpacts(null)
      } else {
        setMarketSnapshot(data?.market_snapshot ?? null)
        setUpcomingEvents(data?.upcoming_events ?? null)
        setActionQueue(data?.action_queue ?? null)
        setNewsImpacts(data?.news_impacts ?? null)
        setRefreshStatus(data?.refresh_status ?? null)
        setArtifactFreshness(data?.artifact_freshness ?? {})
      }
    } catch {
      setSnapshotError('Dashboard API 연결 실패')
      setEventsError('Dashboard API 연결 실패')
      setQueueError('Dashboard API 연결 실패')
      setNewsImpactError('Dashboard API 연결 실패')
      setMarketSnapshot(null)
      setUpcomingEvents(null)
      setActionQueue(null)
      setNewsImpacts(null)
    } finally {
      setSnapshotLoading(false)
      setEventsLoading(false)
      setQueueLoading(false)
      setNewsImpactLoading(false)
    }
  }, [])

  const refreshMarketSnapshot = useCallback(async () => {
    setSnapshotRefreshing(true)
    setSnapshotError('')
    try {
      const res = await fetch('/api/market/snapshot/update', { method: 'POST' })
      const data = await res.json().catch(() => null)
      if (!res.ok) setSnapshotError(data?.error ?? '시장 스냅샷을 갱신하지 못했습니다.')
      else setMarketSnapshot(data ?? null)
    } catch {
      setSnapshotError('시장 스냅샷을 갱신하지 못했습니다.')
    } finally {
      setSnapshotRefreshing(false)
      await loadDashboardSnapshot()
    }
  }, [loadDashboardSnapshot])

  const refreshUpcomingEvents = useCallback(async () => {
    setEventsRefreshing(true)
    setEventsError('')
    try {
      const res = await fetch('/api/events/upcoming/update', { method: 'POST' })
      const data = await res.json().catch(() => null)
      if (!res.ok) setEventsError(data?.error ?? '예정 이벤트를 갱신하지 못했습니다.')
      else setUpcomingEvents(data ?? null)
    } catch {
      setEventsError('예정 이벤트를 갱신하지 못했습니다.')
    } finally {
      setEventsRefreshing(false)
      await loadDashboardSnapshot()
    }
  }, [loadDashboardSnapshot])

  const refreshActionQueue = useCallback(async () => {
    setQueueRefreshing(true)
    setQueueError('')
    try {
      const res = await fetch('/api/action-queue/update', { method: 'POST' })
      const data = await res.json().catch(() => null)
      if (!res.ok) setQueueError(data?.error ?? '확인할 작업을 갱신하지 못했습니다.')
      else setActionQueue(data ?? null)
    } catch {
      setQueueError('확인할 작업을 갱신하지 못했습니다.')
    } finally {
      setQueueRefreshing(false)
      await loadDashboardSnapshot()
    }
  }, [loadDashboardSnapshot])

  const refreshNewsImpacts = useCallback(async () => {
    setNewsImpactRefreshing(true)
    setNewsImpactError('')
    try {
      const res = await fetch('/api/news-impacts/update', { method: 'POST' })
      const data = await res.json().catch(() => null)
      if (!res.ok) setNewsImpactError(data?.error ?? '공시/뉴스 검토 힌트를 갱신하지 못했습니다.')
      else setNewsImpacts(data ?? null)
    } catch {
      setNewsImpactError('공시/뉴스 검토 힌트를 갱신하지 못했습니다.')
    } finally {
      setNewsImpactRefreshing(false)
      await loadDashboardSnapshot()
    }
  }, [loadDashboardSnapshot])

  const loadLatestDiff = useCallback(async () => {
    setLatestDiffLoading(true)
    setLatestDiffError('')
    try {
      const res = await fetch('/api/history/latest-diff', { cache: 'no-store' })
      const data = await res.json().catch(() => null)
      if (!res.ok) {
        setLatestDiffError(data?.error ?? '최근 변화를 불러오지 못했습니다.')
        setLatestDiff(null)
      } else {
        setLatestDiff(data ?? null)
      }
    } catch {
      setLatestDiffError('최근 변화를 불러오지 못했습니다.')
      setLatestDiff(null)
    } finally {
      setLatestDiffLoading(false)
    }
  }, [])

  useEffect(() => {
    Promise.all([
      fetch('/api/decisions').then(r => r.json()).catch(() => []),
      fetch('/api/factsheets').then(r => r.json()).catch(() => []),
    ]).then(([dec, fs]) => {
      setDecisions(Array.isArray(dec) ? dec : [])
      setFactsheets(Array.isArray(fs) ? fs : [])
    }).finally(() => setLoading(false))

    const saved = localStorage.getItem('portfolio')
    if (saved) {
      try { setPortfolio(JSON.parse(saved)) } catch {}
    }
    loadDashboardSnapshot()
    loadLatestDiff()
  }, [loadDashboardSnapshot, loadLatestDiff])

  const v2Decisions = decisions.filter(isDebateV2Decision)
  const legacyDecisions = decisions.filter(d => !isDebateV2Decision(d))
  const totalWeight = portfolio?.stocks.reduce((sum, stock) => sum + stock.weight, 0) ?? 0
  const dashboardGeneratedAt =
    refreshStatus?.generated_at ||
    actionQueue?.generated_at ||
    marketSnapshot?.generated_at ||
    upcomingEvents?.generated_at ||
    newsImpacts?.generated_at ||
    ''

  return (
    <div className="-m-3 min-h-screen space-y-3 bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
      <header className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm shadow-slate-200/70 md:px-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-blue-600">Operation Board</p>
            <h1 className="mt-1 text-xl font-bold text-slate-950">오늘 확인할 작업을 먼저 점검하세요</h1>
            <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500">
              Action Queue와 데이터 상태를 먼저 확인하고, 시장·일정·공시/뉴스는 검토 맥락으로 사용합니다.
            </p>
          </div>
          <div className="inline-flex w-fit items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600">
            <span className="font-medium text-slate-700">최근 생성</span>
            <span>{dashboardGeneratedAt || '확인 필요'}</span>
          </div>
        </div>
      </header>

      <MarketSnapshotCard
        snapshot={marketSnapshot}
        mode="full"
        previewSummaryLimit={2}
        loading={snapshotLoading}
        refreshing={snapshotRefreshing}
        error={snapshotError}
        onRefresh={refreshMarketSnapshot}
      />

      <div className="flex flex-col gap-2 rounded-xl border border-slate-200 bg-white p-4">
        <DashboardRefreshButton onComplete={() => loadDashboardSnapshot()} />
        <p className="text-xs text-slate-500">
          시장 맥락, 이벤트, 작업 목록, 포트폴리오 상태를 다시 생성합니다.
          Radar 후보 생성은 Radar 화면에서 실행합니다.
        </p>
      </div>

      <TodayWorkSummary 
        data={actionQueue} 
        refreshStatus={refreshStatus}
        artifactFreshness={artifactFreshness}
      />

      <ActionQueueCard
        data={actionQueue}
        mode="preview"
        previewLimit={5}
        loading={queueLoading}
        refreshing={queueRefreshing}
        error={queueError}
        onRefresh={refreshActionQueue}
      />

      <div className="grid grid-cols-1 gap-3">
        <UpcomingEventsCard
          data={upcomingEvents}
          mode="preview"
          previewLimit={3}
          loading={eventsLoading}
          refreshing={eventsRefreshing}
          error={eventsError}
          onRefresh={refreshUpcomingEvents}
        />
      </div>

      <NewsImpactCard
        data={newsImpacts}
        mode="preview"
        previewImpactLimit={3}
        previewWatchLimit={3}
        loading={newsImpactLoading}
        refreshing={newsImpactRefreshing}
        error={newsImpactError}
        onRefresh={refreshNewsImpacts}
      />

      <div className="rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <PieChart size={17} className="text-emerald-600" />
            <p className="text-sm font-semibold text-slate-950">포트폴리오 현황</p>
          </div>
          <Link href="/portfolio" className="text-xs font-medium text-blue-600 hover:text-blue-700">
            관리 보기
          </Link>
        </div>

        {!portfolio || portfolio.stocks.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-center">
            <p className="text-xs text-slate-500">포트폴리오 데이터 없음 (상세는 포트폴리오 페이지에서 확인)</p>
            <Link href="/portfolio" className="mt-0.5 inline-block text-[11px] text-blue-600 hover:text-blue-700">
              포트폴리오 페이지 이동
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="mb-4 flex justify-between text-sm">
              <span className="text-slate-500">총 금액</span>
              <span className="font-bold text-slate-950">₩{formatKRW(portfolio.totalValue)}</span>
            </div>

            {portfolio.stocks.map((stock, index) => {
              const targetValue = portfolio.totalValue * (stock.weight / 100)
              const color = STOCK_COLORS[index % STOCK_COLORS.length]
              return (
                <div key={stock.id}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span className="h-2 w-2 flex-shrink-0 rounded-full" style={{ background: color }} />
                      <span className="font-medium text-slate-900">{stock.name}</span>
                      {stock.ticker && <span className="text-slate-500">{stock.ticker}</span>}
                    </div>
                    <div className="flex items-center gap-3 text-slate-500">
                      <span>₩{formatKRW(targetValue)}</span>
                      <span className="w-10 text-right font-semibold text-slate-900">{stock.weight}%</span>
                    </div>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${Math.min(stock.weight * 5, 100)}%`, background: color }}
                    />
                  </div>
                </div>
              )
            })}

            <div className="mt-2 flex justify-between border-t border-slate-200 pt-2 text-xs">
              <span className="text-slate-500">총 배분</span>
              <span className={totalWeight > 100 ? 'font-semibold text-amber-700' : 'font-semibold text-emerald-700'}>
                {totalWeight.toFixed(1)}%
              </span>
            </div>
          </div>
        )}
      </div>

      <details className="group rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
        <summary className="cursor-pointer list-none">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-sm font-semibold text-slate-950">참고용 기존 분석 영역</p>
              <p className="mt-1 text-xs text-slate-500">
                KPI, 분석 자료 생성 링크, 최근 debate 결과는 운영 흐름 하단의 참고 정보로 접어 둡니다.
              </p>
            </div>
            <span className="text-xs font-medium text-blue-600 group-open:hidden">펼치기</span>
            <span className="hidden text-xs font-medium text-blue-600 group-open:inline">접기</span>
          </div>
        </summary>

        <div className="mt-5 space-y-7">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <p className="mb-2 text-xs text-slate-500">분석 종목</p>
              <p className="text-2xl font-bold text-blue-700">
                {factsheets.length}<span className="ml-1 text-sm font-normal text-slate-500">개</span>
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <p className="mb-2 text-xs text-slate-500">Debate v2</p>
              <p className="text-2xl font-bold text-purple-700">
                {v2Decisions.length}<span className="ml-1 text-sm font-normal text-slate-500">건</span>
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4">
              <p className="mb-2 text-xs text-slate-500">Legacy Debate</p>
              <p className="text-2xl font-bold text-slate-700">
                {legacyDecisions.length}<span className="ml-1 text-sm font-normal text-slate-500">건</span>
              </p>
            </div>
          </div>

          <div>
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">참고용 분석 자료 생성 링크</h2>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {PIPELINE_STEPS.map((step, index) => (
                <Link
                  key={step.href}
                  href={step.href}
                  className="group flex items-start gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-5 transition-colors hover:border-blue-200 hover:bg-blue-50/60"
                >
                  <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-blue-50 transition-colors group-hover:bg-blue-100">
                    <step.icon size={17} className="text-blue-600" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-medium text-slate-500">STEP {index + 1}</p>
                      <ArrowRight size={14} className="text-slate-400 transition-colors group-hover:text-blue-600" />
                    </div>
                    <p className="mt-0.5 text-sm font-semibold text-slate-950">{step.label}</p>
                    <p className="mt-1 text-xs text-slate-500">{step.desc}</p>
                  </div>
                </Link>
              ))}
            </div>
          </div>

          <div>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">최근 debate 검토 결과</h2>
              <Link href="/debate" className="text-xs font-medium text-blue-600 hover:text-blue-700">전체 보기</Link>
            </div>

            {loading ? (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {[1, 2].map(index => <div key={index} className="h-56 animate-pulse rounded-2xl border border-slate-200 bg-slate-50" />)}
              </div>
            ) : decisions.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-10 text-center">
                <MessageSquareCode size={32} className="mx-auto mb-3 text-slate-400" />
                <p className="text-sm text-slate-500">Debate 검토 결과 없음</p>
                <p className="mt-1 text-xs text-slate-400">필요한 경우 debate 화면에서 확인하세요.</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {decisions.slice(0, 2).map((decision) => (
                  <DecisionCard key={decision.ticker || (decision as any).code} d={decision} />
                ))}
              </div>
            )}
          </div>
        </div>
      </details>
    </div>
  )
}