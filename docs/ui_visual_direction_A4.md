# A-4 Clean Portfolio Dashboard Visual Direction

생성일: 2026-05-07

이 문서는 A-5/A-6 UI 개선을 위한 visual direction spec이다. 이번 단계는 실제 대규모 UI 구현이 아니라, 앞으로 적용할 디자인 방향과 금지선을 고정하는 데 목적이 있다.

## 1. 선택한 방향

선택한 방향은 **2안 — Clean Portfolio Dashboard**다.

현재의 어두운 터미널형 화면에서 벗어나, 더 깔끔하고 현대적인 light dashboard 방향으로 전환한다. 단, 소비자 금융 앱처럼 가볍거나 투자 기회를 강조하는 화면이 아니라, 실전 운용자가 매일 보는 source/status/review board로 유지한다.

핵심 키워드:

- clean
- calm
- professional
- portfolio dashboard
- research assistant
- source/status/review board
- generous whitespace
- rounded cards
- clear hierarchy
- muted colors
- minimal charts
- operational clarity

## 2. 왜 이 방향인가

현재 UI는 운영 데이터의 구성은 갖췄지만, 어두운 터미널 느낌과 높은 정보 밀도 때문에 장시간 반복 사용 시 피로도가 생길 수 있다. Clean Portfolio Dashboard는 다음 장점을 준다.

- 매일 확인할 작업을 더 빠르게 파악할 수 있다.
- source_status, warnings, missing 상태를 숨기지 않으면서도 더 차분하게 보여줄 수 있다.
- 포트폴리오/시장/이벤트/공시뉴스를 같은 운영판 안에서 맥락별로 구분할 수 있다.
- 점수나 라벨이 투자 결론처럼 보이지 않고, 검토 우선순위로 읽히게 만들 수 있다.
- A-5 Dashboard, A-6 Stock Detail로 작게 나눠 적용하기 쉽다.

## 3. 전체 화면 철학

Clean Portfolio Dashboard는 보여주기식 대시보드가 아니다. 사용자가 “오늘 무엇을 확인하고, 어떤 원문을 열어봐야 하는지”를 빠르게 알게 하는 운영 화면이다.

원칙:

- 첫 화면에서 “오늘 확인할 작업”을 가장 먼저 보여준다.
- 포트폴리오, 시장, 이벤트, 뉴스는 보조 맥락으로 보여준다.
- `source_status`, missing, warnings를 숨기지 않는다.
- 점수와 라벨은 투자 결론이 아니라 검토 우선순위/맥락 신호로 표현한다.
- 원문 링크, source path, 다음 작업이 차트보다 우선이다.
- 매수/매도/주문/자동매매 흐름은 만들지 않는다.

## 4. Dashboard 레이아웃 방향

A-5는 Dashboard부터 작게 적용한다.

권장 구조:

### 상단

- 좌측: 인사/운영 요약
- 우측: generated_at, 데이터 업데이트 상태, refresh 안내
- 문구는 투자 기회가 아니라 “오늘 확인할 작업”과 “데이터 상태” 중심

### 첫 번째 영역

가장 먼저 “오늘 확인할 작업”을 둔다.

표시:

- 열린 작업 수
- 중요 작업 수
- Pipeline 필요
- 리스크 점검
- 검토 작업
- 전체 작업 보기 링크

Action Queue는 Dashboard의 중심이다. 작업 수는 투자 신호가 아니라 운영 상태다.

### 두 번째 영역

- 데이터 상태 compact card
- Market Snapshot card
- Upcoming Events card

Market Snapshot은 매매 신호처럼 보이면 안 된다. 시장 리스크 맥락, 데이터 신뢰도, fallback 상태를 함께 보여준다.

### 세 번째 영역

- 공시/뉴스 검토 힌트
- Action Queue preview 또는 주요 작업
- Stock Detail preview가 필요하면 작게

News Impact는 “공시/뉴스 검토 힌트”로 표현한다. impact_score는 투자 점수가 아니라 원문 확인 우선순위다.

### 하단

- legacy/reference 영역은 접기 또는 참고용으로 분리한다.
- KPI, Pipeline link, Recent Decisions가 메인 운영 흐름과 섞이지 않게 한다.

## 5. Stock Detail 레이아웃 방향

A-6 이후 Stock Detail에 적용한다.

권장 구조:

### 상단

- 종목명 (코드)
- pipeline_status
- generated_at
- candidate_status

### 첫 번째 영역

“이 종목에서 다음에 할 일”

표시:

- factsheet 없음/있음
- debate note 없음/있음
- action_queue open 수
- warnings 수
- DART filings 수
- Naver news 후보 수

### 두 번째 영역

- source_status
- missing_sections
- warnings

error는 눈에 띄게, missing은 보조 톤으로, ok는 과하게 강조하지 않는다.

### 세 번째 영역

- Action Queue
- Factsheet / Debate

Action Queue는 종목 상세에서도 원문 확인과 다음 작업의 출발점이다.

### 네 번째 영역

- Radar 발견/검토 신호
- DART 공시 원문 후보
- Naver 뉴스 원문 후보
- 공시/뉴스 검토 힌트

### 하단

- Portfolio

주의:

- 종목 상세는 투자 결론 화면이 아니라 source/status/review 화면이다.
- Naver weak 뉴스는 재검증 필요 review source로만 보인다.
- 원문 링크와 source path가 가장 중요하다.

## 6. Action Queue 레이아웃 방향

Action Queue는 작업 관리 화면처럼 정리한다.

권장 구조:

- open / done / snoozed tabs
- priority filter
- source type filter
- 검색
- 각 작업 카드 또는 row

각 작업 카드/row에 포함할 정보:

- priority
- next_action
- target
- reason
- source_path
- related filings/news links
- stock detail link
- status action

주의:

- 작업 상태 관리이지 매매 액션이 아니다.
- “오늘 할 일” 중심으로 보여준다.
- 완료/보류 상태는 사라지는 것이 아니라 필터로 확인 가능해야 한다.

## 7. 색상/톤 가이드

배경:

- light neutral
- 예: `#F7F8FA`, `#F8FAFC`, `#FFFFFF`

텍스트:

- primary: 거의 검정에 가까운 slate
- secondary: gray/slate
- muted: light gray

강조색:

- blue: 링크, 선택, primary action
- green: 정상/ok
- amber: stale, partial, warning
- red: error, risk, high priority
- purple: 최소 사용

주의:

- 너무 많은 색을 쓰지 않는다.
- 빨간색은 진짜 warning/error/high priority에만 제한한다.
- 수익률/손실처럼 보이는 색 강조가 화면 전체를 지배하지 않게 한다.

## 8. 카드/섹션 스타일 가이드

- rounded card
- thin border
- soft shadow는 최소
- 카드 내부 여백 충분히
- 정보 밀도는 유지하되 답답하지 않게
- 섹션 제목은 명확하게
- 긴 목록은 기본 상위 N개 표시
- source/status/warnings는 compact하게

피할 것:

- glassmorphism 과사용
- gradient 과사용
- 데모용 대형 차트
- 의미 없는 아이콘 남발
- 카드 안에 카드가 과도하게 중첩되는 구조

## 9. Badge / Status 스타일 가이드

source status:

| 내부 값 | 표시 라벨 |
|---|---|
| ok | 정상 |
| cached | 캐시 사용 |
| partial | 일부 수집 |
| stale | 오래된 데이터 |
| missing | 미수집/누락 |
| error | 오류 |
| not_implemented | 미구현 |

priority:

| 내부 값 | 표시 라벨 |
|---|---|
| high | 중요 |
| medium | 보통 |
| low | 낮음 |

action / hint:

| 내부 값 | 표시 라벨 |
|---|---|
| review | 검토 |
| risk_check | 리스크 점검 |
| pipeline_required | Pipeline 실행 필요 |
| data_required | 데이터 보강 필요 |
| debate_rerun | 재심의 필요 |
| monitoring | 모니터링 |

Badge는 투자 판단이 아니라 운영 상태/검토 상태로 보이게 한다.

## 10. Typography / Spacing 가이드

- 페이지 제목: 크고 명확하게
- 카드 제목: 중간 크기, bold
- body: 읽기 쉬운 크기
- metadata/source path: 작고 muted
- 숫자는 크게 쓰되 투자 기회처럼 과장하지 않음
- line-height 충분히
- dense table은 필요한 곳만 사용
- 긴 reason은 요약하고 원문은 title/detail에서 확인

## 11. 하지 말아야 할 디자인

- 매수/매도/주문 CTA 금지
- “추천 종목”, “투자 기회”, “진입 신호” 같은 표현 금지
- flashy chart dashboard 금지
- source_status/warnings 숨기기 금지
- Naver weak news를 중요 뉴스처럼 보이게 만들기 금지
- legacy 영역을 메인 운영 흐름과 섞기 금지
- 모바일 우선으로 정보 밀도를 과하게 낮추기 금지
- Toss식 소비자 앱처럼 지나치게 가볍게 만들기 금지

## 12. A-5 구현 범위 제안

A-5는 Dashboard부터 적용한다.

작게 구현할 범위:

1. Dashboard light theme 기반 레이아웃 정리
2. 상단 greeting/operation summary 추가
3. 오늘 확인할 작업 card 개선
4. 데이터 상태/시장/이벤트 card 정리
5. 공시/뉴스 검토 힌트 card 정리
6. legacy/reference 영역 하단 접기 유지
7. 기존 API 응답 구조 변경 없음

A-5에서 하지 않을 것:

- Stock Detail 전면 개선
- Action Queue 상세 전면 개선
- 백엔드 변경
- Google 뉴스
- 자동매매/주문
- 차트 추가

## 13. A-6 이후로 미룰 것

- Stock Detail light design pass
- Action Queue 상세 페이지 design pass
- history snapshot timeline UI
- Portfolio scenario UI
- 전체 design system 정리
- 반응형/mobile 최적화
- Google 뉴스 source

## 14. 참고 이미지 방향

2안 Clean Portfolio Dashboard mockup을 기준으로 한다.

핵심 특징:

- light theme
- 좌측 사이드바
- 넓은 여백
- rounded cards
- 오늘 확인할 작업 상단 배치
- 데이터 상태/시장/이벤트/공시뉴스 힌트 명확한 카드 구분
- 포트폴리오/종목 미리보기는 보조 영역

이미지 파일은 프로젝트에 넣지 않는다. 이 문서의 방향 설명을 기준으로 A-5/A-6을 진행한다.

