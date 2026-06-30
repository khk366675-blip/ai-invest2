'use client'

import { useState } from 'react'
import Link from 'next/link'
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, ExternalLink, ListChecks, RefreshCw } from 'lucide-react'
import {
  formatActionReason,
  formatSourceList,
  labelActionHint,
  labelActionStatus,
  labelActionType,
  labelPriority,
  labelSource,
  labelSourceStatus,
  summarizeWarning,
} from '@/lib/labels'

export type RelatedFiling = {
  title?: string
  date?: string
  url?: string
  impact_score?: number
  direction?: string
  action_hint?: string
}

export type ActionQueueItem = {
  id?: string
  type?: string
  priority?: 'low' | 'medium' | 'high' | string
  status?: string
  source?: string
  code?: string
  name?: string
  title?: string
  reason?: string
  action_hint?: string
  related_event_date?: string | null
  due_date?: string | null
  related_filings?: RelatedFiling[]
  health_flags?: string[]
  age_reference_date?: string | null
  age_days?: number | null
  user_note?: string
  snoozed_until?: string | null
  state_updated_at?: string | null
  metadata?: Record<string, unknown>
}

export type ActionQueueData = {
  generated_at?: string
  items?: ActionQueueItem[]
  summary?: {
    total_items?: number
    high_priority_count?: number
    pipeline_required_count?: number
    debate_rerun_count?: number
    risk_check_count?: number
    data_required_count?: number
    ai_enrichment_available_count?: number
    review_count?: number
    open_count?: number
    done_count?: number
    snoozed_count?: number
  }
  health?: {
    open_count?: number
    high_priority_open_count?: number
    overdue_count?: number
    stale_open_count?: number
    grouped_stock_count?: number
    expired_snooze_count?: number
  }
  groups?: {
    stocks?: Array<{
      code?: string
      name?: string
      open_count?: number
      high_priority_count?: number
      pipeline_required_count?: number
      risk_check_count?: number
      review_count?: number
      data_required_count?: number
      overdue_count?: number
      stale_open_count?: number
      types?: string[]
      latest_due_date?: string | null
      item_ids?: string[]
    }>
    ungrouped?: {
      open_count?: number
      high_priority_count?: number
      pipeline_required_count?: number
      risk_check_count?: number
      review_count?: number
      data_required_count?: number
      overdue_count?: number
      stale_open_count?: number
      types?: string[]
      item_ids?: string[]
    }
  }
  warnings?: string[]
  source_status?: Record<string, string>
}

type Props = {
  data: ActionQueueData | null
  mode?: 'full' | 'preview'
  previewLimit?: number
  loading?: boolean
  refreshing?: boolean
  error?: string
  focusedCodes?: Set<string>
  onRefresh?: () => void
}

function priorityBadge(priority?: string) {
  if (priority === 'high') return 'border-red-200 bg-red-50 text-red-700'
  if (priority === 'medium') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function typeBadge(type?: string) {
  if (type === 'risk_check') return 'bg-red-50 text-red-700'
  if (type === 'pipeline_required' || type === 'data_required') return 'bg-blue-50 text-blue-700'
  if (type === 'ai_enrichment_available') return 'bg-violet-50 text-violet-700'
  if (type === 'debate_rerun') return 'bg-purple-50 text-purple-700'
  if (type === 'portfolio_update') return 'bg-emerald-50 text-emerald-700'
  return 'bg-slate-100 text-slate-600'
}

function compactDate(value?: string | null) {
  if (!value) return ''
  const parts = value.split('-')
  if (parts.length === 3) return `${parts[1]}/${parts[2]}`
  return value
}

function itemFilings(item: ActionQueueItem): RelatedFiling[] {
  const metadataFilings = Array.isArray(item.metadata?.related_filings)
    ? item.metadata.related_filings as RelatedFiling[]
    : []
  return Array.isArray(item.related_filings) && item.related_filings.length > 0
    ? item.related_filings
    : metadataFilings
}

function normalizedStatus(status?: string) {
  return String(status || 'open').trim().toLowerCase()
}

function normalizedPriority(priority?: string) {
  return String(priority || '').trim().toLowerCase()
}

function isOpenItem(item: ActionQueueItem) {
  return normalizedStatus(item.status) === 'open'
}

function HealthBadges({ item }: { item: ActionQueueItem }) {
  const flags = Array.isArray(item.health_flags) ? item.health_flags : []
  if (flags.length === 0) return null
  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5">
      {flags.includes('overdue') && (
        <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] text-amber-700">
          기한 지남
        </span>
      )}
      {flags.includes('stale_open') && (
        <span className="rounded-full border border-slate-200 bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
          오래된 open{typeof item.age_days === 'number' ? ` ${item.age_days}일` : ''}
        </span>
      )}
    </div>
  )
}

function HealthStrip({ health }: { health?: ActionQueueData['health'] }) {
  if (!health) return null
  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
      <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5">
        <p className="text-[11px] text-amber-700">기한 지남</p>
        <p className="text-sm font-semibold text-amber-800">{health.overdue_count ?? 0}</p>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
        <p className="text-[11px] text-slate-500">오래된 open</p>
        <p className="text-sm font-semibold text-slate-900">{health.stale_open_count ?? 0}</p>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
        <p className="text-[11px] text-slate-500">중요 open</p>
        <p className="text-sm font-semibold text-slate-900">{health.high_priority_open_count ?? 0}</p>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
        <p className="text-[11px] text-slate-500">종목 수</p>
        <p className="text-sm font-semibold text-slate-900">{health.grouped_stock_count ?? 0}</p>
      </div>
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
        <p className="text-[11px] text-slate-500">스누즈 복귀</p>
        <p className="text-sm font-semibold text-slate-900">{health.expired_snooze_count ?? 0}</p>
      </div>
    </div>
  )
}

function RelatedFilings({ filings }: { filings: RelatedFiling[] }) {
  if (filings.length === 0) return null
  const visible = filings.slice(0, 2)
  const hidden = Math.max(0, filings.length - visible.length)
  return (
    <div className="mt-2 rounded-lg border border-slate-200 bg-white px-3 py-2">
      <p className="mb-1 text-[11px] text-slate-500">
        관련 공시 {visible.length}건 표시{hidden > 0 ? ` / 외 ${hidden}건` : ''}
      </p>
      <div className="flex flex-wrap gap-2">
        {visible.map((filing, index) => filing.url ? (
          <a
            key={`${filing.url}-${index}`}
            href={filing.url}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:text-blue-700"
            title={filing.title || 'DART 공시'}
          >
            {filing.date ? `${compactDate(filing.date)} 공시 원문 보기` : '공시 원문 보기'}
            <ExternalLink size={10} />
          </a>
        ) : (
          <span key={`${filing.title}-${index}`} className="text-[11px] text-slate-500" title={filing.title || ''}>
            {filing.date ? `${compactDate(filing.date)} 공시` : filing.title || '공시 제목 확인'}
          </span>
        ))}
      </div>
    </div>
  )
}

function cleanTitle(item: ActionQueueItem): string {
  // Prevent raw enum leak in title fallback
  return item.title || labelActionType(item.type || 'review')
}

function CompactRow({ item, isFocused }: { item: ActionQueueItem; isFocused?: boolean }) {
  const title = cleanTitle(item)
  const code = item.code?.trim()
  const name = item.name?.trim()
  return (
    <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
      <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] ${priorityBadge(item.priority)}`}>
        {labelPriority(item.priority || 'medium')}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <p className="truncate text-sm font-semibold text-slate-950">{title}</p>
          {isFocused && (
            <span className="shrink-0 rounded-full border border-violet-200 bg-violet-50 px-2 py-0.5 text-[11px] font-medium text-violet-700">집중 검토</span>
          )}
        </div>
        <div className="mt-0.5 flex min-w-0 items-center gap-2 text-[11px] text-slate-500">
          {code ? (
            <Link href={`/stocks/${encodeURIComponent(code)}`} className="truncate font-medium text-blue-600 hover:text-blue-700">
              {name ? `${name} (${code})` : code}
            </Link>
          ) : name ? (
            <span className="truncate">{name}</span>
          ) : (
            <span className="truncate text-amber-600">종목 식별 필요</span>
          )}
          {item.reason && <span className="truncate" title={item.reason}>{formatActionReason(item.reason)}</span>}
          {item.due_date && <span className="shrink-0">{compactDate(item.due_date)}</span>}
        </div>
      </div>
      <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] ${typeBadge(item.type)}`}>
        {labelActionType(item.type || 'review')}
      </span>
    </div>
  )
}

export default function ActionQueueCard({
  data,
  mode = 'full',
  previewLimit = 5,
  loading = false,
  refreshing = false,
  error = '',
  focusedCodes,
  onRefresh,
}: Props) {
  const isPreview = mode === 'preview'
  const items = Array.isArray(data?.items) ? data.items : []
  const openItems = items.filter(isOpenItem)
  const highItems = openItems.filter(item => normalizedPriority(item.priority) === 'high').slice(0, 5)
  const queueItems = openItems.slice(0, 10)
  const previewItems = openItems.slice(0, previewLimit)
  const summary = data?.summary ?? {}
  const openCount = openItems.length
  const doneCount = summary.done_count ?? items.filter(item => normalizedStatus(item.status) === 'done').length
  const snoozedCount = summary.snoozed_count ?? items.filter(item => normalizedStatus(item.status) === 'snoozed').length
  const openTypeCount = (type: string) => openItems.filter(item => item.type === type).length
  const warnings = Array.isArray(data?.warnings) ? data.warnings.filter(Boolean) : []
  const sources = data?.source_status ?? {}
  const health = data?.health

  if (isPreview) {
    const summaryCounts = [
      { label: '기초자료 생성 필요', value: openTypeCount('pipeline_required'), type: 'pipeline_required' as const },
      { label: 'AI 보강 가능', value: openTypeCount('ai_enrichment_available'), type: 'ai_enrichment_available' as const },
      { label: '리스크 점검', value: openTypeCount('risk_check'), type: 'risk_check' as const },
      { label: '원문/상태 확인', value: openTypeCount('review'), type: 'review' as const },
    ]
    return (
      <section className="space-y-2 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <ListChecks size={15} className="text-blue-600" />
              <h2 className="text-sm font-semibold text-slate-950">오늘 확인할 작업</h2>
            </div>
            <p className="mt-0.5 text-[11px] text-slate-500">
              열린 작업 {openCount}개
            </p>
          </div>
          <Link href="/action-queue" className="whitespace-nowrap text-[11px] font-medium text-blue-600 hover:text-blue-700">
            전체 작업 보기
          </Link>
        </div>

        {loading ? (
          <div className="grid animate-pulse grid-cols-2 gap-2 md:grid-cols-4">
            <div className="h-10 rounded-lg bg-slate-100" />
            <div className="h-10 rounded-lg bg-slate-100" />
            <div className="h-10 rounded-lg bg-slate-100" />
            <div className="h-10 rounded-lg bg-slate-100" />
          </div>
        ) : !data ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-sm text-slate-500">
            확인할 작업 데이터 미수집
            {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
          </div>
        ) : (
          <>
            {/* Summary counts */}
            <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
              {summaryCounts.map(({ label, value, type }) => (
                <div key={type} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                  <p className="text-[11px] text-slate-500">{label}</p>
                  <p className="text-sm font-semibold text-slate-950">{value}</p>
                </div>
              ))}
            </div>

            {previewItems.length === 0 ? (
              <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-4 text-sm text-slate-500">
                <CheckCircle2 size={15} className="mt-0.5 flex-shrink-0 text-emerald-600" />
                <span>현재 열린 작업 없음</span>
              </div>
            ) : (
              <div className="space-y-1.5">
                {previewItems.slice(0, previewLimit).map((item, index) => (
                  <CompactRow key={item.id || `preview-${index}-${item.title}`} item={item} isFocused={focusedCodes?.has(item.code?.trim() ?? '')} />
                ))}
                {openItems.length > previewLimit && (
                  <p className="text-[11px] text-slate-500">
                    총 {openItems.length}개 중 {previewLimit}개 표시
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </section>
    )
  }

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <ListChecks size={16} className="text-blue-600" />
            <h2 className="text-sm font-semibold text-slate-950">오늘 확인할 작업</h2>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            열린 작업 {openCount}개 / 중요 작업 {highItems.length}개
            {(doneCount > 0 || snoozedCount > 0) && (
              <span className="ml-2 text-slate-400">
                완료 {doneCount}개 · 보류 {snoozedCount}개
              </span>
            )}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/action-queue" className="whitespace-nowrap text-xs font-medium text-blue-600 hover:text-blue-700">
            전체 작업 보기
          </Link>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading || refreshing}
            className="flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700 transition-colors hover:bg-slate-100 disabled:opacity-50"
          >
            <RefreshCw size={12} className={refreshing ? 'animate-spin' : ''} />
            갱신
          </button>
        </div>
      </div>

      {loading ? (
        <div className="grid animate-pulse grid-cols-1 gap-3 md:grid-cols-3">
          <div className="h-20 rounded-2xl bg-slate-100" />
          <div className="h-20 rounded-2xl bg-slate-100" />
          <div className="h-20 rounded-2xl bg-slate-100" />
        </div>
      ) : !data ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-5 text-sm text-slate-500">
          확인할 작업 데이터 미수집
          {error && <p className="mt-2 text-xs text-red-700">{error}</p>}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
            {[
              ['열린 작업', openCount],
              ['우선 확인', highItems.length],
              ['분석 자료 필요', openTypeCount('pipeline_required')],
              ['AI 보강 가능', openTypeCount('ai_enrichment_available')],
              ['리스크 점검', openTypeCount('risk_check')],
              ['원문/상태 확인', openTypeCount('review')],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5">
                <p className="text-[11px] text-slate-500">{label}</p>
                <p className="text-sm font-semibold text-slate-950">{value}</p>
              </div>
            ))}
          </div>

          <HealthStrip health={health} />

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">우선 확인</p>
            {highItems.length === 0 ? (
              <p className="text-xs text-slate-500">열려 있는 우선 확인 작업 없음</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {highItems.map((item, index) => (
                  <CompactRow key={item.id || `high-${index}-${item.title}`} item={item} isFocused={focusedCodes?.has(item.code?.trim() ?? '')} />
                ))}
              </div>
            )}
          </div>

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">열린 작업</p>
            {queueItems.length === 0 ? (
              <div className="flex items-start gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-4 text-sm text-slate-500">
                <CheckCircle2 size={15} className="mt-0.5 flex-shrink-0 text-emerald-600" />
                <span>
                  현재 열린 작업 없음
                  <br />
                  <span className="text-xs text-slate-400">완료/보류된 작업은 전체 작업 페이지에서 확인할 수 있습니다.</span>
                </span>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {queueItems.map((item, index) => (
                  <CompactRow key={item.id || `item-${index}-${item.title}`} item={item} isFocused={focusedCodes?.has(item.code?.trim() ?? '')} />
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-medium text-slate-600">경고</p>
              {warnings.length === 0 ? (
                <p className="text-xs text-emerald-700">현재 주요 경고 없음</p>
              ) : (
                <div className="space-y-1.5">
                  {warnings.slice(0, 4).map((warning, index) => (
                    <div key={`${warning}-${index}`} className="flex gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                      <AlertTriangle size={12} className="mt-0.5 flex-shrink-0" />
                      <span title={warning}>{summarizeWarning(warning)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
            <div>
              <p className="mb-2 text-xs font-medium text-slate-600">데이터 상태</p>
              <div className="grid grid-cols-2 gap-2">
                {Object.entries(sources).slice(0, 6).map(([key, value]) => (
                  <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                    <p className="truncate text-[11px] text-slate-500">{labelSource(key)}</p>
                    <p className="truncate text-xs text-slate-700">{labelSourceStatus(value) || '-'}</p>
                  </div>
                ))}
                {Object.keys(sources).length === 0 && (
                  <p className="text-xs text-slate-500">데이터 상태 없음</p>
                )}
              </div>
            </div>
          </div>

          {data.generated_at && <p className="text-[11px] text-slate-500">생성 시각: {data.generated_at}</p>}
          <p className="text-[11px] leading-relaxed text-slate-500">
            확인할 작업은 원문 확인, 데이터 보강, 분석 자료 생성 여부 검토, 리스크 점검을 위한 작업판입니다. 투자 결론이 아닙니다.
          </p>
        </>
      )}
    </section>
  )
}
