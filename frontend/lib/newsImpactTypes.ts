export type RelatedImpactTarget = {
  code?: string
  name?: string
  source?: string
  status?: string
  action?: string
  risk_score?: number | null
}

export type NewsImpactItem = {
  id?: string
  source_type?: string
  source_id?: string
  source_title?: string
  source_date?: string | null
  category?: string
  themes?: string[]
  impact_score?: number
  direction?: string
  what_it_means?: string[]
  related_candidates?: RelatedImpactTarget[]
  related_portfolio?: RelatedImpactTarget[]
  action_hints?: string[]
  warnings?: string[]
  url?: string
  metadata?: Record<string, unknown>
  review_status?: string
  review_updated_at?: string | null
}

export type RelatedFiling = {
  title?: string
  date?: string
  url?: string
  importance_hint?: string
  impact_score?: number
  direction?: string
  action_hint?: string
}

export type WhatToWatchItem = {
  code?: string
  name?: string
  status?: string
  source?: string
  action?: string
  conviction?: string
  quality_score?: number | null
  investment_score?: number | null
  risk_score?: number | null
  current_weight_pct?: number | null
  max_impact_score?: number | null
  filing_impact_count?: number | null
  risk_filing_count?: number | null
  latest_filing_date?: string | null
  theme?: string
  reason?: string
  next_action?: string
  related_filings?: RelatedFiling[]
  warnings?: string[]
}

export type NewsImpactsSummary = {
  impact_count?: number
  what_to_watch_count?: number
  portfolio_match_count?: number
  candidate_match_count?: number
  pipeline_required_count?: number
  data_required_count?: number
  filing_impact_count?: number
  dart_filing_count?: number
  high_impact_filing_count?: number
  risk_filing_count?: number
  risk_impact_count?: number
  review_impact_count?: number
  recent_impact_count?: number
  actionable_impact_count?: number
  active_count?: number
  done_count?: number
  hidden_count?: number
  duplicate_count?: number
  low_relevance_count?: number
}

export type NewsImpactsData = {
  generated_at?: string
  version?: string
  mode?: string
  summary?: NewsImpactsSummary
  impacts?: NewsImpactItem[]
  top_impacts?: NewsImpactItem[]
  top_filing_impacts?: NewsImpactItem[]
  risk_impacts?: NewsImpactItem[]
  recent_impacts?: NewsImpactItem[]
  what_to_watch?: WhatToWatchItem[]
  top_what_to_watch?: WhatToWatchItem[]
  warnings?: string[]
  source_status?: Record<string, string>
  coverage?: Record<string, unknown>
}
