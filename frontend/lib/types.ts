export interface Decision {
  ticker: string
  name: string
  date: string
  decision: {
    include: boolean
    weight_pct: number
    conviction: 'high' | 'medium' | 'low'
    rationale: string
    risks: string[]
    watchlist: string[]
  }
  cost_summary: {
    total_cost_usd: number
    total_input_tokens: number
    total_output_tokens: number
    calls: number
  }
}

export interface PortfolioStock {
  id: string
  name: string
  ticker: string
  weight: number
  entryPrice?: number  // 편입 당시 주가 (원)
  entryDate?: string   // YYYY-MM-DD
  note?: string
}

export interface Portfolio {
  totalValue: number
  stocks: PortfolioStock[]
}

export interface Candidate {
  종목명: string
  종목코드?: string
  [key: string]: unknown
}

export interface Factsheet {
  name: string
  updated_at: string
}
