'use client'

import { AlertTriangle, CalendarDays, Clock, RefreshCw } from 'lucide-react'
import {
  formatEventAction,
  labelEventCategory,
  labelEventImportance,
  labelSource,
  labelSourceStatus,
  normalizeEventNote,
  summarizeWarning,
} from '@/lib/labels'

export type UpcomingEvent = {
  date?: string
  title?: string
  category?: string
  importance?: 'low' | 'medium' | 'high' | string
  source?: string
  related_codes?: string[]
  related_names?: string[]
  related_themes?: string[]
  action_hint?: string
  note?: string
  days_until?: number
}

export type UpcomingEventsData = {
  generated_at?: string
  window?: {
    start?: string
    end?: string
    days_ahead?: number
  }
  events?: UpcomingEvent[]
  summary?: {
    total_events?: number
    high_importance_count?: number
    candidate_event_count?: number
    portfolio_event_count?: number
    macro_event_count?: number
  }
  warnings?: string[]
  source_status?: Record<string, string>
}

type Props = {
  data: UpcomingEventsData | null
  mode?: 'full' | 'preview'
  previewLimit?: number
  loading?: boolean
  refreshing?: boolean
  error?: string
  onRefresh?: () => void
}

function importanceBadge(importance?: string) {
  if (importance === 'high') return 'border-red-200 bg-red-50 text-red-700'
  if (importance === 'medium') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function categoryBadge(category?: string) {
  if (category === 'macro') return 'bg-blue-50 text-blue-700'
  if (category === 'portfolio') return 'bg-emerald-50 text-emerald-700'
  if (category === 'candidate') return 'bg-purple-50 text-purple-700'
  return 'bg-slate-100 text-slate-600'
}

function daysLabel(days?: number) {
  if (typeof days !== 'number') return '-'
  if (days === 0) return '오늘'
  if (days > 0) return `+${days}d`
  return `${days}d`
}

function shortDate(value?: string) {
  if (!value) return '-'
  const parts = value.split('-')
  if (parts.length === 3) return `${parts[1]}/${parts[2]}`
  return value
}

function relatedLabel(event: UpcomingEvent) {
  const names = Array.isArray(event.related_names) ? event.related_names.filter(Boolean) : []
  const codes = Array.isArray(event.related_codes) ? event.related_codes.filter(Boolean) : []
  if (names.length > 0) return names.join(', ')
  if (codes.length > 0) return codes.join(', ')
  return ''
}

function eventKey(event: UpcomingEvent) {
  return [event.date, event.title, event.source, event.category].join('|')
}

function isDataRequiredReviewEvent(event: UpcomingEvent) {
  const title = String(event.title ?? '').toLowerCase()
  const actionHint = String(event.action_hint ?? '').toLowerCase()
  return title.includes('data_required review') || actionHint === 'data_required'
}

function EventRow({ event }: { event: UpcomingEvent }) {
  const related = relatedLabel(event)
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 px-3 py-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-slate-500">{shortDate(event.date)}</span>
        <span className="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[11px] text-slate-500">
          <Clock size={10} />
          {daysLabel(event.days_until)}
        </span>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${importanceBadge(event.importance)}`}>
          {labelEventImportance(event.importance || 'medium')}
        </span>
        <span className={`rounded-full px-2 py-0.5 text-[11px] ${categoryBadge(event.category)}`}>
          {labelEventCategory(event.category || 'manual')}
        </span>
      </div>
      <p className="text-sm font-semibold leading-snug text-slate-950">{event.title || '이벤트 확인 필요'}</p>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
        <span>{formatEventAction(event)}</span>
        {event.source && <span>출처: {labelSource(event.source)}</span>}
        {related && <span>관련: {related}</span>}
      </div>
      {event.note && <p className="mt-2 text-xs leading-relaxed text-slate-600">{normalizeEventNote(event.note)}</p>}
    </div>
  )
}

export default function UpcomingEventsCard({
  data,
  mode = 'full',
  previewLimit = 3,
  loading = false,
  refreshing = false,
  error = '',
  onRefresh,
}: Props) {
  const isPreview = mode === 'preview'
  const events = (Array.isArray(data?.events) ? data.events : []).filter(event => !isDataRequiredReviewEvent(event))
  const highEvents = events.filter(event => event.importance === 'high').slice(0, 5)
  const highKeys = new Set(highEvents.map(eventKey))
  const upcomingEvents = events.filter(event => !highKeys.has(eventKey(event))).slice(0, 10)
  const summary = {
    total_events: events.length,
    high_importance_count: events.filter(event => event.importance === 'high').length,
    candidate_event_count: events.filter(event => event.category === 'candidate').length,
    portfolio_event_count: events.filter(event => event.category === 'portfolio').length,
    macro_event_count: events.filter(event => event.category === 'macro').length,
  }
  const window = data?.window ?? {}
  const warnings = Array.isArray(data?.warnings) ? data.warnings.filter(Boolean) : []
  const sources = data?.source_status ?? {}
  const previewEvents = events.slice(0, previewLimit)

  if (isPreview) {
    return (
      <section className="space-y-2 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <CalendarDays size={15} className="text-amber-600" />
              <h2 className="text-sm font-semibold text-slate-950">예정 이벤트</h2>
            </div>
            <p className="mt-0.5 text-[11px] text-slate-500">상위 {previewLimit}개 일정 preview</p>
          </div>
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

        {loading ? (
          <div className="grid animate-pulse grid-cols-1 gap-2">
            <div className="h-16 rounded-xl bg-slate-100" />
            <div className="h-16 rounded-xl bg-slate-100" />
          </div>
        ) : !data || previewEvents.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-sm text-slate-500">
            예정 이벤트 없음
            <p className="mt-1 text-xs text-slate-400">상세 화면은 추후 분리 예정</p>
            {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
          </div>
        ) : (
          <div className="space-y-1.5">
            {previewEvents.map((event, index) => (
              <div key={`preview-${eventKey(event)}-${index}`} className="grid grid-cols-[auto,1fr,auto] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                <span className="text-[11px] text-slate-500">{shortDate(event.date)}</span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-slate-950">{event.title || '이벤트 확인 필요'}</p>
                  <p className="truncate text-[11px] text-slate-500">{formatEventAction(event)}</p>
                </div>
                <div className="text-right">
                  <span className={`rounded-full border px-2 py-0.5 text-[11px] ${importanceBadge(event.importance)}`}>
                    {labelEventImportance(event.importance || 'medium')}
                  </span>
                  <p className="mt-0.5 text-[11px] text-slate-500">{daysLabel(event.days_until)}</p>
                </div>
              </div>
            ))}
            {events.length > previewEvents.length && (
              <p className="text-[11px] text-slate-500">총 {events.length}개 중 {previewEvents.length}개 표시</p>
            )}
          </div>
        )}
      </section>
    )
  }

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <CalendarDays size={16} className="text-amber-600" />
            <h2 className="text-sm font-semibold text-slate-950">예정 이벤트</h2>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            기간: {window.start || '-'} ~ {window.end || '-'}
            {typeof window.days_ahead === 'number' ? ` (${window.days_ahead}일)` : ''}
          </p>
        </div>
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

      {loading ? (
        <div className="grid animate-pulse grid-cols-1 gap-3 md:grid-cols-3">
          <div className="h-20 rounded-2xl bg-slate-100" />
          <div className="h-20 rounded-2xl bg-slate-100" />
          <div className="h-20 rounded-2xl bg-slate-100" />
        </div>
      ) : !data ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-5 text-sm text-slate-500">
          예정 이벤트 없음
          {error && <p className="mt-2 text-xs text-red-700">{error}</p>}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
            {[
              ['전체', summary.total_events ?? 0],
              ['중요', summary.high_importance_count ?? 0],
              ['후보 관련', summary.candidate_event_count ?? 0],
              ['보유종목 관련', summary.portfolio_event_count ?? 0],
              ['매크로', summary.macro_event_count ?? 0],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <p className="text-[11px] text-slate-500">{label}</p>
                <p className="text-sm font-semibold text-slate-950">{value}</p>
              </div>
            ))}
          </div>

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
              {error}
            </div>
          )}

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">주요 일정</p>
            {highEvents.length === 0 ? (
              <p className="text-xs text-slate-500">주요 일정 없음</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {highEvents.map((event, index) => <EventRow key={`high-${index}-${event.title}`} event={event} />)}
              </div>
            )}
          </div>

          {upcomingEvents.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-medium text-slate-600">예정 일정</p>
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {upcomingEvents.map((event, index) => <EventRow key={`event-${index}-${event.title}`} event={event} />)}
              </div>
            </div>
          )}

          {events.length === 0 && (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-5 text-sm text-slate-500">
              예정 이벤트 없음
            </div>
          )}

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
                {Object.keys(sources).length === 0 && <p className="text-xs text-slate-500">데이터 상태 없음</p>}
              </div>
            </div>
          </div>

          {data.generated_at && <p className="text-[11px] text-slate-500">생성 시각: {data.generated_at}</p>}
        </>
      )}
    </section>
  )
}
