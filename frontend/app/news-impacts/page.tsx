'use client'

import { useCallback, useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { AlertTriangle, ArrowLeft, CalendarDays, CheckCircle2, ChevronDown, ChevronUp, ExternalLink, FileSearch, Filter, RefreshCw, Search } from 'lucide-react'
import {
  formatActionReason,
  formatSourceList,
  labelActionHint,
  labelImpactCategory,
  labelImpactDirection,
  labelImpactHint,
  labelSource,
  labelSourceStatus,
  labelSourceType,
  summarizeWarning,
} from '@/lib/labels'
import type { NewsImpactItem, NewsImpactsData, WhatToWatchItem } from '@/lib/newsImpactTypes'

type SourceTypeFilter = 'all' | 'filing' | 'macro_event' | 'report' | 'news'
type DirectionFilter = 'all' | 'bullish' | 'bearish' | 'mixed' | 'neutral' | 'unknown'
type ActionFilter = 'all' | 'risk_check' | 'review' | 'monitoring' | 'pipeline_required'
type ScoreFilter = 'all' | '75' | '50' | '30'
type QuickFilter = 'all' | 'risk' | 'review' | 'recent' | 'filing' | 'naver'

type QueueType = 'urgent_risk' | 'thesis_impact' | 'related_holdings' | 'data_check' | 'all_candidates'

const SOURCE_TYPE_OPTIONS: Array<{ value: SourceTypeFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'filing', label: '공시' },
  { value: 'macro_event', label: '매크로 일정' },
  { value: 'report', label: '리포트' },
  { value: 'news', label: '뉴스' },
]

const DIRECTION_OPTIONS: Array<{ value: DirectionFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'bullish', label: '긍정 가능성' },
  { value: 'bearish', label: '부정 가능성' },
  { value: 'mixed', label: '혼재 가능성' },
  { value: 'neutral', label: '중립 가능성' },
  { value: 'unknown', label: '미확인' },
]

const ACTION_OPTIONS: Array<{ value: ActionFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'risk_check', label: '리스크 점검' },
  { value: 'review', label: '원문/상태 확인' },
  { value: 'monitoring', label: '모니터링' },
  { value: 'pipeline_required', label: '분석 자료 생성 필요' },
]

const SCORE_OPTIONS: Array<{ value: ScoreFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: '75', label: '75 이상' },
  { value: '50', label: '50 이상' },
  { value: '30', label: '30 이상' },
]

const QUICK_FILTER_OPTIONS: Array<{ value: QuickFilter; label: string }> = [
  { value: 'all', label: '전체' },
  { value: 'risk', label: '리스크 점검' },
  { value: 'review', label: '원문/상태 확인' },
  { value: 'recent', label: '최근 7일' },
  { value: 'filing', label: 'DART 공시' },
  { value: 'naver', label: 'Naver 뉴스' },
]

function normalize(value?: string | null) {
  return String(value ?? '').trim().toLowerCase()
}

// ===== Classification Functions (Task 1) =====

function isUrgentRisk(item: NewsImpactItem): boolean {
  const importanceHint = String(item.metadata?.importance_hint ?? '')
  const riskHints = ['legal_risk', 'trading_halt', 'disclosure_risk', 'dilution_risk']
  
  if (importanceHint && riskHints.includes(importanceHint)) return true
  if ((item.action_hints ?? []).includes('risk_check')) return true
  if ((item.impact_score ?? 0) >= 75 && item.direction === 'bearish') return true
  
  return false
}

function isThesisImpact(item: NewsImpactItem): boolean {
  const importanceHint = String(item.metadata?.importance_hint ?? '')
  const thesisHints = ['positive_contract', 'capex', 'earnings', 'buyback']
  
  if (importanceHint && thesisHints.includes(importanceHint)) return true
  if ((item.impact_score ?? 0) >= 50 && item.direction === 'bullish') return true
  if (item.source_type === 'filing' && 
      ['bullish', 'mixed'].includes(item.direction ?? '') && 
      (item.impact_score ?? 0) >= 50) return true
  
  return false
}

function isRelatedHoldings(item: NewsImpactItem): boolean {
  if ((item.related_portfolio ?? []).length > 0) return true
  if ((item.related_candidates ?? []).some(c => c?.status === 'portfolio_holding')) return true
  if ((item.related_candidates ?? []).length > 0) return true
  
  return false
}

function isDataCheck(item: NewsImpactItem): boolean {
  if ((item.action_hints ?? []).includes('pipeline_required')) return true
  if ((item.related_candidates ?? []).some(c => c?.status === 'data_required')) return true
  
  const warnings = (item.warnings ?? []).join(' ').toLowerCase()
  const keywords = ['source', 'data', 'factsheet', 'check']
  if (keywords.some(kw => warnings.includes(kw))) return true
  
  return false
}

// ===== Deduplication Logic (Task 2) =====

interface QueueAssignment {
  urgentRisk: NewsImpactItem[]
  thesisImpact: NewsImpactItem[]
  relatedHoldings: NewsImpactItem[]
  dataCheck: NewsImpactItem[]
  allCandidates: NewsImpactItem[]
}

function getItemId(item: NewsImpactItem): string {
  return item.id || `${item.source_title}-${item.source_date}`
}

function classifyAndDeduplicate(items: NewsImpactItem[]): QueueAssignment {
  const assignment: QueueAssignment = {
    urgentRisk: [],
    thesisImpact: [],
    relatedHoldings: [],
    dataCheck: [],
    allCandidates: items, // All items always included
  }
  
  const assigned = new Set<string>() // Track assigned items by ID
  
  // Priority order: urgentRisk → thesisImpact → relatedHoldings → dataCheck
  for (const item of items) {
    const itemId = getItemId(item)
    
    if (!assigned.has(itemId) && isUrgentRisk(item)) {
      assignment.urgentRisk.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isThesisImpact(item)) {
      assignment.thesisImpact.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isRelatedHoldings(item)) {
      assignment.relatedHoldings.push(item)
      assigned.add(itemId)
      continue
    }
    
    if (!assigned.has(itemId) && isDataCheck(item)) {
      assignment.dataCheck.push(item)
      assigned.add(itemId)
    }
  }
  
  return assignment
}

function fullDate(value?: string | null) {
  if (!value) return '-'
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('ko-KR', { year: 'numeric', month: '2-digit', day: '2-digit' }).format(date)
}

function directionBadge(direction?: string) {
  if (direction === 'bearish') return 'border-red-200 bg-red-50 text-red-700'
  if (direction === 'bullish') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (direction === 'mixed') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function actionBadge(action?: string) {
  if (action === 'risk_check') return 'bg-red-50 text-red-700'
  if (action === 'pipeline_required' || action === 'data_required') return 'bg-blue-50 text-blue-700'
  if (action === 'monitoring') return 'bg-sky-50 text-sky-700'
  return 'bg-slate-100 text-slate-600'
}

function getImpactTargets(item: NewsImpactItem) {
  return [...(item.related_portfolio ?? []), ...(item.related_candidates ?? [])]
}

function impactTargetLabel(item: NewsImpactItem) {
  const first = getImpactTargets(item).find(target => target?.name || target?.code)
  if (!first) return ''
  return [first.name, first.code].filter(Boolean).join(' / ')
}

function impactUrl(item: NewsImpactItem) {
  const metadataUrl = typeof item.metadata?.url === 'string' ? item.metadata.url : ''
  return item.url || metadataUrl
}

function impactSearchText(item: NewsImpactItem) {
  const targetText = getImpactTargets(item).map(target => [target.code, target.name, target.source].map(normalize).join(' ')).join(' ')
  return [item.source_title, item.source_type, item.category, item.direction, item.what_it_means?.join(' '), item.action_hints?.join(' '), targetText].map(normalize).join(' ')
}

function isRiskImpact(item: NewsImpactItem) {
  if (item.source_type === 'macro_event' && (item.impact_score ?? 0) === 0 && item.direction === 'unknown') return false
  return (item.action_hints ?? []).includes('risk_check') || (item.impact_score ?? 0) >= 50
}

function isRecentImpact(item: NewsImpactItem) {
  if (!item.source_date) return false
  const date = new Date(`${item.source_date}T00:00:00`)
  if (Number.isNaN(date.getTime())) return false
  const diffDays = (new Date().getTime() - date.getTime()) / (1000 * 60 * 60 * 24)
  return diffDays >= 0 && diffDays <= 7
}

function watchSearchText(item: WhatToWatchItem) {
  return [item.code, item.name, item.status, item.source, item.next_action, item.reason, item.warnings?.join(' ')].map(normalize).join(' ')
}

function SummaryCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm shadow-slate-200/60">
      <p className="text-[11px] text-slate-500">{label}</p>
      <p className="mt-0.5 text-xl font-bold text-slate-950">{value}</p>
    </div>
  )
}

function FilterSelect({ label, value, options, onChange }: {
  label: string
  value: string
  options: Array<{ value: string; label: string }>
  onChange: (value: string) => void
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-slate-500">{label}</span>
      <select value={value} onChange={event => onChange(event.target.value)} className="h-9 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none transition-colors focus:border-blue-400 focus:ring-1 focus:ring-blue-100">
        {options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
      </select>
    </label>
  )
}

function ImpactCard({ item }: { item: NewsImpactItem }) {
  const targets = getImpactTargets(item)
  const firstTarget = targets.find(t => t?.name || t?.code)
  const target = impactTargetLabel(item)
  const url = impactUrl(item)
  const importanceHint = String(item.metadata?.importance_hint ?? '')
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-mono text-[11px] text-slate-400">{fullDate(item.source_date)}</span>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${directionBadge(item.direction)}`}>
          검토 우선도 {item.impact_score ?? 0} / {labelImpactDirection(item.direction || 'unknown')}
        </span>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelSourceType(item.source_type || 'manual')}</span>
        {item.category && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelImpactCategory(item.category)}</span>}
        {importanceHint && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelImpactHint(importanceHint)}</span>}
      </div>
      <div className="mt-2.5">
        {target && (
          firstTarget?.code ? (
            <Link href={`/stocks/${encodeURIComponent(firstTarget.code)}`} className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700">
              {target} <ExternalLink size={10} />
            </Link>
          ) : (
            <p className="text-xs font-medium text-slate-600">{target}</p>
          )
        )}
        <h2 className="mt-0.5 text-sm font-semibold leading-snug text-slate-950">{item.source_title || '공시/뉴스 확인 필요'}</h2>
      </div>
      {item.action_hints && item.action_hints.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {item.action_hints.map(hint => <span key={hint} className={`rounded-full px-2 py-0.5 text-[11px] ${actionBadge(hint)}`}>{labelActionHint(hint)}</span>)}
        </div>
      )}
      {item.what_it_means && item.what_it_means.length > 0 && (
        <div className="mt-2 space-y-1">
          {item.what_it_means.map((text, index) => <p key={`${text}-${index}`} className="line-clamp-2 text-xs leading-relaxed text-slate-600" title={text}>{text}</p>)}
        </div>
      )}
      {url && (
        <a href={url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:text-blue-700">
          {item.source_type === 'news' ? 'Naver 뉴스 원문 보기' : '공시 원문 보기'}
          <ExternalLink size={10} />
        </a>
      )}
      {item.warnings && item.warnings.length > 0 && (
        <div className="mt-2 space-y-1">
          {item.warnings.map((warning, index) => <p key={`${warning}-${index}`} className="text-[11px] text-amber-700" title={warning}>{summarizeWarning(warning)}</p>)}
        </div>
      )}
    </article>
  )
}

function WatchCard({ item }: { item: WhatToWatchItem }) {
  const filings = Array.isArray(item.related_filings) ? item.related_filings : []
  const visible = filings.slice(0, 3)
  const hidden = Math.max(0, filings.length - visible.length)
  const nameCode = [item.name, item.code].filter(Boolean).join(' / ') || '점검 대상'
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${actionBadge(item.next_action)}`}>{labelActionHint(item.next_action || 'review')}</span>
        {item.status && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{item.status}</span>}
        {item.source && <span className="text-[11px] text-slate-400">{formatSourceList(item.source)}</span>}
      </div>
      <div className="mt-2.5">
        {item.code ? (
          <Link href={`/stocks/${encodeURIComponent(item.code)}`} className="inline-flex items-center gap-1 text-sm font-semibold text-blue-600 hover:text-blue-700">
            {nameCode} <ExternalLink size={11} />
          </Link>
        ) : (
          <p className="text-sm font-semibold text-slate-950">{nameCode}</p>
        )}
        {item.theme && <p className="mt-0.5 text-[11px] text-slate-500">{item.theme}</p>}
      </div>
      {item.reason && (
        <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600" title={item.reason}>
          {formatActionReason(item.reason)}
        </p>
      )}
      {filings.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
          {visible.map((filing, index) => filing.url ? (
            <a key={`${filing.url}-${index}`} href={filing.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-700" title={filing.title || ''}>
              {filing.date ? `${filing.date.slice(5)} 공시 원문 보기` : '공시 원문 보기'}
              <ExternalLink size={10} />
            </a>
          ) : <span key={`${filing.title}-${index}`} className="text-slate-500">{filing.title || '공시 제목 확인'}</span>)}
          {hidden > 0 && <span className="text-slate-500">외 {hidden}건</span>}
        </div>
      )}
      {item.warnings && item.warnings.length > 0 && (
        <div className="mt-2 space-y-1">
          {item.warnings.map((warning, index) => <p key={`${warning}-${index}`} className="text-[11px] text-amber-700" title={warning}>{summarizeWarning(warning)}</p>)}
        </div>
      )}
    </article>
  )
}

function sortImpacts(items: NewsImpactItem[]) {
  return [...items].sort((a, b) => {
    const riskDiff = Number(isRiskImpact(b)) - Number(isRiskImpact(a))
    if (riskDiff !== 0) return riskDiff
    const scoreDiff = (b.impact_score ?? 0) - (a.impact_score ?? 0)
    if (scoreDiff !== 0) return scoreDiff
    const dateDiff = normalize(b.source_date).localeCompare(normalize(a.source_date), 'ko')
    if (dateDiff !== 0) return dateDiff
    return normalize(a.source_title).localeCompare(normalize(b.source_title), 'ko')
  })
}

function sortWatchItems(items: WhatToWatchItem[]) {
  const actionOrder: Record<string, number> = { risk_check: 0, pipeline_required: 1, data_required: 2, monitoring: 3, review: 4, none: 5 }
  return [...items].sort((a, b) => {
    const actionDiff = (actionOrder[a.next_action || 'none'] ?? 9) - (actionOrder[b.next_action || 'none'] ?? 9)
    if (actionDiff !== 0) return actionDiff
    const scoreDiff = (b.max_impact_score ?? 0) - (a.max_impact_score ?? 0)
    if (scoreDiff !== 0) return scoreDiff
    return normalize(a.name || a.code).localeCompare(normalize(b.name || b.code), 'ko')
  })
}

// ===== Enhanced Impact Card (Task 4) =====

interface EnhancedImpactCardProps {
  item: NewsImpactItem
  queueType: QueueType
  badgeColor: string
  whyImportant: string
  whatToDo: string
  onUpdateStatus?: (itemId: string, status: string) => void
  saving?: boolean
}

function EnhancedImpactCard({ item, queueType, badgeColor, whyImportant, whatToDo, onUpdateStatus, saving }: EnhancedImpactCardProps) {
  const targets = getImpactTargets(item)
  const firstTarget = targets.find(t => t?.name || t?.code)
  const target = impactTargetLabel(item)
  const url = impactUrl(item)
  const importanceHint = String(item.metadata?.importance_hint ?? '')
  const itemId = getItemId(item)
  const disabled = saving || !itemId
  
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      {/* Queue badge */}
      <div className="mb-2 flex items-center justify-between">
        <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${badgeColor}`}>
          {queueType === 'urgent_risk' && '긴급 리스크'}
          {queueType === 'thesis_impact' && 'Thesis 영향'}
          {queueType === 'related_holdings' && '관심/보유/Radar'}
          {queueType === 'data_check' && '데이터 확인'}
        </span>
        
        {/* Action buttons */}
        {onUpdateStatus && (
          <div className="flex gap-1">
            <button
              type="button"
              onClick={() => onUpdateStatus(itemId, 'done')}
              disabled={disabled}
              className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 transition-colors hover:bg-emerald-100 disabled:cursor-not-allowed disabled:opacity-50"
              title="확인 완료"
            >
              확인 완료
            </button>
            <button
              type="button"
              onClick={() => onUpdateStatus(itemId, 'hidden')}
              disabled={disabled}
              className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              title="숨김"
            >
              숨김
            </button>
            <button
              type="button"
              onClick={() => onUpdateStatus(itemId, 'duplicate')}
              disabled={disabled}
              className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              title="중복"
            >
              중복
            </button>
            <button
              type="button"
              onClick={() => onUpdateStatus(itemId, 'low_relevance')}
              disabled={disabled}
              className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
              title="관련도 낮음"
            >
              관련도 낮음
            </button>
          </div>
        )}
      </div>
      
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="font-mono text-[11px] text-slate-400">{fullDate(item.source_date)}</span>
        <span 
          className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${directionBadge(item.direction)}`}
          title="이 점수는 원문을 먼저 확인해야 하는 우선도이며, 투자 판단 점수가 아닙니다."
        >
          검토 우선도 {item.impact_score ?? 0} / {labelImpactDirection(item.direction || 'unknown')}
        </span>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelSourceType(item.source_type || 'manual')}</span>
        {item.category && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelImpactCategory(item.category)}</span>}
        {importanceHint && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">{labelImpactHint(importanceHint)}</span>}
      </div>
      
      <div className="mt-2.5">
        {target && (
          firstTarget?.code ? (
            <Link href={`/stocks/${encodeURIComponent(firstTarget.code)}`} className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:text-blue-700">
              {target} <ExternalLink size={10} />
            </Link>
          ) : (
            <p className="text-xs font-medium text-slate-600">{target}</p>
          )
        )}
        <h2 className="mt-0.5 text-sm font-semibold leading-snug text-slate-950">{item.source_title || '공시/뉴스 확인 필요'}</h2>
      </div>
      
      {/* Why important section */}
      {whyImportant && (
        <div className="mt-2 rounded-lg bg-slate-50 px-2.5 py-1.5">
          <p className="text-xs font-medium text-slate-700">왜 중요한가</p>
          <p className="mt-0.5 text-xs text-slate-600">{whyImportant}</p>
        </div>
      )}
      
      {/* What to do section */}
      {whatToDo && (
        <div className="mt-2 rounded-lg bg-blue-50 px-2.5 py-1.5">
          <p className="text-xs font-medium text-slate-700">무엇을 해야 하나</p>
          <p className="mt-0.5 text-xs text-slate-600">{whatToDo}</p>
        </div>
      )}
      
      {item.action_hints && item.action_hints.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {item.action_hints.map(hint => <span key={hint} className={`rounded-full px-2 py-0.5 text-[11px] ${actionBadge(hint)}`}>{labelActionHint(hint)}</span>)}
        </div>
      )}
      
      {item.what_it_means && item.what_it_means.length > 0 && (
        <div className="mt-2 space-y-1">
          {item.what_it_means.map((text, index) => <p key={`${text}-${index}`} className="line-clamp-2 text-xs leading-relaxed text-slate-600" title={text}>{text}</p>)}
        </div>
      )}
      
      {url && (
        <a href={url} target="_blank" rel="noreferrer" className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-blue-600 hover:text-blue-700">
          {item.source_type === 'news' ? 'Naver 뉴스 원문 보기' : '공시 원문 보기'}
          <ExternalLink size={10} />
        </a>
      )}
      
      {item.warnings && item.warnings.length > 0 && (
        <div className="mt-2 space-y-1">
          {item.warnings.map((warning, index) => <p key={`${warning}-${index}`} className="text-[11px] text-amber-700" title={warning}>{summarizeWarning(warning)}</p>)}
        </div>
      )}
    </article>
  )
}

// ===== Queue Section Component (Task 3) =====

interface QueueSectionProps {
  title: string
  items: NewsImpactItem[]
  defaultExpanded: boolean
  defaultVisibleCount: number
  emptyMessage: string
  queueType: QueueType
  badgeColor: string
  getWhyImportant: (item: NewsImpactItem) => string
  getWhatToDo: (item: NewsImpactItem) => string
  onUpdateStatus?: (itemId: string, status: string) => void
  savingItemId?: string
}

function QueueSection({
  title,
  items,
  defaultExpanded,
  defaultVisibleCount,
  emptyMessage,
  queueType,
  badgeColor,
  getWhyImportant,
  getWhatToDo,
  onUpdateStatus,
  savingItemId,
}: QueueSectionProps) {
  const [expanded, setExpanded] = useState(defaultExpanded)
  const [showAll, setShowAll] = useState(false)
  
  const visibleItems = showAll ? items : items.slice(0, defaultVisibleCount)
  const hasMore = items.length > defaultVisibleCount
  
  return (
    <section className="space-y-2.5">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex w-full items-center justify-between px-0.5 transition-colors hover:opacity-70"
      >
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
          {title}
        </h2>
        <div className="flex items-center gap-2">
          <p className="text-[11px] text-slate-400">{items.length}</p>
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </div>
      </button>
      
      {expanded && (
        <>
          {items.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center">
              {queueType === 'urgent_risk' && <CheckCircle2 size={22} className="mx-auto mb-2 text-emerald-400" />}
              <p className="text-sm text-slate-500">{emptyMessage}</p>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-2.5">
                {visibleItems.map((item, index) => (
                  <EnhancedImpactCard
                    key={item.id || `${queueType}-${index}-${item.source_title}`}
                    item={item}
                    queueType={queueType}
                    badgeColor={badgeColor}
                    whyImportant={getWhyImportant(item)}
                    whatToDo={getWhatToDo(item)}
                    onUpdateStatus={onUpdateStatus}
                    saving={savingItemId === getItemId(item)}
                  />
                ))}
              </div>
              
              {hasMore && !showAll && (
                <button
                  onClick={() => setShowAll(true)}
                  className="w-full rounded-lg border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
                >
                  더 보기 ({items.length - defaultVisibleCount}개 더)
                </button>
              )}
            </>
          )}
        </>
      )}
    </section>
  )
}

export default function NewsImpactsPage() {
  const [data, setData] = useState<NewsImpactsData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [sourceTypeFilter, setSourceTypeFilter] = useState<SourceTypeFilter>('all')
  const [directionFilter, setDirectionFilter] = useState<DirectionFilter>('all')
  const [actionFilter, setActionFilter] = useState<ActionFilter>('all')
  const [scoreFilter, setScoreFilter] = useState<ScoreFilter>('all')
  const [quickFilter, setQuickFilter] = useState<QuickFilter>('all')
  const [search, setSearch] = useState('')
  const [allCandidatesExpanded, setAllCandidatesExpanded] = useState(false)
  const [savingItemId, setSavingItemId] = useState('')

  const loadNewsImpacts = useCallback(async () => {
    setError('')
    try {
      const res = await fetch('/api/news-impacts', { cache: 'no-store' })
      const payload = await res.json().catch(() => null)
      if (!res.ok) {
        setData(null)
        setError(payload?.error ?? '공시/뉴스 검토 힌트를 불러오지 못했습니다.')
        return
      }
      setData(payload ?? null)
    } catch {
      setData(null)
      setError('공시/뉴스 검토 힌트를 불러오지 못했습니다.')
    }
  }, [])

  const refreshNewsImpacts = useCallback(async () => {
    setRefreshing(true)
    setError('')
    try {
      const res = await fetch('/api/news-impacts/update', { method: 'POST' })
      const payload = await res.json().catch(() => null)
      if (!res.ok) setError(payload?.error ?? '공시/뉴스 검토 힌트를 갱신하지 못했습니다.')
      else setData(payload ?? null)
    } catch {
      setError('공시/뉴스 검토 힌트를 갱신하지 못했습니다.')
    } finally {
      await loadNewsImpacts()
      setRefreshing(false)
    }
  }, [loadNewsImpacts])

  const updateItemStatus = useCallback(async (itemId: string, status: string) => {
    setSavingItemId(itemId)
    try {
      const res = await fetch(`/api/disclosure-review-state/${encodeURIComponent(itemId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status }),
      })
      const payload = await res.json().catch(() => null)
      if (!res.ok) {
        setError(payload?.error ?? '상태 업데이트에 실패했습니다.')
        return
      }
      setData(payload ?? null)
    } catch {
      setError('상태 업데이트에 실패했습니다.')
    } finally {
      setSavingItemId('')
    }
  }, [])

  useEffect(() => {
    setLoading(true)
    loadNewsImpacts().finally(() => setLoading(false))
  }, [loadNewsImpacts])

  const impacts = useMemo(() => (Array.isArray(data?.impacts) ? data.impacts : []), [data])
  const whatToWatch = useMemo(() => (Array.isArray(data?.what_to_watch) ? data.what_to_watch : []), [data])
  const summary = data?.summary ?? {}
  const warnings = Array.isArray(data?.warnings) ? data.warnings.filter(Boolean) : []
  const sourceStatus = data?.source_status ?? {}

  // Separate active and processed items
  const activeImpacts = useMemo(() => impacts.filter(item => !item.review_status || item.review_status === 'active'), [impacts])
  const processedImpacts = useMemo(() => impacts.filter(item => item.review_status && item.review_status !== 'active'), [impacts])

  const visibleImpacts = useMemo(() => {
    const query = normalize(search)
    const scoreThreshold = scoreFilter === 'all' ? 0 : Number(scoreFilter)
    return sortImpacts(activeImpacts.filter(item => {
      if (quickFilter === 'risk' && !isRiskImpact(item)) return false
      if (quickFilter === 'review' && !(item.action_hints ?? []).some(h => h === 'review' || h === 'monitoring')) return false
      if (quickFilter === 'recent' && !isRecentImpact(item)) return false
      if (quickFilter === 'filing' && item.source_type !== 'filing') return false
      if (quickFilter === 'naver' && item.source_type !== 'news') return false
      if (sourceTypeFilter !== 'all' && item.source_type !== sourceTypeFilter) return false
      if (directionFilter !== 'all' && item.direction !== directionFilter) return false
      if (actionFilter !== 'all' && !(item.action_hints ?? []).includes(actionFilter)) return false
      if ((item.impact_score ?? 0) < scoreThreshold) return false
      if (!query) return true
      return impactSearchText(item).includes(query)
    }))
  }, [actionFilter, directionFilter, activeImpacts, quickFilter, scoreFilter, search, sourceTypeFilter])

  const visibleWatch = useMemo(() => {
    const query = normalize(search)
    const sorted = sortWatchItems(whatToWatch)
    if (!query) return sorted
    return sorted.filter(item => watchSearchText(item).includes(query))
  }, [search, whatToWatch])

  // ===== Queue Classification (Task 5) =====
  
  const queues = useMemo(() => {
    return classifyAndDeduplicate(visibleImpacts)
  }, [visibleImpacts])
  
  // Helper functions for each queue
  function getUrgentRiskWhyImportant(item: NewsImpactItem): string {
    const importanceHint = String(item.metadata?.importance_hint ?? '')
    if (importanceHint === 'legal_risk') return '법적 리스크 확인 필요'
    if (importanceHint === 'trading_halt') return '거래정지 관련'
    if (importanceHint === 'disclosure_risk') return '공시 리스크'
    if (importanceHint === 'dilution_risk') return '지분 희석 가능성'
    if ((item.action_hints ?? []).includes('risk_check')) return '리스크 점검 필요'
    if ((item.impact_score ?? 0) >= 75 && item.direction === 'bearish') return '부정적 영향 가능성'
    return ''
  }
  
  function getUrgentRiskWhatToDo(): string {
    return '원문 확인 후 리스크 평가'
  }
  
  function getThesisImpactWhyImportant(item: NewsImpactItem): string {
    const importanceHint = String(item.metadata?.importance_hint ?? '')
    if (importanceHint === 'positive_contract') return '긍정적 계약 체결'
    if (importanceHint === 'capex') return '투자 확대'
    if (importanceHint === 'earnings') return '실적 관련'
    if (importanceHint === 'buyback') return '자사주 매입'
    if ((item.impact_score ?? 0) >= 50 && item.direction === 'bullish') return '긍정적 영향 가능성'
    return ''
  }
  
  function getThesisImpactWhatToDo(): string {
    return '원문 확인 후 Thesis 업데이트 검토'
  }
  
  function getRelatedHoldingsWhyImportant(item: NewsImpactItem): string {
    if ((item.related_portfolio ?? []).length > 0) return '보유 종목 관련'
    if ((item.related_candidates ?? []).length > 0) return '관심 종목 관련'
    return ''
  }
  
  function getRelatedHoldingsWhatToDo(): string {
    return '원문 확인 후 포트폴리오 영향 검토'
  }
  
  function getDataCheckWhyImportant(item: NewsImpactItem): string {
    if ((item.action_hints ?? []).includes('pipeline_required')) return '분석 자료 생성 필요'
    if ((item.related_candidates ?? []).some(c => c?.status === 'data_required')) return '데이터 보강 필요'
    const warnings = (item.warnings ?? []).join(' ').toLowerCase()
    if (['source', 'data', 'factsheet', 'check'].some(kw => warnings.includes(kw))) return '데이터 품질 확인 필요'
    return ''
  }
  
  function getDataCheckWhatToDo(): string {
    return '원문 확인 후 Factsheet 생성 또는 데이터 보강'
  }

  const naverImpacts = visibleImpacts.filter(item => item.source_type === 'news')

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
                <FileSearch size={18} className="text-blue-600" />
                <h1 className="text-xl font-bold text-slate-950">공시/뉴스 검토 힌트</h1>
              </div>
              <p className="mt-0.5 text-xs text-slate-500">DART 공시와 뉴스 원문 후보를 검토 우선도 기준으로 확인합니다.</p>
            </div>
            <div className="flex items-center gap-2">
              {data?.generated_at && (
                <span className="flex items-center gap-1 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-500">
                  <CalendarDays size={11} />{data.generated_at.slice(0, 16)}
                </span>
              )}
              <button
                type="button"
                onClick={refreshNewsImpacts}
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
        <div className="space-y-2">
          {/* Primary row - Priority queues */}
          <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
            <SummaryCard label="긴급 리스크" value={queues.urgentRisk.length} />
            <SummaryCard label="Thesis 영향" value={queues.thesisImpact.length} />
            <SummaryCard label="관심/보유/Radar" value={queues.relatedHoldings.length} />
            <SummaryCard label="데이터/원문 확인" value={queues.dataCheck.length} />
            <SummaryCard label="전체 원문 후보" value={queues.allCandidates.length} />
            <SummaryCard label="확인 대상" value={summary.what_to_watch_count ?? whatToWatch.length} />
          </div>
          
          {/* Secondary row - Source counts */}
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <SummaryCard label="DART 공시" value={summary.dart_filing_count ?? summary.filing_impact_count ?? 0} />
            <SummaryCard label="고우선 공시" value={summary.high_impact_filing_count ?? 0} />
            <SummaryCard label="리스크 공시" value={summary.risk_filing_count ?? 0} />
            <SummaryCard label="Naver 뉴스" value={naverImpacts.length} />
          </div>
          
          {/* Tertiary row - Processed counts */}
          {processedImpacts.length > 0 && (
            <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
              <SummaryCard label="처리된 항목" value={processedImpacts.length} />
              <SummaryCard label="확인 완료" value={summary.done_count ?? 0} />
              <SummaryCard label="숨김" value={summary.hidden_count ?? 0} />
              <SummaryCard label="중복" value={summary.duplicate_count ?? 0} />
              <SummaryCard label="관련도 낮음" value={summary.low_relevance_count ?? 0} />
            </div>
          )}
        </div>

        {/* Warnings */}
        {warnings.length > 0 && (
          <section className="rounded-2xl border border-amber-200 bg-amber-50 p-3">
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-amber-800">
              <AlertTriangle size={13} />경고
              {warnings.length > 5 && <span className="ml-auto text-[11px] text-amber-600">총 {warnings.length}개 중 5개 표시</span>}
            </div>
            <div className="space-y-1">
              {warnings.slice(0, 5).map((warning, index) => (
                <p key={`${warning}-${index}`} className="line-clamp-1 text-xs text-amber-700" title={warning}>{summarizeWarning(warning)}</p>
              ))}
            </div>
          </section>
        )}

        {/* Quick filter tabs */}
        <div className="flex flex-wrap gap-1 rounded-2xl border border-slate-200 bg-white p-1 shadow-sm shadow-slate-200/60">
          {QUICK_FILTER_OPTIONS.map(option => {
            const active = quickFilter === option.value
            return (
              <button
                key={option.value}
                type="button"
                onClick={() => setQuickFilter(option.value)}
                className={`flex-1 rounded-xl px-3 py-1.5 text-xs font-medium transition-colors ${active ? 'bg-blue-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-100'}`}
              >
                {option.label}
              </button>
            )
          })}
        </div>

        {/* Filter panel */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
          <div className="mb-3 flex items-center gap-1.5 text-xs font-medium text-slate-600">
            <Filter size={13} className="text-slate-400" />상세 필터
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
            <FilterSelect label="분류" value={sourceTypeFilter} options={SOURCE_TYPE_OPTIONS} onChange={value => setSourceTypeFilter(value as SourceTypeFilter)} />
            <FilterSelect label="방향" value={directionFilter} options={DIRECTION_OPTIONS} onChange={value => setDirectionFilter(value as DirectionFilter)} />
            <FilterSelect label="할 일" value={actionFilter} options={ACTION_OPTIONS} onChange={value => setActionFilter(value as ActionFilter)} />
            <FilterSelect label="검토 우선도" value={scoreFilter} options={SCORE_OPTIONS} onChange={value => setScoreFilter(value as ScoreFilter)} />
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
              <button type="button" onClick={loadNewsImpacts} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50">
                <RefreshCw size={12} />다시 시도
              </button>
            </div>
          </section>
        )}

        {/* Priority Queue Sections (Task 5) */}
        
        {/* Urgent Risk Queue */}
        {loading ? (
          <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ) : (
          <QueueSection
            title="긴급 리스크"
            items={queues.urgentRisk}
            defaultExpanded={true}
            defaultVisibleCount={5}
            emptyMessage="긴급 리스크 항목 없음"
            queueType="urgent_risk"
            badgeColor="bg-red-50 text-red-700"
            getWhyImportant={getUrgentRiskWhyImportant}
            getWhatToDo={getUrgentRiskWhatToDo}
            onUpdateStatus={updateItemStatus}
            savingItemId={savingItemId}
          />
        )}
        
        {/* Thesis Impact Queue */}
        {loading ? (
          <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ) : (
          <QueueSection
            title="Thesis 영향"
            items={queues.thesisImpact}
            defaultExpanded={true}
            defaultVisibleCount={5}
            emptyMessage="Thesis 영향 항목 없음"
            queueType="thesis_impact"
            badgeColor="bg-blue-50 text-blue-700"
            getWhyImportant={getThesisImpactWhyImportant}
            getWhatToDo={getThesisImpactWhatToDo}
            onUpdateStatus={updateItemStatus}
            savingItemId={savingItemId}
          />
        )}
        
        {/* Related Holdings Queue */}
        {loading ? (
          <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ) : (
          <QueueSection
            title="관심/보유/Radar 관련"
            items={queues.relatedHoldings}
            defaultExpanded={true}
            defaultVisibleCount={10}
            emptyMessage="관심/보유/Radar 관련 항목 없음"
            queueType="related_holdings"
            badgeColor="bg-purple-50 text-purple-700"
            getWhyImportant={getRelatedHoldingsWhyImportant}
            getWhatToDo={getRelatedHoldingsWhatToDo}
            onUpdateStatus={updateItemStatus}
            savingItemId={savingItemId}
          />
        )}
        
        {/* Data Check Queue */}
        {loading ? (
          <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ) : (
          <QueueSection
            title="데이터/원문 확인 필요"
            items={queues.dataCheck}
            defaultExpanded={false}
            defaultVisibleCount={5}
            emptyMessage="데이터 확인 필요 항목 없음"
            queueType="data_check"
            badgeColor="bg-yellow-50 text-yellow-700"
            getWhyImportant={getDataCheckWhyImportant}
            getWhatToDo={getDataCheckWhatToDo}
            onUpdateStatus={updateItemStatus}
            savingItemId={savingItemId}
          />
        )}
        
        {/* All Candidates Queue */}
        {loading ? (
          <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ) : (
          <section className="space-y-2.5">
            <button
              onClick={() => setAllCandidatesExpanded(!allCandidatesExpanded)}
              className="flex w-full items-center justify-between px-0.5 transition-colors hover:opacity-70"
            >
              <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                전체 원문 후보
              </h2>
              <div className="flex items-center gap-2">
                <p className="text-[11px] text-slate-400">{queues.allCandidates.length}</p>
                {allCandidatesExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              </div>
            </button>
            
            {allCandidatesExpanded && (
              <>
                {queues.allCandidates.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center">
                    <p className="text-sm text-slate-500">검토 힌트 없음</p>
                  </div>
                ) : (
                  <div className="grid grid-cols-1 gap-2.5">
                    {queues.allCandidates.map((item, index) => (
                      <ImpactCard key={item.id || `all-${index}-${item.source_title}`} item={item} />
                    ))}
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {/* Processed Items Section */}
        {processedImpacts.length > 0 && (
          <section className="space-y-2.5">
            <details className="group">
              <summary className="flex cursor-pointer items-center justify-between px-0.5 transition-colors hover:opacity-70">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  처리된 항목
                </h2>
                <div className="flex items-center gap-2">
                  <p className="text-[11px] text-slate-400">{processedImpacts.length}</p>
                  <ChevronDown size={14} className="transition-transform group-open:rotate-180" />
                </div>
              </summary>
              
              <div className="mt-2.5 space-y-2">
                {processedImpacts.map((item, index) => {
                  const itemId = getItemId(item)
                  const statusLabel = item.review_status === 'done' ? '확인 완료' : 
                                     item.review_status === 'hidden' ? '숨김' :
                                     item.review_status === 'duplicate' ? '중복' :
                                     item.review_status === 'low_relevance' ? '관련도 낮음' : '처리됨'
                  const statusBadge = item.review_status === 'done' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                                     'bg-slate-100 text-slate-600 border-slate-200'
                  
                  return (
                    <article key={item.id || `processed-${index}`} className="rounded-xl border border-slate-200 bg-white p-3 opacity-60">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${statusBadge}`}>
                              {statusLabel}
                            </span>
                            <span className="font-mono text-[11px] text-slate-400">{fullDate(item.source_date)}</span>
                          </div>
                          <h3 className="mt-1 line-clamp-1 text-sm font-medium text-slate-700">{item.source_title || '공시/뉴스'}</h3>
                          {item.review_updated_at && (
                            <p className="mt-0.5 text-[11px] text-slate-400">처리: {item.review_updated_at.slice(0, 16)}</p>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => updateItemStatus(itemId, 'active')}
                          disabled={savingItemId === itemId}
                          className="shrink-0 rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-600 transition-colors hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          다시 열기
                        </button>
                      </div>
                    </article>
                  )
                })}
              </div>
            </details>
          </section>
        )}

        {/* What to watch section */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between px-0.5">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">확인할 대상</h2>
            <p className="text-[11px] text-slate-400">{visibleWatch.length} / {whatToWatch.length}</p>
          </div>
          {loading ? (
            <div className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
          ) : visibleWatch.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center">
              <p className="text-sm text-slate-500">현재 확인 대상 없음</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-2">
              {visibleWatch.map((item, index) => <WatchCard key={`${item.code || item.name || 'watch'}-${index}`} item={item} />)}
            </div>
          )}
        </section>

        {/* Source status panel */}
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
          <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-500">데이터 상태</h2>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            {Object.entries(sourceStatus).map(([key, value]) => (
              <div key={key} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2">
                <p className="text-[11px] text-slate-400">{labelSource(key)}</p>
                <p className="mt-0.5 text-xs text-slate-700">{labelSourceStatus(value) || '-'}</p>
              </div>
            ))}
            {Object.keys(sourceStatus).length === 0 && (
              <p className="text-xs text-slate-500">데이터 상태 없음</p>
            )}
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-slate-400">
            공시/뉴스 검토 힌트는 제목 기반 원문 확인 우선순위입니다. 확정 투자판단이 아니며 원문 확인과 분석 자료 생성 여부 검토가 필요합니다.
          </p>
        </section>

      </div>
    </div>
  )
}
