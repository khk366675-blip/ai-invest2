'use client'

import type { PriceScenario } from '@/lib/priceScenarioTypes'

interface PriceScenarioSummaryProps {
  scenario: PriceScenario
  currentPrice?: number | null
  priceSource?: string | null
  priceError?: string | null
  loadingPrice?: boolean
  isDraft?: boolean
}

function formatPrice(price: number | null | undefined): string {
  if (price === null || price === undefined) return '-'
  return `${new Intl.NumberFormat('ko-KR').format(price)}원`
}

function formatPercentage(value: number): string {
  const sign = value >= 0 ? '+' : ''
  return `${sign}${value.toFixed(1)}%`
}

function calculateUpside(basePrice: number, targetPrice: number): number {
  return ((targetPrice - basePrice) / basePrice) * 100
}

function calculateDownside(basePrice: number, stopLoss: number): number {
  return ((stopLoss - basePrice) / basePrice) * 100
}

function calculateRiskReward(entry: number | null | undefined, target: number | null | undefined, stop: number | null | undefined) {
  if (!entry || !target || !stop || entry <= 0 || stop >= entry) return null
  const rewardPct = ((target - entry) / entry) * 100
  const riskPct = ((entry - stop) / entry) * 100
  if (riskPct <= 0) return null
  return {
    rewardPct,
    riskPct,
    ratio: rewardPct / riskPct,
  }
}

function getRiskRewardLabel(ratio: number): { label: string; className: string } {
  if (ratio >= 3) return { label: '우수', className: 'bg-green-100 text-green-800' }
  if (ratio >= 2) return { label: '양호', className: 'bg-blue-100 text-blue-800' }
  return { label: '확인 필요', className: 'bg-orange-100 text-orange-800' }
}

function getBuyZonePosition(
  currentPrice: number,
  buyZoneLow: number | null,
  buyZoneHigh: number | null,
): { label: string; color: string } {
  if (buyZoneLow === null && buyZoneHigh === null) {
    return { label: '관심가 미설정', color: 'gray' }
  }

  // PRICE-SCENARIO-FIX-001: if current price is below the entire buy zone, the buy zone
  // is above current price (meaning the "관심가" is actually a breakout/confirmation level,
  // not a general entry). Surface this as a distinct status so users don't see "관심가 상단 위".
  if (buyZoneLow !== null && currentPrice < buyZoneLow) {
    return { label: '현재가가 관심가 아래 — 추가 하락 리스크 확인 필요', color: 'blue' }
  }

  if (buyZoneHigh !== null && currentPrice > buyZoneHigh) {
    return { label: '현재가가 관심가 위 — 진입가 재검토 필요', color: 'orange' }
  }

  if (
    (buyZoneLow === null || currentPrice >= buyZoneLow) &&
    (buyZoneHigh === null || currentPrice <= buyZoneHigh)
  ) {
    return { label: '매수 관심구간 내', color: 'green' }
  }

  return { label: '관심가 미설정', color: 'gray' }
}

export default function PriceScenarioSummary({
  scenario,
  currentPrice,
  priceSource,
  priceError,
  loadingPrice,
  isDraft = false,
}: PriceScenarioSummaryProps) {
  const hasCurrentPrice = currentPrice !== null && currentPrice !== undefined && !priceError
  const targetPrice = scenario.target_price
  const stopLoss = scenario.stop_loss

  let upside: number | null = null
  let downside: number | null = null
  let buyZonePosition: { label: string; color: string } | null = null
  let entryAboveCurrent = false

  if (hasCurrentPrice && currentPrice) {
    if (targetPrice !== null) {
      upside = calculateUpside(currentPrice, targetPrice)
    }
    if (stopLoss !== null) {
      downside = calculateDownside(currentPrice, stopLoss)
    }
    buyZonePosition = getBuyZonePosition(currentPrice, scenario.buy_zone_low, scenario.buy_zone_high)
    // PRICE-SCENARIO-FIX-001: detect entries above current price (logical contradiction)
    entryAboveCurrent =
      (scenario.buy_zone_low !== null && scenario.buy_zone_low > currentPrice) ||
      (scenario.buy_zone_high !== null && scenario.buy_zone_high > currentPrice)
  }

  const rrRows = [
    {
      label: '1차',
      entry: scenario.entry_price_1,
      target: scenario.target_price_1 || scenario.target_price,
    },
    {
      label: '2차',
      entry: scenario.entry_price_2,
      target: scenario.target_price_2 || scenario.target_price,
    },
    {
      label: '3차',
      entry: scenario.entry_price_3,
      target: scenario.target_price_3 || scenario.target_price,
    },
  ]
    .map((row) => ({ ...row, rr: calculateRiskReward(row.entry, row.target, stopLoss) }))
    .filter((row) => row.entry || row.target || row.rr)

  return (
    <div className="space-y-4">
      {isDraft && (
        <div className="rounded-md bg-amber-50 p-3 text-sm text-amber-900">
          차트 데이터 기반 자동 초안입니다. 저장 전까지 확정된 시나리오가 아니며, 직접 수정한 뒤 저장해야 차트에 반영됩니다.
        </div>
      )}

      {loadingPrice && <div className="text-sm text-gray-600">현재가 조회 중...</div>}

      {!loadingPrice && priceError && <div className="text-sm text-red-600">{priceError}</div>}

      {!loadingPrice && hasCurrentPrice && currentPrice && (
        <div className="rounded-md bg-blue-50 p-3">
          <div className="mb-2 flex items-center gap-2">
            <span className="text-lg font-semibold text-gray-900">현재가: {formatPrice(currentPrice)}</span>
            {priceSource && (
              <span className="inline-flex items-center rounded-md bg-blue-100 px-2 py-1 text-xs font-medium text-blue-800">
                {priceSource}
              </span>
            )}
          </div>

          {buyZonePosition && (
            <div className="flex items-center gap-2">
              <span className="text-sm text-gray-700">상태:</span>
              <span
                className={`inline-flex items-center rounded-md px-2 py-1 text-xs font-medium ${
                  buyZonePosition.color === 'green'
                    ? 'bg-green-100 text-green-800'
                    : buyZonePosition.color === 'blue'
                      ? 'bg-blue-100 text-blue-800'
                      : buyZonePosition.color === 'orange'
                        ? 'bg-orange-100 text-orange-800'
                        : 'bg-gray-100 text-gray-800'
                }`}
              >
                {buyZonePosition.label}
              </span>
            </div>
          )}

          {entryAboveCurrent && (
            <div className="mt-2 rounded-md bg-amber-100 p-2 text-xs text-amber-900">
              저장된 매수 관심구간이 현재가 위에 있습니다. 일반 매수 진입가가 아니라
              <strong>돌파 확인선 / 반등 확인선 / 상단 기준선</strong>으로 해석해야 합니다.
              현재가 기준 진입을 검토하려면 시나리오를 다시 계산하거나 직접 수정하세요.
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
        <div className="rounded-md border border-gray-200 bg-white p-3">
          <div className="mb-1 text-xs font-medium text-gray-500">현재 국면</div>
          <div className="text-sm font-semibold text-gray-900">{scenario.market_phase || '-'}</div>
        </div>

        <div className="rounded-md border border-gray-200 bg-white p-3">
          <div className="mb-1 text-xs font-medium text-gray-500">매수 관심구간</div>
          <div className="text-base font-semibold text-gray-900">
            {scenario.buy_zone_low !== null && scenario.buy_zone_high !== null
              ? formatPrice(scenario.buy_zone_low)
              : scenario.buy_zone_low !== null
                ? formatPrice(scenario.buy_zone_low)
                : scenario.buy_zone_high !== null
                  ? formatPrice(scenario.buy_zone_high)
                  : '-'}
          </div>
          {scenario.buy_zone_low !== null && scenario.buy_zone_high !== null && (
            <div className="mt-0.5 text-xs text-gray-600">~ {formatPrice(scenario.buy_zone_high)}</div>
          )}
        </div>

        <div className="rounded-md border border-green-200 bg-green-50 p-3">
          <div className="mb-1 text-xs font-medium text-green-700">대표 목표가</div>
          <div className="text-base font-semibold text-green-900">{formatPrice(targetPrice)}</div>
          {hasCurrentPrice && upside !== null && (
            <div className={`mt-0.5 text-xs font-medium ${upside >= 0 ? 'text-green-700' : 'text-red-700'}`}>
              {formatPercentage(upside)}
            </div>
          )}
        </div>

        <div className="rounded-md border border-red-200 bg-red-50 p-3">
          <div className="mb-1 text-xs font-medium text-red-700">손절가</div>
          <div className="text-base font-semibold text-red-900">{formatPrice(stopLoss)}</div>
          {hasCurrentPrice && downside !== null && (
            <div className={`mt-0.5 text-xs font-medium ${downside >= 0 ? 'text-green-700' : 'text-red-700'}`}>
              {formatPercentage(downside)}
            </div>
          )}
        </div>
      </div>

      {(scenario.entry_price_1 || scenario.entry_price_2 || scenario.entry_price_3) && (
        <div className="overflow-x-auto rounded-md border border-gray-200">
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead className="bg-gray-50 text-xs font-medium text-gray-600">
              <tr>
                <th className="px-3 py-2 text-left">구간</th>
                <th className="px-3 py-2 text-right">진입가</th>
                <th className="px-3 py-2 text-right">목표가</th>
                <th className="px-3 py-2 text-right">상승여력</th>
                <th className="px-3 py-2 text-right">하락위험</th>
                <th className="px-3 py-2 text-right">R:R</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 bg-white">
              {rrRows.map((row) => {
                const label = row.rr ? getRiskRewardLabel(row.rr.ratio) : null
                return (
                  <tr key={row.label}>
                    <td className="px-3 py-2 font-medium text-gray-800">{row.label}</td>
                    <td className="px-3 py-2 text-right text-gray-900">{formatPrice(row.entry)}</td>
                    <td className="px-3 py-2 text-right text-gray-900">{formatPrice(row.target)}</td>
                    <td className="px-3 py-2 text-right text-green-700">
                      {row.rr ? formatPercentage(row.rr.rewardPct) : '-'}
                    </td>
                    <td className="px-3 py-2 text-right text-red-700">
                      {row.rr ? `-${row.rr.riskPct.toFixed(1)}%` : '-'}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {row.rr && label ? (
                        <span className={`inline-flex rounded-md px-2 py-1 text-xs font-medium ${label.className}`}>
                          {row.rr.ratio.toFixed(1)}x · {label.label}
                        </span>
                      ) : (
                        '-'
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="text-sm text-gray-600">
        <span className="font-medium">분석 기준일:</span> {scenario.analysis_date}
      </div>
    </div>
  )
}

