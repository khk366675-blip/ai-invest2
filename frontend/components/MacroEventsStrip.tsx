'use client'

import { useEffect, useState } from 'react'
import { Calendar, AlertCircle, Settings } from 'lucide-react'
import MacroEventManager from './MacroEventManager'

type MacroEvent = {
  date: string
  time?: string
  country?: string
  category?: string
  title: string
  importance?: 'high' | 'medium' | 'low'
  description?: string
  source?: string
}

type MacroEventsData = {
  events: MacroEvent[]
  status: string
  warnings?: string[]
}

function importanceTone(importance?: string) {
  if (importance === 'high') return 'border-red-200 bg-red-50 text-red-700'
  if (importance === 'medium') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-50 text-slate-600'
}

function categoryLabel(category?: string) {
  const labels: Record<string, string> = {
    inflation: '물가',
    rates: '금리',
    jobs: '고용',
    growth: '성장',
    pmi: 'PMI',
    energy: '에너지',
    korea: '한국',
    market_structure: '시장구조',
    earnings: '실적',
  }
  return labels[category || ''] || category || ''
}

function formatDate(dateStr: string) {
  try {
    const date = new Date(dateStr)
    const month = date.getMonth() + 1
    const day = date.getDate()
    return `${month}/${day}`
  } catch {
    return dateStr
  }
}

function getDayLabel(dateStr: string) {
  try {
    const date = new Date(dateStr)
    const today = new Date()
    today.setHours(0, 0, 0, 0)
    date.setHours(0, 0, 0, 0)
    
    const diffTime = date.getTime() - today.getTime()
    const diffDays = Math.round(diffTime / (1000 * 60 * 60 * 24))
    
    if (diffDays === 0) return '오늘'
    if (diffDays === 1) return '내일'
    if (diffDays > 1 && diffDays <= 7) return `${diffDays}일 후`
    return ''
  } catch {
    return ''
  }
}

export default function MacroEventsStrip() {
  const [data, setData] = useState<MacroEventsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [showManager, setShowManager] = useState(false)

  function loadEvents() {
    setLoading(true)
    fetch('/api/events/macro-manual', { cache: 'no-store' })
      .then(r => r.json())
      .then(d => setData(d))
      .catch(() => setData({ events: [], status: 'error', warnings: ['Failed to load events'] }))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadEvents()
  }, [])

  function handleManagerClose() {
    setShowManager(false)
  }

  function handleManagerSave() {
    loadEvents()
  }

  // Always get events data (even if empty)
  const events = data?.events || []
  
  // Group by date
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const tomorrow = new Date(today)
  tomorrow.setDate(tomorrow.getDate() + 1)
  const next7Days = new Date(today)
  next7Days.setDate(next7Days.getDate() + 7)

  const todayEvents = events.filter(e => {
    try {
      const date = new Date(e.date)
      date.setHours(0, 0, 0, 0)
      return date.getTime() === today.getTime()
    } catch {
      return false
    }
  })

  const tomorrowEvents = events.filter(e => {
    try {
      const date = new Date(e.date)
      date.setHours(0, 0, 0, 0)
      return date.getTime() === tomorrow.getTime()
    } catch {
      return false
    }
  })

  const upcomingEvents = events.filter(e => {
    try {
      const date = new Date(e.date)
      date.setHours(0, 0, 0, 0)
      return date.getTime() > tomorrow.getTime() && date.getTime() <= next7Days.getTime()
    } catch {
      return false
    }
  }).slice(0, 5) // Limit to 5 upcoming events

  const hasEvents = todayEvents.length > 0 || tomorrowEvents.length > 0 || upcomingEvents.length > 0
  const hasError = data?.status === 'error'
  const isNotFound = !data || data.status === 'not_found'

  return (
    <>
      <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Calendar size={14} className="text-blue-600" />
            <h3 className="text-xs font-semibold text-slate-950">주요 일정</h3>
            {loading ? (
              <span className="text-[11px] text-slate-400">로딩 중...</span>
            ) : hasEvents ? (
              <span className="text-[11px] text-slate-400">
                {todayEvents.length > 0 && `오늘 ${todayEvents.length}개`}
                {tomorrowEvents.length > 0 && ` · 내일 ${tomorrowEvents.length}개`}
                {upcomingEvents.length > 0 && ` · 7일 내 ${upcomingEvents.length}개`}
              </span>
            ) : (
              <span className="text-[11px] text-slate-400">등록된 일정 없음</span>
            )}
          </div>
          <button
            onClick={() => setShowManager(true)}
            className="flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-2.5 py-1.5 text-xs font-medium text-blue-700 hover:bg-blue-100"
            title="수동 예정 이벤트 추가/수정"
          >
            <Settings size={14} />
            <span>이벤트 관리</span>
          </button>
        </div>

        {loading ? (
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
            주요 일정 로딩 중...
          </div>
        ) : hasError ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
            <div className="flex items-center gap-2">
              <AlertCircle size={14} />
              <span>주요 일정을 불러오지 못했습니다. 이벤트 관리 버튼을 눌러 새로 추가하세요.</span>
            </div>
          </div>
        ) : !hasEvents ? (
          <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
            등록된 주요 일정이 없습니다. 이벤트 관리 버튼을 눌러 추가하세요.
          </div>
        ) : null}

        {hasEvents && (
          <div className="space-y-1.5">
            {todayEvents.slice(0, 3).map((event, i) => (
              <div key={`today-${i}`} className="flex items-start gap-2 rounded-lg border border-blue-200 bg-blue-50 px-2 py-1.5">
                <span className="shrink-0 rounded border border-blue-300 bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">
                  오늘
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-medium text-slate-900">{event.title}</p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                    {event.time && <span>{event.time}</span>}
                    {event.category && <span className="rounded border border-slate-200 bg-white px-1 py-0.5">{categoryLabel(event.category)}</span>}
                    {event.importance && <span className={`rounded border px-1 py-0.5 ${importanceTone(event.importance)}`}>{event.importance}</span>}
                  </div>
                </div>
              </div>
            ))}

            {tomorrowEvents.slice(0, 3).map((event, i) => (
              <div key={`tomorrow-${i}`} className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5">
                <span className="shrink-0 rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                  내일
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-medium text-slate-900">{event.title}</p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                    {event.time && <span>{event.time}</span>}
                    {event.category && <span className="rounded border border-slate-200 bg-white px-1 py-0.5">{categoryLabel(event.category)}</span>}
                    {event.importance && <span className={`rounded border px-1 py-0.5 ${importanceTone(event.importance)}`}>{event.importance}</span>}
                  </div>
                </div>
              </div>
            ))}

            {upcomingEvents.map((event, i) => (
              <div key={`upcoming-${i}`} className="flex items-start gap-2 rounded-lg border border-slate-200 bg-white px-2 py-1.5">
                <span className="shrink-0 rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                  {formatDate(event.date)}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs text-slate-800">{event.title}</p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-500">
                    {event.category && <span className="rounded border border-slate-200 bg-slate-50 px-1 py-0.5">{categoryLabel(event.category)}</span>}
                    {event.importance === 'high' && <span className={`rounded border px-1 py-0.5 ${importanceTone(event.importance)}`}>중요</span>}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {hasEvents && data?.warnings && data.warnings.length > 0 && (
          <p className="mt-2 text-[10px] text-amber-600">{data.warnings[0]}</p>
        )}
      </div>

      {showManager && (
        <MacroEventManager 
          onClose={handleManagerClose} 
          onSave={handleManagerSave} 
        />
      )}
    </>
  )
}
