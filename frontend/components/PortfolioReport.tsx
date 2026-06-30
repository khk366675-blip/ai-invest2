'use client'
import { useState } from 'react'
import { BarChart2 } from 'lucide-react'
import RunButton from './RunButton'

interface ReportResult {
  candidate_count: number
  include_count: number
  watchlist_count: number
  data_required_count: number
  exclude_count: number
  report: string
}

export default function PortfolioReport() {
  const [regime, setRegime] = useState('neutral')
  const [result, setResult] = useState<ReportResult | null>(null)

  const handleComplete = (data: unknown) => {
    const d = data as ReportResult
    if (d && typeof d === 'object' && 'report' in d) {
      setResult(d)
    }
  }

  const badges = result ? [
    { label: '전체',      value: result.candidate_count,    cls: 'text-slate-600 bg-slate-100'          },
    { label: '편입',      value: result.include_count,      cls: 'text-emerald-700 bg-emerald-50'       },
    { label: '관찰',      value: result.watchlist_count,    cls: 'text-blue-700 bg-blue-50'             },
    { label: '데이터 보강 필요', value: result.data_required_count, cls: 'text-amber-700 bg-amber-50' },
    { label: '제외',      value: result.exclude_count,      cls: 'text-red-700 bg-red-50'               },
  ] : []

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm shadow-slate-200/60 space-y-4">
      <div className="flex items-center gap-2">
        <BarChart2 size={16} className="text-emerald-600" />
        <p className="text-sm font-medium text-slate-950">포트폴리오 매니저 보고서</p>
      </div>

      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-500">시장 국면</label>
          <select
            value={regime}
            onChange={e => setRegime(e.target.value)}
            className="bg-white border border-slate-200 text-slate-900 text-xs rounded-lg px-2 py-1.5 focus:outline-none focus:border-blue-400 focus:ring-1 focus:ring-blue-100"
          >
            <option value="neutral">neutral</option>
            <option value="risk_on">risk_on</option>
            <option value="risk_off">risk_off</option>
          </select>
        </div>
        <RunButton
          label="포트폴리오 업데이트"
          action="portfolio_update"
          payload={{ market_regime: regime }}
          onComplete={handleComplete}
          size="sm"
        />
      </div>

      {result && (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            {badges.map(({ label, value, cls }) => (
              <span key={label} className={`text-xs px-2.5 py-1 rounded-lg border border-transparent ${cls}`}>
                {label} {value}
              </span>
            ))}
          </div>
          {result.report && (
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 max-h-[600px] overflow-y-auto">
              <pre className="text-xs text-slate-700 whitespace-pre-wrap font-mono leading-relaxed">
                {result.report}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
