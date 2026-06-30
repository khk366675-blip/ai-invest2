'use client'

import { useState } from 'react'
import { Activity, AlertTriangle, RefreshCw } from 'lucide-react'

type AssetFreshness = 'live' | 'stale' | 'missing' | 'error' | string

export type MacroAssetMetric = {
  label?: string
  value?: number | null
  change_1d_pct?: number | null
  change_5d_pct?: number | null
  change_20d_pct?: number | null
  change_60d_pct?: number | null
  position_120d_pct?: number | null
  as_of?: string
  source?: string
  symbol?: string
  freshness?: AssetFreshness
  warning?: string | null
  cache_generated_at?: string
}

export type MarketSnapshot = {
  generated_at?: string
  as_of?: string
  date?: string
  title?: string
  market_regime?: 'risk_on' | 'neutral' | 'risk_off' | string
  risk_meter?: number
  risk_label?: string
  summary_bullets?: string[]
  key_takeaways?: string[]
  warnings?: string[]
  source_status?: Record<string, string>
  global_assets?: Record<string, MacroAssetMetric>
  korea_market?: {
    kospi?: MacroAssetMetric
    kosdaq?: MacroAssetMetric
    breadth?: {
      score?: number | null
      value?: number | null
      status?: string
      source?: string
      reason?: string
    }
    korea_meter?: {
      label?: string
      value?: number | null
      market_regime?: string
      risk_label?: string
      source?: string
      freshness?: string
    }
  }
  macro_summary?: {
    global_risk?: string
    korea_health?: string
    fx_pressure?: string
    commodity_pressure?: string
    one_line?: string
  }
  investors_risk?: {
    status?: string
    score?: number | null
    max_score?: number
    label?: string | null
    summary?: string | null
    generated_at?: string | null
    generated_at_kst?: string | null
    source_file?: string | null
    source_dir?: string | null
    direction?: string
    investor_scores?: Array<{
      investor?: string
      score?: number
      level?: string
    }>
    key_indicators?: Array<{
      indicator?: string
      value?: string
      status?: string
    }>
    warnings?: string[]
  }
  macro_assets_cache?: {
    used?: boolean
    status?: string
    generated_at?: string
    age_hours?: number | null
  }
  market_data?: {
    cache?: {
      used?: boolean
      status?: string
      generated_at?: string
      trading_date?: string
      age_hours?: number | null
    }
    data_freshness?: {
      market_components_live?: boolean
      uses_stale_market_data?: boolean
      freshness_note?: string
    }
  }
  market_data_quality?: {
    live_component_count?: number
    fresh_component_count?: number
    stale_component_count?: number
    local_component_count?: number
    missing_component_count?: number
    implemented_component_count?: number
    not_implemented_component_count?: number
    confidence?: 'low' | 'medium' | 'high' | string
    confidence_reason?: string
    uses_stale_data?: boolean
    has_live_market_data?: boolean
  }
  coverage?: {
    candidate_count?: number
    portfolio_position_count?: number
    radar_candidate_count?: number
    db_required?: boolean
    note?: string
  }
}

type Props = {
  snapshot: MarketSnapshot | null
  mode?: 'full' | 'preview'
  previewSummaryLimit?: number
  loading?: boolean
  refreshing?: boolean
  error?: string
  onRefresh?: () => void
}

type DisplayRow = {
  key: string
  label: string
  value?: number | null
  suffix?: string
  decimals?: number
  change_1d_pct?: number | null
  change_20d_pct?: number | null
  change_5d_pct?: number | null
  change_60d_pct?: number | null
  position_120d_pct?: number | null
  source?: string
  symbol?: string
  as_of?: string
  freshness?: string
  cache_generated_at?: string
  inverse?: boolean
}

type KoreaMarketComment = {
  label: string
  comment: string
  tone: 'positive' | 'neutral' | 'warning' | 'muted'
}

function isFiniteNumber(value?: number | null): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

function firstFiniteNumber(...values: Array<number | null | undefined>) {
  return values.find(isFiniteNumber) ?? null
}

function regimeLabel(regime?: string, riskLabel?: string) {
  if (riskLabel === 'Overheated') return 'Overheated'
  if (regime === 'risk_on') return 'Risk-On'
  if (regime === 'risk_off') return 'Risk-Off'
  if (regime === 'neutral') return 'Neutral'
  return 'Unknown'
}

function regimeTone(regime?: string, riskLabel?: string) {
  if (riskLabel === 'Overheated') return 'border-orange-300/50 bg-orange-300/15 text-orange-50'
  if (regime === 'risk_on') return 'border-emerald-300/50 bg-emerald-300/15 text-emerald-50'
  if (regime === 'risk_off') return 'border-red-300/50 bg-red-300/15 text-red-50'
  if (regime === 'neutral') return 'border-sky-300/50 bg-sky-300/15 text-sky-50'
  return 'border-slate-300/40 bg-white/10 text-slate-100'
}

function meterColor(value?: number | null) {
  if (!isFiniteNumber(value)) return 'text-slate-700'
  if (value >= 80) return 'text-orange-700'
  if (value >= 60) return 'text-emerald-700'
  if (value < 35) return 'text-red-700'
  return 'text-sky-700'
}

function summaryLabel(value?: string) {
  const labels: Record<string, string> = {
    risk_on: '우호',
    neutral: '중립',
    risk_off: '부담',
    unknown: '확인 필요',
    strong: '양호',
    weak: '약함',
    low: '낮음',
    medium: '중간',
    high: '높음',
  }
  return labels[value || ''] || value || '확인 필요'
}

function normalizedFreshness(value?: string) {
  const text = String(value || '').trim().toLowerCase()
  if (!text) return 'missing'
  if (text.includes('error') || text.includes('expired')) return 'error'
  if (text.includes('missing') || text.includes('unavailable')) return 'missing'
  if (text.includes('stale')) return 'stale'
  if (text.includes('partial')) return 'partial'
  if (text.includes('manual')) return 'manual'
  if (text.includes('cache') || text.includes('cached') || text.includes('fallback')) return 'cached'
  if (text.includes('ok') || text.includes('fresh') || text.includes('updated') || text.includes('live')) return 'fresh'
  return text
}

function freshnessLabel(value?: string) {
  const freshness = normalizedFreshness(value)
  const labels: Record<string, string> = {
    fresh: '수집됨',
    live: '수집됨',
    ok: '수집됨',
    updated: '수집됨',
    cached: '캐시',
    manual: '수동',
    stale: '지연',
    partial: '일부',
    missing: '누락',
    error: '확인',
  }
  return labels[freshness] || '확인'
}

function freshnessTone(value?: string) {
  const freshness = normalizedFreshness(value)
  if (freshness === 'fresh' || freshness === 'manual') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (freshness === 'cached' || freshness === 'stale' || freshness === 'partial') return 'border-amber-200 bg-amber-50 text-amber-700'
  if (freshness === 'error') return 'border-red-200 bg-red-50 text-red-700'
  return 'border-slate-200 bg-slate-50 text-slate-500'
}

function headerFreshnessTone(value?: string) {
  const freshness = normalizedFreshness(value)
  if (freshness === 'fresh' || freshness === 'manual') return 'border-emerald-300/50 bg-emerald-300/15 text-emerald-50'
  if (freshness === 'cached' || freshness === 'stale' || freshness === 'partial') return 'border-amber-300/50 bg-amber-300/15 text-amber-50'
  if (freshness === 'error') return 'border-red-300/50 bg-red-300/15 text-red-50'
  return 'border-slate-300/40 bg-white/10 text-slate-100'
}

function isIssueFreshness(value?: string) {
  const freshness = normalizedFreshness(value)
  return freshness === 'stale' || freshness === 'missing' || freshness === 'error' || freshness === 'partial'
}

function formatNumber(value?: number | null, suffix = '', decimals?: number) {
  if (!isFiniteNumber(value)) return '-'
  return `${new Intl.NumberFormat('ko-KR', {
    maximumFractionDigits: decimals ?? (Math.abs(value) >= 100 ? 1 : 2),
  }).format(value)}${suffix}`
}

function formatPct(value?: number | null) {
  if (!isFiniteNumber(value)) return '-'
  const sign = value > 0 ? '+' : ''
  return `${sign}${value.toFixed(1)}%`
}

function pctClass(value?: number | null, _inverse = false) {
  // Unified color rule: positive = green, negative = red, regardless of asset type.
  if (!isFiniteNumber(value) || value === 0) return 'text-slate-500'
  return value > 0 ? 'text-emerald-700' : 'text-red-700'
}

function getKoreaMarketBreadthComment(koreaMeter?: number | null, breadth?: number | null): KoreaMarketComment {
  if (!isFiniteNumber(koreaMeter) || !isFiniteNumber(breadth)) {
    return {
      label: '해석 제한',
      comment: 'Korea Meter 또는 Breadth 데이터가 부족해 한국 시장 내부 상태 해석은 제한적입니다.',
      tone: 'muted',
    }
  }

  if (koreaMeter >= 55 && breadth >= 55) {
    const overheatingNote = koreaMeter >= 85 || breadth >= 85
      ? ' 다만 단기 과열 여부는 함께 확인할 필요가 있습니다.'
      : ''
    return {
      label: '위험 선호 확인',
      comment: `한국 시장 환경과 내부 확산도가 모두 양호해 전반적인 위험 선호가 살아 있는 국면입니다.${overheatingNote}`,
      tone: 'positive',
    }
  }

  if (koreaMeter >= 55 && breadth >= 45 && breadth < 55) {
    return {
      label: '선별 장세',
      comment: '한국 시장 환경은 중립보다 약간 우호적이지만, 상승 확산도는 아직 강하지 않아 선별 종목 중심으로 해석됩니다.',
      tone: 'neutral',
    }
  }

  if (koreaMeter >= 55 && breadth < 55) {
    return {
      label: '선별 장세',
      comment: '한국 시장 환경은 중립보다 우호적이지만, 상승 확산도는 제한적이어서 주도주·선별 종목 중심 장세로 해석됩니다.',
      tone: 'neutral',
    }
  }

  if (koreaMeter < 45 && breadth >= 55) {
    return {
      label: '반등 확인 필요',
      comment: '시장 내부 반등은 일부 확인되지만, 한국 시장 종합 환경은 아직 약해 매크로·수급 부담을 함께 확인해야 하는 국면입니다.',
      tone: 'warning',
    }
  }

  if (koreaMeter < 45 && breadth < 45) {
    return {
      label: '리스크 점검',
      comment: '한국 시장 환경과 내부 확산도가 모두 약해 신규 후보 검토보다 리스크 점검이 우선되는 국면입니다.',
      tone: 'warning',
    }
  }

  if (koreaMeter >= 45 && koreaMeter < 55 && breadth >= 45 && breadth < 55) {
    return {
      label: '중립 구간',
      comment: '한국 시장은 뚜렷한 방향성이 약한 중립 구간으로, 종목별 선별 판단이 중요한 국면입니다.',
      tone: 'neutral',
    }
  }

  if (breadth < 45) {
    return {
      label: '확산도 약함',
      comment: '한국 시장 종합 환경은 중립권에 가깝지만, 상승 확산도가 약해 내부 체력은 추가 확인이 필요한 국면입니다.',
      tone: 'warning',
    }
  }

  return {
    label: '중립 확인',
    comment: '한국 시장은 중립권에 가까우며, 내부 확산도와 매크로 부담을 함께 확인해야 하는 국면입니다.',
    tone: 'neutral',
  }
}

function koreaCommentToneClass(tone: KoreaMarketComment['tone']) {
  if (tone === 'positive') return 'border-emerald-200 bg-emerald-50 text-emerald-900'
  if (tone === 'warning') return 'border-amber-200 bg-amber-50 text-amber-900'
  if (tone === 'muted') return 'border-slate-200 bg-slate-100 text-slate-600'
  return 'border-sky-200 bg-sky-50 text-sky-900'
}

function compactDate(value?: string) {
  if (!value) return '업데이트 시각 확인 불가'
  return value.replace('T', ' ').slice(0, 16)
}

function asAssetRow(key: string, fallbackLabel: string, metric?: MacroAssetMetric, inverse = false): DisplayRow | null {
  if (!metric || !isFiniteNumber(metric.value)) return null
  return {
    key,
    label: metric.label || fallbackLabel,
    value: metric.value,
    change_1d_pct: metric.change_1d_pct,
    change_5d_pct: metric.change_5d_pct,
    change_20d_pct: metric.change_20d_pct,
    change_60d_pct: metric.change_60d_pct,
    position_120d_pct: metric.position_120d_pct,
    source: metric.source,
    symbol: metric.symbol,
    as_of: metric.as_of,
    freshness: metric.freshness,
    cache_generated_at: metric.cache_generated_at,
    inverse,
  }
}

function freshnessSummary(rows: DisplayRow[], snapshot?: MarketSnapshot | null, error?: string) {
  if (error) return { label: '데이터 확인 필요', status: 'error' }
  if (rows.length === 0) {
    const status = snapshot?.market_data?.data_freshness?.uses_stale_market_data ? 'stale' : 'missing'
    return { label: status === 'stale' ? '캐시 기준' : '확인 필요', status }
  }
  if (rows.some((row) => normalizedFreshness(row.freshness) === 'error' || normalizedFreshness(row.freshness) === 'missing')) {
    return { label: '일부 누락', status: 'partial' }
  }
  if (rows.some((row) => normalizedFreshness(row.freshness) === 'stale' || normalizedFreshness(row.freshness) === 'cached')) {
    return { label: '일부 지연', status: 'stale' }
  }
  if (rows.some((row) => normalizedFreshness(row.freshness) === 'partial')) return { label: '일부 확인', status: 'partial' }
  return { label: '수집됨', status: 'fresh' }
}

function buildDetailRows(groups: DisplayRow[][]) {
  return groups.flat().filter((row) => row.source || row.freshness || row.as_of || row.symbol || row.cache_generated_at)
}

function AssetRow({ row }: { row: DisplayRow }) {
  const pos = isFiniteNumber(row.position_120d_pct) ? Math.max(0, Math.min(100, row.position_120d_pct || 0)) : null
  
  let guideTooltip = ''
  if (row.key === 'korea_meter') {
    guideTooltip = 'Korea Meter (한국 시장 종합 환경 지표)\n- 80 이상: 과열 (Overheated)\n- 60~79: 위험 선호 (Risk-On)\n- 35~59: 중립 (Neutral)\n- 35 미만: 위험 회피 (Risk-Off)'
  } else if (row.key === 'breadth') {
    guideTooltip = 'Breadth (시장 상승 확산도)\n- 55 이상: 확산 양호 (전반적인 동반 상승)\n- 45~54: 선별 장세 (주도주/테마 중심 차별화)\n- 45 미만: 확산 약함 (소수 종목만 상승, 체력 약화)'
  }

  const detailTitle = [
    guideTooltip,
    row.source ? `source: ${row.source}` : '',
    row.symbol ? `symbol: ${row.symbol}` : '',
    row.as_of ? `as_of: ${row.as_of}` : '',
  ].filter(Boolean).join('\n\n')

  return (
    <div className="rounded-md border border-slate-200 bg-white px-2.5 py-2 shadow-[0_1px_0_rgba(15,23,42,0.03)]" title={detailTitle || undefined}>
      <div className="flex min-w-0 items-center justify-between gap-2">
        <p className="min-w-0 truncate text-[11px] font-semibold uppercase tracking-wide text-slate-700">{row.label}</p>
        <div className="flex shrink-0 items-center gap-2">
          <p className="whitespace-nowrap text-sm font-bold tabular-nums text-slate-950">
            {formatNumber(row.value, row.suffix, row.decimals)}
          </p>
          <span className={`rounded-full border px-1.5 py-0.5 text-[10px] font-medium ${freshnessTone(row.freshness)}`}>
            {freshnessLabel(row.freshness)}
          </span>
        </div>
      </div>
      <div className="mt-2 flex items-center gap-2">
        {/* 1D change - unified: + green / - red */}
        <span className={`inline-flex items-center gap-1 rounded-md border px-2 py-1 text-sm font-bold tabular-nums ${
          !isFiniteNumber(row.change_1d_pct) || row.change_1d_pct === 0
            ? 'border-slate-200 bg-slate-50 text-slate-500'
            : row.change_1d_pct > 0
            ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
            : 'border-red-200 bg-red-50 text-red-700'
        }`} title="1일 변화율">
          <span className="text-[10px] font-medium opacity-70">1D</span>
          {formatPct(row.change_1d_pct)}
        </span>

        {/* 20D change - unified: + green / - red */}
        <span className={`text-xs font-semibold tabular-nums ${pctClass(row.change_20d_pct)}`} title="20일 변화율">
          20D {formatPct(row.change_20d_pct)}
        </span>

        {/* 120D position bar - compact */}
        <span className="ml-auto flex min-w-0 items-center gap-1.5 text-[10px] text-slate-500">
          <span className="h-1.5 w-16 rounded-full bg-slate-100">
            <span className="block h-1.5 rounded-full bg-sky-500" style={{ width: `${pos ?? 0}%` }} />
          </span>
          <span className="shrink-0 tabular-nums">{pos === null ? '-' : `${pos.toFixed(0)}%`}</span>
        </span>
      </div>
    </div>
  )
}

function GroupPanel({ title, rows }: { title: string; rows: DisplayRow[] }) {
  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white/90">
      <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2">
        <h3 className="text-[11px] font-bold uppercase tracking-wide text-slate-700">{title}</h3>
        <span className="text-[10px] text-slate-400">{rows.length} items</span>
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-2">
        {rows.length > 0 ? (
          rows.map((row) => <AssetRow key={row.key} row={row} />)
        ) : (
          <div className="flex min-h-20 items-center rounded-md border border-dashed border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
            표시 가능한 최근 수집 지표가 없습니다.
          </div>
        )}
      </div>
    </div>
  )
}

function DetailSection({
  snapshot,
  rows,
  error,
}: {
  snapshot: MarketSnapshot
  rows: DisplayRow[]
  error?: string
}) {
  const investorsRisk = snapshot.investors_risk || {}
  
  const cacheRows = [
    {
      label: 'Korea cache',
      status: snapshot.market_data?.cache?.status,
      generated_at: snapshot.market_data?.cache?.generated_at,
    },
    {
      label: 'Macro cache',
      status: snapshot.macro_assets_cache?.status || snapshot.source_status?.market_macro_assets_cache,
      generated_at: snapshot.macro_assets_cache?.generated_at,
    },
  ]

  return (
    <details className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
      <summary className="cursor-pointer font-semibold text-slate-800">데이터 상태 상세</summary>
      <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
        일부 지표는 무료 데이터 소스 사정에 따라 지연 또는 누락될 수 있습니다. 상세는 Source / Freshness / as_of 중심으로만 표시합니다.
      </p>
      
      {/* Investors Risk 상세 */}
      {investorsRisk.status === 'ok' && (investorsRisk.investor_scores?.length || 0) > 0 && (
        <div className="mt-3 rounded-lg border border-violet-200 bg-violet-50 p-2">
          <h4 className="text-[11px] font-bold uppercase tracking-wide text-violet-700">Investors Risk 투자자별 점수</h4>
          <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-3">
            {investorsRisk.investor_scores?.map((inv, idx) => (
              <div key={idx} className="rounded border border-violet-200 bg-white px-2 py-1">
                <p className="text-[10px] font-semibold text-violet-900">{inv.investor}</p>
                <p className="text-xs font-bold tabular-nums text-violet-700">
                  {inv.score} <span className="text-[10px] font-medium text-violet-500">{inv.level}</span>
                </p>
              </div>
            ))}
          </div>
          {investorsRisk.key_indicators && investorsRisk.key_indicators.length > 0 && (
            <div className="mt-2">
              <h5 className="text-[10px] font-semibold uppercase tracking-wide text-violet-600">주요 지표</h5>
              <div className="mt-1 space-y-1">
                {investorsRisk.key_indicators.slice(0, 5).map((ind, idx) => (
                  <div key={idx} className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="truncate text-violet-800">{ind.indicator}</span>
                    <span className="shrink-0 font-medium text-violet-600">{ind.value} · {ind.status}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
          <p className="mt-2 text-[10px] text-violet-500">
            {investorsRisk.generated_at_kst || investorsRisk.generated_at || '생성 시각 확인 불가'} · {investorsRisk.source_file || 'source 확인 불가'}
          </p>
        </div>
      )}
      
      <div className="mt-3 grid grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_260px]">
        <div className="overflow-hidden rounded-lg border border-slate-200">
          <div className="grid grid-cols-[minmax(100px,1fr)_minmax(92px,0.8fr)_72px_minmax(88px,0.7fr)_72px] gap-2 bg-slate-50 px-2 py-1.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500">
            <span>Asset</span>
            <span>Source</span>
            <span>Freshness</span>
            <span>as_of</span>
            <span>Symbol</span>
          </div>
          {rows.length > 0 ? (
            rows.map((row) => (
              <div key={row.key} className="grid grid-cols-[minmax(100px,1fr)_minmax(92px,0.8fr)_72px_minmax(88px,0.7fr)_72px] gap-2 border-t border-slate-100 px-2 py-1.5">
                <span className="truncate font-medium text-slate-700">{row.label}</span>
                <span className="truncate">{row.source || '-'}</span>
                <span className={`w-fit rounded-full border px-1.5 py-0.5 text-[10px] ${freshnessTone(row.freshness)}`}>
                  {freshnessLabel(row.freshness)}
                </span>
                <span className="truncate tabular-nums">{row.as_of || '-'}</span>
                <span className="truncate">{row.symbol || '-'}</span>
              </div>
            ))
          ) : (
            <div className="border-t border-slate-100 px-2 py-3 text-slate-500">표시 가능한 asset detail이 없습니다.</div>
          )}
        </div>
        <div className="space-y-2">
          {cacheRows.map((cache) => (
            <div key={cache.label} className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-700">{cache.label}</span>
                <span className={`rounded-full border px-1.5 py-0.5 text-[10px] ${freshnessTone(cache.status)}`}>
                  {freshnessLabel(cache.status)}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-slate-500">{cache.generated_at || 'cache_generated_at 없음'}</p>
            </div>
          ))}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-2.5 py-2 text-red-700">
              데이터를 다시 확인해야 합니다.
            </div>
          )}
        </div>
      </div>
    </details>
  )
}

export default function MarketSnapshotCard({
  snapshot,
  loading = false,
  refreshing = false,
  error = '',
  onRefresh,
}: Props) {
  const [showGuide, setShowGuide] = useState(false)
  const global = snapshot?.global_assets || {}
  const korea = snapshot?.korea_market || {}
  const macro = snapshot?.macro_summary || {}
  const investorsRisk = snapshot?.investors_risk || {}
  const sourceStatus = snapshot?.source_status || {}
  const riskMeter = firstFiniteNumber(korea.korea_meter?.value, snapshot?.risk_meter)
  const breadthValue = firstFiniteNumber(korea.breadth?.score, korea.breadth?.value)
  const asOf = snapshot?.as_of || snapshot?.generated_at || snapshot?.date
  const koreaComment = getKoreaMarketBreadthComment(riskMeter, breadthValue)

  const globalRows = [
    asAssetRow('sp500', 'S&P 500', global.sp500),
    asAssetRow('nasdaq100', 'Nasdaq 100', global.nasdaq100),
    asAssetRow('vix', 'VIX', global.vix),
    investorsRisk.status === 'ok' && isFiniteNumber(investorsRisk.score)
      ? {
          key: 'investors_risk',
          label: 'Investors Risk',
          value: investorsRisk.score,
          suffix: `/${investorsRisk.max_score || 100}`,
          decimals: 0,
          freshness: 'manual',
          source: investorsRisk.source_file || 'Investors Risk Radar',
          as_of: investorsRisk.generated_at_kst || investorsRisk.generated_at || undefined,
        }
      : null,
  ].filter(Boolean) as DisplayRow[]

  const koreaRows = [
    asAssetRow('kospi', 'KOSPI', korea.kospi),
    asAssetRow('kosdaq', 'KOSDAQ', korea.kosdaq),
    isFiniteNumber(riskMeter)
      ? {
          key: 'korea_meter',
          label: 'Korea Meter',
          value: riskMeter,
          suffix: '/100',
          decimals: 0,
          freshness: korea.korea_meter?.freshness || sourceStatus.korea_market_korea_meter || sourceStatus.market_data_freshness,
          source: korea.korea_meter?.source || 'Market Snapshot',
          as_of: asOf,
        }
      : null,
    isFiniteNumber(breadthValue)
      ? {
          key: 'breadth',
          label: 'Breadth',
          value: breadthValue,
          suffix: '/100',
          decimals: 0,
          freshness: korea.breadth?.status || sourceStatus.market_data_freshness,
          source: korea.breadth?.source || 'Market Snapshot',
          as_of: asOf,
        }
      : null,
  ].filter(Boolean) as DisplayRow[]

  const fxRows = [
    asAssetRow('usdkrw', 'USD/KRW', global.usdkrw),
    asAssetRow('dxy', 'DXY', global.dxy),
    asAssetRow('us10y', 'US 10Y', global.us10y),
  ].filter(Boolean) as DisplayRow[]

  const realAssetRows = [
    asAssetRow('gold', 'Gold', global.gold),
    asAssetRow('silver', 'Silver', global.silver),
    asAssetRow('wti', 'WTI Oil', global.wti),
  ].filter(Boolean) as DisplayRow[]

  const allVisibleRows = [...globalRows, ...koreaRows, ...fxRows, ...realAssetRows]
  const detailRows = buildDetailRows([globalRows, koreaRows, fxRows, realAssetRows])
  const freshness = freshnessSummary(allVisibleRows, snapshot, error)
  const issueCount = allVisibleRows.filter((row) => isIssueFreshness(row.freshness)).length + (error ? 1 : 0)
  const hasMacroAssets = globalRows.length > 0 || fxRows.length > 0 || realAssetRows.length > 0 || koreaRows.some((row) => row.key === 'kospi' || row.key === 'kosdaq')
  const oneLine = macro.one_line || (hasMacroAssets ? '최근 수집된 주요 지표를 기준으로 시장 상황을 확인합니다.' : '일부 매크로 지표를 불러오지 못했습니다. 기존 Korea Meter 중심으로 확인합니다.')

  return (
    <section className="overflow-hidden rounded-2xl border border-slate-300 bg-slate-50 shadow-sm shadow-slate-300/50">
      <div className="bg-slate-950 px-3 py-3 text-white md:px-4">
        <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Activity size={16} className="text-sky-300" />
              <h2 className="text-base font-bold tracking-tight">Market Situation Board</h2>
              <span className={`rounded-full border px-2 py-0.5 text-[11px] font-bold ${regimeTone(snapshot?.market_regime, snapshot?.risk_label)}`}>
                {regimeLabel(snapshot?.market_regime, snapshot?.risk_label)}
              </span>
              {issueCount > 0 && (
                <span className="rounded-full border border-amber-300/50 bg-amber-300/15 px-2 py-0.5 text-[11px] font-semibold text-amber-50">
                  데이터 확인 {issueCount}
                </span>
              )}
            </div>
            <p className="mt-1 text-[11px] text-slate-300">최근 수집 snapshot 기준 · 장마감/캐시 데이터 포함 · 체결 시세 아님</p>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="rounded-full border border-white/15 bg-white/10 px-2 py-1">Korea {formatNumber(riskMeter, '', 0)}</span>
            <span className="rounded-full border border-white/15 bg-white/10 px-2 py-1">Global {summaryLabel(macro.global_risk)}</span>
            <span className="rounded-full border border-white/15 bg-white/10 px-2 py-1">FX {summaryLabel(macro.fx_pressure)}</span>
            <span className={`rounded-full border px-2 py-1 ${headerFreshnessTone(freshness.status)}`}>Freshness {freshness.label}</span>
            <span className="rounded-full border border-white/15 bg-white/10 px-2 py-1 tabular-nums">{compactDate(asOf)}</span>
            <button
              type="button"
              onClick={onRefresh}
              disabled={loading || refreshing}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white px-2.5 py-1 font-semibold text-slate-900 transition-colors hover:bg-slate-100 disabled:opacity-50"
            >
              <RefreshCw size={12} className={refreshing ? 'animate-spin' : ''} />
              갱신
            </button>
          </div>
        </div>
      </div>

      <div className="space-y-3 p-3 md:p-4">
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2">
          <p className="line-clamp-2 text-sm font-medium leading-relaxed text-slate-800">{oneLine}</p>
        </div>

        <div className={`rounded-xl border px-3 py-2 ${koreaCommentToneClass(koreaComment.tone)}`}>
          <div className="flex flex-col gap-2">
            <div className="flex flex-col gap-1 md:flex-row md:items-center md:gap-2">
              <div className="flex shrink-0 flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                <span>한국 시장 해석</span>
                <span className="rounded-full border border-current/20 bg-white/50 px-1.5 py-0.5">{koreaComment.label}</span>
              </div>
              <p className="line-clamp-2 text-xs leading-relaxed flex-1">{koreaComment.comment}</p>
              <button
                type="button"
                onClick={() => setShowGuide(!showGuide)}
                className="shrink-0 self-end md:self-auto text-[10px] font-bold border border-current/25 hover:bg-current/10 px-2 py-0.5 rounded transition-all"
              >
                {showGuide ? '가이드 닫기' : '수치 가이드 보기'}
              </button>
            </div>
            
            {showGuide && (
              <div className="mt-2 grid grid-cols-1 md:grid-cols-2 gap-3 border-t border-current/15 pt-2 text-[11px] leading-relaxed">
                <div className="space-y-1.5">
                  <h4 className="font-bold flex items-center gap-1 text-current">
                    📊 Korea Meter (한국 시장 종합 환경)
                  </h4>
                  <p className="opacity-90 text-[10px] mb-1">
                    매크로, 환율, 금리, 자금 수급 등을 종합하여 한국 시장의 위험/선호 환경을 0~100 점수로 평가합니다.
                  </p>
                  <ul className="space-y-1 pl-1">
                    <li><strong className="font-bold">≥ 80 (과열):</strong> 매크로/수급 매우 우호적, 단기 과열 경계</li>
                    <li><strong className="font-bold">60 ~ 79 (위험 선호):</strong> 시장 환경 우호적, 적극적 기회 검토 가능</li>
                    <li><strong className="font-bold">35 ~ 59 (중립):</strong> 방향성 불분명, 매크로와 수급이 균형을 이룸</li>
                    <li><strong className="font-bold">&lt; 35 (위험 회피):</strong> 매크로/수급 악화, 리스크 관리 및 보수적 대응 최우선</li>
                  </ul>
                  <p className="text-[9px] opacity-75 mt-1">* 해석 로직 경계: 55 이상(우호 경계), 45 이하(부담 경계)</p>
                </div>
                
                <div className="space-y-1.5">
                  <h4 className="font-bold flex items-center gap-1 text-current">
                    📈 Breadth (상승 확산도)
                  </h4>
                  <p className="opacity-90 text-[10px] mb-1">
                    전체 상장 종목 또는 스크리닝 대상 종목 중 상승 추세(이동평균선 상회 등)를 유지하는 종목의 비중(%)입니다.
                  </p>
                  <ul className="space-y-1 pl-1">
                    <li><strong className="font-bold">≥ 55 (확산 양호):</strong> 다수 종목이 동반 상승, 시장 체력이 강하고 상승세가 고르게 분포</li>
                    <li><strong className="font-bold">45 ~ 54 (선별/중립):</strong> 지수 대비 상승 종목이 제한적, 특정 주도주/테마 중심 차별화</li>
                    <li><strong className="font-bold">&lt; 45 (확산 약함):</strong> 상승 종목 소수, 대다수 종목 하락세로 시장 내부 체력 급격히 약화</li>
                  </ul>
                  <p className="text-[9px] opacity-75 mt-1">* 지수만 오르고 내부는 무너지는 &apos;착시 장세&apos;를 걸러내는 핵심 지표입니다.</p>
                </div>
              </div>
            )}
          </div>
        </div>

        {loading ? (
          <div className="grid animate-pulse grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-4">
            <div className="h-44 rounded-xl bg-slate-200" />
            <div className="h-44 rounded-xl bg-slate-200" />
            <div className="h-44 rounded-xl bg-slate-200" />
            <div className="h-44 rounded-xl bg-slate-200" />
          </div>
        ) : !snapshot ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white px-3 py-4 text-sm text-slate-500">
            Market Snapshot 데이터가 없습니다.
            {error && <p className="mt-1 text-xs text-red-700">데이터를 다시 확인해야 합니다.</p>}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-4">
              <GroupPanel title="GLOBAL" rows={globalRows} />
              <GroupPanel title="KOREA" rows={koreaRows} />
              <GroupPanel title="FX / RATES" rows={fxRows} />
              <GroupPanel title="REAL ASSETS" rows={realAssetRows} />
            </div>

            {!hasMacroAssets && (
              <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                <AlertTriangle size={13} className="shrink-0" />
                <span>일부 매크로 지표를 불러오지 못했습니다. 기존 Korea Meter 또는 캐시 기준으로 확인합니다.</span>
              </div>
            )}

            <DetailSection snapshot={snapshot} rows={detailRows} error={error} />
          </>
        )}
      </div>
    </section>
  )
}
