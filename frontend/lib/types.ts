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
  code?: string
  name?: string
  [key: string]: unknown
}

export interface Factsheet {
  name: string
  updated_at: string
}

export interface DebateV2Decision {
  code?: string
  ticker?: string
  name: string
  date: string
  decision: {
    include: boolean
    weight_pct: number
    conviction: string
    rationale: string
    risks?: string[]
    watchlist?: string[]
  }
  metadata?: {
    is_v2?: boolean
    agents?: Record<string, any>
  }
  [key: string]: any
}

export type LegacyDecision = Decision

export function isDebateV2Decision(d: any): d is DebateV2Decision {
  return !!(d && d.metadata && (d.metadata.is_v2 || d.metadata.agents))
}
