import { Decision } from '@/lib/types'
import { TrendingUp, TrendingDown, AlertCircle, Eye } from 'lucide-react'

const CONVICTION_LABEL: Record<string, string> = { high: '높음', medium: '보통', low: '낮음' }
const CONVICTION_COLOR: Record<string, string> = {
  high:   'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  medium: 'text-amber-400   bg-amber-500/10   border-amber-500/20',
  low:    'text-slate-400   bg-slate-500/10   border-slate-500/20',
}

function fmt(dateStr: string) {
  if (dateStr.length === 8)
    return `${dateStr.slice(0,4)}.${dateStr.slice(4,6)}.${dateStr.slice(6,8)}`
  return dateStr
}

export default function DecisionCard({ d }: { d: Decision }) {
  const { include, weight_pct, conviction, rationale, risks, watchlist } = d.decision
  return (
    <div className={`rounded-2xl border p-5 transition-all hover:border-slate-600 ${
      include
        ? 'bg-slate-900 border-emerald-800/40'
        : 'bg-slate-900 border-slate-800'
    }`}>
      {/* Top row */}
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-bold text-white text-base">{d.name}</span>
            <span className="text-slate-500 text-xs">{d.ticker}</span>
          </div>
          <p className="text-xs text-slate-500 mt-0.5">{fmt(d.date)}</p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          {include ? (
            <span className="flex items-center gap-1 bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 text-xs font-semibold px-2.5 py-1 rounded-lg">
              <TrendingUp size={12} /> 편입
            </span>
          ) : (
            <span className="flex items-center gap-1 bg-red-500/10 border border-red-500/20 text-red-400 text-xs font-semibold px-2.5 py-1 rounded-lg">
              <TrendingDown size={12} /> 제외
            </span>
          )}
          <span className={`text-xs font-medium px-2.5 py-1 rounded-lg border ${CONVICTION_COLOR[conviction] ?? CONVICTION_COLOR.low}`}>
            {CONVICTION_LABEL[conviction] ?? conviction}
          </span>
        </div>
      </div>

      {/* Weight */}
      {include && (
        <div className="mb-4">
          <div className="flex justify-between text-xs text-slate-400 mb-1.5">
            <span>제안 비중</span>
            <span className="text-white font-semibold">{weight_pct}%</span>
          </div>
          <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-blue-500 rounded-full transition-all"
              style={{ width: `${Math.min(weight_pct * 10, 100)}%` }}
            />
          </div>
        </div>
      )}

      {/* Rationale */}
      <p className="text-sm text-slate-300 leading-relaxed mb-4">{rationale}</p>

      {/* Risks */}
      {risks.length > 0 && (
        <div className="mb-3">
          <div className="flex items-center gap-1.5 text-xs text-slate-500 mb-2">
            <AlertCircle size={11} /> 리스크
          </div>
          <div className="flex flex-wrap gap-1.5">
            {risks.map((r, i) => (
              <span key={i} className="text-xs bg-red-500/8 border border-red-500/15 text-red-400 px-2 py-0.5 rounded-md">
                {r}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Watchlist */}
      {watchlist.length > 0 && (
        <div>
          <div className="flex items-center gap-1.5 text-xs text-slate-500 mb-2">
            <Eye size={11} /> 모니터링
          </div>
          <div className="flex flex-wrap gap-1.5">
            {watchlist.map((w, i) => (
              <span key={i} className="text-xs bg-blue-500/8 border border-blue-500/15 text-blue-400 px-2 py-0.5 rounded-md">
                {w}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Cost */}
      <div className="mt-4 pt-3 border-t border-slate-800 flex justify-between text-xs text-slate-600">
        <span>API 비용</span>
        <span>${d.cost_summary.total_cost_usd.toFixed(4)}</span>
      </div>
    </div>
  )
}
