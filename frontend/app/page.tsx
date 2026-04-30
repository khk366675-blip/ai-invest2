'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { TrendingUp, TrendingDown, Radio, Zap, MessageSquareCode, ArrowRight, PieChart } from 'lucide-react'
import { Decision, Portfolio, Factsheet } from '@/lib/types'
import DecisionCard from '@/components/DecisionCard'

const PIPELINE_STEPS = [
  { href: '/radar',    icon: Radio,             label: 'Radar 스크리너',     desc: '퀀트 필터로 후보 종목 선별' },
  { href: '/pipeline', icon: Zap,               label: 'AI 분석 파이프라인', desc: '재무·수급·뉴스 데이터 수집 및 AI 요약' },
  { href: '/debate',   icon: MessageSquareCode, label: '토론 에이전트',       desc: '멀티 에이전트 토론 후 편입 결정' },
]

const STOCK_COLORS = [
  '#3B82F6','#10B981','#F59E0B','#EF4444','#8B5CF6',
  '#06B6D4','#F97316','#84CC16','#EC4899','#14B8A6',
]

function formatKRW(n: number) {
  if (n >= 100_000_000) return `${(n / 100_000_000).toFixed(1)}억`
  if (n >= 10_000)      return `${Math.round(n / 10_000)}만`
  return n.toLocaleString()
}

export default function Dashboard() {
  const [decisions, setDecisions] = useState<Decision[]>([])
  const [factsheets, setFactsheets] = useState<Factsheet[]>([])
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetch('/api/decisions').then(r => r.json()).catch(() => []),
      fetch('/api/factsheets').then(r => r.json()).catch(() => []),
    ]).then(([dec, fs]) => {
      setDecisions(Array.isArray(dec) ? dec : [])
      setFactsheets(Array.isArray(fs) ? fs : [])
    }).finally(() => setLoading(false))

    const saved = localStorage.getItem('portfolio')
    if (saved) {
      try { setPortfolio(JSON.parse(saved)) } catch {}
    }
  }, [])

  const included = decisions.filter(d => d.decision.include)
  const excluded = decisions.filter(d => !d.decision.include)
  const totalWeight = portfolio?.stocks.reduce((s, x) => s + x.weight, 0) ?? 0

  return (
    <div className="space-y-8">
      {/* Page title */}
      <div>
        <h1 className="text-2xl font-bold text-white">대시보드</h1>
        <p className="text-slate-400 text-sm mt-1">AI 가치투자 파이프라인 현황</p>
      </div>

      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <p className="text-xs text-slate-500 mb-2">분석 종목</p>
          <p className="text-2xl font-bold text-blue-400">
            {factsheets.length}<span className="text-sm font-normal ml-1 text-slate-400">개</span>
          </p>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <p className="text-xs text-slate-500 mb-2">편입 결정</p>
          <p className="text-2xl font-bold text-emerald-400">
            {included.length}<span className="text-sm font-normal ml-1 text-slate-400">개</span>
          </p>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <p className="text-xs text-slate-500 mb-2">제외 결정</p>
          <p className="text-2xl font-bold text-red-400">
            {excluded.length}<span className="text-sm font-normal ml-1 text-slate-400">개</span>
          </p>
        </div>
      </div>

      {/* Portfolio summary */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <PieChart size={16} className="text-emerald-400" />
            <p className="font-semibold text-white text-sm">포트폴리오 현황</p>
          </div>
          <Link href="/portfolio" className="text-xs text-blue-400 hover:text-blue-300">
            관리 →
          </Link>
        </div>

        {!portfolio || portfolio.stocks.length === 0 ? (
          <div className="text-center py-6">
            <p className="text-slate-500 text-sm">등록된 종목이 없습니다.</p>
            <Link href="/portfolio" className="text-xs text-blue-400 hover:text-blue-300 mt-1 inline-block">
              포트폴리오 탭에서 종목을 추가하세요 →
            </Link>
          </div>
        ) : (
          <div className="space-y-3">
            {/* Total value */}
            <div className="flex justify-between text-sm mb-4">
              <span className="text-slate-400">총 금액</span>
              <span className="font-bold text-white">₩{formatKRW(portfolio.totalValue)}</span>
            </div>

            {/* Stock bars */}
            {portfolio.stocks.map((stock, i) => {
              const targetValue = portfolio.totalValue * (stock.weight / 100)
              const color = STOCK_COLORS[i % STOCK_COLORS.length]
              return (
                <div key={stock.id}>
                  <div className="flex items-center justify-between text-xs mb-1">
                    <div className="flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: color }} />
                      <span className="text-white font-medium">{stock.name}</span>
                      {stock.ticker && <span className="text-slate-500">{stock.ticker}</span>}
                    </div>
                    <div className="flex items-center gap-3 text-slate-400">
                      <span>₩{formatKRW(targetValue)}</span>
                      <span className="font-semibold text-white w-10 text-right">{stock.weight}%</span>
                    </div>
                  </div>
                  <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{ width: `${Math.min(stock.weight * 5, 100)}%`, background: color }}
                    />
                  </div>
                </div>
              )
            })}

            {/* Total allocation */}
            <div className="flex justify-between text-xs pt-2 border-t border-slate-800 mt-2">
              <span className="text-slate-500">총 배분</span>
              <span className={totalWeight > 100 ? 'text-amber-400 font-semibold' : 'text-emerald-400 font-semibold'}>
                {totalWeight.toFixed(1)}%
              </span>
            </div>
          </div>
        )}
      </div>

      {/* Pipeline steps */}
      <div>
        <h2 className="text-sm font-medium text-slate-400 uppercase tracking-wider mb-3">파이프라인</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {PIPELINE_STEPS.map((step, i) => (
            <Link key={step.href} href={step.href}
              className="group bg-slate-900 hover:bg-slate-800 border border-slate-800 hover:border-slate-700 rounded-2xl p-5 transition-all flex items-start gap-4">
              <div className="w-9 h-9 rounded-xl bg-blue-500/10 flex items-center justify-center flex-shrink-0 group-hover:bg-blue-500/20 transition-colors">
                <step.icon size={17} className="text-blue-400" />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <p className="text-xs text-slate-500 font-medium">STEP {i + 1}</p>
                  <ArrowRight size={14} className="text-slate-600 group-hover:text-slate-400 transition-colors" />
                </div>
                <p className="font-semibold text-white text-sm mt-0.5">{step.label}</p>
                <p className="text-xs text-slate-400 mt-1">{step.desc}</p>
              </div>
            </Link>
          ))}
        </div>
      </div>

      {/* Recent decisions */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-medium text-slate-400 uppercase tracking-wider">최근 편입 결정</h2>
          <Link href="/debate" className="text-xs text-blue-400 hover:text-blue-300">전체 보기 →</Link>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[1, 2].map(i => <div key={i} className="h-56 bg-slate-900 border border-slate-800 rounded-2xl animate-pulse" />)}
          </div>
        ) : decisions.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center">
            <MessageSquareCode size={32} className="text-slate-700 mx-auto mb-3" />
            <p className="text-slate-400 text-sm">아직 토론 결과가 없습니다.</p>
            <p className="text-slate-600 text-xs mt-1">토론 에이전트 탭에서 분석을 실행해 보세요.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {decisions.slice(0, 4).map((d, i) => <DecisionCard key={i} d={d} />)}
          </div>
        )}
      </div>
    </div>
  )
}
