# ai-invest — Agents Archive (2026-05)

이 파일은 완성된 구현 로그를 보관합니다. 운영 정책은 AGENTS.md를 참고하세요.

---

## M-2: Market Snapshot FDR 기반 복구 1차 구현 (2026-05)

**배경**: `pykrx 1.2.7`은 KRX_ID/KRX_PW 인증 없이 `http://data.krx.co.kr` API를 호출할 때 HTTP 400 LOGOUT/HTML 응답을 받아 `JSONDecodeError`가 발생한다. 이로 인해 KOSPI/KOSDAQ trend, breadth, flows가 모두 실패하고 Market Snapshot이 neutral fallback + low confidence로 표시됐다.

**구현 내용**:
- `market/data.py`에 `_load_finance_data_reader()` 로더 추가. import 실패 시 `None` 반환.
- `collect_market_risk_inputs()`는 FDR을 우선 시도하고, FDR 불가 시 pykrx로 fallback.
- KOSPI trend: `fdr.DataReader("KS11", start, end)` → `Close` 컬럼 → 기존 `_score_index_trend()` 재사용. `source="FinanceDataReader"`.
- KOSDAQ trend: `fdr.DataReader("KQ11", start, end)` → 동일 방식.
- breadth: `fdr.StockListing("KOSPI")` + `fdr.StockListing("KOSDAQ")` → `ChagesRatio` 컬럼 → 기존 `_score_breadth_frame()` 재사용.
- flows: FDR path에서 `status="not_implemented"`. KRX 인증 없이 안정적인 source가 확보될 때까지 not_implemented 유지.
- FDR으로 kospi/kosdaq/breadth 중 하나라도 성공하면 cache write.
- FDR 실패 + stale cache 존재 → stale fallback.

**테스트**: `market/tests/test_data.py`에 8개 FDR 테스트 추가 (총 29 passed). autouse fixture에 `_load_finance_data_reader=None` mock 추가.

---

## C-2A: Naver News Source 1차 구현 (2026-05-07)

- `insights/news_sources/naver_news.py`가 실제 Naver Search News API를 호출하는 소스로 교체됐다. 기존 `not_implemented` stub이었던 것을 8단계 흐름으로 재구현했다.
- **대상 universe 제한**: `safety.py`의 `collect_news_target_universe()`가 반환하는 후보/포트폴리오/what_to_watch/Radar 종목만 조회한다. 전 종목 crawl은 금지(`full_market_scan_allowed=False`).
- **API 키 없을 때**: `NAVER_CLIENT_ID`/`NAVER_CLIENT_SECRET` 환경변수가 없으면 status=`missing_key`를 반환하고 graceful하게 종료. 스테일 캐시가 있으면 캐시로 fallback한다.
- **캐시**: `data/.cache/news_sources/naver_news.json`에 저장. TTL은 `NEWS_SOURCE_CACHE_TTL_DAYS`. 캐시 키는 정렬된 code 목록 + params의 SHA1 해시(`codes_hash`). 전체 fetch 실패 시 스테일 캐시 fallback. `force_refresh=True`로 강제 갱신 가능.
- **Safety 필터 3단계**: `dedupe_news_items` → `classify_news_item_quality` → `filter_news_items_for_safety(min_confidence=0.25)`. weak 매칭은 포함하되 `metadata.match_status="weak"` + warning 추가. rejected는 제외.
- **status 값**: `ok` / `cached` / `partial` / `empty` / `missing_key` / `error`.
- **표준 라이브러리만 사용**: `urllib.request`, `hashlib`, `html`, `email.utils.parsedate_to_datetime`. 신규 의존성 없음.
- **metadata 필드**: `target_count`, `raw_item_count`, `safe_item_count`, `duplicates_removed`, `excluded_count`, `weak_count`, `days_back`, `display`, `max_codes`, `full_market_scan_allowed=False`, `safety_filters_applied=True`, `cache_used`.
- **registry 연동**: `registry.py`의 `_source_kwargs`가 `naver_news`에 `max_codes`, `display`, `days_back`, `force_refresh`를 전달한다.
- **google_news는 stub 유지**: `not_implemented` 상태 그대로.
- **테스트**: `insights/news_sources/tests/test_naver_news.py` — 17개 테스트, 실 API 호출 0회.

---

## C-2B: Naver 뉴스 수집 품질 점검/보강 (2026-05-07)

**safety.py 보강**:
- `QUALITY_REJECT_KEYWORDS` 확장: `세력주`, `작전주`, `문자추천`, `수익 보장`, `추천주` 추가.
- `QUALITY_LOW_KEYWORDS` 확장: `단타`, `매수 타점`, `오늘의 추천` 추가.
- LOW 키워드 페널티: `-25 → -40` (score < 45 → `quality=low` 보장).
- `filter_news_items_for_safety`: 최종 safe item metadata에 `review_only=True`, `direct_action_allowed=False` 추가.
- `dedupe_news_items`: 크로스소스 title dedupe 추가 — `(code, date, normalized_title)` 키로 출처(source)가 달라도 같은 기사 제거.

**naver_news.py 보강**:
- Step 4.5 날짜 필터: 수집 후 `days_back` 초과 기사 제거. pubDate 파싱 성공한 item만 필터 적용.
- 날짜 필터 결과는 warnings에 `"naver_news: N item(s) older than X days filtered out"` 형식으로 기록.

**동명이의어 처리**:
- 종목명 단독 매칭은 기본 `weak` (confidence=0.35). `strong` 상향은 disambiguation related keyword 필요.
- unrelated_keywords가 등록·매칭된 경우에만 `rejected` 처리. 미등록 시 `weak` 유지.

**진단 스크립트**: `scripts/inspect_naver_news_quality.py` 신규 추가.

**테스트** (총 158 passed):
- `test_safety.py`: reject 확장 키워드, low 확장 키워드, review_only/direct_action_allowed, 크로스소스 dedupe, 다른 code 유지 (5건)
- `test_naver_news.py`: days_back 날짜 필터, 날짜 없는 기사 통과, review_only 메타데이터, 확장 reject 키워드 (4건)
- `test_matching.py`: 짧은 종목명 weak, 동명이의어 미등록 weak, 종목명 없으면 rejected, 관련 키워드 있으면 medium/strong (4건)

---

## C-2C: Naver 뉴스 → News Impact 제한 연결 (2026-05-07)

**Gate 조건** (모두 충족해야 통과):
- `source == "naver_news"` AND `source_type == "news"`
- `metadata.review_only == True` AND `metadata.direct_action_allowed == False`
- `match_status in {"medium", "strong"}` — weak/rejected/unknown은 모두 차단
- `news_quality in {"medium", "high"}` — low-quality는 차단
- `title`이 비어 있지 않음
- **quality=high여도 match_status=weak면 gate 통과 불가 (최우선 원칙)**

**Gate 불통 처리**: 조용히 skip. 경고 없음. 빈 Naver impacts(0개)도 정상.

**Naver impact 특성**:
- `category: "news_review"` / `source_type: "news"`
- `impact_score` cap: `NAVER_NEWS_IMPACT_SCORE_CAP = 35`
- `action_hints: ["review_source"]` 고정 — risk_check/pipeline_required 직접 생성 금지
- `review_only: True`, `direct_action_allowed: False` 유지
- `metadata.source_reliability: "title_description_only"`, `lower_confidence_than_dart: True`, `action_queue_urgency_allowed: False`
- `what_it_means: ["Naver 뉴스 제목/요약 기반 검토 후보입니다. 원문을 직접 확인하세요."]`
- warnings 포함: "Naver 뉴스는 title/description 기반이며 DART 공시보다 신뢰도가 낮습니다."

**what_to_watch 연결**: gate 통과 시 `next_action="review"`, reason="뉴스 원문 확인 필요: {제목}". related_filings에 URL 최대 3개.

**구현**: `insights/news_impact.py`에 `_naver_news_passes_gate()`, `_naver_news_to_impact()`, `_naver_news_watch_update()` 3개 함수 추가. `NAVER_NEWS_IMPACT_SCORE_CAP = 35` 상수 추가.

**테스트** (총 170 passed):
- `test_news_impact.py`: weak/rejected/low-quality 차단, high-quality but weak 차단, medium/strong 통과, score cap, metadata fields, risk_check/pipeline 미생성, DART 공존, google_news 차단, partial/missing_key 비실패, review_only 미설정 차단 (12건)

---

## C-2D: News Source 운영 안정화 점검 (2026-05-07)

**429 처리 방식**:
- `urllib.error.HTTPError`를 `except Exception` 앞에서 선별해 `exc.code == 429`를 감지한다.
- 429 발생 시 `naver_news: HTTP 429 Too Many Requests for {code} {name}` warning을 남기고 `rate_limited_count`를 증가한다.
- 429로 일부 target 실패 + 일부 성공 → `status=partial` (raw_items 있음이므로 stale 사용 않음).
- 429로 전체 실패 + stale cache 있음 → stale fallback, `cache_status="stale"`, `stale_cache_used=True`.
- 429로 전체 실패 + cache 없음 → `status=error`, 예외 없이 반환.

**cache/stale fallback 동작**:
- Step 3 fresh cache: `force_refresh=False` + TTL 이내 + `codes_hash`/`params` 일치 → `status=cached`, `cache_status="fresh"`.
- Step 5 stale fallback: fetch 전체 실패 + stale cache 존재 + `_cache_matches` → `status=cached`, `cache_status="stale"`. stale임을 warning에 명시.
- `force_refresh=True` → Step 3 무시, fetch 시도.

**metadata 신규 필드**: `cache_status` ("fresh"/"stale"/"none"), `cache_age_hours`, `stale_cache_used`, `fetch_error_count`, `rate_limited_count`.

**구현**: `insights/news_sources/naver_news.py` 수정.
- `_cache_age_hours()` 헬퍼 추가.
- `_cached_response()` - `stale` 파라미터 추가, `cache_status/cache_age_hours/stale_cache_used` 자동 설정.
- `_build_metadata()` - `cache_status/cache_age_hours/stale_cache_used/fetch_error_count/rate_limited_count` 파라미터 추가.
- fetch 루프 - `urllib.error.HTTPError` 분기 추가, `rate_limited_count` 추적.

**테스트** (총 223 passed, 10개 신규):
- `test_naver_news.py` (7건): force_refresh 무시, params 변경 cache 무효화, 429 partial, 429+stale fallback, 429+no_cache, rate_limited_count, cache_status fresh
- `test_action_queue_news_impacts.py` (2건): naver_only watch → AQ 미생성, news_impacts 비어도 AQ 0개
- `test_snapshot.py` (1건): news_source_items/status가 snapshot targets에 포함

---

## A-7: Action Queue 상세 페이지 Light Design Pass (2026-05-07)

**변경 파일**: `frontend/app/action-queue/page.tsx`

- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- Header: compact화. Dashboard 링크(ArrowLeft) + 제목 + 설명 + generated_at pill + 갱신 버튼.
- Summary cards: `bg-white border-slate-200 shadow-sm` light 스타일로 통일. 10개 카드.
- Status tabs: open/done/snoozed/전체를 tab 버튼으로 표시. active tab blue accent. count badge 포함.
- Filter panel: `bg-white` 카드 안에 4개 필터(중요도/작업유형/출처/검색).
- ActionItemCard: `bg-white rounded-2xl border-slate-200` light card. badge 전부 light 계열.
- Stock Detail 링크: code 있는 항목에서 target 영역을 `/stocks/{code}` Link로 표시. ExternalLink 아이콘 포함.
- user_note 표시: 저장된 메모가 있으면 카드 하단에 `bg-slate-50` 메모 박스로 표시.

유지된 기능: open/done/snoozed/user_note 상태 변경 API 호출 방식 유지. 갱신 버튼 → `POST /api/action-queue/update` 동작 유지. sortItems, 필터, 검색 로직 변경 없음.

---

## A-8: News Impact 상세 페이지 Light Design Pass (2026-05-07)

**변경 파일**: `frontend/app/news-impacts/page.tsx`

- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- Header: compact화. Dashboard 링크(ArrowLeft) + 제목 + 설명 + generated_at pill + 갱신 버튼.
- Summary cards: `bg-white border-slate-200 shadow-sm` light 스타일 10개 카드.
- Quick filter tabs: 6개 tab bar (전체/리스크 점검/검토/최근 7일/DART 공시/Naver 뉴스).
- directionBadge / actionBadge: dark opacity → light (`bg-red-50 text-red-700` 계열).
- ImpactCard: `bg-white rounded-2xl border-slate-200 shadow-sm`. source_type === 'news'면 "Naver 뉴스 원문 보기", 그 외 "공시 원문 보기".
- Naver 탭 empty 시 "weak 뉴스는 impact로 만들지 않는 것이 정상입니다" 문구.

유지된 기능: News Impact scoring/gate/urgency 정책 변경 없음. `refreshNewsImpacts`/`loadNewsImpacts` API 호출 방식 유지.

---

## A-9-1: RunButton + Radar Light Design Pass (2026-05-07)

**변경 파일**: `frontend/components/RunButton.tsx`, `frontend/app/radar/page.tsx`

RunButton:
- loading 상태: `bg-slate-700 text-slate-300` → `bg-slate-200 text-slate-700`
- success message: `text-emerald-400` → `text-emerald-700`
- error message: `text-red-400` → `text-red-700`
- 동작 로직/API payload/callback 변경 없음.

Radar:
- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- 전략 카드 (A–D): `bg-white rounded-2xl border-slate-200 shadow-sm`.
- 탐색 카드 (E–F): `text-red-700 bg-red-50` / `text-orange-700 bg-orange-50`. "고위험 탐색 후보" 배지.
- `/stocks/{code}` 링크: code가 `'-'`가 아닐 때 종목명 + 종목코드 모두 Link 적용.
- E/F 점수 컬럼 헤더: `"점수"` → `"발견/검토 신호"`.

---

## A-9-2: Pipeline Light Design Pass (2026-05-07)

**변경 파일**: `frontend/app/pipeline/page.tsx`

- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- Header: compact card. "실행 결과는 검토 자료 생성 상태이며 투자 결론이 아닙니다" 설명 추가.
- 결과 출력 영역: `bg-slate-50 border-slate-200 text-slate-700` pre block. terminal green 제거.
- input: `bg-white border-slate-200 text-slate-700 placeholder-slate-400` light style.
- candidate chips: `bg-white border-slate-200 text-slate-700`, active = `bg-blue-600 border-blue-600 text-white`.

유지된 기능: `fetchCandidates` → `/api/candidates` 호출 방식 변경 없음. RunButton 실행 액션 (`pipeline`, `pipeline_single`) 변경 없음.

---

## A-9-3: Portfolio Light Design Pass (2026-05-07)

**변경 파일**: `frontend/app/portfolio/page.tsx`, `frontend/components/PortfolioHoldings.tsx`

portfolio/page.tsx:
- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- Header: compact card. "보유/관찰 포지션과 데이터 상태를 검토합니다" 설명.
- PortfolioManager 구분: "시각화 트래커 (브라우저 저장) — legacy" 라벨.

PortfolioHoldings.tsx:
- badge 함수 3개: `severityColor`, `riskLevelBadge`, `actionBadge` 모두 light variant.
- PositionModal: overlay `bg-black/40`, 컨테이너 `bg-white border-slate-200 shadow-lg`.
- Summary cards: `bg-white border-slate-200 shadow-sm`.
- Holdings table: `bg-white border-slate-200`, 헤더 `bg-slate-50`.
- `/stocks/{code}` 링크: `asset_type === 'stock' || 'etf'` 조건으로 Link 추가.
- recommended_actions 행: `suggested_weight_pct` → "{n}% 검토 참고".

유지된 기능: fetchPositions/fetchAnalysis/handleSave/handleDelete/handleUpdateAnalysis 로직 변경 없음.

---

## A-9-4: Debate + DecisionCard Light Design Pass (2026-05-07)

**변경 파일**: `frontend/app/debate/page.tsx`, `frontend/components/DecisionCard.tsx`

debate/page.tsx:
- 전체 배경: `bg-[#F7F8FA] min-h-screen` 래퍼 적용.
- 필터 탭: 라벨: "전체" / "debate 편입 후보" / "debate 제외 판단".
- 결과 헤더: "결정 내역" → "검토 결과 목록".
- `type Filter` 충돌 제거: `FilterType` alias + `FILTER_LABELS` 상수로 분리.

DecisionCard.tsx:
- 카드 컨테이너: `bg-slate-900` → `bg-white shadow-sm`.
- 종목명/ticker: `text-blue-700 hover:underline` + `/stocks/{ticker}` Link.
- include 배지: "debate 편입 후보" / `bg-emerald-50 border-emerald-200 text-emerald-700`.
- exclude 배지: "debate 제외 판단" / `bg-red-50 border-red-200 text-red-700`.
- weight 라벨: "제안 비중" → "검토 참고 비중".

유지된 기능: `fetchDecisions` / Debate 실행 RunButton payload / `onComplete` 변경 없음.

---

## A-10.1: 배포 전 P0/P1 UI Base Fix (2026-05-07)

**변경 파일**: `frontend/app/globals.css`, `frontend/components/PasswordModal.tsx`

globals.css 변경 규칙:
- `color-scheme: dark` → `color-scheme: light`
- `body background: #020617` 금지 → `#F7F8FA` 사용 (body dark background는 first-load flash를 만들 수 있으므로 앞으로도 사용 금지)
- `body color: #f1f5f9` 금지 → `#0f172a` 사용
- scrollbar-track: `#0f172a` → `#f1f5f9`
- scrollbar-thumb: `#334155` → `#cbd5e1`
- `input[type="range"]` track background: `#1e293b` → `#e2e8f0`

PasswordModal.tsx:
- overlay: `bg-black/75` → `bg-slate-950/30`
- modal: `bg-slate-900 border-slate-700` → `bg-white border-slate-200 shadow-xl`
- label 문구: "실행 확인" → "앱 접근 확인"
- input: dark → `bg-white border-slate-200 text-slate-900 placeholder-slate-400 focus:ring-1 focus:ring-blue-100`
- error: `text-red-400` → `text-red-600 bg-red-50 border-red-200 rounded-lg` 블록 스타일

불변 규칙: 인증 로직(`onConfirm`, `onClose`, `pw` 상태, `localStorage/session`) 변경 금지.

---

## A-10.2: PortfolioManager / PortfolioReport Legacy Light Pass (2026-05-08)

**변경 파일**: `frontend/components/PortfolioManager.tsx`, `frontend/components/PortfolioReport.tsx`

PortfolioManager 변경 규칙:
- `Link from 'next/link'` 추가 — 종목 ticker가 있으면 `/stocks/{ticker}` 링크 제공.
- loading skeleton: `bg-slate-800` → `bg-slate-100`.
- 최상단 legacy notice 배너 추가 — "브라우저 저장 시각화 트래커 — 운영 포트폴리오와 별도입니다."
- 모든 카드: `bg-slate-900 border-slate-800` → `bg-white border-slate-200 shadow-sm`.
- tooltip contentStyle: dark → `background: #ffffff, border: #e2e8f0, color: #0f172a`.
- form input: `bg-slate-800 border-slate-700 text-white` → `bg-white border-slate-200 text-slate-900`.
- 종목명: ticker 있으면 `text-blue-700 hover:underline` Link.
- "투자 배분" → "비중 합계" (중립 표현).

PortfolioReport 변경 규칙:
- 컨테이너: `bg-slate-900 border-slate-800` → `bg-white border-slate-200 shadow-sm`.
- select: `bg-slate-800 text-white` → `bg-white text-slate-900 border-slate-200`.
- badge cls: 400계열 dark 색상 → 50/700 light variant.
- 리포트 pre: `bg-slate-800 text-slate-300` → `bg-slate-50 border-slate-200 text-slate-700`.

불변 규칙: `PortfolioManager` localStorage key/저장 구조/계산 로직 변경 금지. `PortfolioReport` RunButton payload/action/handleComplete 변경 금지.
