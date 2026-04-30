'use client'
import { useState, useEffect, useCallback } from 'react'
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
      <div className="h-10 bg-slate-800 rounded-xl w-48" />
      <div className="h-64 bg-slate-800 rounded-2xl" />
    </div>
  )

  return (
    <div className="space-y-6">
      {/* Total value + portfolio return */}
      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <div className="flex items-start justify-between flex-wrap gap-4">
          <div className="flex-1">
            <p className="text-xs text-slate-500 uppercase tracking-wider mb-2">총 포트폴리오 금액</p>
            <div className="flex items-center gap-3">
              <span className="text-slate-400 text-sm">₩</span>
              <input
                type="number"
                value={portfolio.totalValue}
                onChange={e => save({ ...portfolio, totalValue: Number(e.target.value) })}
                className="bg-transparent text-2xl font-bold text-white focus:outline-none w-full"
              />
            </div>
          </div>
          {portfolioReturn !== null && (
            <div className="text-right">
              <p className="text-xs text-slate-500 mb-1">포트폴리오 수익률</p>
              <p className={`text-2xl font-bold ${portfolioReturn >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                {portfolioReturn >= 0 ? '+' : ''}{portfolioReturn.toFixed(2)}%
              </p>
              <p className={`text-xs mt-0.5 ${portfolioReturn >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>
                {portfolioReturn >= 0 ? '+' : ''}₩{formatKRW(portfolio.totalValue * portfolioReturn / 100)}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {/* Allocation chart */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <p className="text-sm font-medium text-white mb-4">비중 배분</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={pieData} cx="50%" cy="50%" innerRadius={55} outerRadius={88}
                  paddingAngle={2} dataKey="value">
                  {pieData.map((_, i) => (
                    <Cell key={i} fill={i === pieData.length - 1 && cashWeight > 0 ? '#1e293b' : COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 8, fontSize: 12 }}
                  formatter={(v: number) => [`${v.toFixed(1)}%`, '']}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            {pieData.map((d, i) => (
              <div key={i} className="flex items-center gap-1.5 text-xs text-slate-400">
                <span className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                  style={{ background: i === pieData.length - 1 && cashWeight > 0 ? '#1e293b' : COLORS[i % COLORS.length] }} />
                {d.name} {d.value.toFixed(1)}%
              </div>
            ))}
          </div>
        </div>

        {/* Add stock form */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col gap-4">
          <p className="text-sm font-medium text-white">종목 추가</p>
          <input
            value={newName} onChange={e => setNewName(e.target.value)}
            placeholder="종목명 (예: 삼성전자)"
            className="bg-slate-800 border border-slate-700 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none"
          />
          <input
            value={newTicker} onChange={e => setNewTicker(e.target.value)}
            placeholder="종목코드 (예: 005930)"
            className="bg-slate-800 border border-slate-700 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none"
          />
          <input
            value={newEntryPrice} onChange={e => setNewEntryPrice(e.target.value)}
            placeholder="편입 현재가 (원, 선택)"
            type="number"
            className="bg-slate-800 border border-slate-700 focus:border-blue-500 rounded-xl px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none"
          />
          <div>
            <div className="flex justify-between text-xs text-slate-400 mb-2">
              <span>비중</span>
              <span className="font-medium text-white">{newWeight}%</span>
            </div>
            <input type="range" min={0.5} max={20} step={0.5} value={newWeight}
              onChange={e => setNewWeight(Number(e.target.value))}
              className="w-full accent-blue-500" />
          </div>
          <button onClick={addStock} disabled={!newName.trim()}
            className="flex items-center justify-center gap-2 bg-blue-600 hover:bg-blue-500 disabled:opacity-40 rounded-xl py-2.5 text-sm font-medium text-white transition-colors">
            <Plus size={15} /> 추가
          </button>
        </div>
      </div>

      {/* Stock list */}
      {portfolio.stocks.length > 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
          <div className="flex items-center justify-between px-5 py-3 border-b border-slate-800">
            <p className="text-sm font-medium text-white">보유 종목 ({portfolio.stocks.length})</p>
            <div className="flex items-center gap-3">
              {overAllocated && (
                <span className="flex items-center gap-1.5 text-xs text-amber-400 bg-amber-500/10 border border-amber-500/20 px-2.5 py-1 rounded-lg">
                  <AlertTriangle size={11} /> 총 {totalWeight.toFixed(1)}% — 초과
                </span>
              )}
              <button
                onClick={() => fetchPrices(portfolio.stocks)}
                disabled={pricesLoading}
                className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-white transition-colors disabled:opacity-40"
              >
                <RefreshCw size={12} className={pricesLoading ? 'animate-spin' : ''} />
                현재가 갱신
              </button>
            </div>
          </div>

          <div className="divide-y divide-slate-800">
            {portfolio.stocks.map((stock, i) => {
              const targetValue  = portfolio.totalValue * (stock.weight / 100)
              const currentPrice = stock.ticker ? prices[stock.ticker] : undefined
              const hasReturn    = stock.entryPrice && currentPrice
              const returnPct    = hasReturn
                ? (currentPrice - stock.entryPrice!) / stock.entryPrice! * 100
                : null
              const pnlKRW       = hasReturn && returnPct !== null
                ? targetValue * returnPct / 100
                : null
              const days         = stock.entryDate ? daysHeld(stock.entryDate) : null

              return (
                <div key={stock.id} className="px-5 py-4">
                  {/* Row 1: name + value/weight */}
                  <div className="flex items-center justify-between mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                        style={{ background: COLORS[i % COLORS.length] }} />
                      <span className="font-medium text-white text-sm">{stock.name}</span>
                      {stock.ticker && <span className="text-xs text-slate-500">{stock.ticker}</span>}
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-xs text-slate-400">₩{formatKRW(targetValue)}</span>
                      <span className="text-sm font-semibold text-white w-10 text-right">{stock.weight}%</span>
                      <button onClick={() => removeStock(stock.id)}
                        className="text-slate-600 hover:text-red-400 transition-colors p-1">
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>

                  {/* Row 2: return info */}
                  {stock.entryPrice && (
                    <div className="flex items-center gap-3 mb-2 flex-wrap">
                      <span className="text-xs text-slate-500">
                        편입가 {formatPrice(stock.entryPrice)}
                      </span>
                      {currentPrice ? (
                        <>
                          <span className="text-xs text-slate-600">→</span>
                          <span className="text-xs text-slate-300">
                            현재 {formatPrice(currentPrice)}
                          </span>
                          {returnPct !== null && (
                            <span className={`flex items-center gap-0.5 text-xs font-semibold px-2 py-0.5 rounded-md ${
                              returnPct >= 0
                                ? 'text-emerald-400 bg-emerald-500/10'
                                : 'text-red-400 bg-red-500/10'
                            }`}>
                              {returnPct >= 0
                                ? <TrendingUp size={10} />
                                : <TrendingDown size={10} />}
                              {returnPct >= 0 ? '+' : ''}{returnPct.toFixed(2)}%
                            </span>
                          )}
                          {pnlKRW !== null && (
                            <span className={`text-xs ${pnlKRW >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>
                              ({pnlKRW >= 0 ? '+' : ''}₩{formatKRW(pnlKRW)})
                            </span>
                          )}
                          {days !== null && (
                            <span className="text-xs text-slate-600">
                              {days === 0 ? '오늘 편입' : `${days}일 보유`}
                            </span>
                          )}
                        </>
                      ) : pricesLoading ? (
                        <span className="text-xs text-slate-600">조회 중...</span>
                      ) : (
                        <span className="text-xs text-slate-600">현재가 없음</span>
                      )}
                    </div>
                  )}

                  <input type="range" min={0.5} max={20} step={0.5} value={stock.weight}
                    onChange={e => updateWeight(stock.id, Number(e.target.value))}
                    className="w-full accent-blue-500" />
                </div>
              )
            })}
          </div>

          <div className="px-5 py-3 bg-slate-800/50 border-t border-slate-800 flex justify-between text-sm">
            <span className="text-slate-400">투자 배분</span>
            <span className={`font-semibold ${overAllocated ? 'text-amber-400' : 'text-emerald-400'}`}>
              {totalWeight.toFixed(1)}% / 100%
            </span>
          </div>
        </div>
      )}
    </div>
  )
}
