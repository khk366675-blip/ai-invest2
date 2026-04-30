'use client'
import { useEffect, useState } from 'react'
import { MessageSquareCode, Filter, RefreshCw } from 'lucide-react'
import RunButton from '@/components/RunButton'
import DecisionCard from '@/components/DecisionCard'
import { Decision, Candidate, Factsheet } from '@/lib/types'

type Filter = 'all' | 'include' | 'exclude'

export default function DebatePage() {
  const [decisions, setDecisions] = useState<Decision[]>([])
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [factsheets, setFactsheets] = useState<Factsheet[]>([])
  const [filter, setFilter] = useState<Filter>('all')
  const [stock, setStock] = useState('')
  const [loading, setLoading] = useState(true)

  const fetchDecisions = () => {
    setLoading(true)
    fetch('/api/decisions')
      .then(r => r.json())
      .then(d => setDecisions(Array.isArray(d) ? d : []))
      .catch(() => setDecisions([]))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchDecisions()
    fetch('/api/candidates')
      .then(r => r.json())
      .then((d: Record<string, Candidate[]>) => {
        const all = Object.values(d).flat()
        setCandidates(Array.from(new Map(all.map(c => [c.종목명, c])).values()))
      })
      .catch(() => setCandidates([]))
    fetch('/api/factsheets')
      .then(r => r.json())
      .then(d => setFactsheets(Array.isArray(d) ? d : []))
      .catch(() => setFactsheets([]))
  }, [])

  const visible = decisions.filter(d =>
    filter === 'all' ? true :
    filter === 'include' ? d.decision.include :
    !d.decision.include
  )

  const included = decisions.filter(d => d.decision.include).length
  const excluded = decisions.filter(d => !d.decision.include).length

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <div className="flex items-center gap-2 mb-1">
          <MessageSquareCode size={20} className="text-purple-400" />
          <h1 className="text-2xl font-bold text-white">토론 에이전트</h1>
        </div>
        <p className="text-slate-400 text-sm">
          Growth Maximizer × Risk Manager 토론 후 Judge가 편입을 결정합니다.
        </p>
      </div>

      {/* Run debate */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
        <p className="font-semibold text-white">토론 실행</p>
        <div className="flex gap-3 flex-wrap items-end">
          <div className="flex-1 min-w-48">
            <label className="text-xs text-slate-500 mb-1.5 block">종목명</label>
            <input
              value={stock}
              onChange={e => setStock(e.target.value)}
              placeholder="예: 삼성전자"
              className="w-full bg-slate-800 border border-slate-700 focus:border-blue-500 rounded-xl px-4 py-2 text-sm text-white placeholder-slate-500 focus:outline-none"
            />
          </div>
          <RunButton
            label="토론 실행"
            action="debate"
            payload={{ stock }}
            onComplete={fetchDecisions}
          />
        </div>

        {/* Factsheet shortcuts — 파이프라인 분석 완료 종목 */}
        {factsheets.length > 0 && (
          <div>
            <p className="text-xs text-slate-500 mb-2">분석 완료 종목에서 선택</p>
            <div className="flex flex-wrap gap-2">
              {factsheets.map((f, i) => (
                <button
                  key={i}
                  onClick={() => setStock(f.name)}
                  className={`text-xs px-3 py-1.5 rounded-lg border transition-colors ${
                    stock === f.name
                      ? 'bg-blue-600 border-blue-600 text-white'
                      : 'border-slate-700 text-slate-400 hover:border-slate-500 hover:text-white'
                  }`}
                >
                  {f.name}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Candidate shortcuts — Radar 후보 (파이프라인 미실행 종목용) */}
        {candidates.length > 0 && (
          <div>
            <p className="text-xs text-slate-500 mb-2">Radar 후보에서 선택</p>
            <div className="flex flex-wrap gap-2">
              {candidates.map((c, i) => (
                <button
                  key={i}
                  onClick={() => setStock(c.종목명)}
                  className={`text-xs px-3 py-1.5 rounded-lg border transition-colors ${
                    stock === c.종목명
                      ? 'bg-blue-600 border-blue-600 text-white'
                      : 'border-slate-700 text-slate-400 hover:border-slate-500 hover:text-white'
                  }`}
                >
                  {c.종목명}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Results */}
      <div>
        <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
          <div className="flex items-center gap-3">
            <h2 className="font-semibold text-white">결정 내역</h2>
            <span className="text-xs text-slate-500">{decisions.length}건</span>
          </div>
          <div className="flex items-center gap-2">
            {/* Filter tabs */}
            <div className="flex bg-slate-800 rounded-lg p-0.5 text-xs">
              {(['all', 'include', 'exclude'] as Filter[]).map(f => (
                <button
                  key={f}
                  onClick={() => setFilter(f)}
                  className={`px-3 py-1.5 rounded-md transition-colors ${
                    filter === f
                      ? 'bg-slate-700 text-white'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {f === 'all' ? `전체 ${decisions.length}` :
                   f === 'include' ? `편입 ${included}` : `제외 ${excluded}`}
                </button>
              ))}
            </div>
            <button
              onClick={fetchDecisions}
              className="p-2 text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition-colors"
            >
              <RefreshCw size={14} />
            </button>
          </div>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[1, 2, 3, 4].map(i => (
              <div key={i} className="h-64 bg-slate-900 border border-slate-800 rounded-2xl animate-pulse" />
            ))}
          </div>
        ) : visible.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-12 text-center">
            <Filter size={32} className="text-slate-700 mx-auto mb-3" />
            <p className="text-slate-400 text-sm">
              {decisions.length === 0
                ? '아직 토론 결과가 없습니다. 위에서 종목을 선택해 토론을 실행해 보세요.'
                : '해당 필터에 일치하는 결과가 없습니다.'}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {visible.map((d, i) => <DecisionCard key={i} d={d} />)}
          </div>
        )}
      </div>
    </div>
  )
}
