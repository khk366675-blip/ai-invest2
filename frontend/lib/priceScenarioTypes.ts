export interface PriceScenario {
  code: string
  name: string
  analysis_date: string
  buy_zone_low: number | null
  buy_zone_high: number | null
  target_price: number | null
  stop_loss: number | null
  entry_price_1?: number | null
  entry_price_2?: number | null
  entry_price_3?: number | null
  target_price_1?: number | null
  target_price_2?: number | null
  target_price_3?: number | null
  market_phase?: string
  auto_draft_used?: boolean
  auto_draft_generated_at?: string | null
  auto_draft_basis?: string
  risk_management_note?: string
  current_price_note: string
  technical_note: string
  scenario_note: string
  created_at?: string
  updated_at?: string
}

export interface PriceHistoryPoint {
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number | null
  volume: number | null
}

export interface PriceHistorySeriesPoint {
  date: string
  close: number | null
  volume: number | null
  ma20: number | null
  ma60: number | null
  ma120: number | null
}

export interface PriceHistoryData {
  code: string
  period: string
  source: string
  as_of: string
  prices: PriceHistoryPoint[]
  indicators: {
    ma20: number | null
    ma60: number | null
    ma120: number | null
  }
  series: PriceHistorySeriesPoint[]
  source_status: {
    price_history: string
  }
  warnings: string[]
}

export type PriceScenarioDraft = Partial<PriceScenario> & {
  analysis_date: string
  buy_zone_low: number | null
  buy_zone_high: number | null
  target_price: number | null
  stop_loss: number | null
  auto_draft_used: true
  auto_draft_generated_at: string
  auto_draft_basis: string
}

