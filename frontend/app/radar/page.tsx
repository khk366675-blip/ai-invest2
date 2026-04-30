'use client'
import { useEffect, useState } from 'react'
import { Radio, Layers, TrendingUp, BarChart3, Star } from 'lucide-react'
import RunButton from '@/components/RunButton'
import { Candidate } from '@/lib/types'

const STRATEGIES = [
  {
    key: 'radar_a', action: 'radar_a', label: '전략 A 실행',
    icon: Layers, name: '전략 A — 낙폭과대 대형주',
    desc: '시총 1조↑, 고점 대비 -40% 이하, OCF 흑자, ICR ≥ 5.0',
    color: 'text-blue-400 bg-blue-500/10',
  },
  {
    key: 'radar_b', action: 'radar_b', label: '전략 B 실행',
    icon: TrendingUp, name: '전략 B — 소외된 고성장 중소형주',
    desc: '시총 1천~5천억, TTM OCF ≥ TTM OP, OPM 10%+, Z-Score 랭킹',
    color: 'text-emerald-400 bg-emerald-500/10',
  },
  {
    key: 'radar_c', action: 'radar_c', label: '전략 C 실행',
    icon: BarChart3, name: '전략 C — 구조적 성장 주도주',
    desc: '시총 상위 30, 60일선 상회, 2분기 연속 QoQ 성장, FCF > 0',
    color: 'text-amber-400 bg-amber-500/10',
  },
  {
    key: 'radar_d', action: 'radar_d', label: '전략 D 실행',
    icon: Star, name: '전략 D — Smart Money 이상 징후',
    desc: '내부자 매수 3억↑, 거래대금 3배 폭발, 외인/기관 순매수',
    color: 'text-purple-400 bg-purple-500/10',
  },
]

export default function RadarPage() {
  const [candidates, setCandidates] = useState<Record<string, Candidate[]>>({})
  const [loading, setLoading] = useState(true)

  const fetchCandidates = () => {
    fetch('/api/candidates')
      .then(r => r.json())
      .then(d => setCandidates(d ?? {}))
      .catch(() => setCandidates({}))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchCandidates() }, [])

  return (
    <div className="space-y-8">
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <Radio size={20} className="text-blue-400" />
            <h1 className="text-2xl font-bold text-white">Radar 스크리너</h1>
          </div>
          <p className="text-slate-400 text-sm">퀀트 필터 4가지 전략으로 오늘의 후보 종목을 선별합니다.</p>
        </div>
        <RunButton label="전체 스크리너 실행" action="radar_all" onComplete={fetchCandidates} />
      </div>

      {/* Strategy cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {STRATEGIES.map(s => {
          const stratKey = s.key.replace('radar_', '').toUpperCase()
          const list: Candidate[] = candidates[stratKey] ?? []
          return (
            <div key={s.key} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
              {/* Header */}
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <div className={`w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0 ${s.color}`}>
                    <s.icon size={17} />
                  </div>
                  <div>
                    <p className="font-semibold text-white text-sm">{s.name}</p>
                    <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">{s.desc}</p>
                  </div>
                </div>
                {list.length > 0 && (
                  <span className="text-xs bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 px-2 py-0.5 rounded-lg flex-shrink-0">
                    {list.length}종목
                  </span>
                )}
              </div>

              {/* Candidates table */}
              {loading ? (
                <div className="h-16 bg-slate-800 rounded-xl animate-pulse" />
              ) : list.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="text-slate-500 border-b border-slate-800">
                        <th className="text-left pb-2 font-medium">종목명</th>
                        <th className="text-left pb-2 font-medium">종목코드</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/50">
                      {list.map((c, i) => (
                        <tr key={i}>
                          <td className="py-1.5 text-white">{c.종목명}</td>
                          <td className="py-1.5 text-slate-400">{c.종목코드 ?? '-'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-slate-600 text-center py-4">
                  결과 없음 — 스크리너를 실행하세요
                </p>
              )}

              <RunButton
                label={s.label}
                action={s.action}
                size="sm"
                onComplete={fetchCandidates}
              />
            </div>
          )
        })}
      </div>
    </div>
  )
}
