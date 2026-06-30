'use client'

import { useEffect, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { PriceHistoryData, PriceScenario } from '@/lib/priceScenarioTypes'

interface PriceScenarioOverlay {
  analysis_date?: string | null
  buy_zone_low?: number | null
  buy_zone_high?: number | null
  target_price?: number | null
  stop_loss?: number | null
  entry_price_1?: number | null
  entry_price_2?: number | null
  entry_price_3?: number | null
  target_price_1?: number | null
  target_price_2?: number | null
  target_price_3?: number | null
}

interface PriceHistoryChartProps {
  code: string
  isFocused: boolean
  priceScenario?: PriceScenarioOverlay | PriceScenario | null
  onDataLoaded?: (data: PriceHistoryData | null) => void
}

type Period = '3m' | '6m' | '1y' | '3y'

function formatPrice(price: number | null | undefined): string {
  if (price === null || price === undefined) return '-'
  return `${new Intl.NumberFormat('ko-KR').format(price)}원`
}

function formatVolume(volume: number | null | undefined): string {
  if (volume === null || volume === undefined) return '-'
  if (volume >= 1000000) return `${(volume / 1000000).toFixed(1)}M`
  if (volume >= 1000) return `${(volume / 1000).toFixed(1)}K`
  return volume.toString()
}

function isPositivePrice(price: number | null | undefined): price is number {
  return typeof price === 'number' && Number.isFinite(price) && price > 0
}

export default function PriceHistoryChart({ code, isFocused, priceScenario, onDataLoaded }: PriceHistoryChartProps) {
  const [period, setPeriod] = useState<Period>('1y')
  const [data, setData] = useState<PriceHistoryData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!isFocused) return
    loadPriceHistory()
  }, [code, period, isFocused])

  const loadPriceHistory = async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`/api/prices/history?code=${code}&period=${period}`, { cache: 'no-store' })
      if (res.ok) {
        const result: PriceHistoryData = await res.json()
        setData(result)
        onDataLoaded?.(result)
        if (result.warnings && result.warnings.length > 0 && (!result.series || result.series.length === 0)) {
          setError(result.warnings.join('; '))
        }
      } else {
        const errorData = await res.json().catch(() => ({ detail: '가격 차트 데이터를 불러오지 못했습니다.' }))
        setData(null)
        onDataLoaded?.(null)
        setError(errorData.detail || '가격 차트 데이터를 불러오지 못했습니다.')
      }
    } catch (err) {
      setData(null)
      onDataLoaded?.(null)
      setError('가격 차트 데이터를 불러오지 못했습니다.')
    } finally {
      setLoading(false)
    }
  }

  if (!isFocused) {
    return null
  }

  const periods: Period[] = ['3m', '6m', '1y', '3y']
  const periodLabels: Record<Period, string> = {
    '3m': '3개월',
    '6m': '6개월',
    '1y': '1년',
    '3y': '3년',
  }

  const scenarioPrices = [
    priceScenario?.target_price,
    priceScenario?.stop_loss,
    priceScenario?.buy_zone_low,
    priceScenario?.buy_zone_high,
    priceScenario?.entry_price_1,
    priceScenario?.entry_price_2,
    priceScenario?.entry_price_3,
    priceScenario?.target_price_1,
    priceScenario?.target_price_2,
    priceScenario?.target_price_3,
  ].filter(isPositivePrice)

  const calculateYAxisDomain = (): [number, number] | undefined => {
    if (!data || data.series.length === 0) return undefined

    const allPrices: number[] = []
    data.series.forEach((item) => {
      if (isPositivePrice(item.close)) allPrices.push(item.close)
      if (isPositivePrice(item.ma20)) allPrices.push(item.ma20)
      if (isPositivePrice(item.ma60)) allPrices.push(item.ma60)
      if (isPositivePrice(item.ma120)) allPrices.push(item.ma120)
    })
    allPrices.push(...scenarioPrices)

    if (allPrices.length === 0) return undefined
    const minPrice = Math.min(...allPrices)
    const maxPrice = Math.max(...allPrices)
    return [minPrice * 0.95, maxPrice * 1.05]
  }

  const isAnalysisDateInRange = (): boolean => {
    if (!priceScenario?.analysis_date || !data || data.series.length === 0) return false
    const analysisDate = priceScenario.analysis_date
    const firstDate = data.series[0].date
    const lastDate = data.series[data.series.length - 1].date
    return analysisDate >= firstDate && analysisDate <= lastDate
  }

  const getLatestClose = (): number | null => {
    if (!data || data.series.length === 0) return null
    return data.series[data.series.length - 1].close
  }

  const getBuyZone = (): { low: number; high: number } | null => {
    if (!priceScenario) return null
    const low = priceScenario.buy_zone_low
    const high = priceScenario.buy_zone_high
    if (!isPositivePrice(low) || !isPositivePrice(high)) return null
    return low > high ? { low: high, high: low } : { low, high }
  }

  const yAxisDomain = calculateYAxisDomain()
  const latestClose = getLatestClose()
  const buyZone = getBuyZone()
  const showAnalysisDate = isAnalysisDateInRange()

  const entryLines: Array<{ label: string; value: number }> = [
    { label: '1차 진입', value: priceScenario?.entry_price_1 },
    { label: '2차 진입', value: priceScenario?.entry_price_2 },
    { label: '3차 진입', value: priceScenario?.entry_price_3 },
  ].flatMap((line) => (isPositivePrice(line.value) ? [{ label: line.label, value: line.value }] : []))

  const targetLines: Array<{ label: string; value: number }> = [
    { label: '1차 목표', value: priceScenario?.target_price_1 },
    { label: '2차 목표', value: priceScenario?.target_price_2 },
    { label: '최종 목표', value: priceScenario?.target_price_3 },
  ].flatMap((line) => (isPositivePrice(line.value) ? [{ label: line.label, value: line.value }] : []))

  return (
    <div className="mt-6 rounded-lg border border-gray-200 bg-white p-6">
      <div className="mb-4">
        <h2 className="mb-1 text-lg font-semibold text-gray-900">가격 차트</h2>
        <p className="text-sm text-gray-600">집중 검토 종목의 가격 흐름과 이동평균선을 확인합니다.</p>
      </div>

      <div className="mb-4 flex gap-2">
        {periods.map((p) => (
          <button
            key={p}
            onClick={() => setPeriod(p)}
            className={`rounded-md px-3 py-1 text-sm transition-colors ${
              period === p ? 'bg-blue-600 text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
            }`}
          >
            {periodLabels[p]}
          </button>
        ))}
      </div>

      {loading && <div className="py-8 text-center text-gray-600">차트 데이터 로딩 중...</div>}

      {!loading && error && <div className="rounded-md bg-red-50 p-4 text-sm text-red-800">{error}</div>}

      {!loading && !error && data && data.series.length === 0 && (
        <div className="py-8 text-center text-gray-600">가격 히스토리 데이터가 없습니다.</div>
      )}

      {!loading && !error && data && data.series.length > 0 && (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md bg-gray-50 px-3 py-2 text-xs">
            <div className="flex items-center gap-1.5">
              <span className="text-gray-600">최근 종가</span>
              <span className="font-semibold text-gray-900">{formatPrice(data.series[data.series.length - 1]?.close)}</span>
            </div>
            <span className="text-gray-300">·</span>
            <div className="flex items-center gap-1.5">
              <span className="text-gray-600">MA20</span>
              <span className="font-semibold text-gray-900">{formatPrice(data.indicators.ma20)}</span>
            </div>
            <span className="text-gray-300">·</span>
            <div className="flex items-center gap-1.5">
              <span className="text-gray-600">MA60</span>
              <span className="font-semibold text-gray-900">{formatPrice(data.indicators.ma60)}</span>
            </div>
            <span className="text-gray-300">·</span>
            <div className="flex items-center gap-1.5">
              <span className="text-gray-600">MA120</span>
              <span className="font-semibold text-gray-900">{formatPrice(data.indicators.ma120)}</span>
            </div>
          </div>

          <div className="mb-3 flex items-center gap-2 text-xs text-gray-600">
            <span>데이터 출처:</span>
            <span className="inline-flex items-center rounded-md bg-blue-50 px-2 py-1 font-medium text-blue-700">
              {data.source.toUpperCase()}
            </span>
            <span>·</span>
            <span>기준일 {data.as_of}</span>
          </div>

          <ResponsiveContainer width="100%" height={500} className="h-[400px] md:h-[500px]">
            <ComposedChart data={data.series} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
              <XAxis
                dataKey="date"
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => {
                  const date = new Date(value)
                  return `${date.getMonth() + 1}/${date.getDate()}`
                }}
              />
              <YAxis
                yAxisId="price"
                domain={yAxisDomain || ['auto', 'auto']}
                tick={{ fontSize: 12 }}
                tickFormatter={(value) => {
                  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`
                  if (value >= 1000) return `${(value / 1000).toFixed(0)}K`
                  return value.toString()
                }}
              />
              <YAxis yAxisId="volume" orientation="right" tick={false} tickFormatter={(value) => formatVolume(value)} />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'white',
                  border: '1px solid #e5e7eb',
                  borderRadius: '6px',
                  fontSize: '12px',
                }}
                formatter={(value: any, label: string) => {
                  if (label === '거래량') return [formatVolume(value), label]
                  return [formatPrice(value), label]
                }}
                labelFormatter={(label) => `날짜: ${label}`}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />

              {buyZone && (
                <ReferenceArea
                  yAxisId="price"
                  y1={buyZone.low}
                  y2={buyZone.high}
                  fill="#10b981"
                  fillOpacity={0.05}
                  stroke="#10b981"
                  strokeOpacity={0.2}
                />
              )}

              {entryLines.map((line) => (
                <ReferenceLine
                  key={line.label}
                  yAxisId="price"
                  y={line.value}
                  stroke="#2563eb"
                  strokeWidth={1}
                  strokeDasharray="2 5"
                />
              ))}

              {targetLines.map((line) => (
                <ReferenceLine
                  key={line.label}
                  yAxisId="price"
                  y={line.value}
                  stroke="#059669"
                  strokeWidth={1}
                  strokeDasharray="6 4"
                />
              ))}

              {isPositivePrice(priceScenario?.target_price) && (
                <ReferenceLine
                  yAxisId="price"
                  y={priceScenario?.target_price}
                  stroke="#10b981"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
              )}

              {isPositivePrice(priceScenario?.stop_loss) && (
                <ReferenceLine
                  yAxisId="price"
                  y={priceScenario?.stop_loss}
                  stroke="#ef4444"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                />
              )}

              {latestClose != null && (
                <ReferenceLine yAxisId="price" y={latestClose} stroke="#6b7280" strokeWidth={1} strokeDasharray="5 5" />
              )}

              {showAnalysisDate && priceScenario?.analysis_date && (
                <ReferenceLine
                  yAxisId="price"
                  x={priceScenario.analysis_date}
                  stroke="#8b5cf6"
                  strokeWidth={1.5}
                  strokeDasharray="3 3"
                />
              )}

              <Line yAxisId="price" type="monotone" dataKey="close" stroke="#3b82f6" strokeWidth={2.5} dot={false} name="종가" />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="ma20"
                stroke="#10b981"
                strokeWidth={1.5}
                dot={false}
                name="MA20"
                strokeDasharray="5 5"
              />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="ma60"
                stroke="#f59e0b"
                strokeWidth={1.5}
                dot={false}
                name="MA60"
                strokeDasharray="5 5"
              />
              <Line
                yAxisId="price"
                type="monotone"
                dataKey="ma120"
                stroke="#ef4444"
                strokeWidth={1.5}
                dot={false}
                name="MA120"
                strokeDasharray="5 5"
              />
              <Bar yAxisId="volume" dataKey="volume" fill="#93c5fd" opacity={0.15} name="거래량" />
            </ComposedChart>
          </ResponsiveContainer>

          {priceScenario && (
            <div className="mt-3 space-y-2">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-gray-700">
                {buyZone && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-3 w-3 flex-shrink-0 rounded border border-green-300 bg-green-100" />
                    <span className="font-medium">매수 관심구간</span>
                    <span className="text-gray-900">
                      {formatPrice(buyZone.low)} ~ {formatPrice(buyZone.high)}
                    </span>
                  </div>
                )}
                {entryLines.length > 0 && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-0.5 w-3 flex-shrink-0 border-t-2 border-dashed border-blue-600" />
                    <span className="font-medium">분할 진입</span>
                    <span className="text-gray-900">{entryLines.map((line) => formatPrice(line.value)).join(' / ')}</span>
                  </div>
                )}
                {targetLines.length > 0 && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-0.5 w-3 flex-shrink-0 border-t-2 border-dashed border-green-600" />
                    <span className="font-medium">목표가</span>
                    <span className="text-gray-900">{targetLines.map((line) => formatPrice(line.value)).join(' / ')}</span>
                  </div>
                )}
                {isPositivePrice(priceScenario.target_price) && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-0.5 w-3 flex-shrink-0 border-t-2 border-dashed border-green-600 bg-green-600" />
                    <span className="font-medium">대표 목표가</span>
                    <span className="text-gray-900">{formatPrice(priceScenario.target_price)}</span>
                  </div>
                )}
                {isPositivePrice(priceScenario.stop_loss) && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-0.5 w-3 flex-shrink-0 border-t-2 border-dashed border-red-600 bg-red-600" />
                    <span className="font-medium">손절가</span>
                    <span className="text-gray-900">{formatPrice(priceScenario.stop_loss)}</span>
                  </div>
                )}
                {latestClose != null && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-0.5 w-3 flex-shrink-0 border-t-2 border-dashed border-gray-600 bg-gray-600" />
                    <span className="font-medium">최근 종가</span>
                    <span className="text-gray-900">{formatPrice(latestClose)}</span>
                  </div>
                )}
                {showAnalysisDate && priceScenario.analysis_date && (
                  <div className="flex items-center gap-1.5">
                    <div className="h-3 w-0.5 flex-shrink-0 border-l-2 border-dashed border-purple-600 bg-purple-600" />
                    <span className="font-medium">분석일</span>
                    <span className="text-gray-900">{priceScenario.analysis_date}</span>
                  </div>
                )}
              </div>
            </div>
          )}

          {!priceScenario && (
            <div className="mt-4 rounded-md bg-blue-50 p-3 text-sm text-blue-800">
              가격 시나리오를 저장하면 차트에 매수 관심구간, 목표가, 손절가가 표시됩니다.
            </div>
          )}
        </>
      )}
    </div>
  )
}
