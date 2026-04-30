'use client'
import { useEffect, useState } from 'react'
import { Zap, Database, FileText, TrendingUp, Globe } from 'lucide-react'
import RunButton from '@/components/RunButton'
import { Candidate } from '@/lib/types'

const COLLECTORS = [
  { icon: TrendingUp, label: '주가·수급', desc: 'pykrx: OHLCV, 외인/기관/개인, 52주 고저' },
  { icon: FileText,   label: '재무제표',  desc: 'OpenDartReader: TTM 매출/영업익/OCF, ICR' },
  { icon: Globe,      label: '공시·뉴스', desc: 'DART 공시 목록 + Naver RSS 뉴스' },
  { icon: Database,   label: 'AI 요약',   desc: 'Claude Haiku: 감성 분석, 리스크 태그' },
]

export default function PipelinePage() {
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [stock, setStock] = useState('')
  const [loading, setLoading] = useState(true)
  const [result, setResult] = useState<string>('')

  useEffect(() => {
    fetch('/api/candidates')
      .then(r => r.json())
      .then((d: Record<string, Candidate[]>) => {
        const all = Object.values(d).flat()
        const unique = Array.from(new Map(all.map(c => [c.종목명, c])).values())
        setCandidates(unique)
      })
      .catch(() => setCandidates([]))
      .finally(() => setLoading(false))
  }, [])

  return (
    <div className="space-y-8">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <Zap size={20} className="text-amber-400" />
          <h1 className="text-2xl font-bold text-white">AI 분석 파이프라인</h1>
        </div>
        <p className="text-slate-400 text-sm">Radar 후보 종목의 데이터를 수집하고 AI 요약·감성 분석을 수행합니다.</p>
      </div>

      {/* Collectors info */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {COLLECTORS.map(c => (
          <div key={c.label} className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
            <c.icon size={16} className="text-amber-400 mb-2" />
            <p className="text-sm font-medium text-white">{c.label}</p>
            <p className="text-xs text-slate-500 mt-1 leading-relaxed">{c.desc}</p>
          </div>
        ))}
      </div>

      {/* Run all */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div>
            <p className="font-semibold text-white">전체 파이프라인 실행</p>
            <p className="text-sm text-slate-400 mt-1">
              오늘의후보_*.csv 내 모든 종목을 병렬로 수집·분석·Obsidian 저장합니다.
            </p>
          </div>
          <RunButton
            label="파이프라인 실행"
            action="pipeline"
            onComplete={(d: unknown) => setResult((d as { message?: string }).message ?? '')}
          />
        </div>
        {result && (
          <div className="mt-4 p-3 bg-slate-800 rounded-xl">
            <pre className="text-xs text-emerald-400 whitespace-pre-wrap">{result}</pre>
          </div>
        )}
      </div>

      {/* Run single */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-4">
        <p className="font-semibold text-white">단일 종목 실행</p>
        <div className="flex gap-3 flex-wrap">
          <input
            value={stock}
            onChange={e => setStock(e.target.value)}
            placeholder="종목명 (예: 삼성전자)"
            className="bg-slate-800 border border-slate-700 focus:border-blue-500 rounded-xl px-4 py-2 text-sm text-white placeholder-slate-500 focus:outline-none flex-1 min-w-48"
          />
          <RunButton
            label="단일 실행"
            action="pipeline_single"
            payload={{ stock }}
          />
        </div>

        {/* Candidate list shortcuts */}
        {!loading && candidates.length > 0 && (
          <div>
            <p className="text-xs text-slate-500 mb-2">Radar 후보 종목에서 선택</p>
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
    </div>
  )
}
