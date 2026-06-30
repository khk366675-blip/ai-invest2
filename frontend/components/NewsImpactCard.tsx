'use client'

import Link from 'next/link'
import { AlertTriangle, ExternalLink, FileSearch, RefreshCw } from 'lucide-react'
import {
  formatActionReason,
  formatSourceList,
  labelActionHint,
  labelImpactDirection,
  labelImpactHint,
  labelSource,
  labelSourceStatus,
  labelSourceType,
  summarizeWarning,
} from '@/lib/labels'
import type { NewsImpactItem, NewsImpactsData, WhatToWatchItem } from '@/lib/newsImpactTypes'

type Props = {
  data: NewsImpactsData | null
  mode?: 'full' | 'preview'
  previewImpactLimit?: number
  previewWatchLimit?: number
  loading?: boolean
  refreshing?: boolean
  error?: string
  onRefresh?: () => void
}

function impactBadge(direction?: string) {
  if (direction === 'bearish') return 'border-red-200 bg-red-50 text-red-700'
  if (direction === 'bullish') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (direction === 'mixed') return 'border-amber-200 bg-amber-50 text-amber-700'
  return 'border-slate-200 bg-slate-100 text-slate-600'
}

function actionBadge(action?: string) {
  if (action === 'risk_check') return 'bg-red-50 text-red-700'
  if (action === 'pipeline_required' || action === 'data_required') return 'bg-blue-50 text-blue-700'
  if (action === 'monitoring') return 'bg-cyan-50 text-cyan-700'
  return 'bg-slate-100 text-slate-600'
}

function firstTarget(item: NewsImpactItem) {
  const targets = [...(item.related_portfolio ?? []), ...(item.related_candidates ?? [])]
  return targets.find(target => target?.name || target?.code)
}

function targetLabel(item: NewsImpactItem) {
  const first = firstTarget(item)
  if (!first) return ''
  return [first.name, first.code].filter(Boolean).join(' / ')
}

function impactUrl(item: NewsImpactItem) {
  const metadataUrl = typeof item.metadata?.url === 'string' ? item.metadata.url : ''
  return item.url || metadataUrl
}

function isOperationalHighImpact(item: NewsImpactItem) {
  const score = item.impact_score ?? 0
  const hints = item.action_hints ?? []
  if (item.source_type === 'macro_event' && score === 0 && item.direction === 'unknown') return false
  return score >= 50 || hints.includes('risk_check')
}

function ImpactRow({ item }: { item: NewsImpactItem }) {
  const target = targetLabel(item)
  const targetData = firstTarget(item)
  const action = item.action_hints?.[0]
  const importanceHint = String(item.metadata?.importance_hint ?? '')
  const url = impactUrl(item)
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 px-3 py-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-slate-500">{item.source_date || '-'}</span>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${impactBadge(item.direction)}`}>
          검토 우선도 {item.impact_score ?? 0} / {labelImpactDirection(item.direction || 'unknown')}
        </span>
        <span className="rounded-full bg-white px-2 py-0.5 text-[11px] text-slate-600">
          {labelSourceType(item.source_type || 'filing')}
        </span>
        {importanceHint && (
          <span className="rounded-full bg-white px-2 py-0.5 text-[11px] text-slate-600">
            {labelImpactHint(importanceHint)}
          </span>
        )}
      </div>
      {target && (
        targetData?.code ? (
          <Link href={`/stocks/${encodeURIComponent(targetData.code)}`} className="mb-1 inline-block text-xs font-medium text-blue-600 hover:text-blue-700">
            {target}
          </Link>
        ) : (
          <p className="mb-1 text-xs font-medium text-blue-600">{target}</p>
        )
      )}
      <p className="text-sm font-semibold leading-snug text-slate-950">{item.source_title || '공시 확인 필요'}</p>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-500">
        {action && <span>할 일: {labelActionHint(action)}</span>}
        {item.category && <span>분류: {labelSourceType(item.source_type || item.category)}</span>}
        {url && (
          <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-blue-600 hover:text-blue-700">
            공시 원문 보기
            <ExternalLink size={10} />
          </a>
        )}
      </div>
      {item.what_it_means?.[0] && <p className="mt-2 text-xs leading-relaxed text-slate-600">{item.what_it_means[0]}</p>}
    </div>
  )
}

function WatchRow({ item }: { item: WhatToWatchItem }) {
  const filings = Array.isArray(item.related_filings) ? item.related_filings : []
  const visible = filings.slice(0, 2)
  const hidden = Math.max(0, filings.length - visible.length)
  return (
    <div className="rounded-2xl border border-slate-200 bg-slate-50 px-3 py-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className={`rounded-full px-2 py-0.5 text-[11px] ${actionBadge(item.next_action)}`}>
          {labelActionHint(item.next_action || 'review')}
        </span>
        {item.source && <span className="text-[11px] text-slate-500">{formatSourceList(item.source)}</span>}
      </div>
      {item.code ? (
        <Link href={`/stocks/${encodeURIComponent(item.code)}`} className="text-sm font-semibold text-slate-950 hover:text-blue-700">
          {[item.name, item.code].filter(Boolean).join(' / ') || '검토 대상'}
        </Link>
      ) : (
        <p className="text-sm font-semibold text-slate-950">{[item.name, item.code].filter(Boolean).join(' / ') || '검토 대상'}</p>
      )}
      {item.reason && (
        <p className="mt-2 text-xs leading-relaxed text-slate-600" title={item.reason}>
          {formatActionReason(item.reason)}
        </p>
      )}
      {filings.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
          {visible.map((filing, index) => filing.url ? (
            <a key={`${filing.url}-${index}`} href={filing.url} target="_blank" rel="noreferrer" className="font-medium text-blue-600 hover:text-blue-700" title={filing.title || ''}>
              {filing.date ? `${filing.date.slice(5)} 공시 원문 보기` : '공시 원문 보기'}
            </a>
          ) : (
            <span key={`${filing.title}-${index}`} className="text-slate-500">{filing.title || '공시 제목 확인'}</span>
          ))}
          {hidden > 0 && <span className="text-slate-500">외 {hidden}건</span>}
        </div>
      )}
    </div>
  )
}

export default function NewsImpactCard({
  data,
  mode = 'full',
  previewImpactLimit = 3,
  previewWatchLimit = 3,
  loading = false,
  refreshing = false,
  error = '',
  onRefresh,
}: Props) {
  const isPreview = mode === 'preview'
  const summary = data?.summary ?? {}
  const warnings = Array.isArray(data?.warnings) ? data.warnings.filter(Boolean) : []
  const sources = data?.source_status ?? {}
  const riskImpacts = (data?.risk_impacts ?? data?.top_impacts ?? [])
    .filter(isOperationalHighImpact)
    .slice(0, 3)
  const topFilingImpacts = (data?.top_filing_impacts ?? data?.top_impacts ?? data?.impacts ?? [])
    .filter(item => item.source_type === 'filing')
    .slice(0, 3)
  const topWatch = (data?.top_what_to_watch ?? data?.what_to_watch ?? []).slice(0, 5)
  const previewImpacts = (data?.top_impacts ?? data?.impacts ?? []).slice(0, previewImpactLimit)
  const previewWatch = (data?.top_what_to_watch ?? data?.what_to_watch ?? []).slice(0, previewWatchLimit)

  if (isPreview) {
    return (
      <section className="space-y-2 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm shadow-slate-200/60">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <FileSearch size={15} className="text-cyan-700" />
              <h2 className="text-sm font-semibold text-slate-950">공시/뉴스 검토 힌트</h2>
            </div>
            <p className="mt-0.5 text-[11px] text-slate-500">검토 힌트 {summary.impact_count ?? 0}개 중 preview</p>
          </div>
          <Link href="/news-impacts" className="whitespace-nowrap text-[11px] font-medium text-blue-600 hover:text-blue-700">
            전체 검토 힌트 보기
          </Link>
        </div>

        {loading ? (
          <div className="grid animate-pulse grid-cols-1 gap-2 md:grid-cols-2">
            <div className="h-16 rounded-xl bg-slate-100" />
            <div className="h-16 rounded-xl bg-slate-100" />
          </div>
        ) : !data ? (
          <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3 py-4 text-sm text-slate-500">
            현재 연결된 공시/뉴스 검토 힌트 없음
            {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
          </div>
        ) : (
          <>
            <div className="space-y-1.5">
              {previewImpacts.length === 0 ? (
                <p className="text-xs text-slate-500">표시할 검토 힌트 없음</p>
              ) : previewImpacts.map((item, index) => {
                const target = firstTarget(item)
                const sourceDate = item.source_date || ''
                return (
                  <div key={item.id || `preview-impact-${index}`} className="grid grid-cols-[auto,1fr,auto] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
                    <span className={`rounded-full border px-2 py-0.5 text-[11px] ${impactBadge(item.direction)}`}>
                        검토 우선도 {item.impact_score ?? 0}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-950">{item.source_title || '공시 확인 필요'}</p>
                      <div className="mt-0.5 flex min-w-0 items-center gap-2 text-[11px] text-slate-500">
                        {target?.code ? (
                          <Link href={`/stocks/${encodeURIComponent(target.code)}`} className="truncate font-medium text-blue-600 hover:text-blue-700">
                            {[target.name, target.code].filter(Boolean).join(' / ')}
                          </Link>
                        ) : (
                          <span className="truncate">{[target?.name, target?.code].filter(Boolean).join(' / ') || '검토 대상'}</span>
                        )}
                        <span className="shrink-0">{labelActionHint(item.action_hints?.[0] || 'review')}</span>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-[11px] text-slate-500">{labelSourceType(item.source_type || 'filing')}</p>
                      {sourceDate && <p className="text-[11px] text-slate-500">{sourceDate}</p>}
                    </div>
                  </div>
                )
              })}
              {(summary.impact_count ?? 0) > previewImpacts.length && (
                <p className="text-[11px] text-slate-500">총 {summary.impact_count ?? 0}개 중 {previewImpacts.length}개 표시</p>
              )}
            </div>

            <div>
              <p className="mb-1 text-xs font-medium text-slate-600">확인 대상 preview</p>
              {previewWatch.length === 0 ? (
                <p className="text-xs text-slate-500">확인 대상 없음</p>
              ) : (
                <div className="space-y-1">
                  {previewWatch.map((item, index) => (
                    <div key={`${item.code || item.name || 'watch'}-${index}`} className="grid grid-cols-[1fr,auto] items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                      {item.code ? (
                        <Link href={`/stocks/${encodeURIComponent(item.code)}`} className="truncate text-[11px] font-medium text-blue-600 hover:text-blue-700">
                          {[item.name, item.code].filter(Boolean).join(' / ') || '검토 대상'}
                        </Link>
                      ) : (
                        <p className="truncate text-[11px] font-medium text-slate-700">{[item.name, item.code].filter(Boolean).join(' / ') || '검토 대상'}</p>
                      )}
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600">
                        {labelActionHint(item.next_action || 'review')}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </>
        )}
      </section>
    )
  }

  return (
    <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm shadow-slate-200/60">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <FileSearch size={16} className="text-cyan-700" />
            <h2 className="text-sm font-semibold text-slate-950">공시/뉴스 검토 힌트</h2>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            제목 기반 원문 검토 힌트 {summary.impact_count ?? 0}개 / 확인 대상 {summary.what_to_watch_count ?? 0}개
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link href="/news-impacts" className="whitespace-nowrap text-xs font-medium text-blue-600 hover:text-blue-700">
            전체 힌트 보기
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
          현재 연결된 공시/뉴스 검토 힌트 없음
          {error && <p className="mt-2 text-xs text-red-700">{error}</p>}
        </div>
      ) : (
        <>
          <p className="rounded-2xl border border-blue-100 bg-blue-50 px-3 py-2 text-xs leading-relaxed text-blue-800">
          공시/뉴스 검토 힌트는 제목 기반 원문 확인 순서이며 확정 투자판단이 아닙니다. 원문 확인과 분석 자료 생성 여부 검토가 필요합니다.
          </p>

          <div className="grid grid-cols-2 gap-2 md:grid-cols-6">
            {[
              ['검토 힌트', summary.impact_count ?? 0],
              ['공시', summary.filing_impact_count ?? 0],
              ['리스크', summary.risk_impact_count ?? summary.risk_filing_count ?? 0],
              ['고우선 공시', summary.high_impact_filing_count ?? 0],
              ['확인 대상', summary.what_to_watch_count ?? 0],
              ['분석 자료 필요', summary.pipeline_required_count ?? 0],
            ].map(([label, value]) => (
              <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                <p className="text-[11px] text-slate-500">{label}</p>
                <p className="text-sm font-semibold text-slate-950">{value}</p>
              </div>
            ))}
          </div>

          {error && <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">{error}</div>}

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">중요 리스크/고우선 검토</p>
            {riskImpacts.length === 0 ? (
              <p className="text-xs text-slate-500">우선 검토할 리스크 힌트 없음</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {riskImpacts.map((item, index) => <ImpactRow key={item.id || `risk-${index}-${item.source_title}`} item={item} />)}
              </div>
            )}
          </div>

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">공시 검토 우선도</p>
            {topFilingImpacts.length === 0 ? (
              <p className="text-xs text-slate-500">표시할 DART 공시 검토 힌트 없음</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {topFilingImpacts.map((item, index) => <ImpactRow key={item.id || `filing-${index}-${item.source_title}`} item={item} />)}
              </div>
            )}
          </div>

          <div>
            <p className="mb-2 text-xs font-medium text-slate-600">확인 대상</p>
            {topWatch.length === 0 ? (
              <p className="text-xs text-slate-500">확인 대상 없음</p>
            ) : (
              <div className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                {topWatch.map((item, index) => <WatchRow key={`${item.code || item.name || 'watch'}-${index}`} item={item} />)}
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
