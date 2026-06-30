'use client'
import { useState, useEffect, useCallback } from 'react'
import Link from 'next/link'
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts'
import { Plus, Trash2, AlertTriangle, RefreshCw, TrendingUp, TrendingDown } from 'lucide-react'
import { Portfolio, PortfolioStock } from '@/lib/types'

const COLORS = [
  '#3B82F6','#10B981','#F59E0B','#EF4444','#8B5CF6',
  '#06B6D4','#F97316','#84CC16','#EC4899','#14B8A6',
]

const DEFAULT: Portfolio = { totalValue: 50_000_000, stocks: [] }

function formatKRW(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}백만`
  if (n >= 10_000)    return `${Math.round(n / 10_000)}만`
  return n.toLocaleString()
}

function formatPrice(n: number) {
  return n.toLocaleString() + '원'
}

function daysHeld(entryDate: string) {
  return Math.floor((Date.now() - new Date(entryDate).getTime()) / 86_400_000)
}

function todayStr() {
  return new Date().toISOString().slice(0, 10)
}

export default function PortfolioManager() {
  const [portfolio, setPortfolio]       = useState<Portfolio>(DEFAULT)
  const [newName, setNewName]           = useState('')
  const [newTicker, setNewTicker]       = useState('')
  const [newWeight, setNewWeight]       = useState(5)
  const [newEntryPrice, setNewEntryPrice] = useState('')
  const [mounted, setMounted]           = useState(false)
  const [prices, setPrices]             = useState<Record<string, number>>({})
  const [pricesLoading, setPricesLoading] = useState(false)

  useEffect(() => {
    const saved = localStorage.getItem('portfolio')
    if (saved) {
      try { setPortfolio(JSON.parse(saved)) } catch {}
    }
    setMounted(true)
  }, [])

  const save = useCallback((p: Portfolio) => {
    setPortfolio(p)
    localStorage.setItem('portfolio', JSON.stringify(p))
  }, [])

  const fetchPrices = useCallback(async (stocks: PortfolioStock[]) => {
    const tickers = stocks.map(s => s.ticker).filter(Boolean).join(',')
    if (!tickers) return
    setPricesLoading(true)
    try {
      const res = await fetch(`/api/prices?tickers=${encodeURIComponent(tickers)}`)
      if (res.ok) setPrices(await res.json())
    } catch {}
    finally { setPricesLoading(false) }
  }, [])

  useEffect(() => {
    if (mounted) fetchPrices(portfolio.stocks)
  }, [mounted, fetchPrices]) // eslint-disable-line react-hooks/exhaustive-deps

  const totalWeight   = portfolio.stocks.reduce((s, x) => s + x.weight, 0)
  const overAllocated = totalWeight > 100

  const addStock = () => {
    if (!newName.trim()) return
    const stock: PortfolioStock = {
      id:         Date.now().toString(),
      name:       newName.trim(),
      ticker:     newTicker.trim(),
      weight:     newWeight,
      entryPrice: newEntryPrice ? Number(newEntryPrice.replace(/,/g, '')) : undefined,
      entryDate:  newEntryPrice ? todayStr() : undefined,
    }
    const next = { ...portfolio, stocks: [...portfolio.stocks, stock] }
    save(next)
    fetchPrices(next.stocks)
    setNewName(''); setNewTicker(''); setNewWeight(5); setNewEntryPrice('')
  }

  const removeStock = (id: string) => {
    const next = { ...portfolio, stocks: portfolio.stocks.filter(s => s.id !== id) }
    save(next)
  }

  const updateWeight = (id: string, w: number) =>
    save({ ...portfolio, stocks: portfolio.stocks.map(s => s.id === id ? { ...s, weight: w } : s) })

  const pieData = portfolio.stocks
    .filter(s => s.weight > 0)
    .map(s => ({ name: s.name, value: s.weight }))
  const cashWeight = Math.max(0, 100 - totalWeight)
  if (cashWeight > 0) pieData.push({ name: '현금', value: cashWeight })

  // 포트폴리오 가중평균 수익률
  const trackedStocks = portfolio.stocks.filter(
    s => s.entryPrice && s.ticker && prices[s.ticker]
  )
  const portfolioReturn = trackedStocks.length > 0
    ? trackedStocks.reduce((sum, s) => {
        const ret = (prices[s.ticker]! - s.entryPrice!) / s.entryPrice! * 100
        return sum + ret * (s.weight / totalWeight)
      }, 0)
    : null

  if (!mounted) return (
    <div className="animate-pulse space-y-4">
      <div className="h-10 bg-slate-200 rounded-xl w-48" />
      <div className="h-64 bg-slate-200 rounded-2xl" />
    </div>
  )

  return (
    <div className="space-y-6">
      {/* Total value + portfolio return */}
      <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div className="flex-1">
            <p className="text-xs text-slate-400 uppercase tracking-wider mb-2 font-medium">총 포트폴리오 금액</p>
            <div className="flex items-center gap-3">
              <span className="text-slate-400 text-sm font-semibold">₩</span>
              <input
                type="number"
                value={portfolio.totalValue}
                onChange={e => save({ ...portfolio, totalValue: Number(e.target.value) })}
                className="bg-transparent text-2xl font-bold text-slate-900 focus:outline-none w-full"
              />
            </div>
          </div>
          {portfolioReturn !== null && (
            <div className="text-right">
              <p className="text-xs text-slate-400 mb-1 font-medium">포트폴리오 수익률</p>
              <p className={`text-2xl font-bold ${portfolioReturn >= 0 ? 'text-emerald-600' : 'text-rose-600'}`}>
                {portfolioReturn >= 0 ? '+' : ''}{portfolioReturn.toFixed(2)}%
              </p>
              <p className={`text-xs mt-0.5 ${portfolioReturn >= 0 ? 'text-emerald-500' : 'text-rose-500'}`}>
                {portfolioReturn >= 0 ? '+' : ''}₩{formatKRW(portfolio.totalValue * portfolioReturn / 100)}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Allocation chart */}
        <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs">
          <p className="text-sm font-semibold text-slate-800 mb-4">비중 배분</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={pieData} cx="50%" cy="50%" innerRadius={55} outerRadius={88}
                  paddingAngle={2} dataKey="value">
                  {pieData.map((_, i) => (
                    <Cell key={i} fill={i === pieData.length - 1 && cashWeight > 0 ? '#E2E8F0' : COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 12, boxShadow: '0 1px 3px 0 rgba(0,0,0,0.05)' }}
                  formatter={(v: number) => [`${v.toFixed(1)}%`, '']}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {pieData.map((d, i) => (
              <div key={i} className="flex items-center gap-1.5 text-xs text-slate-500 font-medium">
                <span className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                  style={{ background: i === pieData.length - 1 && cashWeight > 0 ? '#E2E8F0' : COLORS[i % COLORS.length] }} />
                {d.name} {d.value.toFixed(1)}%
              </div>
            ))}
          </div>
        </div>

        {/* Add stock form */}
        <div className="bg-white border border-slate-200/80 rounded-2xl p-5 flex flex-col gap-4 shadow-xs">
          <p className="text-sm font-semibold text-slate-800">종목 추가</p>
          <input
            value={newName} onChange={e => setNewName(e.target.value)}
            placeholder="종목명 (예: 삼성전자)"
            className="bg-slate-50 border border-slate-200 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none transition-all"
          />
          <input
            value={newTicker} onChange={e => setNewTicker(e.target.value)}
            placeholder="종목코드 (예: 005930)"
            className="bg-slate-50 border border-slate-200 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none transition-all"
          />
          <input
            value={newEntryPrice} onChange={e => setNewEntryPrice(e.target.value)}
            placeholder="편입 현재가 (원, 선택)"
            type="number"
            className="bg-slate-50 border border-slate-200 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-slate-800 placeholder-slate-400 focus:outline-none transition-all"
          />
          <div>
            <div className="flex justify-between text-xs text-slate-500 mb-2 font-medium">
              <span>비중</span>
              <span className="font-semibold text-slate-800">{newWeight}%</span>
            </div>
            <input type="range" min={0.5} max={20} step={0.5} value={newWeight}
              onChange={e => setNewWeight(Number(e.target.value))}
              className="w-full accent-blue-500" />
          </div>
          <button onClick={addStock} disabled={!newName.trim()}
            className="flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 rounded-xl py-2.5 text-sm font-semibold text-white transition-all shadow-md shadow-blue-600/10">
            <Plus size={15} /> 추가
          </button>
        </div>
      </div>

      {/* Stock list */}
      {portfolio.stocks.length > 0 && (
        <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-xs">
          <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-800">보유 종목 현황</span>
            <div className="flex items-center gap-3">
              {overAllocated && (
                <div className="flex items-center gap-1.5 text-xs text-rose-600 bg-rose-50 border border-rose-100 px-2 py-0.5 rounded-lg font-medium animate-pulse">
                  <AlertTriangle size={12} /> 비중 합이 100%를 초과했습니다 ({totalWeight}%)
                </div>
              )}
              <button onClick={() => fetchPrices(portfolio.stocks)} disabled={pricesLoading}
                className="text-xs text-blue-600 hover:text-blue-500 flex items-center gap-1 font-semibold disabled:opacity-50 transition-colors">
                <RefreshCw size={12} className={pricesLoading ? 'animate-spin' : ''} /> 시세 갱신
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="text-xs text-slate-400 bg-slate-50/50 border-b border-slate-100 font-medium">
                <tr>
                  <th className="px-5 py-3 font-semibold">종목명</th>
                  <th className="px-5 py-3 font-semibold">종목코드</th>
                  <th className="px-5 py-3 font-semibold text-right">목표 비중</th>
                  <th className="px-5 py-3 font-semibold text-right">매수 단가</th>
                  <th className="px-5 py-3 font-semibold text-right">현재가</th>
                  <th className="px-5 py-3 font-semibold text-right">평가 손익</th>
                  <th className="px-5 py-3 font-semibold">편입일</th>
                  <th className="px-5 py-3 text-center font-semibold">작업</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-slate-700">
                {portfolio.stocks.map(s => {
                  const currentPrice = s.ticker ? prices[s.ticker] : undefined
                  const hasReturn    = s.entryPrice && currentPrice
                  const gainPct      = hasReturn ? (currentPrice! - s.entryPrice!) / s.entryPrice! * 100 : null
                  const days         = s.entryDate ? daysHeld(s.entryDate) : null

                  return (
                    <tr key={s.id} className="hover:bg-slate-50/40 transition-colors">
                      <td className="px-5 py-3.5 font-medium text-slate-900">
                        <Link href={`/stocks/${s.ticker}`} className="hover:text-blue-600 transition-colors">
                          {s.name}
                        </Link>
                      </td>
                      <td className="px-5 py-3.5 text-slate-400 font-mono">
                        <Link href={`/stocks/${s.ticker}`} className="hover:text-blue-600 transition-colors">
                          {s.ticker || '-'}
                        </Link>
                      </td>
                      <td className="px-5 py-3.5 text-right font-medium">
                        <div className="flex items-center justify-end gap-2">
                          <input type="number" value={s.weight} step={0.5} min={0.5} max={100}
                            onChange={e => updateWeight(s.id, Number(e.target.value))}
                            className="w-12 bg-transparent text-right font-semibold text-slate-800 focus:outline-none focus:border-b focus:border-blue-500" />
                          <span className="text-slate-400 text-xs">%</span>
                        </div>
                      </td>
                      <td className="px-5 py-3.5 text-right text-slate-500 font-mono">
                        {s.entryPrice ? formatPrice(s.entryPrice) : '-'}
                      </td>
                      <td className="px-5 py-3.5 text-right text-slate-800 font-mono font-medium">
                        {currentPrice ? formatPrice(currentPrice) : '-'}
                      </td>
                      <td className="px-5 py-3.5 text-right font-mono font-semibold">
                        {gainPct !== null ? (
                          <span className={gainPct >= 0 ? 'text-emerald-600' : 'text-rose-600'}>
                            {gainPct >= 0 ? '+' : ''}{gainPct.toFixed(1)}%
                          </span>
                        ) : '-'}
                      </td>
                      <td className="px-5 py-3.5 text-slate-400 text-xs font-mono">
                        {s.entryDate ? (
                          <div title={s.entryDate}>
                            {s.entryDate.slice(2)}
                            {days !== null && <span className="text-[10px] bg-slate-100 text-slate-500 px-1 rounded-sm ml-1">{days}일차</span>}
                          </div>
                        ) : '-'}
                      </td>
                      <td className="px-5 py-3.5 text-center">
                        <button onClick={() => removeStock(s.id)}
                          className="text-rose-600 hover:text-rose-500 hover:bg-rose-50 p-1.5 rounded-lg transition-colors"
                          title="삭제">
                          <Trash2 size={14} />
                        </button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
