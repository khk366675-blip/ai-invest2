function fallback(value: string | undefined | null, emptyLabel = '알 수 없음') {
  const text = String(value ?? '').trim()
  return text || emptyLabel
}

function normalized(value: string | undefined | null) {
  return fallback(value, '').toLowerCase()
}

export function labelMarketRegime(value?: string): string {
  const map: Record<string, string> = {
    risk_on: '우호적 시장',
    neutral: '중립 시장',
    risk_off: '방어적 시장',
    auto: '자동 시장 판단',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelRiskLabel(value?: string): string {
  const map: Record<string, string> = {
    'risk-off': '방어 모드',
    neutral: '중립',
    'risk-on': '우호적',
    overheated: '과열 주의',
    unknown: '데이터 부족',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelPriority(value?: string): string {
  const map: Record<string, string> = {
    high: '높음',
    medium: '보통',
    low: '낮음',
    none: '없음',
    unknown: '알 수 없음',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelActionType(value?: string): string {
  const map: Record<string, string> = {
    pipeline_required: '기초자료 생성 필요',
    debate_rerun: '심층 검토 재확인 필요',
    risk_check: '리스크 점검',
    portfolio_update: '포트폴리오 갱신',
    data_required: '기초자료 미생성',
    ai_enrichment_available: 'AI 보강 가능',
    review: '검토 필요',
    monitoring: '모니터링',
    other: '기타',
    include: 'debate 편입 검토값',
    starter: '소액 검토',
    watchlist: 'debate 관찰 검토값',
    watch: 'debate 관찰 검토값',
    speculative_watch: '고위험 성장옵션 관찰',
    exclude: 'debate 제외 검토값',
    hold: '상태 유지',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelActionHint(value?: string): string {
  const map: Record<string, string> = {
    pipeline_required: '기초자료 생성 필요',
    debate_rerun: '심층 검토 재확인 필요',
    risk_check: '리스크 점검 필요',
    review: '검토 필요',
    monitoring: '모니터링 필요',
    data_required: '기초자료 미생성',
    ai_enrichment: 'AI 보강',
    quality_check: '데이터 품질 확인',
    rebalance_review: '비중 점검',
    portfolio_update_auto: '자동 시장판단으로 포트폴리오 리포트 갱신',
    none: '확인 필요',
    unknown: '확인 필요',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelEventCategory(value?: string): string {
  const map: Record<string, string> = {
    macro: '매크로',
    candidate: '후보',
    portfolio: '포트폴리오',
    filing: '공시',
    earnings: '실적',
    manual: '수동 등록',
    company: '기업 일정',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelEventImportance(value?: string): string {
  return labelPriority(value)
}

export function labelSource(value?: string): string {
  const map: Record<string, string> = {
    candidate_registry: '후보 레지스트리',
    portfolio_positions: '보유종목 CSV',
    radar_outputs: 'Radar 산출물',
    dart_filings: 'DART 공시',
    local_reports: '로컬 리포트',
    news_impacts: '공시/뉴스 검토 힌트',
    news_source_items: '공시/뉴스 소스',
    upcoming_events: '예정 이벤트',
    market_snapshot: '시장 스냅샷',
    bls_cpi: '미국 노동통계국 CPI',
    fed_fomc: '미국 FOMC',
    bok_mpc: '한국은행 금통위',
    macro_auto_bls_cpi: '미국 CPI 일정',
    macro_auto_fed_fomc: 'FOMC 일정',
    macro_auto_bok_mpc: '한국은행 금통위 일정',
    market_data_pykrx: '국내시장 데이터 수집기',
    market_data_fx: '환율 데이터',
    market_data_rates: '금리 데이터',
    market_data_cache: '시장 데이터 캐시',
    market_data_freshness: '시장 데이터 최신성',
    market_data_manual: 'Excel 업로드 데이터',
    market_data_breadth: 'Excel 시장 폭',
    market_data_flows: 'Excel 투자자 수급',
    manual_macro_events: '수동 매크로 이벤트',
    macro_events: '매크로 이벤트',
    portfolio_report: '포트폴리오 리포트',
    market_data: '시장 데이터',
    unknown: '기타',
  }
  return map[normalized(value)] ?? fallback(value, '기타')
}

export function labelSourceStatus(value?: string): string {
  const map: Record<string, string> = {
    ok: '정상',
    cached: '캐시 사용',
    partial: '일부 수집',
    missing: '미수집/누락',
    error: '오류',
    not_implemented: '미구현',
    not_configured: '미설정',
    fallback: '대체값 사용',
    stale: '오래된 데이터',
    'ok:stale': '기준일 오래됨',
    'ok:manual': '파일 기준',
    manual: '수동 등록',
    not_provided: '입력 없음',
    fresh: '최신',
    updated: '갱신됨',
    disabled: '비활성화',
    empty: '데이터 없음/빈 값',
    expired: '만료됨',
    live: '실시간 수집',
    open: '열림',
    closed: '닫힘',
    done: '완료',
    snoozed: '보류',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelActionStatus(value?: string): string {
  return labelSourceStatus(value)
}

export function labelMetricName(value?: string): string {
  const map: Record<string, string> = {
    total: '전체',
    high: '중요',
    candidate: '후보 관련',
    portfolio: '보유종목 관련',
    macro: '매크로',
    impact_count: '공시/뉴스 검토 힌트',
    filing_impact_count: '공시',
    risk_impact_count: '리스크',
    high_impact_filing_count: '고우선 공시',
    what_to_watch_count: '확인 대상',
    pipeline_required_count: '분석 자료 생성 필요',
    data_required_count: '기초자료 미생성',
    ai_enrichment_available_count: 'AI 보강 가능',
    debate_rerun_count: '심층 검토 재확인 필요',
    review_count: '원문/상태 확인',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelImpactDirection(value?: string): string {
  const map: Record<string, string> = {
    bullish: '긍정 가능성',
    bearish: '부정 가능성',
    mixed: '혼재 가능성',
    neutral: '중립 가능성',
    unknown: '미확인',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelImpactCategory(value?: string): string {
  const map: Record<string, string> = {
    macro: '매크로',
    filing: '공시',
    company: '기업',
    sector: '섹터',
    policy: '정책',
    market: '시장',
    event: '이벤트',
    manual: '수동',
    unknown: '기타',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelSourceType(value?: string): string {
  const map: Record<string, string> = {
    news: '뉴스',
    filing: '공시',
    macro_event: '매크로 일정',
    report: '리포트',
    manual: '수동',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function labelImpactHint(value?: string): string {
  const map: Record<string, string> = {
    positive_contract: '공급계약',
    capex: '설비투자',
    dilution_risk: '희석 리스크',
    governance: '지배구조',
    buyback: '자사주',
    earnings: '실적',
    legal_risk: '법적 리스크',
    trading_halt: '거래정지',
    disclosure_risk: '공시 리스크',
    unknown: '기타',
  }
  return map[normalized(value)] ?? fallback(value)
}

export function formatSourceList(sources?: string | string[]): string {
  const parts = Array.isArray(sources)
    ? sources
    : String(sources ?? '').split('+')
  const labels = parts.map(part => part.trim()).filter(Boolean).map(labelSource)
  return labels.length ? labels.join(' + ') : '출처 확인 필요'
}

export function summarizeWarning(warning: string): string {
  const raw = String(warning ?? '').trim()
  const lower = raw.toLowerCase()
  if (!raw) return '확인할 경고가 없습니다.'
  if (lower.includes('kospi_trend unavailable')) return 'KOSPI 추세 수집 실패'
  if (lower.includes('kosdaq_trend unavailable')) return 'KOSDAQ 추세 수집 실패'
  if (lower.includes('breadth unavailable')) return '시장 breadth 수집 실패'
  if (lower.includes('flows unavailable')) return '투자자 수급 수집 실패'
  if (lower.includes('theme_concentration unavailable') || lower.includes("component 'theme_concentration' ignored")) return '테마 집중도 데이터 없음'
  if (lower.includes('component') && lower.includes('ignored')) return '일부 시장 구성요소 확인 불가'
  if (raw.includes('Excel 업로드 기준 사용 중')) return 'Excel 업로드 기준 데이터 사용 중'
  if (raw.includes('Excel 업로드 값이') || raw.includes('Excel 업로드 최근')) return 'Excel 업로드 데이터가 시장 수집값을 보완했습니다'
  if (raw.includes('수동 입력 기준 사용 중')) return '이전 수동 기준 데이터 사용 중'
  if (lower.includes('수동 입력 기준일이') && lower.includes('경과')) return '이전 수동 기준일이 오래됨 (갱신 필요)'
  if (lower.includes('json parse')) return '데이터 응답 형식 오류'
  if (raw.includes('지수명')) return 'pykrx 응답에 예상 지수 컬럼이 없습니다'
  if (lower.includes('columns')) return '데이터 컬럼 형식이 예상과 다릅니다'
  if (raw.includes('Only local theme data is available')) {
    return '실시간 핵심 시장 데이터가 없어 로컬 테마 정보만 참고 중입니다.'
  }
  if (raw.includes('No live market components available')) {
    return '사용 가능한 시장 데이터 캐시가 없습니다. 리스크 미터는 중립 기준을 유지합니다.'
  }
  return raw.length > 120 ? `${raw.slice(0, 120)}...` : raw
}

export function normalizeEventNote(note?: string): string {
  const text = fallback(note, '')
  if (!text) return ''
  if (text.includes('BLS Consumer Price Index news release')) {
    return '미국 소비자물가지수(CPI) 공식 발표 일정'
  }
  return text
}

export function labelPortfolioStatus(value?: string): string {
  const map: Record<string, string> = {
    holding: '보유',
    watch: '관심',
    candidate: '후보',
    excluded: '제외',
    cash: '현금',
    unknown: '미등록',
  }
  return map[normalized(value)] ?? fallback(value, '미등록')
}

export function portfolioStatusTone(value?: string): string {
  const status = normalized(value)
  if (status === 'holding') return 'border-emerald-200 bg-emerald-50 text-emerald-700'
  if (status === 'watch') return 'border-blue-200 bg-blue-50 text-blue-700'
  if (status === 'candidate') return 'border-violet-200 bg-violet-50 text-violet-700'
  if (status === 'excluded') return 'border-red-200 bg-red-50 text-red-700'
  if (status === 'cash') return 'border-slate-200 bg-slate-100 text-slate-600'
  return 'border-slate-200 bg-slate-50 text-slate-500'
}

export function formatEventAction(event: { source?: string; action_hint?: string; title?: string }): string {
  const source = normalized(event.source)
  const title = String(event.title ?? '')
  if (source.includes('bls_cpi') || title.toLowerCase().includes('cpi')) {
    return '점검: 금리 민감주, 성장주, 환율 민감도 확인'
  }
  if (source.includes('bok_mpc') || title.includes('금통위')) {
    return '점검: 금리·은행·부동산·환율 민감도 확인'
  }
  if (source.includes('fed_fomc') || title.toLowerCase().includes('fomc')) {
    return '점검: 미국 금리 경로와 성장주 민감도 확인'
  }
  if (event.action_hint === 'risk_check') return '점검: 일정 전후 리스크 확인'
  return `확인: ${labelActionHint(event.action_hint || 'review')}`
}

export function formatActionReason(reason?: string): string {
  const raw = fallback(reason, '')
  if (!raw) return ''
  const hasRadar = /Radar_[A-Z]/.test(raw) || raw.includes('Radar')
  const hasPipeline = raw.toLowerCase().includes('pipeline')
  const hasDart = raw.includes('DART') || raw.includes('공시')
  const hasNewsRecheck = raw.includes('뉴스 매칭') || raw.includes('news match')
  if (hasRadar && hasPipeline && hasDart) {
    return `${hasNewsRecheck ? '뉴스 매칭 재검증이 필요합니다. ' : ''}Radar 후보이며 DART 공시 확인 후 분석 자료 생성 여부를 검토합니다.`
  }

  const filings = raw.split('/').map(part => part.trim()).filter(part => part.includes('DART') || part.includes('공시'))
  if (filings.length > 3) {
    const head = filings.slice(0, 3).join(' / ')
    return `${head} ... 외 ${filings.length - 3}건`
  }
  return raw.length > 180 ? `${raw.slice(0, 180)}...` : raw
}

export function labelRadarType(value?: string): string {
  const text = fallback(value, '')
  const key = normalized(text).replace(/^radar[\s_-]*/, '')
  const map: Record<string, string> = {
    a: '시장 주도주 / 추세 돌파 후보',
    b: '중소형 가치·품질 후보',
    c: '대형 구조 성장 후보',
    d: 'Smart Money 이상 징후 후보',
    e: '낙폭 회복 / 턴어라운드 후보',
    f: '초기 성장 / Emerging Compounder 후보',
    market_leadership: '시장 주도주 / 추세 돌파 후보',
    '시장 주도주 / 추세 돌파 후보': '시장 주도주 / 추세 돌파 후보',
  }
  return map[key] ?? text
}

export function labelRadarWarning(value?: string): string {
  const raw = fallback(value, '')
  const lower = raw.toLowerCase()
  if (!raw) return ''
  if (lower === 'pattern_overheat_not_checked') return '윗꼬리/장대음봉 등 세부 패턴은 수동 확인 필요'
  if (lower.includes('pattern_overheat_not_checked')) {
    return raw
      .split(/[;,/]/)
      .map(part => labelRadarWarning(part.trim()))
      .filter(Boolean)
      .join(' · ')
  }
  if (lower.includes('market_cap_missing')) return '시가총액 확인 필요'
  if (lower.includes('insufficient_price_history')) return '가격 이력 부족'
  if (lower.includes('trading_value_missing')) return '거래대금 확인 필요'
  if (lower.includes('high_short_term_return')) return '단기 상승 과열 여부 확인 필요'
  return raw
}

export function formatRadarReason(reason?: string): string {
  const raw = fallback(reason, '')
  if (!raw) return ''
  return raw
    .split(/[;|]/)
    .map(part => part.trim())
    .filter(Boolean)
    .slice(0, 5)
    .join(' · ')
}
