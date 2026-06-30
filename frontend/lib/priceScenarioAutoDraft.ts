import type {
  PriceHistoryData,
  PriceHistoryPoint,
  PriceHistorySeriesPoint,
  PriceScenarioDraft,
} from './priceScenarioTypes'

type MarketPhase =
  | '장기 박스권'
  | '추세 초입'
  | '추세 진행 중 눌림목'
  | '과열/급등 구간'
  | '하락 추세 또는 회복 전'
  | '판단 보류'

interface GenerateDraftInput {
  code: string
  name: string
  priceHistory: PriceHistoryData
  currentPrice?: number | null
}

interface DraftMetrics {
  latestClose: number
  ma20: number | null
  ma60: number | null
  ma120: number | null
  return20: number | null
  return60: number | null
  high120: number
  low120: number
  high52: number
  low52: number
  drawdownFrom120High: number
  range120Ratio: number
  atr14: number | null
  fib382: number | null
  fib50: number | null
  fib618: number | null
  volumeTrend: string
  warnings: string[]
}

export interface PriceScenarioDraftResult {
  ok: boolean
  draft: PriceScenarioDraft | null
  reason: string | null
  warnings: string[]
  metrics?: DraftMetrics
}

const MIN_DRAFT_POINTS = 60

function isPositiveNumber(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

function todayLocal(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

export function roundKoreanPrice(price: number | null | undefined): number | null {
  if (!isPositiveNumber(price)) return null

  let unit = 1
  if (price < 1000) unit = 5
  else if (price < 5000) unit = 10
  else if (price < 10000) unit = 10
  else if (price < 50000) unit = 50
  else if (price < 100000) unit = 100
  else if (price < 500000) unit = 500
  else unit = 1000

  return Math.max(unit, Math.round(price / unit) * unit)
}

function formatPrice(price: number | null | undefined): string {
  if (!isPositiveNumber(price)) return '-'
  return `${new Intl.NumberFormat('ko-KR').format(price)}원`
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '-'
  const sign = value >= 0 ? '+' : ''
  return `${sign}${value.toFixed(1)}%`
}

function average(values: number[]): number | null {
  if (values.length === 0) return null
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

function latestClose(series: PriceHistorySeriesPoint[]): number | null {
  for (let idx = series.length - 1; idx >= 0; idx -= 1) {
    const close = series[idx]?.close
    if (isPositiveNumber(close)) return close
  }
  return null
}

function movingAverage(series: PriceHistorySeriesPoint[], days: number): number | null {
  const closes = series.map((point) => point.close).filter(isPositiveNumber)
  if (closes.length < days) return null
  return average(closes.slice(-days))
}

function calculateReturn(series: PriceHistorySeriesPoint[], days: number, current: number): number | null {
  const closes = series.map((point) => point.close).filter(isPositiveNumber)
  if (closes.length <= days) return null
  const base = closes[closes.length - 1 - days]
  if (!isPositiveNumber(base)) return null
  return ((current - base) / base) * 100
}

function lastValidPrices(prices: PriceHistoryPoint[]): PriceHistoryPoint[] {
  return prices.filter((point) => isPositiveNumber(point.close))
}

function highValue(point: PriceHistoryPoint): number | null {
  return isPositiveNumber(point.high) ? point.high : point.close
}

function lowValue(point: PriceHistoryPoint): number | null {
  return isPositiveNumber(point.low) ? point.low : point.close
}

function maxPrice(points: PriceHistoryPoint[]): number | null {
  const values = points.map(highValue).filter(isPositiveNumber)
  return values.length ? Math.max(...values) : null
}

function minPrice(points: PriceHistoryPoint[]): number | null {
  const values = points.map(lowValue).filter(isPositiveNumber)
  return values.length ? Math.min(...values) : null
}

function calculateAtr14(prices: PriceHistoryPoint[]): number | null {
  const valid = prices.filter(
    (point) => isPositiveNumber(point.high) && isPositiveNumber(point.low) && isPositiveNumber(point.close),
  )
  if (valid.length < 15) return null

  const trueRanges: number[] = []
  for (let idx = 1; idx < valid.length; idx += 1) {
    const current = valid[idx]
    const previous = valid[idx - 1]
    if (
      !isPositiveNumber(current.high) ||
      !isPositiveNumber(current.low) ||
      !isPositiveNumber(previous.close)
    ) {
      continue
    }
    trueRanges.push(
      Math.max(
        current.high - current.low,
        Math.abs(current.high - previous.close),
        Math.abs(current.low - previous.close),
      ),
    )
  }

  return average(trueRanges.slice(-14))
}

function volumeTrend(prices: PriceHistoryPoint[]): string {
  const volumes = prices.map((point) => point.volume).filter(isPositiveNumber)
  if (volumes.length < 20) return '거래량 비교 데이터 부족'
  const recent5 = average(volumes.slice(-5))
  const recent20 = average(volumes.slice(-20))
  if (!isPositiveNumber(recent5) || !isPositiveNumber(recent20)) return '거래량 비교 데이터 부족'
  if (recent5 >= recent20 * 1.5) return '최근 5일 거래량이 20일 평균 대비 증가'
  if (recent5 <= recent20 * 0.7) return '최근 5일 거래량이 20일 평균 대비 감소'
  return '최근 거래량은 20일 평균 부근'
}

function buildMetrics(priceHistory: PriceHistoryData, currentPrice?: number | null): DraftMetrics | null {
  const series = priceHistory.series || []
  const validPrices = lastValidPrices(priceHistory.prices || [])
  const close = currentPrice && currentPrice > 0 ? currentPrice : latestClose(series)

  if (!isPositiveNumber(close) || series.filter((point) => isPositiveNumber(point.close)).length < MIN_DRAFT_POINTS) {
    return null
  }

  const recent120 = validPrices.slice(-120)
  const recent252 = validPrices.slice(-252)
  const high120 = maxPrice(recent120)
  const low120 = minPrice(recent120)
  const high52 = maxPrice(recent252.length ? recent252 : validPrices)
  const low52 = minPrice(recent252.length ? recent252 : validPrices)

  if (!isPositiveNumber(high120) || !isPositiveNumber(low120) || !isPositiveNumber(high52) || !isPositiveNumber(low52)) {
    return null
  }

  const warnings: string[] = []
  if (validPrices.length < 120) {
    warnings.push('120거래일 미만 데이터로 장기 지지/저항 계산 신뢰도가 낮습니다.')
  }

  let fib382: number | null = null
  let fib50: number | null = null
  let fib618: number | null = null
  const range = high120 - low120
  if (range > 0) {
    const lowIndex = recent120.findIndex((point) => lowValue(point) === low120)
    const highIndex = recent120.findIndex((point) => highValue(point) === high120)
    if (lowIndex >= 0 && highIndex >= 0 && lowIndex < highIndex) {
      fib382 = high120 - range * 0.382
      fib50 = high120 - range * 0.5
      fib618 = high120 - range * 0.618
    } else {
      warnings.push('120일 저점 이후 고점 형성이 명확하지 않아 피보나치 되돌림은 보조 참고만 합니다.')
    }
  }

  const ma20 = priceHistory.indicators?.ma20 || movingAverage(series, 20)
  const ma60 = priceHistory.indicators?.ma60 || movingAverage(series, 60)
  const ma120 = priceHistory.indicators?.ma120 || movingAverage(series, 120)

  return {
    latestClose: close,
    ma20,
    ma60,
    ma120,
    return20: calculateReturn(series, 20, close),
    return60: calculateReturn(series, 60, close),
    high120,
    low120,
    high52,
    low52,
    drawdownFrom120High: ((close - high120) / high120) * 100,
    range120Ratio: range / ((high120 + low120) / 2),
    atr14: calculateAtr14(validPrices),
    fib382,
    fib50,
    fib618,
    volumeTrend: volumeTrend(validPrices),
    warnings,
  }
}

function classifyMarketPhase(metrics: DraftMetrics): MarketPhase {
  const { latestClose, ma20, ma60, ma120, return20, return60, drawdownFrom120High, range120Ratio } = metrics
  const maValues = [ma20, ma60, ma120].filter(isPositiveNumber)
  const maSpread =
    maValues.length >= 2
      ? (Math.max(...maValues) - Math.min(...maValues)) / (average(maValues) || latestClose)
      : null

  if (
    (return20 !== null && return20 >= 40) ||
    (isPositiveNumber(ma20) && latestClose >= ma20 * 1.2) ||
    (isPositiveNumber(ma60) && latestClose >= ma60 * 1.35)
  ) {
    return '과열/급등 구간'
  }

  if (
    isPositiveNumber(ma60) &&
    latestClose > ma60 &&
    drawdownFrom120High <= -5 &&
    drawdownFrom120High >= -20 &&
    ((isPositiveNumber(ma20) && Math.abs(latestClose / ma20 - 1) <= 0.08) ||
      Math.abs(latestClose / ma60 - 1) <= 0.1)
  ) {
    return '추세 진행 중 눌림목'
  }

  if (
    isPositiveNumber(ma60) &&
    latestClose > ma60 &&
    ((isPositiveNumber(ma20) && ma20 > ma60) || (return20 !== null && return20 > 0)) &&
    return60 !== null &&
    return60 > 0
  ) {
    return '추세 초입'
  }

  if (range120Ratio <= 0.35 && maSpread !== null && maSpread <= 0.12) {
    return '장기 박스권'
  }

  if (
    isPositiveNumber(ma60) &&
    latestClose < ma60 &&
    isPositiveNumber(ma20) &&
    ma20 < ma60 &&
    return60 !== null &&
    return60 < 0
  ) {
    return '하락 추세 또는 회복 전'
  }

  return '판단 보류'
}

function firstValid(...values: Array<number | null | undefined>): number | null {
  return values.find(isPositiveNumber) || null
}

interface NormalizedEntriesResult {
  entries: [number | null, number | null, number | null]
  breakoutLevels: number[]
  reclassifiedAny: boolean
}

function normalizeEntries(
  metrics: DraftMetrics,
  candidates: Array<number | null | undefined>,
): NormalizedEntriesResult {
  const currentPrice = metrics.latestClose
  const roundedCandidates = candidates
    .map(roundKoreanPrice)
    .filter(isPositiveNumber)

  const breakoutSet = new Set<number>()
  const eligibleSet = new Set<number>()

  for (const value of roundedCandidates) {
    if (value > currentPrice) {
      breakoutSet.add(value)
    } else {
      eligibleSet.add(value)
    }
  }

  const fallbackRaw = [currentPrice * 0.97, currentPrice * 0.93, currentPrice * 0.88]
  for (const value of fallbackRaw.map(roundKoreanPrice).filter(isPositiveNumber)) {
    if (value <= currentPrice) eligibleSet.add(value)
  }

  const eligible = Array.from(eligibleSet).sort((a, b) => b - a)
  const breakouts = Array.from(breakoutSet).sort((a, b) => a - b)
  const reclassifiedAny = breakoutSet.size > 0

  return {
    entries: [eligible[0] || null, eligible[1] || null, eligible[2] || null],
    breakoutLevels: breakouts,
    reclassifiedAny,
  }
}

function normalizeTargets(metrics: DraftMetrics, candidates: Array<number | null | undefined>): [number | null, number | null, number | null] {
  const fallback = [metrics.high120, metrics.high52, Math.max(metrics.high120, metrics.high52) * 1.1]
  const rounded = [...candidates, ...fallback]
    .map(roundKoreanPrice)
    .filter(isPositiveNumber)
    .sort((a, b) => a - b)

  const unique = rounded.filter((value, index) => index === 0 || value !== rounded[index - 1])
  return [unique[0] || null, unique[1] || null, unique[2] || null]
}

function stopCandidate(metrics: DraftMetrics, entry3: number | null, support: number | null): number | null {
  const baseSupport = firstValid(support, entry3, metrics.low120)
  if (!isPositiveNumber(baseSupport)) return null

  const supportStop = baseSupport * 0.96
  const atrStop = isPositiveNumber(metrics.atr14) && isPositiveNumber(entry3) ? entry3 - metrics.atr14 * 2 : null
  return roundKoreanPrice(Math.min(supportStop, atrStop || supportStop))
}

interface PhaseDraftResult {
  entries: [number | null, number | null, number | null]
  targets: [number | null, number | null, number | null]
  stop: number | null
  note: string
  breakoutLevels: number[]
  reclassifiedAny: boolean
}

function phaseDraft(metrics: DraftMetrics, phase: MarketPhase): PhaseDraftResult {
  const highBase = Math.max(metrics.high120, metrics.high52)

  if (phase === '과열/급등 구간') {
    const entriesResult = normalizeEntries(metrics, [metrics.ma20, metrics.ma60, metrics.fib50, metrics.ma120])
    const targets = normalizeTargets(metrics, [highBase, highBase * 1.1, highBase * 1.2])
    return {
      entries: entriesResult.entries,
      targets,
      stop: stopCandidate(metrics, entriesResult.entries[2], firstValid(metrics.ma60, metrics.fib618, metrics.low120)),
      note: '단기 급등 구간으로 판단되어 현재가 추격보다 MA20/MA60 회귀 시나리오를 우선합니다.',
      breakoutLevels: entriesResult.breakoutLevels,
      reclassifiedAny: entriesResult.reclassifiedAny,
    }
  }

  if (phase === '추세 진행 중 눌림목') {
    const entriesResult = normalizeEntries(metrics, [metrics.ma20, metrics.ma60, metrics.ma120, metrics.fib618])
    const targets = normalizeTargets(metrics, [metrics.high120, metrics.high52, highBase * 1.1])
    return {
      entries: entriesResult.entries,
      targets,
      stop: stopCandidate(metrics, entriesResult.entries[2], firstValid(metrics.ma120, metrics.fib618, metrics.low120)),
      note: '추세는 유지되지만 고점 대비 눌림이 있어 MA20/MA60/MA120 분할 진입을 기준으로 계산했습니다.',
      breakoutLevels: entriesResult.breakoutLevels,
      reclassifiedAny: entriesResult.reclassifiedAny,
    }
  }

  if (phase === '추세 초입') {
    const entriesResult = normalizeEntries(metrics, [metrics.ma20, metrics.latestClose * 0.95, metrics.ma60, metrics.fib50, metrics.ma120])
    const targets = normalizeTargets(metrics, [metrics.high120, metrics.high52, metrics.high52 * 1.1])
    return {
      entries: entriesResult.entries,
      targets,
      stop: stopCandidate(metrics, entriesResult.entries[2], firstValid(metrics.ma60, metrics.fib618, metrics.low120)),
      note: '추세 초입 가능성을 전제로 현재가 추격보다 MA20/MA60 리테스트 가격을 우선했습니다.',
      breakoutLevels: entriesResult.breakoutLevels,
      reclassifiedAny: entriesResult.reclassifiedAny,
    }
  }

  if (phase === '장기 박스권') {
    const range = metrics.high120 - metrics.low120
    const entriesResult = normalizeEntries(metrics, [metrics.low120 + range * 0.5, metrics.low120 + range / 3, metrics.low120])
    const targets = normalizeTargets(metrics, [metrics.high120, metrics.high120 * 1.05, metrics.high120 * 1.1])
    return {
      entries: entriesResult.entries,
      targets,
      stop: stopCandidate(metrics, entriesResult.entries[2], metrics.low120),
      note: '장기 박스권 성격으로 보아 박스 중단/하단 분할 진입과 박스 상단 목표를 기준으로 계산했습니다.',
      breakoutLevels: entriesResult.breakoutLevels,
      reclassifiedAny: entriesResult.reclassifiedAny,
    }
  }

  if (phase === '하락 추세 또는 회복 전') {
    const entriesResult = normalizeEntries(metrics, [metrics.ma20, metrics.latestClose * 0.97, metrics.low120 * 1.03, metrics.low120])
    const targets = normalizeTargets(metrics, [metrics.ma60, metrics.ma120, metrics.high120])
    return {
      entries: entriesResult.entries,
      targets,
      stop: stopCandidate(metrics, entriesResult.entries[2], metrics.low120),
      note: '하락 추세 또는 회복 전 구간으로 판단되어 가격 회복 확인 전에는 보수적 접근이 필요합니다.',
      breakoutLevels: entriesResult.breakoutLevels,
      reclassifiedAny: entriesResult.reclassifiedAny,
    }
  }

  const entriesResult = normalizeEntries(metrics, [metrics.ma20, metrics.ma60, metrics.fib50, metrics.fib618, metrics.low120])
  const targets = normalizeTargets(metrics, [metrics.high120, metrics.high52, metrics.high52 * 1.1])
  return {
    entries: entriesResult.entries,
    targets,
    stop: stopCandidate(metrics, entriesResult.entries[2], firstValid(metrics.fib618, metrics.low120)),
    note: '뚜렷한 추세 판정이 어려워 이동평균과 120일 고저 범위를 함께 사용한 보수적 초안입니다.',
    breakoutLevels: entriesResult.breakoutLevels,
    reclassifiedAny: entriesResult.reclassifiedAny,
  }
}

function formatPriceList(prices: number[]): string {
  return prices.map((p) => new Intl.NumberFormat('ko-KR').format(p) + '원').join(', ')
}

export function generatePriceScenarioDraft({
  code,
  name,
  priceHistory,
  currentPrice,
}: GenerateDraftInput): PriceScenarioDraftResult {
  const metrics = buildMetrics(priceHistory, currentPrice)

  if (!metrics) {
    return {
      ok: false,
      draft: null,
      reason: `가격 데이터가 부족합니다. 최소 ${MIN_DRAFT_POINTS}거래일 이상의 종가 데이터가 필요합니다.`,
      warnings: [],
    }
  }

  const phase = classifyMarketPhase(metrics)
  const { entries, targets, stop, note, breakoutLevels, reclassifiedAny } = phaseDraft(metrics, phase)
  const [entry1, entry2, entry3] = entries
  const [target1, target2, target3] = targets
  const buyZoneLow = entry3
  const buyZoneHigh = entry1
  const representativeTarget = target2 || target3 || target1

  const entriesAdjusted = reclassifiedAny || entries.every((value) => value === null)
  const technicalNoteParts: string[] = [note]
  if (breakoutLevels.length > 0) {
    technicalNoteParts.push(
      `참고 — 돌파 확인선/반등 확인선(현재가 ${formatPrice(metrics.latestClose)} 위): ${formatPriceList(breakoutLevels)}. 일반 매수 진입가가 아니라 추세 회복/돌파 확인 기준입니다.`,
    )
  }
  if (entriesAdjusted) {
    technicalNoteParts.push(
      '현재가가 산출 진입가보다 낮아 일반 매수 진입가는 현재가 기준으로 보정했습니다.',
    )
  }

  const basisLines = [
    `종목: ${name} (${code})`,
    `현재 국면: ${phase}`,
    `사용 데이터: ${priceHistory.period} 가격 히스토리, 출처 ${priceHistory.source?.toUpperCase() || '확인 필요'}, 기준일 ${priceHistory.as_of}`,
    `현재가: ${formatPrice(metrics.latestClose)}, MA20: ${formatPrice(metrics.ma20)}, MA60: ${formatPrice(metrics.ma60)}, MA120: ${formatPrice(metrics.ma120)}`,
    `최근 20일 수익률: ${formatPercent(metrics.return20)}, 최근 60일 수익률: ${formatPercent(metrics.return60)}`,
    `120일 고점/저점: ${formatPrice(metrics.high120)} / ${formatPrice(metrics.low120)}, 고점 대비: ${formatPercent(metrics.drawdownFrom120High)}`,
    `52주권 고점/저점: ${formatPrice(metrics.high52)} / ${formatPrice(metrics.low52)}`,
    `피보나치 후보: 0.382 ${formatPrice(metrics.fib382)}, 0.5 ${formatPrice(metrics.fib50)}, 0.618 ${formatPrice(metrics.fib618)}`,
    `ATR14: ${formatPrice(metrics.atr14)}, 거래량: ${metrics.volumeTrend}`,
    breakoutLevels.length > 0
      ? `현재가 위 후보(돌파/반등 확인선): ${formatPriceList(breakoutLevels)}`
      : '현재가 위 후보(돌파/반등 확인선): 없음',
    entriesAdjusted
      ? '진입가 보정: 현재가가 산출 진입가보다 낮아 일반 매수 진입가는 현재가 기준으로 보정함.'
      : '진입가 보정: 보정 없음 (산출 진입가가 현재가 이하).',
    `계산 한계: 무료 차트 데이터 기반 초안이며 Report, Debate, 재무 수치, 수급 세부 분석은 반영하지 않았습니다.`,
    ...metrics.warnings.map((warning) => `주의: ${warning}`),
  ]

  const draft: PriceScenarioDraft = {
    analysis_date: todayLocal(),
    entry_price_1: entry1,
    entry_price_2: entry2,
    entry_price_3: entry3,
    buy_zone_low: buyZoneLow,
    buy_zone_high: buyZoneHigh,
    target_price_1: target1,
    target_price_2: target2,
    target_price_3: target3,
    target_price: representativeTarget,
    stop_loss: stop,
    market_phase: phase,
    current_price_note: `현재가는 ${formatPrice(metrics.latestClose)}이며, ${phase}으로 분류했습니다.${entriesAdjusted ? ' 진입가는 현재가 이하로 보정되었습니다.' : ''}`,
    technical_note: technicalNoteParts.join(' '),
    scenario_note: '차트 기반 분할매수 초안입니다. 투자 포인트, 실적, 리스크를 별도로 확인한 뒤 직접 수정해 저장하세요.',
    risk_management_note: '손절가는 핵심 지지선과 ATR 2배 후보 중 더 보수적인 값을 사용했습니다. 변동성이 커지면 비중과 손절 기준을 다시 확인하세요.',
    auto_draft_used: true,
    auto_draft_generated_at: new Date().toISOString(),
    auto_draft_basis: basisLines.join('\n'),
  }

  return {
    ok: true,
    draft,
    reason: null,
    warnings: metrics.warnings,
    metrics,
  }
}

