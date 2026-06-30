# Requirements: Disclosure Priority Queue Redesign

## Introduction

공시/뉴스 검토 힌트 페이지를 "전체 목록 나열"에서 "실전 우선순위 검토 큐"로 재설계한다. 현재 115개 이상의 항목이 한 화면에 펼쳐지는 문제를 해결하고, 사용자가 오늘 우선적으로 확인해야 할 항목을 명확히 파악할 수 있도록 한다.

이 작업은 단순 UI 리디자인이 아니라, 검토 힌트를 실전 우선순위 기준으로 재분류하고 기본 화면에서 핵심 항목만 노출하는 구조적 변경이다.

## Glossary

- **Priority Queue**: 우선순위 기준으로 분류된 검토 큐. 긴급 리스크, Thesis 영향, 관심/보유/Radar 관련, 데이터/원문 확인 필요, 전체 원문 후보 5개 섹션으로 구성
- **Review Hint**: 공시/뉴스 검토 힌트 항목 (NewsImpactItem)
- **검토 우선도 (Review Priority)**: impact_score를 의미하며, 투자 점수가 아닌 원문 확인 우선도
- **Deduplication**: 동일 항목이 여러 큐에 해당될 때 최상위 우선순위 큐에만 표시하는 로직
- **Default Visibility**: 기본 화면에서 펼쳐진 상태로 표시되는 항목 수 제한
- **Collapsible Section**: 기본 접힌 상태로 표시되며 사용자가 클릭해야 펼쳐지는 섹션

## User Stories & Acceptance Criteria

### Requirement 1: Priority Queue 기본 구조

**User Story**: As a user, I want to see review hints organized by priority queues, so that I can focus on the most urgent items first.

#### Acceptance Criteria

1. 페이지는 5개의 priority queue 섹션으로 구성된다:
   - 긴급 리스크 (Urgent Risk)
   - Thesis 영향 (Thesis Impact)
   - 관심/보유/Radar 관련 (Related Holdings)
   - 데이터/원문 확인 필요 (Data Check)
   - 전체 원문 후보 (All Candidates)

2. 각 섹션은 독립적인 collapsible 영역이다

3. 섹션 헤더에는 다음 정보가 표시된다:
   - 섹션 제목 (한글)
   - 해당 큐의 항목 수
   - 펼침/접힘 아이콘

4. Priority view toggle 버튼은 만들지 않는다 (기본 화면이 priority queue view)

5. 기존 "중요 리스크/고우선 검토", "DART 공시 검토 우선도" 섹션은 제거된다

### Requirement 2: 긴급 리스크 큐 (Urgent Risk)

**User Story**: As a user, I want to immediately see urgent risk items, so that I can address critical issues first.

#### Acceptance Criteria

1. 다음 조건 중 하나라도 만족하면 긴급 리스크로 분류:
   - `metadata.importance_hint` in (`legal_risk`, `trading_halt`, `disclosure_risk`, `dilution_risk`)
   - `action_hints` includes `"risk_check"`
   - `impact_score >= 75` AND `direction == "bearish"`

2. 기본 화면에서 Top 5 항목만 표시 (펼쳐진 상태)

3. "더 보기" 버튼 클릭 시 전체 긴급 리스크 항목 표시

4. 항목이 0개인 경우:
   - 빈 상태 메시지: "긴급 리스크 항목 없음"
   - 녹색 체크 아이콘 표시

5. 각 카드에 "긴급 리스크" 배지 표시 (빨간색)

6. 각 카드에 "왜 중요한가" 텍스트 표시:
   - legal_risk → "법적 리스크 확인 필요"
   - trading_halt → "거래정지 관련"
   - disclosure_risk → "공시 리스크"
   - dilution_risk → "지분 희석 가능성"
   - risk_check → "리스크 점검 필요"
   - bearish + high score → "부정적 영향 가능성"

7. 각 카드에 "무엇을 해야 하나" 텍스트 표시:
   - "원문 확인 후 리스크 평가"

### Requirement 3: Thesis 영향 큐 (Thesis Impact)

**User Story**: As a user, I want to see items that may impact my investment thesis, so that I can update my analysis.

#### Acceptance Criteria

1. 다음 조건 중 하나라도 만족하면 Thesis 영향으로 분류:
   - `metadata.importance_hint` in (`positive_contract`, `capex`, `earnings`, `buyback`)
   - `impact_score >= 50` AND `direction == "bullish"`
   - `source_type == "filing"` AND `direction` in (`bullish`, `mixed`) AND `impact_score >= 50`

2. 기본 화면에서 Top 5 항목만 표시 (펼쳐진 상태)

3. "더 보기" 버튼 클릭 시 전체 Thesis 영향 항목 표시

4. 항목이 0개인 경우:
   - 빈 상태 메시지: "Thesis 영향 항목 없음"

5. 각 카드에 "Thesis 영향" 배지 표시 (파란색)

6. 각 카드에 "왜 중요한가" 텍스트 표시:
   - positive_contract → "긍정적 계약 체결"
   - capex → "투자 확대"
   - earnings → "실적 관련"
   - buyback → "자사주 매입"
   - bullish + high score → "긍정적 영향 가능성"

7. 각 카드에 "무엇을 해야 하나" 텍스트 표시:
   - "원문 확인 후 Thesis 업데이트 검토"

### Requirement 4: 관심/보유/Radar 관련 큐 (Related Holdings)

**User Story**: As a user, I want to see items related to my holdings and watchlist, so that I can monitor my portfolio.

#### Acceptance Criteria

1. 다음 조건 중 하나라도 만족하면 관심/보유/Radar 관련으로 분류:
   - `related_portfolio` 배열이 비어있지 않음
   - `related_candidates` 배열에 `status == "portfolio_holding"` 항목 존재
   - `related_candidates` 배열이 비어있지 않음

2. 기본 화면에서 Top 10 항목 표시 (펼쳐진 상태)

3. "더 보기" 버튼 클릭 시 전체 관련 항목 표시

4. 항목이 0개인 경우:
   - 빈 상태 메시지: "관심/보유/Radar 관련 항목 없음"

5. 각 카드에 "관심/보유/Radar" 배지 표시 (보라색)

6. 각 카드에 "왜 중요한가" 텍스트 표시:
   - portfolio 연관 → "보유 종목 관련"
   - candidate 연관 → "관심 종목 관련"

7. 각 카드에 "무엇을 해야 하나" 텍스트 표시:
   - "원문 확인 후 포트폴리오 영향 검토"

### Requirement 5: 데이터/원문 확인 필요 큐 (Data Check)

**User Story**: As a user, I want to see items that need data verification, so that I can improve data quality.

#### Acceptance Criteria

1. 다음 조건 중 하나라도 만족하면 데이터/원문 확인 필요로 분류:
   - `action_hints` includes `"pipeline_required"`
   - `related_candidates` 배열에 `status == "data_required"` 항목 존재
   - `warnings` 배열에 "source", "data", "factsheet", "check" 키워드 포함

2. 기본 화면에서 **접힌 상태**로 표시

3. 섹션 헤더 클릭 시 Top 5 항목 표시

4. "더 보기" 버튼 클릭 시 전체 데이터 확인 항목 표시

5. 항목이 0개인 경우:
   - 빈 상태 메시지: "데이터 확인 필요 항목 없음"

6. 각 카드에 "데이터 확인" 배지 표시 (노란색)

7. 각 카드에 "왜 중요한가" 텍스트 표시:
   - pipeline_required → "분석 자료 생성 필요"
   - data_required → "데이터 보강 필요"
   - warnings → "데이터 품질 확인 필요"

8. 각 카드에 "무엇을 해야 하나" 텍스트 표시:
   - "원문 확인 후 Factsheet 생성 또는 데이터 보강"

### Requirement 6: 전체 원문 후보 큐 (All Candidates)

**User Story**: As a user, I want to access all review hints when needed, so that I don't miss any items.

#### Acceptance Criteria

1. 모든 review hint 항목을 포함 (중복 포함)

2. 기본 화면에서 **접힌 상태**로 표시

3. 섹션 헤더 클릭 시 전체 항목 표시 (기존 정렬 순서 유지)

4. 항목이 0개인 경우:
   - 빈 상태 메시지: "검토 힌트 없음"

5. 배지는 표시하지 않음 (기존 direction/action_hints 배지만 표시)

6. "왜 중요한가", "무엇을 해야 하나" 텍스트는 표시하지 않음

7. 기존 ImpactCard 컴포넌트 그대로 사용

### Requirement 7: Deduplication (중복 제거)

**User Story**: As a user, I don't want to see the same item multiple times in the default view, so that I can review efficiently.

#### Acceptance Criteria

1. 동일 항목이 여러 큐에 해당되는 경우, 다음 우선순위로 분류:
   - 1순위: 긴급 리스크
   - 2순위: Thesis 영향
   - 3순위: 관심/보유/Radar 관련
   - 4순위: 데이터/원문 확인 필요

2. 기본 화면 (Top N 표시)에서는 최상위 우선순위 큐에만 표시

3. "더 보기" 클릭 시에도 해당 큐 내에서만 표시 (다른 큐에 중복 표시 안 함)

4. "전체 원문 후보" 큐는 예외: 모든 항목을 중복 포함하여 표시

5. Deduplication은 `item.id` 또는 `item.source_title + item.source_date` 조합으로 판단

6. 필터/검색 적용 시에도 deduplication 로직 유지

### Requirement 8: 검토 우선도 표시 (Review Priority Display)

**User Story**: As a user, I want to understand that impact_score is a review priority, not an investment score, so that I don't misinterpret it.

#### Acceptance Criteria

1. `impact_score` 표시 시 "검토 우선도" 또는 "원문 확인 우선도" 용어 사용

2. "투자 점수", "매수 점수", "추천 점수", "매력도 점수" 용어 사용 금지

3. 각 카드의 score 배지에 tooltip 추가:
   - "이 점수는 원문을 먼저 확인해야 하는 우선도이며, 투자 판단 점수가 아닙니다."

4. 페이지 하단 disclaimer 텍스트 유지:
   - "공시/뉴스 검토 힌트는 제목 기반 원문 확인 우선순위입니다. 확정 투자판단이 아니며 원문 확인과 분석 자료 생성 여부 검토가 필요합니다."

### Requirement 9: Summary Cards 업데이트

**User Story**: As a user, I want to see priority queue counts in the summary, so that I can understand the overall status at a glance.

#### Acceptance Criteria

1. Summary cards를 다음 순서로 재구성:
   - 긴급 리스크
   - Thesis 영향
   - 관심/보유/Radar
   - 데이터/원문 확인
   - 전체 원문 후보
   - 확인 대상 (What to Watch)

2. 기존 "검토 힌트", "보유종목 연관", "후보 연관", "분석 자료 필요", "데이터 보강 필요" 카드 제거

3. "DART 공시", "고우선 공시", "리스크 공시", "Naver 뉴스" 카드는 유지하되 secondary 정보로 표시

4. 각 카드는 해당 큐의 항목 수를 표시

5. 카드 클릭 시 해당 섹션으로 스크롤 (optional)

### Requirement 10: 기존 필터/검색 유지

**User Story**: As a user, I want to use existing filters and search, so that I can narrow down items within priority queues.

#### Acceptance Criteria

1. 기존 Quick Filter 탭 유지:
   - 전체, 리스크 점검, 원문/상태 확인, 최근 7일, DART 공시, Naver 뉴스

2. 기존 상세 필터 유지:
   - 분류 (source_type)
   - 방향 (direction)
   - 할 일 (action_hints)
   - 검토 우선도 (impact_score threshold)
   - 검색 (text search)

3. 필터/검색은 priority queue 분류 **이후** 적용

4. 필터 적용 시 각 큐의 항목 수가 동적으로 변경

5. 필터 적용 시에도 deduplication 로직 유지

6. 빈 큐는 빈 상태 메시지 표시

### Requirement 11: 원문 링크 및 Stock Detail 링크 유지

**User Story**: As a user, I want to access original sources and stock details, so that I can verify information.

#### Acceptance Criteria

1. 각 카드에 원문 링크 유지:
   - DART 공시: "공시 원문 보기"
   - Naver 뉴스: "Naver 뉴스 원문 보기"

2. 각 카드에 Stock Detail 링크 유지:
   - 종목 코드가 있는 경우: `/stocks/{code}` 링크
   - 종목명 클릭 시 Stock Detail 페이지로 이동

3. 링크는 새 탭에서 열림 (`target="_blank"`)

4. 외부 링크 아이콘 표시 유지

### Requirement 12: What to Watch 섹션 유지

**User Story**: As a user, I want to see "What to Watch" items separately, so that I can track stocks that need monitoring.

#### Acceptance Criteria

1. "확인할 대상" (What to Watch) 섹션은 priority queue와 별도로 유지

2. 기존 WatchCard 컴포넌트 그대로 사용

3. 섹션 위치: priority queue 섹션들 이후, "데이터 상태" 섹션 이전

4. 기존 정렬 및 필터 로직 유지

### Requirement 13: 상태 저장 기능 제외 (DISCLOSURE-QUEUE-2로 분리)

**User Story**: As a user, I understand that state management features will be added in a future update.

#### Acceptance Criteria

1. 다음 기능은 이번 작업에서 **제외**:
   - 확인 완료 표시
   - 항목 숨김
   - 중복 숨김
   - 관심종목 아님 표시

2. 이 기능들은 DISCLOSURE-QUEUE-2 작업으로 분리

3. UI에 "상태 저장 기능은 추후 추가 예정" 안내 표시하지 않음 (기능 없이 자연스럽게 동작)

### Requirement 14: AI 요약/분석 기능 제외

**User Story**: As a user, I understand that AI features are not included in this update.

#### Acceptance Criteria

1. 다음 기능은 이번 작업에서 **제외**:
   - AI 요약 생성
   - AI 분석 추가
   - LLM 호출

2. 기존 `what_it_means` 필드는 그대로 표시 (AI 생성 아님, rule-based)

### Requirement 15: Error Handling 및 Graceful Degradation

**User Story**: As a user, I want the page to work even with old or partial data, so that I don't see crashes.

#### Acceptance Criteria

1. 다음 경우에도 crash 없이 동작:
   - `data.impacts` 배열이 없거나 빈 경우
   - `item.metadata` 필드가 없는 경우
   - `item.related_portfolio` 또는 `item.related_candidates` 필드가 없는 경우
   - `item.action_hints` 배열이 없는 경우
   - `item.warnings` 배열이 없는 경우

2. 필드가 없는 경우 기본값 사용:
   - 배열 필드 → 빈 배열 `[]`
   - 숫자 필드 → `0`
   - 문자열 필드 → `''`

3. 분류 로직에서 필드 접근 시 optional chaining (`?.`) 사용

4. 각 큐가 0개 항목인 경우 빈 상태 메시지 표시

5. 전체 데이터 로딩 실패 시 기존 에러 메시지 표시

### Requirement 16: Build 및 테스트

**User Story**: As a developer, I want the build to pass, so that the changes can be deployed.

#### Acceptance Criteria

1. `npm run build` 명령이 에러 없이 완료

2. TypeScript 타입 에러 없음

3. 기존 테스트가 깨지지 않음 (있는 경우)

4. 다음 시나리오에서 수동 테스트 완료:
   - 전체 데이터 로딩 성공
   - 각 큐에 항목이 있는 경우
   - 각 큐가 비어있는 경우
   - 필터 적용
   - 검색 적용
   - "더 보기" 클릭
   - 섹션 펼침/접힘

## Correctness Properties

### Property 1: Deduplication Correctness
**Given** an item that matches multiple queue criteria  
**When** the priority queues are rendered  
**Then** the item appears in exactly one queue (the highest priority) in the default view  
**And** the item appears in the "All Candidates" queue

### Property 2: Queue Classification Correctness
**Given** a review hint item with specific metadata  
**When** the classification logic runs  
**Then** the item is assigned to the correct queue(s) based on the criteria  
**And** the classification is deterministic (same input → same output)

### Property 3: Default Visibility Correctness
**Given** a priority queue with N items  
**When** the page loads  
**Then** only the specified number of items are visible (5 for Urgent Risk, 5 for Thesis Impact, 10 for Related Holdings)  
**And** "Data Check" and "All Candidates" sections are collapsed

### Property 4: Filter Application Correctness
**Given** a filter is applied  
**When** the priority queues are re-rendered  
**Then** only items matching the filter are shown in each queue  
**And** the deduplication logic still applies  
**And** the queue counts are updated correctly

### Property 5: No Crash on Missing Data
**Given** an item with missing or null fields  
**When** the classification and rendering logic runs  
**Then** no JavaScript errors occur  
**And** the item is classified using default values  
**And** the card renders with available data only

## Out of Scope

다음 항목은 이번 작업 범위에 포함되지 않는다:

1. 상태 저장 기능 (확인 완료, 숨김, 중복 숨김, 관심종목 아님) → DISCLOSURE-QUEUE-2
2. AI 요약/분석 기능
3. Backend API 변경 (기존 `/api/news-impacts` 엔드포인트 그대로 사용)
4. 새로운 데이터 수집 로직
5. DART/Naver 수집 로직 변경
6. Factsheet/Report/Radar/Action Queue 연동 변경
7. 자동 새로고침 기능
8. 알림 기능
9. 모바일 앱 대응 (반응형 웹은 유지)

## Dependencies

- 기존 `/api/news-impacts` API 응답 구조 유지
- 기존 `NewsImpactItem`, `NewsImpactsData` 타입 유지
- 기존 `labelActionHint`, `labelImpactDirection` 등 label 함수 유지
- 기존 `ImpactCard`, `WatchCard` 컴포넌트 재사용 가능

## Success Metrics

1. 기본 화면에서 표시되는 항목 수: 115+ → 20~25개 (Top 5 + Top 5 + Top 10)
2. 사용자가 스크롤 없이 볼 수 있는 핵심 정보 증가
3. 긴급 리스크 항목을 놓치는 경우 감소
4. 페이지 로딩 시간 변화 없음 (분류 로직은 클라이언트 사이드)
5. Build 시간 변화 없음
