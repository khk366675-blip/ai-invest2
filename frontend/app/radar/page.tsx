'use client'
import { useEffect, useState } from 'react'
import { Radio, Layers, TrendingUp, BarChart3, Star, AlertTriangle, Flame } from 'lucide-react'
import Link from 'next/link'
import RunButton from '@/components/RunButton'
import RadarRefreshSummaryButton from '@/components/RadarRefreshSummaryButton'
import { Candidate } from '@/lib/types'

const STRATEGIES = [
  {
    key: 'radar_a', action: 'radar_a', label: '전략 A 실행',
    icon: Layers, name: '전략 A — 낙폭과대 대형주',
    desc: '시총 1조↑, 고점 대비 -40% 이하, OCF 흑자, ICR ≥ 5.0',
    color: 'text-blue-600 bg-blue-50',
  },
  {
    key: 'radar_b', action: 'radar_b', label: '전략 B 실행',
    icon: TrendingUp, name: '전략 B — 소외된 고성장 중소형주',
    desc: '시총 1천~5천억, TTM OCF ≥ TTM OP, OPM 10%+, Z-Score 랭킹',
    color: 'text-emerald-600 bg-emerald-50',
  },
  {
    key: 'radar_c', action: 'radar_c', label: '전략 C 실행',
    icon: BarChart3, name: '전략 C — 구조적 성장 주도주',
    desc: '시총 상위 30, 60일선 상회, 2분기 연속 QoQ 성장, FCF > 0',
    color: 'text-amber-600 bg-amber-50',
  },
  {
    key: 'radar_d', action: 'radar_d', label: '전략 D 실행',
    icon: Star, name: '전략 D — Smart Money 이상 징후',
    desc: '내부자 매수 3억↑, 거래대금 3배 폭발, 외인/기관 순매수',
    color: 'text-purple-600 bg-purple-50',
  },
  {
    key: 'radar_e', action: 'radar_e', label: '전략 E 실행',
    icon: AlertTriangle, name: '전략 E — Turnaround Optionality',
    desc: '낙폭 회복 / 턴어라운드 high-risk 발견 후보 (수동 검증 필수)',
    color: 'text-rose-600 bg-rose-50',
  },
  {
    key: 'radar_f', action: 'radar_f', label: '전략 F 실행',
    icon: Flame, name: '전략 F — Early Growth',
    desc: '초기 성장 / Emerging Compounder high-risk 발견 후보',
    color: 'text-indigo-600 bg-indigo-50',
  },
]

export default function RadarPage() {
  const [candidates, setCandidates] = useState<Record<string, Candidate[]>>({})
  const [loading, setLoading] = useState(true)

  const fetchCandidates = () => {
    setLoading(true)
    fetch('/api/candidates')
      .then(r => r.json())
      .then(d => setCandidates(d ?? {}))
      .catch(() => setCandidates({}))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchCandidates() }, [])

  return (
    <div className="space-y-8">
      {/* Title section */}
      <div className="flex items-start justify-between flex-wrap gap-4">
        <div>
          <div className="flex items-center gap-2.5 mb-1.5">
            <Radio size={22} className="text-blue-600" />
            <h1 className="text-2xl font-bold text-slate-900">Radar 스크리너</h1>
          </div>
          <p className="text-slate-500 text-sm">퀀트 필터 6가지 전략으로 오늘의 유망 후보 종목을 실시간 선별합니다.</p>
        </div>
        <div className="flex gap-2">
          <RadarRefreshSummaryButton onComplete={fetchCandidates} />
          <RunButton label="전체 스크리너 실행" action="radar_all" onComplete={fetchCandidates} />
        </div>
      </div>

      {/* Strategy cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {STRATEGIES.map(s => {
          const stratKey = s.key.replace('radar_', '').toUpperCase()
          const list: Candidate[] = candidates[stratKey] ?? []
          return (
            <div key={s.key} className="bg-white/80 backdrop-blur-xs border border-slate-200/80 rounded-2xl p-5 space-y-4 shadow-xs flex flex-col justify-between min-h-[220px]">
              <div className="space-y-4">
                {/* Header */}
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <div className={`w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0 ${s.color}`}>
                      <s.icon size={17} />
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900 text-sm">{s.name}</p>
                      <p className="text-xs text-slate-400 mt-0.5 leading-relaxed">{s.desc}</p>
                    </div>
                  </div>
                  {list.length > 0 && (
                    <span className="text-xs bg-emerald-50 border border-emerald-200/60 text-emerald-600 px-2 py-0.5 rounded-lg flex-shrink-0 font-medium">
                      {list.length}종목
                    </span>
                  )}
                </div>

                {/* Candidates table */}
                {loading ? (
                  <div className="h-20 bg-slate-50 rounded-xl animate-pulse" />
                ) : list.length > 0 ? (
                  <div className="overflow-x-auto max-h-[160px] overflow-y-auto pr-1">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-slate-400 border-b border-slate-100">
                          <th className="text-left pb-1.5 font-medium">종목명</th>
                          <th className="text-left pb-1.5 font-medium">종목코드</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {list.map((c, i) => {
                          const name = (c.name || c['종목명'] || '') as string
                          const code = (c.code || c['종목코드'] || '') as string
                          return (
                            <tr key={i} className="hover:bg-slate-50/80 transition-colors">
                              <td className="py-2 text-slate-700 font-medium">
                                <Link href={`/stocks/${code}`} className="hover:text-blue-600 transition-colors">
                                  {name}
                                </Link>
                              </td>
                              <td className="py-2 text-slate-400 font-mono">
                                <Link href={`/stocks/${code}`} className="hover:text-blue-600 transition-colors">
                                  {code}
                                </Link>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <div className="h-16 flex items-center justify-center rounded-xl bg-slate-50/50 border border-dashed border-slate-200/60">
                    <p className="text-xs text-slate-400">발견된 후보 종목이 없습니다.</p>
                  </div>
                )}
              </div>
              
              <div className="pt-2 flex justify-end">
                <RunButton label={s.label} action={s.action} onComplete={fetchCandidates} />
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
