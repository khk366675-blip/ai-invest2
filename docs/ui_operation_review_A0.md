# A-0 UI Operation Review

생성일: 2026-05-07

이 문서는 A-1 Dashboard UI Design Pass를 위한 사전 점검이다. 이번 단계는 UI 구현이 아니라, 현재 운영판이 매일 반복 사용 가능한 의사결정 보조 화면으로 보이는지 확인하고 작은 개선 단위를 정리하는 데 목적이 있다.

## 1. 현재 UI 구조 요약

현재 frontend는 Next.js App Router 기반이다.

- Dashboard: `frontend/app/page.tsx`
  - `/api/dashboard`에서 Market Snapshot, Upcoming Events, Action Queue, News Impact를 한 번에 읽는다.
  - 별도로 `/api/decisions`, `/api/factsheets`, localStorage portfolio도 읽는다.
  - 표시 순서: Page title -> Market Snapshot -> Upcoming Events -> Action Queue -> News Impact -> legacy KPI/Portfolio/Pipeline/Recent Decisions.
- Market Snapshot: `frontend/components/MarketSnapshotCard.tsx`
  - 시장 리스크 미터, 시장 국면, 데이터 품질, warnings, source_status를 표시한다.
  - risk meter가 매매 신호가 아니라 데이터 커버리지와 fallback 맥락을 함께 보여주는 구조다.
- Upcoming Events: `frontend/components/UpcomingEventsCard.tsx`
  - 주요 일정과 예정 일정을 분리하고 중복 표시를 일부 방지한다.
  - source_status와 warnings를 표시한다.
- Action Queue: `frontend/components/ActionQueueCard.tsx`, `frontend/app/action-queue/page.tsx`
  - Dashboard 카드는 open item만 보여준다.
  - 상세 페이지는 open/done/snoozed 필터와 메모/상태 변경을 제공한다.
  - code가 있는 Dashboard item은 `/stocks/{code}`로 이동할 수 있다.
- News Impact: `frontend/components/NewsImpactCard.tsx`, `frontend/app/news-impacts/page.tsx`
  - 공시/뉴스 제목 기반 review hint, filing impact, what_to_watch를 보여준다.
  - 원문 링크를 노출하고, 투자 판단이 아님을 안내한다.
- Stock Detail: `frontend/app/stocks/[code]/page.tsx`
  - 종목별 source/status/review 화면이다.
  - source_status, missing_sections, warnings, Radar, Factsheet, Debate, DART, Naver, News Impact, Action Queue, Portfolio를 한 화면에 보여준다.
- Label helpers: `frontend/lib/labels.ts`
  - 내부 enum/source/status를 한국어 표시용 라벨로 바꾼다.
  - 일부 legacy text는 인코딩 손상처럼 보이는 문자열이 남아 있어 A-1에서 정리 후보다.
- API helper:
  - `frontend/lib/api.ts`는 없다.
  - 각 route handler가 개별적으로 `BACKEND_URL`을 읽어 backend로 proxy한다.

## 2. 실전 운영 관점에서 잘 된 점

- Dashboard가 핵심 운영 산출물인 Market Snapshot, Upcoming Events, Action Queue, News Impact를 한 화면에 모은다.
- Action Queue는 done/snoozed 상태를 Dashboard에서 숨기고 open 중심으로 보여준다.
- Action Queue 상세 페이지에서 상태 변경과 사용자 메모가 가능하다.
- Stock Detail은 종목 하나를 눌렀을 때 factsheet/debate/news/action 흐름을 확인하는 source/status/review 화면으로 기능한다.
- DART 공시와 News Impact는 원문 링크를 제공한다.
- source_status/warnings가 대부분 카드 하단에 남아 있어 실패를 완전히 숨기지 않는다.
- Naver 뉴스는 review-only로 표시하고 weak match를 중요 뉴스처럼 취급하지 않는 방향이 잡혀 있다.
- 자동매매, 주문, 매수/매도 버튼은 없다.

## 3. 문제점 / 노이즈 / 누락

- Dashboard 첫 화면의 가장 중요한 질문인 “오늘 무엇을 확인해야 하는가”보다 Market Snapshot과 Upcoming Events가 먼저 나온다. Action Queue 중심성이 약하다.
- Dashboard 하단에는 legacy KPI, pipeline step, recent decisions 영역이 남아 있다. 일부 텍스트가 인코딩 깨짐처럼 보이고, 현재 Operation Board의 source-of-truth 흐름과 섞여 노이즈가 된다.
- 카드별 source_status/warnings는 존재하지만 흩어져 있어 “현재 운영판 데이터 신뢰 상태”를 한눈에 보기 어렵다.
- Action Queue 카드에서 next action, target, concise reason은 보이지만 source path와 원문 링크의 시각적 우선순위가 아직 낮다.
- high priority count가 많을 경우 모두 긴급해 보일 수 있다. 위험 점검, pipeline 필요, 데이터 보강을 분리해 피로도를 낮출 필요가 있다.
- News Impact 카드는 검토 힌트임을 안내하지만, score/badge가 투자 신호처럼 읽힐 여지가 있다. “원문 확인 우선도” 문구를 더 일관되게 써야 한다.
- Upcoming Events는 macro 일정과 후보/포트폴리오 이벤트가 같은 밀도로 보일 수 있다. 오늘/7일 이내/그 이후 구분이 더 실전적이다.
- Stock Detail은 정보량은 충분하지만 source_status와 next action의 위치가 더 상단에 가까워야 한다.
- `/stocks/{code}` 링크는 ActionQueueCard에는 있으나 NewsImpactCard, Radar list, candidate/portfolio 화면 전반에는 아직 충분히 연결되지 않았다.
- `frontend/lib/labels.ts`와 일부 컴포넌트에 깨진 한글 표시가 남아 있다. A-1에서 UI 표시 문자열 정리가 필요하다.

## 4. A-1에서 바로 고칠 작업 목록

작은 단위로 나눠 순서대로 처리한다.

1. Dashboard 상단에 “오늘 확인할 작업” 요약 블록을 추가하거나 Action Queue 카드를 첫 번째 주요 카드로 올린다.
2. Action Queue 카드에서 각 item의 구조를 `할 일 -> 대상 -> 이유 요약 -> source/original link -> 상태` 순서로 정리한다.
3. Dashboard 상단 또는 Action Queue 카드 안에 open/done/snoozed/high/pipeline/risk 요약을 더 운영자 친화적으로 정리한다.
4. Market Snapshot은 “시장 리스크 맥락”임을 유지하되, risk meter보다 data confidence/source warnings를 더 명확히 보여준다.
5. News Impact 카드 문구를 “검토 우선도”, “원문 확인”, “리스크 점검” 중심으로 통일한다.
6. Upcoming Events를 오늘/7일 이내/이후 또는 주요 일정/일반 일정으로 더 간결하게 정리한다.
7. Dashboard 하단 legacy KPI/Recent Decisions/Pipeline step의 깨진 라벨을 고치거나 접어서 노이즈를 줄인다.
8. Stock Detail로 가는 링크를 NewsImpactCard의 target, Action Queue 상세 페이지 target, Radar/candidate 목록 중 확실한 code가 있는 곳에 소폭 추가한다.
9. source_status/warnings compact summary를 Dashboard 상단에 한 줄로 모으는 방식을 검토한다.
10. `frontend/lib/labels.ts`의 깨진 한국어 라벨을 운영판 문구로 정리한다.

## 5. A-2 이후로 미룰 작업 목록

- Dashboard 전체 레이아웃 재구성.
- 컴포넌트 디자인 시스템 전면 정리.
- 전체 페이지의 정보 IA 재설계.
- 상세 페이지 간 breadcrumb/navigation 체계 정리.
- history snapshot 기반 시계열 비교 UI.
- Portfolio scenario UI 고도화.
- 뉴스 source 실제 확장 또는 Google 뉴스 구현.
- chart 중심의 성과/추세 화면.

## 6. 하지 말아야 할 것

- 매수/매도/주문/자동매매 버튼 추가.
- 점수나 label을 투자 확정 판단처럼 표현.
- Dashboard를 마케팅/데모용 hero 화면처럼 바꾸기.
- 화려한 chart나 animation 추가.
- News Impact 또는 Action Queue urgency 정책 변경.
- backend API 정책 변경.
- Google 뉴스 구현.
- LLM 호출 또는 외부 API 신규 호출.
- source_status/warnings/missing/stale 상태 숨기기.

## 7. Dashboard 정보 우선순위 제안

1. 오늘 확인할 작업
   - open high priority item 수
   - risk_check / pipeline_required / data_required / review count
   - 가장 중요한 item 3~5개
2. 운영판 데이터 상태
   - source_status error/missing/stale count
   - 주요 warning 3개
3. 시장 맥락
   - market_regime, risk_meter, confidence, stale/cache 상태
4. 가까운 일정
   - 오늘/7일 이내 주요 macro/candidate/portfolio event
5. 공시/뉴스 검토 힌트
   - high review priority filing, risk filing, what_to_watch
6. Portfolio 상태
   - cash/risk/new_buy_allowed는 매매 신호가 아니라 운영 capacity로 표시
7. 보조 영역
   - legacy KPI, pipeline step, recent decisions는 접거나 하단 보조로 유지

## 8. Stock Detail 정보 우선순위 제안

1. Header
   - 종목명/코드
   - pipeline_status
   - candidate_status
   - open action count
2. Operational Status
   - source_status error/missing
   - missing_sections
   - warnings
3. Next Review Context
   - Action Queue item
   - News Impact what_to_watch
   - DART/Naver 원문 링크
4. Core Source
   - Factsheet/Debate existence/path/preview
5. Discovery Context
   - Radar 발견 신호
6. Portfolio Context
   - 보유/후보 여부와 비중/메모

## 9. Action Queue 정보 우선순위 제안

1. 상태
   - open / done / snoozed
   - due date / snoozed_until
2. 할 일
   - action_hint 또는 type의 한국어 라벨
3. 대상
   - 종목명/code, `/stocks/{code}` 링크
4. 이유
   - 긴 reason은 요약, 원문은 title 또는 상세에서 보존
5. 원문/source
   - DART filing links, source path, related_event_date
6. 작업 처리
   - done/snoozed/user_note
   - 투자 판단이 아닌 검토 상태 관리로 표시

## 10. A-1 권장 범위

A-1은 “Dashboard Action Queue 중심성 강화 + 깨진/오해되는 운영 문구 정리”까지만 권장한다. 전체 레이아웃을 갈아엎지 말고, 첫 화면에서 오늘 확인할 작업이 더 먼저 보이게 하는 작은 패스를 우선한다.
