'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import {
  AlertTriangle,
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Filter,
  ListChecks,
  RefreshCw,
  Search,
} from 'lucide-react'
import type { ActionQueueData, ActionQueueItem, RelatedFiling } from '@/components/ActionQueueCard'
import {
  formatActionReason,
  formatSourceList,
  labelActionHint,
  labelActionStatus,
  labelActionType,
  labelPortfolioStatus,
  labelPriority,
  labelSource,
  portfolioStatusTone,
  summarizeWarning,
} from '@/lib/labels'

type PriorityFilter = 'all' | 'high' | 'medium' | 'low'
type StatusFilter = 'all' | 'open' | 'done' | 'snoozed'
type TypeFilter = 'all' | 'pipeline_required' | 'debate_rerun' | 'risk_check' | 'ai_enrichment_available' | 'review' | 'monitoring' | 'other'
type SourceFilter = 'all' | 'candidate_registry' | 'portfolio_positions' | 'upcoming_events' | 'market_snapshot' | 'news_impacts' | 'manual'
type HealthFilter = 'all' | 'overdue' | 'stale_open'
type FocusedFilter = 'all' | 'focused'

type PortfolioStatusMap = Record<string, string>

function normalizeCode(code: string): string {
  return code.trim().padStart(6, '0')
}

const PRIORITY_OPTIONS: Array<{ value: PriorityFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'high', label: '높음' },
  { value: 'medium', label: '보통' },
  { value: 'low', label: '낮음' },
]

const STATUS_OPTIONS: Array<{ value: StatusFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'open', label: '열림' },
  { value: 'done', label: '완료' },
  { value: 'snoozed', label: '보류' },
]

const TYPE_OPTIONS: Array<{ value: TypeFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'pipeline_required', label: '기초자료 생성 필요' },
  { value: 'debate_rerun', label: '심층 검토 재확인 필요' },
  { value: 'risk_check', label: '리스크 점검' },
  { value: 'ai_enrichment_available', label: 'AI 보강 가능' },
  { value: 'review', label: '검토 필요' },
  { value: 'monitoring', label: '모니터링' },
  { value: 'other', label: '기타' },
]

const SOURCE_OPTIONS: Array<{ value: SourceFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'candidate_registry', label: '후보 레지스트리' },
  { value: 'portfolio_positions', label: '보유종목 CSV' },
  { value: 'upcoming_events', label: '예정 이벤트' },
  { value: 'market_snapshot', label: '시장 스냅샷' },
  { value: 'news_impacts', label: '공시/뉴스 검토 힌트' },
  { value: 'manual', label: '수동 등록' },
]

const HEALTH_OPTIONS: Array<{ value: HealthFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'overdue', label: '기한 지남' },
  { value: 'stale_open', label: '오래된 open' },
]

const FOCUSED_OPTIONS: Array<{ value: FocusedFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'focused', label: '집중 검토' },
]

const STATUS_ORDER: Record<string, number> = { open: 0, snoozed: 1, done: 2 }
const PRIORITY_ORDER: Record<string, number> = { high: 0, medium: 1, low: 2 }
const TYPE_ORDER: Record<string, number> = {
  risk_check: 0,
  pipeline_required: 1,
  data_required: 2,
  ai_enrichment_available: 3,
  debate_rerun: 4,
  portfolio_update: 5,
  monitoring: 6,
  review: 7,
  other: 8,
}

function normalize(value?: string | null) {
  return String(value ?? '').trim().toLowerCase()
}

function fullDate(value?: string | null) {
  if (!value) return '-'
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(date)
}

function shortDate(value?: string | null) {
  if (!value) return ''
  const parts = value.split('-')
  if (parts.length === 3) return `${parts[1]}/${parts[2]}`
  return value
}

function priorityBadge(priority?: string) {
  if (priority === 'high') return 'border-red-200 bg-red-50 text-red-700'
  if (priority === 'medium') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function statusBadge(status?: string) {
  if (status === 'done') return 'bg-emerald-50 text-emerald-700 border border-emerald-200'
  if (status === 'snoozed') return 'bg-sky-50 text-sky-700 border border-sky-200'
  return 'bg-slate-100 text-slate-600 border border-slate-200'
}

function typeBadge(type?: string) {
  if (type === 'risk_check') return 'bg-red-50 text-red-700'
  if (type === 'pipeline_required' || type === 'data_required') return 'bg-blue-50 text-blue-700'
  if (type === 'ai_enrichment_available') return 'bg-violet-50 text-violet-700'
  if (type === 'debate_rerun') return 'bg-purple-50 text-purple-700'
  if (type === 'monitoring') return 'bg-sky-50 text-sky-700'
  return 'bg-slate-100 text-slate-600'
}

function countType(items: ActionQueueItem[], type: string) {
  return items.filter(item => item.type === type).length
}

function countStatus(items: ActionQueueItem[], status: string) {
  return items.filter(item => (item.status || 'open') === status).length
}

function hasHealthFlag(item: ActionQueueItem, flag: string) {
  return Array.isArray(item.health_flags) && item.health_flags.includes(flag)
}

function isDataEnrichmentTask(item: ActionQueueItem) {
  const title = String(item.title ?? '')
  const reason = String(item.reason ?? '')
  const hint = String(item.action_hint ?? '')
  const metadataAction = String(item.metadata?.action ?? '')

  if (title.includes('기초자료 미생성') || title.includes('기초자료 생성 필요')) return false
  if (title.includes('데이터 보강 필요')) return true
  if (hint === 'data_enrichment' || metadataAction === 'data_enrichment') return true
  return item.type === 'data_required' && reason.includes('data_required review')
}

function buildSummary(items: ActionQueueItem[]) {
  return {
    total_items: items.length,
    high_priority_count: items.filter(item => item.priority === 'high').length,
    pipeline_required_count: countType(items, 'pipeline_required'),
    debate_rerun_count: countType(items, 'debate_rerun'),
    risk_check_count: countType(items, 'risk_check'),
    data_required_count: countType(items, 'data_required'),
    ai_enrichment_available_count: countType(items, 'ai_enrichment_available'),
    review_count: countType(items, 'review'),
    open_count: countStatus(items, 'open'),
    done_count: countStatus(items, 'done'),
    snoozed_count: countStatus(items, 'snoozed'),
  }
}

function buildHealth(items: ActionQueueItem[], expiredSnoozeCount?: number) {
  const openItems = items.filter(item => (item.status || 'open') === 'open')
  const groupedCodes = new Set(openItems.map(item => item.code?.trim()).filter(Boolean))
  return {
    overdue_count: openItems.filter(item => hasHealthFlag(item, 'overdue')).length,
    stale_open_count: openItems.filter(item => hasHealthFlag(item, 'stale_open')).length,
    high_priority_open_count: openItems.filter(item => item.priority === 'high').length,
    grouped_stock_count: groupedCodes.size,
    expired_snooze_count: Number(expiredSnoozeCount ?? 0),
  }
}

function sortItems(items: ActionQueueItem[]) {
  return [...items].sort((a, b) => {
    const statusDiff = (STATUS_ORDER[a.status || 'open'] ?? 99) - (STATUS_ORDER[b.status || 'open'] ?? 99)
    if (statusDiff !== 0) return statusDiff
    const priorityDiff = (PRIORITY_ORDER[a.priority ?? ''] ?? 99) - (PRIORITY_ORDER[b.priority ?? ''] ?? 99)
    if (priorityDiff !== 0) return priorityDiff
    const aDue = a.due_date ? Date.parse(`${a.due_date}T00:00:00`) : Number.POSITIVE_INFINITY
    const bDue = b.due_date ? Date.parse(`${b.due_date}T00:00:00`) : Number.POSITIVE_INFINITY
    if (aDue !== bDue) return aDue - bDue
    const typeDiff = (TYPE_ORDER[a.type ?? ''] ?? 99) - (TYPE_ORDER[b.type ?? ''] ?? 99)
    if (typeDiff !== 0) return typeDiff
    return normalize(a.title).localeCompare(normalize(b.title), 'ko')
  })
}

function itemFilings(item: ActionQueueItem): RelatedFiling[] {
  const metadataFilings = Array.isArray(item.metadata?.related_filings)
    ? item.metadata.related_filings as RelatedFiling[]
    : []
  return Array.isArray(item.related_filings) && item.related_filings.length > 0 ? item.related_filings : metadataFilings
}

function SummaryCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm shadow-slate-200/60">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-0.5 text-xl font-bold text-slate-950">{value}</p>
    </div>
  )
}

function CountNotice({ total, visible }: { total: number; visible: number }) {
  if (total <= visible) return null
  return <p className="mt-2 text-[11px] text-slate-500">총 {total}개 중 {visible}개 표시</p>
}

function HealthBadgeList({ item }: { item: ActionQueueItem }) {
  const flags = Array.isArray(item.health_flags) ? item.health_flags : []
  if (flags.length === 0) return null
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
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

function buildStockGroups(items: ActionQueueItem[]) {
  const openItems = items.filter(item => (item.status || 'open') === 'open')
  const grouped = new Map<string, {
    code: string
    name: string
    types: string[]
    open_count: number
    high_priority_count: number
    pipeline_required_count: number
    risk_check_count: number
    stale_open_count: number
    overdue_count: number
    latest_due_date: string
  }>()
  const ungrouped = { open_count: 0, high_priority_count: 0 }

  for (const item of openItems) {
    const code = item.code?.trim() ?? ''
    if (!code) {
      ungrouped.open_count += 1
      if (item.priority === 'high') ungrouped.high_priority_count += 1
      continue
    }

    const current = grouped.get(code) ?? {
      code,
      name: item.name?.trim() ?? '',
      types: [],
      open_count: 0,
      high_priority_count: 0,
      pipeline_required_count: 0,
      risk_check_count: 0,
      stale_open_count: 0,
      overdue_count: 0,
      latest_due_date: '',
    }

    current.name = current.name || item.name?.trim() || ''
    current.open_count += 1
    if (item.priority === 'high') current.high_priority_count += 1
    if (item.type === 'pipeline_required') current.pipeline_required_count += 1
    if (item.type === 'risk_check') current.risk_check_count += 1
    if (hasHealthFlag(item, 'stale_open')) current.stale_open_count += 1
    if (hasHealthFlag(item, 'overdue')) current.overdue_count += 1
    if (item.type && !current.types.includes(item.type)) current.types.push(item.type)
    if (item.due_date && (!current.latest_due_date || item.due_date < current.latest_due_date)) {
      current.latest_due_date = item.due_date
    }
    grouped.set(code, current)
  }

  return {
    stocks: Array.from(grouped.values()).sort((a, b) => b.open_count - a.open_count || normalize(a.name).localeCompare(normalize(b.name), 'ko')),
    ungrouped,
  }
}

function StockGroupsSection({ items, focusedCodes, portfolioStatusMap, expanded, onToggle }: { items: ActionQueueItem[]; focusedCodes: Set<string>; portfolioStatusMap: PortfolioStatusMap; expanded: boolean; onToggle: () => void }) {
  const { stocks, ungrouped } = useMemo(() => buildStockGroups(items), [items])
  const visible = stocks.slice(0, 10)
  if (!stocks.length && !ungrouped?.open_count) return null
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <button
        type="button"
        onClick={onToggle}
        className="mb-3 flex w-full items-start justify-between gap-3 text-left"
      >
        <div className="flex items-center gap-2">
          {expanded ? <ChevronUp size={16} className="text-slate-400" /> : <ChevronDown size={16} className="text-slate-400" />}
          <div>
            <h2 className="text-sm font-semibold text-slate-950">종목별 작업 요약</h2>
            <p className="mt-0.5 text-xs text-slate-500">open 작업을 종목 단위로 묶은 작업 관리 보조 뷰입니다.</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-600">
            {stocks.length}개 종목
          </span>
          <span className="text-xs text-slate-500">
            {expanded ? '접기' : '펼치기'}
          </span>
        </div>
      </button>
      
      {expanded && (
        <div className="space-y-2">
          {visible.map(group => {
            const code = String(group.code || '')
            const normalizedCode = code ? normalizeCode(code) : ''
            const portfolioStatus = normalizedCode ? portfolioStatusMap[normalizedCode] : undefined
            const typeList = Array.isArray(group.types) ? group.types : []
          const isFocused = code && focusedCodes.has(code)
          return (
            <div key={code || group.name} className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5">
              <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                <div className="min-w-0">
                  {code ? (
                    <Link href={`/stocks/${encodeURIComponent(code)}`} className="inline-flex items-center gap-1 text-sm font-semibold text-blue-600 hover:text-blue-700">
                      {group.name ? `${group.name} (${code})` : code}
                      <ExternalLink size={11} />
                    </Link>
                  ) : (
                    <p className="text-sm font-semibold text-slate-900">{group.name || '종목 코드 없음'}</p>
                  )}
                  <div className="mt-1 flex flex-wrap items-center gap-1.5">
                    {portfolioStatus && portfolioStatus !== 'unknown' && (
                      <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${portfolioStatusTone(portfolioStatus)}`}>
                        {labelPortfolioStatus(portfolioStatus)}
                      </span>
                    )}
                    {isFocused && (
                      <span className="rounded-full border border-violet-200 bg-violet-50 px-2 py-0.5 text-[11px] font-medium text-violet-700">
                        집중 검토
                      </span>
                    )}
                    {typeList.length > 0 && (
                      <span className="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">
                        {labelActionType(typeList[0])}
                      </span>
                    )}
                    {typeList.length > 1 && (
                      <span className="text-[11px] text-slate-400">
                        · 외 {typeList.length - 1}개 포함
                      </span>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-3 gap-1.5 text-right md:grid-cols-6">
                  <div>
                    <p className="text-[10px] text-slate-400">open 작업</p>
                    <p className="text-xs font-semibold text-slate-800">{group.open_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-400">우선 확인 open</p>
                    <p className="text-xs font-semibold text-slate-800">{group.high_priority_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-400">분석 자료</p>
                    <p className="text-xs font-semibold text-slate-800">{group.pipeline_required_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-400">리스크 점검</p>
                    <p className="text-xs font-semibold text-slate-800">{group.risk_check_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-400">오래된 open</p>
                    <p className="text-xs font-semibold text-slate-800">{group.stale_open_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] text-slate-400">기한 지남</p>
                    <p className="text-xs font-semibold text-slate-800">{group.overdue_count ?? 0}</p>
                  </div>
                </div>
              </div>
              {group.latest_due_date ? (
                <p className="mt-1 text-[11px] text-slate-500">가까운 기한: {shortDate(group.latest_due_date)}</p>
              ) : null}
            </div>
          )
        })}
        <CountNotice total={stocks.length} visible={visible.length} />
        {ungrouped?.open_count ? (
          <div className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
            종목 코드 없는 open 작업 {ungrouped.open_count}개
            {ungrouped.high_priority_count ? ` / 우선 확인 open ${ungrouped.high_priority_count}개` : ''}
          </div>
        ) : null}
        </div>
      )}
      
      {!expanded && (
        <p className="text-xs text-slate-500">
          {stocks.length}개 종목의 작업 현황을 확인하려면 펼치기를 클릭하세요.
        </p>
      )}
    </section>
  )
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: string
  options: Array<{ value: string; label: string }>
  onChange: (value: string) => void
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-slate-500">{label}</span>
      <select
        value={value}
        onChange={event => onChange(event.target.value)}
        className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
      >
        {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
    </label>
  )
}

function RelatedFilings({ filings }: { filings: RelatedFiling[] }) {
  if (filings.length === 0) return null
  const visible = filings.slice(0, 3)
  const hidden = Math.max(0, filings.length - visible.length)
  return (
    <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
      <p className="mb-1 text-[11px] text-slate-500">관련 공시 {visible.length}건{hidden > 0 ? ` / 외 ${hidden}건` : ''}</p>
      <div className="flex flex-wrap gap-2">
        {visible.map((filing, index) => filing.url ? (
          <a
            key={`${filing.url}-${index}`}
            href={filing.url}
            target="_blank"
            rel="noreferrer"
            title={filing.title || 'DART 공시'}
            className="inline-flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-700"
          >
            {filing.date ? `${shortDate(filing.date)} 공시 원문 보기` : '공시 원문 보기'}
            <ExternalLink size={10} />
          </a>
        ) : (
          <span key={`${filing.title}-${index}`} className="text-[11px] text-slate-500" title={filing.title || ''}>
            {filing.date ? `${shortDate(filing.date)} 공시` : filing.title || '공시 제목 확인'}
          </span>
        ))}
      </div>
    </div>
  )
}

function cleanTitle(item: ActionQueueItem): string {
  return item.title || labelActionType(item.type || 'review')
}

function ActionItemCard({
  item,
  noteDraft,
  snoozeDraft,
  saving,
  isFocused,
  portfolioStatusMap,
  onNoteChange,
  onSnoozeChange,
  onPatch,
}: {
  item: ActionQueueItem
  noteDraft: string
  snoozeDraft: string
  saving: boolean
  isFocused: boolean
  portfolioStatusMap: PortfolioStatusMap
  onNoteChange: (value: string) => void
  onSnoozeChange: (value: string) => void
  onPatch: (updates: Record<string, string | null>) => void
}) {
  const [expanded, setExpanded] = useState(false)
  const code = item.code?.trim()
  const name = item.name?.trim()
  const status = item.status || 'open'
  const disabled = saving || !item.id
  const filings = itemFilings(item)
  const title = cleanTitle(item)
  
  const normalizedCode = code ? normalizeCode(code) : ''
  const portfolioStatus = normalizedCode ? portfolioStatusMap[normalizedCode] : undefined

  return (
    <article className={`rounded-xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60 transition-opacity ${status === 'done' ? 'opacity-60' : ''}`}>
      {/* Compact row */}
      <div className="flex items-start gap-2">
        <div className="flex flex-1 flex-col gap-1 min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${priorityBadge(item.priority)}`}>{labelPriority(item.priority || 'medium')}</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${typeBadge(item.type)}`}>{labelActionType(item.type || 'review')}</span>
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusBadge(status)}`}>{labelActionStatus(status)}</span>
            {portfolioStatus && portfolioStatus !== 'unknown' && (
              <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${portfolioStatusTone(portfolioStatus)}`}>
                {labelPortfolioStatus(portfolioStatus)}
              </span>
            )}
            {isFocused && (
              <span className="rounded-full border border-violet-200 bg-violet-50 px-2 py-0.5 text-[11px] font-medium text-violet-700">집중 검토</span>
            )}
          </div>
          <h2 className={`text-sm font-semibold leading-snug text-slate-950 ${status === 'done' ? 'line-through decoration-slate-400' : ''}`}>
            {title}
          </h2>
          <div className="flex min-w-0 items-center gap-2 text-[11px] text-slate-500">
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
            {item.due_date && <span className="shrink-0">{shortDate(item.due_date)}</span>}
          </div>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <button
            type="button"
            onClick={() => setExpanded(v => !v)}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100"
          >
            {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
            {expanded ? '접기' : '상세'}
          </button>
          <div className="flex gap-1">
            {status !== 'done' && (
              <button type="button" onClick={() => onPatch({ status: 'done', user_note: noteDraft })} disabled={disabled}
                className="h-7 rounded-md bg-emerald-600 px-2 text-[11px] font-medium text-white transition-colors hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50">
                완료
              </button>
            )}
            {status !== 'snoozed' && (
              <button type="button" onClick={() => onPatch({ status: 'snoozed', user_note: noteDraft, snoozed_until: snoozeDraft || null })} disabled={disabled}
                className="h-7 rounded-md border border-sky-200 bg-sky-50 px-2 text-[11px] font-medium text-sky-700 transition-colors hover:bg-sky-100 disabled:cursor-not-allowed disabled:opacity-50">
                보류
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Expanded detail */}
      {expanded && (
        <div className="mt-3 space-y-3 border-t border-slate-100 pt-3">
          {item.reason && (
            <p className="text-xs leading-relaxed text-slate-600" title={item.reason}>
              {formatActionReason(item.reason)}
            </p>
          )}
          <HealthBadgeList item={item} />
          <RelatedFilings filings={filings} />

          <div className="grid grid-cols-2 gap-1.5 text-xs md:grid-cols-4">
            <div className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5">
              <p className="text-[11px] text-slate-400">할 일</p>
              <p className="mt-0.5 text-slate-700">{labelActionHint(item.action_hint || item.type || 'review')}</p>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5">
              <p className="text-[11px] text-slate-400">기한</p>
              <p className="mt-0.5 text-slate-700">{fullDate(item.due_date)}</p>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5">
              <p className="text-[11px] text-slate-400">관련 이벤트</p>
              <p className="mt-0.5 text-slate-700">{fullDate(item.related_event_date)}</p>
            </div>
            <div className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5">
              <p className="text-[11px] text-slate-400">보류 기한</p>
              <p className="mt-0.5 text-slate-700">{fullDate(item.snoozed_until)}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 lg:grid-cols-[1fr_auto]">
            <label className="block">
              <span className="mb-1 block text-[11px] text-slate-500">검토 메모</span>
              <textarea
                value={noteDraft}
                onChange={event => onNoteChange(event.target.value)}
                rows={2}
                placeholder="확인 내용이나 다음 점검 메모"
                className="w-full resize-y rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none transition-colors placeholder:text-slate-400 focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
              />
            </label>
            <div className="flex flex-col justify-end gap-2 sm:flex-row lg:flex-col">
              <label className="block">
                <span className="mb-1 block text-[11px] text-slate-500">보류 기한</span>
                <input
                  type="date"
                  value={snoozeDraft}
                  onChange={event => onSnoozeChange(event.target.value)}
                  className="h-9 rounded-lg border border-slate-200 bg-white px-3 text-xs text-slate-700 outline-none transition-colors focus:border-blue-400"
                />
              </label>
              <button
                type="button"
                onClick={() => onPatch({ user_note: noteDraft })}
                disabled={disabled}
                className="h-9 rounded-lg border border-slate-200 bg-slate-50 px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                메모 저장
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            {status !== 'open' && (
              <button type="button" onClick={() => onPatch({ status: 'open', user_note: noteDraft, snoozed_until: null })} disabled={disabled}
                className="h-8 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50">
                다시 열기
              </button>
            )}
            {saving && <span className="self-center text-[11px] text-slate-400">저장 중...</span>}
          </div>

          {item.user_note && (
            <p className="rounded-lg border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-600">
              메모: {item.user_note}
            </p>
          )}
          {item.state_updated_at && <p className="text-[11px] text-slate-400">상태 저장: {item.state_updated_at}</p>}
        </div>
      )}
    </article>
  )
}

export default function ActionQueuePage() {
  const [data, setData] = useState<ActionQueueData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [savingItemId, setSavingItemId] = useState('')
  const [error, setError] = useState('')
  const [priorityFilter, setPriorityFilter] = useState<PriorityFilter>('all')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [typeFilter, setTypeFilter] = useState<TypeFilter>('all')
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('all')
  const [healthFilter, setHealthFilter] = useState<HealthFilter>('all')
  const [focusedFilter, setFocusedFilter] = useState<FocusedFilter>('all')
  const [focusedCodes, setFocusedCodes] = useState<Set<string>>(new Set())
  const [portfolioStatusMap, setPortfolioStatusMap] = useState<PortfolioStatusMap>({})
  const [search, setSearch] = useState('')
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({})
  const [snoozeDrafts, setSnoozeDrafts] = useState<Record<string, string>>({})

  const loadQueue = useCallback(async () => {
    setError('')
    try {
      const res = await fetch('/api/action-queue', { cache: 'no-store' })
      const payload = await res.json().catch(() => null)
      if (!res.ok) {
        setData(null)
        setError(payload?.error ?? '확인할 작업을 불러오지 못했습니다.')
        return
      }
      setData(payload ?? null)
    } catch {
      setData(null)
      setError('확인할 작업을 불러오지 못했습니다.')
    }
  }, [])

  const refreshQueue = useCallback(async () => {
    setRefreshing(true)
    setError('')
    try {
      const res = await fetch('/api/action-queue/update', { method: 'POST' })
      const payload = await res.json().catch(() => null)
      if (!res.ok) setError(payload?.error ?? '확인할 작업을 갱신하지 못했습니다.')
      else setData(payload ?? null)
    } catch {
      setError('확인할 작업을 갱신하지 못했습니다.')
    } finally {
      await loadQueue()
      setRefreshing(false)
    }
  }, [loadQueue])

  const patchItem = useCallback(async (itemId: string | undefined, updates: Record<string, string | null>) => {
    if (!itemId) {
      setError('작업 항목 id가 없어 상태를 저장하지 못했습니다.')
      return
    }
    setSavingItemId(itemId)
    setError('')
    try {
      const res = await fetch(`/api/action-queue/items/${encodeURIComponent(itemId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      })
      const payload = await res.json().catch(() => null)
      if (!res.ok) setError(payload?.error ?? '작업 항목 상태를 저장하지 못했습니다.')
      else setData(payload ?? null)
    } catch {
      setError('작업 항목 상태를 저장하지 못했습니다.')
    } finally {
      await loadQueue()
      setSavingItemId('')
    }
  }, [loadQueue])

  useEffect(() => {
    setLoading(true)
    loadQueue().finally(() => setLoading(false))
    
    // Load focused stocks
    fetch('/api/focused-stocks', { cache: 'no-store' })
      .then(res => res.json())
      .then((payload: { items?: Array<{ code?: string }> }) => {
        const codes = new Set<string>(
          (payload?.items ?? []).map((i) => i.code ?? '').filter(Boolean)
        )
        setFocusedCodes(codes)
      })
      .catch(() => {})
    
    // Load portfolio positions
    fetch('/api/portfolio/positions', { cache: 'no-store' })
      .then(res => res.json())
      .then((payload: { positions?: Array<{ code?: string; status?: string }> }) => {
        const statusMap: PortfolioStatusMap = {}
        for (const pos of payload?.positions ?? []) {
          const code = pos.code?.trim()
          if (code) {
            const normalized = normalizeCode(code)
            statusMap[normalized] = pos.status || 'unknown'
          }
        }
        setPortfolioStatusMap(statusMap)
      })
      .catch(() => {
        // Portfolio fetch failure should not break Action Queue page
        // Just continue with empty map
      })
  }, [loadQueue])

  const items = useMemo(() => (Array.isArray(data?.items) ? data.items : []), [data])

  useEffect(() => {
    setNoteDrafts(current => {
      const next = { ...current }
      for (const item of items) if (item.id) next[item.id] = item.user_note || ''
      return next
    })
    setSnoozeDrafts(current => {
      const next = { ...current }
      for (const item of items) if (item.id) next[item.id] = item.snoozed_until || ''
      return next
    })
  }, [items])

  const pageItems = useMemo(() => items.filter(item => !isDataEnrichmentTask(item)), [items])
  const summary = useMemo(() => buildSummary(pageItems), [pageItems])
  const health = useMemo(() => buildHealth(pageItems, data?.health?.expired_snooze_count), [data?.health?.expired_snooze_count, pageItems])
  const warnings = useMemo(() => (Array.isArray(data?.warnings) ? data.warnings.filter(Boolean) : []), [data])

  const visibleItems = useMemo(() => {
    const query = normalize(search)
    return sortItems(pageItems.filter(item => {
      const status = item.status || 'open'
      const sourceParts = String(item.source ?? '').split('+')
      if (priorityFilter !== 'all' && item.priority !== priorityFilter) return false
      if (statusFilter !== 'all' && status !== statusFilter) return false
      if (typeFilter !== 'all' && item.type !== typeFilter) return false
      if (sourceFilter !== 'all' && !sourceParts.includes(sourceFilter)) return false
      if (healthFilter !== 'all' && !hasHealthFlag(item, healthFilter)) return false
      if (focusedFilter === 'focused' && !focusedCodes.has(item.code?.trim() ?? '')) return false
      if (!query) return true
      const haystack = [item.code, item.name, item.title, item.reason, item.action_hint, item.source].map(normalize).join(' ')
      return haystack.includes(query)
    }))
  }, [focusedCodes, focusedFilter, healthFilter, pageItems, priorityFilter, search, sourceFilter, statusFilter, typeFilter])

  // Separate priority items from basic missing factsheet candidates and AI enrichment candidates
  const { priorityItems, basicCandidates, aiEnrichmentCandidates } = useMemo(() => {
    const priority: ActionQueueItem[] = []
    const basic: ActionQueueItem[] = []
    const aiEnrichment: ActionQueueItem[] = []
    
    for (const item of visibleItems) {
      const code = item.code?.trim()
      const normalizedCode = code ? normalizeCode(code) : ''
      const portfolioStatus = normalizedCode ? portfolioStatusMap[normalizedCode] : undefined
      const isFocused = code && focusedCodes.has(code)
      const hasScenario = false // TODO: check price scenarios when available

      if (item.type === 'ai_enrichment_available') {
        aiEnrichment.push(item)
        continue
      }
      
      // Priority criteria: show in main list
      const isPriority = 
        portfolioStatus === 'holding' || // 보유 종목
        portfolioStatus === 'watch' || // 관심 종목
        isFocused || // 집중 검토
        item.type === 'risk_check' || // 리스크 점검
        item.type === 'debate_rerun' || // 심층 검토 재확인
        item.type === 'pipeline_required' || // 기초자료 생성 필요 (Factsheet 있는데 확인 필요)
        item.priority === 'high' || // 높은 우선순위
        hasHealthFlag(item, 'overdue') || // 기한 지남
        hasScenario // 가격 시나리오 있음
      
      // Basic missing factsheet candidate: data_required or review without priority
      const isBasicCandidate = 
        (item.type === 'data_required' || item.type === 'review') && 
        !isPriority
      
      if (isBasicCandidate) {
        basic.push(item)
      } else {
        priority.push(item)
      }
    }
    
    return { priorityItems: priority, basicCandidates: basic, aiEnrichmentCandidates: aiEnrichment }
  }, [visibleItems, portfolioStatusMap, focusedCodes])

  const [basicCandidatesExpanded, setBasicCandidatesExpanded] = useState(false)
  const [aiEnrichmentExpanded, setAiEnrichmentExpanded] = useState(false)
  const [stockGroupsExpanded, setStockGroupsExpanded] = useState(false)

  const emptyText = statusFilter === 'done' ? '완료된 작업 없음' : statusFilter === 'snoozed' ? '스누즈된 작업 없음' : '현재 열린 작업 없음'

  return (
    <div className="-m-3 min-h-screen bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
      <div className="space-y-4">

        {/* Header */}
        <header className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm shadow-slate-200/60">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <Link href="/" className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700">
                <ArrowLeft size={13} /> Dashboard로 돌아가기
              </Link>
              <div className="mt-1 flex items-center gap-2">
                <ListChecks size={18} className="text-blue-600" />
                <h1 className="text-xl font-bold text-slate-950">확인할 작업</h1>
              </div>
          <p className="mt-0.5 text-xs text-slate-500">오늘 점검할 분석 자료 생성, 리스크 점검, 원문 확인 작업을 관리합니다.</p>
            </div>
            <div className="flex items-center gap-2">
              {data?.generated_at && (
                <span className="flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-500">
                  <CalendarDays size={11} />{data.generated_at.slice(0, 16)}
                </span>
              )}
              <button
                type="button"
                onClick={refreshQueue}
                disabled={loading || refreshing}
                className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <RefreshCw size={13} className={refreshing ? 'animate-spin' : ''} />
                갱신
              </button>
            </div>
          </div>
        </header>

        {/* Summary cards */}
        <div className="grid grid-cols-2 gap-2 md:grid-cols-5 xl:grid-cols-11">
          <SummaryCard label="전체 작업" value={summary.total_items} />
          <SummaryCard label="열린 작업" value={summary.open_count} />
          <SummaryCard label="완료" value={summary.done_count} />
          <SummaryCard label="보류" value={summary.snoozed_count} />
          <SummaryCard label="우선 확인" value={summary.high_priority_count} />
          <SummaryCard label="기초자료 생성 필요" value={summary.pipeline_required_count} />
          <SummaryCard label="심층 검토 재확인" value={summary.debate_rerun_count} />
          <SummaryCard label="리스크 점검" value={summary.risk_check_count} />
          <SummaryCard label="AI 보강 가능" value={summary.ai_enrichment_available_count} />
          <SummaryCard label="검토 필요" value={summary.review_count} />
        </div>

        <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
          <SummaryCard label="기한 지남" value={Number(health?.overdue_count ?? 0)} />
          <SummaryCard label="오래된 open" value={Number(health?.stale_open_count ?? 0)} />
          <SummaryCard label="우선 확인 open" value={Number(health?.high_priority_open_count ?? 0)} />
          <SummaryCard label="작업 종목 수" value={Number(health?.grouped_stock_count ?? 0)} />
          <SummaryCard label="스누즈 복귀" value={Number(health?.expired_snooze_count ?? 0)} />
        </div>

        <StockGroupsSection 
          items={pageItems} 
          focusedCodes={focusedCodes} 
          portfolioStatusMap={portfolioStatusMap}
          expanded={stockGroupsExpanded}
          onToggle={() => setStockGroupsExpanded(v => !v)}
        />

        {/* Warnings */}
        {warnings.length > 0 && (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-3">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-amber-800">
              <AlertTriangle size={13} />경고
            </div>
            <div className="space-y-1">
              {warnings.map((warning, index) => (
                <p key={`${warning}-${index}`} className="text-xs leading-relaxed text-amber-700" title={warning}>{summarizeWarning(warning)}</p>
              ))}
            </div>
          </section>
        )}

        {/* Status tabs */}
        <div className="flex items-center gap-1 rounded-2xl border border-slate-200 bg-white p-1 shadow-sm shadow-slate-200/60">
          {STATUS_OPTIONS.map(opt => {
            const count = opt.value === 'all' ? summary.total_items : opt.value === 'open' ? summary.open_count : opt.value === 'done' ? summary.done_count : summary.snoozed_count
            const active = statusFilter === opt.value
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => setStatusFilter(opt.value as StatusFilter)}
                className={`flex-1 rounded-xl px-3 py-1.5 text-xs font-medium transition-colors ${active ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'}`}
              >
                {opt.label}
                <span className={`ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] ${active ? 'bg-blue-500 text-white' : 'bg-slate-100 text-slate-500'}`}>{count ?? 0}</span>
              </button>
            )
          })}
        </div>

        {/* Filter panel */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
          <div className="mb-3 flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <Filter size={13} className="text-slate-400" />필터
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
            <FilterSelect label="중요도" value={priorityFilter} options={PRIORITY_OPTIONS} onChange={value => setPriorityFilter(value as PriorityFilter)} />
            <FilterSelect label="작업 유형" value={typeFilter} options={TYPE_OPTIONS} onChange={value => setTypeFilter(value as TypeFilter)} />
            <FilterSelect label="출처" value={sourceFilter} options={SOURCE_OPTIONS} onChange={value => setSourceFilter(value as SourceFilter)} />
            <FilterSelect label="관리 상태" value={healthFilter} options={HEALTH_OPTIONS} onChange={value => setHealthFilter(value as HealthFilter)} />
            <FilterSelect label="집중 검토" value={focusedFilter} options={FOCUSED_OPTIONS} onChange={value => setFocusedFilter(value as FocusedFilter)} />
            <label className="block">
              <span className="mb-1 block text-xs text-slate-500">검색</span>
              <div className="relative">
                <Search size={13} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  value={search}
                  onChange={event => setSearch(event.target.value)}
                  placeholder="종목, 제목, 이유 검색"
                  className="h-9 w-full rounded-lg border border-slate-200 bg-white pl-8 pr-3 text-sm text-slate-700 outline-none transition-colors placeholder:text-slate-400 focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
                />
              </div>
            </label>
          </div>
        </section>

        {/* Error */}
        {error && (
          <section className="rounded-2xl border border-red-200 bg-red-50 p-3">
            <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
              <p className="text-sm text-red-700">{error}</p>
              <button
                type="button"
                onClick={loadQueue}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50"
              >
                <RefreshCw size={12} />다시 시도
              </button>
            </div>
          </section>
        )}

        {/* List */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between px-0.5">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">확인할 작업 목록</h2>
            <p className="text-[11px] text-slate-400">
              {priorityItems.length + basicCandidates.length} / {pageItems.length - aiEnrichmentCandidates.length}
            </p>
          </div>
          {loading ? (
            <div className="grid grid-cols-1 gap-2.5">
              {[1, 2, 3].map(item => (
                <div key={item} className="h-40 animate-pulse rounded-2xl border border-slate-200 bg-white" />
              ))}
            </div>
          ) : visibleItems.length === 0 || (priorityItems.length === 0 && basicCandidates.length === 0 && aiEnrichmentCandidates.length === 0) ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-10 text-center shadow-sm shadow-slate-200/60">
              <CheckCircle2 size={24} className="mx-auto mb-2 text-emerald-400" />
              <p className="text-sm text-slate-500">{emptyText}</p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {/* Priority items */}
              <div className="grid grid-cols-1 gap-2.5">
                {priorityItems.map((item, index) => {
                  const key = item.id || `${item.type}-${item.code}-${index}`
                  return (
                    <ActionItemCard
                      key={key}
                      item={item}
                      noteDraft={item.id ? noteDrafts[item.id] ?? '' : ''}
                      snoozeDraft={item.id ? snoozeDrafts[item.id] ?? '' : ''}
                      saving={savingItemId === item.id}
                      isFocused={focusedCodes.has(item.code?.trim() ?? '')}
                      portfolioStatusMap={portfolioStatusMap}
                      onNoteChange={value => { if (item.id) setNoteDrafts(current => ({ ...current, [item.id as string]: value })) }}
                      onSnoozeChange={value => { if (item.id) setSnoozeDrafts(current => ({ ...current, [item.id as string]: value })) }}
                      onPatch={updates => patchItem(item.id, updates)}
                    />
                  )
                })}
              </div>

              {/* Basic missing factsheet candidates - collapsible group */}
              {basicCandidates.length > 0 && (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <button
                    type="button"
                    onClick={() => setBasicCandidatesExpanded(v => !v)}
                    className="flex w-full items-center justify-between text-left"
                  >
                    <div className="flex items-center gap-2">
                      {basicCandidatesExpanded ? <ChevronUp size={16} className="text-slate-400" /> : <ChevronDown size={16} className="text-slate-400" />}
                      <span className="text-sm font-medium text-slate-700">기초자료 미생성 후보</span>
                      <span className="rounded-full border border-slate-300 bg-white px-2 py-0.5 text-[11px] text-slate-600">
                        {basicCandidates.length}개
                      </span>
                    </div>
                    <span className="text-xs text-slate-500">
                      {basicCandidatesExpanded ? '접기' : '펼치기'}
                    </span>
                  </button>
                  
                  {basicCandidatesExpanded && (
                    <div className="mt-3 grid grid-cols-1 gap-2.5">
                      {basicCandidates.map((item, index) => {
                        const key = item.id || `basic-${item.type}-${item.code}-${index}`
                        return (
                          <ActionItemCard
                            key={key}
                            item={item}
                            noteDraft={item.id ? noteDrafts[item.id] ?? '' : ''}
                            snoozeDraft={item.id ? snoozeDrafts[item.id] ?? '' : ''}
                            saving={savingItemId === item.id}
                            isFocused={focusedCodes.has(item.code?.trim() ?? '')}
                            portfolioStatusMap={portfolioStatusMap}
                            onNoteChange={value => { if (item.id) setNoteDrafts(current => ({ ...current, [item.id as string]: value })) }}
                            onSnoozeChange={value => { if (item.id) setSnoozeDrafts(current => ({ ...current, [item.id as string]: value })) }}
                            onPatch={updates => patchItem(item.id, updates)}
                          />
                        )
                      })}
                    </div>
                  )}
                  
                  {!basicCandidatesExpanded && (
                    <p className="mt-2 text-xs text-slate-500">
                      Factsheet가 없는 Radar 후보입니다. 필요 시 펼쳐서 확인하세요.
                    </p>
                  )}
                </div>
              )}

              {/* AI enrichment available candidates - collapsible group */}
              {aiEnrichmentCandidates.length > 0 && (
                <div className="rounded-xl border border-violet-200 bg-violet-50 p-3">
                  <button
                    type="button"
                    onClick={() => setAiEnrichmentExpanded(v => !v)}
                    className="flex w-full items-center justify-between text-left"
                  >
                    <div className="flex items-center gap-2">
                      {aiEnrichmentExpanded ? <ChevronUp size={16} className="text-violet-400" /> : <ChevronDown size={16} className="text-violet-400" />}
                      <span className="text-sm font-medium text-violet-700">AI 보강 가능 후보</span>
                      <span className="rounded-full border border-violet-300 bg-white px-2 py-0.5 text-[11px] text-violet-600">
                        {aiEnrichmentCandidates.length}개
                      </span>
                    </div>
                    <span className="text-xs text-violet-500">
                      {aiEnrichmentExpanded ? '접기' : '펼치기'}
                    </span>
                  </button>
                  
                  {aiEnrichmentExpanded && (
                    <div className="mt-3 grid grid-cols-1 gap-2.5">
                      {aiEnrichmentCandidates.map((item, index) => {
                        const key = item.id || `ai-enrichment-${item.type}-${item.code}-${index}`
                        return (
                          <ActionItemCard
                            key={key}
                            item={item}
                            noteDraft={item.id ? noteDrafts[item.id] ?? '' : ''}
                            snoozeDraft={item.id ? snoozeDrafts[item.id] ?? '' : ''}
                            saving={savingItemId === item.id}
                            isFocused={focusedCodes.has(item.code?.trim() ?? '')}
                            portfolioStatusMap={portfolioStatusMap}
                            onNoteChange={value => { if (item.id) setNoteDrafts(current => ({ ...current, [item.id as string]: value })) }}
                            onSnoozeChange={value => { if (item.id) setSnoozeDrafts(current => ({ ...current, [item.id as string]: value })) }}
                            onPatch={updates => patchItem(item.id, updates)}
                          />
                        )
                      })}
                    </div>
                  )}
                  
                  {!aiEnrichmentExpanded && (
                    <p className="mt-2 text-xs text-violet-600">
                      Basic Factsheet가 있는 종목입니다. Stock Detail 페이지에서 AI 보강을 실행할 수 있습니다.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
          <p className="px-0.5 text-[11px] leading-relaxed text-slate-400">
            확인할 작업은 리스크 점검, 기초자료 생성, 검토를 위한 작업판입니다. 투자 확정 신호가 아닙니다.
          </p>
        </section>

      </div>
    </div>
  )
}
