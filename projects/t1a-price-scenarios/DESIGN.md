# T-1A: 가격 시나리오 기능 설계

## 개요

집중 검토 종목에 대해 매수 관심가, 목표가, 손절가 등 가격 시나리오를 기록하고 관리하는 기능.

**핵심 원칙**:
- 집중 검토 종목에만 노출 (FO-1 연동)
- 사용자 수동 입력/수정 구조
- 자동매매/주문 기능 아님
- 개인 로컬 상태 파일 (gitignore 대상)
- 차트/이동평균선은 T-1B/T-1C에서 추가 예정

## 데이터 구조

### 저장 파일

**`data/price_scenarios.json`** (gitignore 대상, 사용자 로컬)

```json
{
  "items": [
    {
      "code": "003030",
      "name": "세아제강지주",
      "analysis_date": "2026-05-09",
      "buy_zone_low": 120000,
      "buy_zone_high": 130000,
      "target_price": 155000,
      "stop_loss": 112000,
      "current_price_note": "현재가가 20일선 위에서 유지되는지 확인",
      "technical_note": "거래량 동반 돌파 여부 확인",
      "scenario_note": "저PBR 재평가 조건은 ROE 개선과 공급계약 세부 확인",
      "created_at": "2026-05-09T18:20:00",
      "updated_at": "2026-05-09T18:20:00"
    }
  ]
}
```

**`data/price_scenarios.example.json`** (git tracked, 예시 파일)

### 필드 정의

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| `code` | string | Y | 종목코드 (6자리 normalize) |
| `name` | string | Y | 종목명 |
| `analysis_date` | string | Y | 분석 기준일 (YYYY-MM-DD) |
| `buy_zone_low` | number\|null | N | 매수 관심가 하단 (원) |
| `buy_zone_high` | number\|null | N | 매수 관심가 상단 (원) |
| `target_price` | number\|null | N | 목표가 (원) |
| `stop_loss` | number\|null | N | 손절가 (원) |
| `current_price_note` | string | N | 현재가 메모 |
| `technical_note` | string | N | 기술적 분석 메모 |
| `scenario_note` | string | N | 시나리오 메모 |
| `created_at` | string | Y | 생성 시각 (ISO 8601) |
| `updated_at` | string | Y | 수정 시각 (ISO 8601) |

## Backend API 설계

### 엔드포인트

#### 1. GET `/price-scenarios`

전체 가격 시나리오 목록 조회.

**Response**:
```json
{
  "items": [
    {
      "code": "003030",
      "name": "세아제강지주",
      "analysis_date": "2026-05-09",
      "buy_zone_low": 120000,
      "buy_zone_high": 130000,
      "target_price": 155000,
      "stop_loss": 112000,
      "current_price_note": "...",
      "technical_note": "...",
      "scenario_note": "...",
      "created_at": "2026-05-09T18:20:00",
      "updated_at": "2026-05-09T18:20:00"
    }
  ]
}
```

**Error handling**:
- 파일 없음 → `{"items": []}`
- JSON 파싱 실패 → `{"items": []}`

#### 2. GET `/price-scenarios/{code}`

특정 종목의 가격 시나리오 조회.

**Response**:
```json
{
  "code": "003030",
  "name": "세아제강지주",
  "analysis_date": "2026-05-09",
  "buy_zone_low": 120000,
  "buy_zone_high": 130000,
  "target_price": 155000,
  "stop_loss": 112000,
  "current_price_note": "...",
  "technical_note": "...",
  "scenario_note": "...",
  "created_at": "2026-05-09T18:20:00",
  "updated_at": "2026-05-09T18:20:00"
}
```

**Error handling**:
- 종목 없음 → `HTTP 404 {"detail": "Price scenario not found"}`
- 파일 없음 → `HTTP 404 {"detail": "Price scenario not found"}`

#### 3. PUT `/price-scenarios/{code}`

가격 시나리오 저장/수정.

**Request body**:
```json
{
  "name": "세아제강지주",
  "analysis_date": "2026-05-09",
  "buy_zone_low": 120000,
  "buy_zone_high": 130000,
  "target_price": 155000,
  "stop_loss": 112000,
  "current_price_note": "...",
  "technical_note": "...",
  "scenario_note": "..."
}
```

**Response**:
```json
{
  "ok": true,
  "item": {
    "code": "003030",
    "name": "세아제강지주",
    "analysis_date": "2026-05-09",
    "buy_zone_low": 120000,
    "buy_zone_high": 130000,
    "target_price": 155000,
    "stop_loss": 112000,
    "current_price_note": "...",
    "technical_note": "...",
    "scenario_note": "...",
    "created_at": "2026-05-09T18:20:00",
    "updated_at": "2026-05-09T18:20:00"
  }
}
```

**Validation**:
- `code`: 6자리 문자열로 normalize
- `name`: 필수
- `analysis_date`: YYYY-MM-DD 형식
- 숫자 필드: null 또는 양수
- 잘못된 숫자 값 → null로 처리

**Error handling**:
- Validation 실패 → `HTTP 400 {"detail": "..."}`
- 파일 쓰기 실패 → `HTTP 500 {"detail": "Failed to save price scenario"}`

#### 4. DELETE `/price-scenarios/{code}`

가격 시나리오 삭제.

**Response**:
```json
{
  "ok": true
}
```

**Error handling**:
- 종목 없음 → `HTTP 404 {"detail": "Price scenario not found"}`

### 파일 I/O 정책

- **인코딩**: UTF-8
- **파일 없음**: `{"items": []}` graceful fallback
- **JSON 파싱 실패**: 앱 전체 크래시 방지, 빈 목록 반환
- **잘못된 숫자 값**: null 또는 빈 값으로 처리
- **code normalize**: 6자리 문자열 (앞에 0 채움)

### Backend 인증

- `X-Backend-Token` 헤더 필요 (B-1 정책 준수)
- `BACKEND_API_TOKEN` 환경 변수 사용

## Frontend 설계

### API Route (Next.js Proxy)

#### `frontend/app/api/price-scenarios/route.ts`

```typescript
// GET /api/price-scenarios
// PUT /api/price-scenarios (전체 목록 조회용)
```

#### `frontend/app/api/price-scenarios/[code]/route.ts`

```typescript
// GET /api/price-scenarios/{code}
// PUT /api/price-scenarios/{code}
// DELETE /api/price-scenarios/{code}
```

**인증 처리**:
- `backendHeaders()` 사용 (BACKEND_API_TOKEN 포함)
- `NEXT_PUBLIC_*` prefix 사용 금지 (브라우저 노출 방지)

### Stock Detail UI

#### 표시 조건

- `focused.is_focused === true`인 종목에만 "가격 시나리오" 섹션 표시
- `focused === false` 또는 `focused === null`인 종목:
  - 섹션 숨김 또는 작은 안내 표시
  - 안내 문구: "집중 검토 종목으로 표시하면 가격 시나리오를 기록할 수 있습니다."

#### 카드 구조

**제목**: "가격 시나리오"

**입력 필드**:
1. 분석 기준일 (date input)
2. 매수 관심가 하단 (number input, 원 단위)
3. 매수 관심가 상단 (number input, 원 단위)
4. 목표가 (number input, 원 단위)
5. 손절가 (number input, 원 단위)
6. 현재가 메모 (textarea)
7. 기술적 분석 메모 (textarea)
8. 시나리오 메모 (textarea)

**버튼**:
- "가격 시나리오 저장" (primary)
- "초기화" 또는 "삭제" (secondary)

**저장 성공 메시지**:
- "가격 시나리오를 저장했습니다"

**저장 실패 메시지**:
- "가격 시나리오 저장 실패"

#### 요약 표시

저장된 값이 있으면 카드 상단에 요약 표시:

```
매수 관심가: 120,000 ~ 130,000원
목표가: 155,000원
손절가: 112,000원
분석 기준일: 2026-05-09
```

**숫자 포맷**:
- 천 단위 콤마 구분
- "원" 단위 표시

### 컴포넌트 구조

```
frontend/components/
  PriceScenarioCard.tsx       # 가격 시나리오 카드 (Stock Detail용)
  PriceScenarioForm.tsx       # 입력 폼
  PriceScenarioSummary.tsx    # 요약 표시
```

## 용어 정리

| 한글 | 영문 | 설명 |
|------|------|------|
| 매수 관심가 | Buy Zone | 매수를 고려하는 가격 범위 |
| 목표가 | Target Price | 목표 수익 실현 가격 |
| 손절가 | Stop Loss | 손실 제한 가격 |
| 가격 시나리오 | Price Scenario | 가격 관련 계획 전체 |
| 기술적 분석 메모 | Technical Note | 차트/지표 관련 메모 |
| 시나리오 메모 | Scenario Note | 전체 시나리오 설명 |

## 제약 사항

### 구현하지 않는 것

1. **자동 주문/자동매매 기능**
2. **현재가 자동 수집/차트 구현** (T-1B/T-1C에서 추가)
3. **이동평균선 계산** (T-1B/T-1C에서 추가)
4. **Report 저장/편집 기능**
5. **Debate 기능 추가**
6. **Portfolio 편입 연결**
7. **portfolio_positions.csv 수정**

### 안전 정책

- 개인 로컬 상태 파일 (gitignore 대상)
- 자동매매/주문 기능 없음
- 투자 추천/신호 아님
- 사용자 수동 입력/관리 전용

## 테스트 요구사항

### Backend 테스트

1. `price_scenarios.json` 파일 없을 때 GET이 빈 목록 반환
2. PUT으로 종목별 시나리오 저장/수정
3. DELETE로 삭제
4. code normalize 6자리 확인
5. 잘못된 숫자 값 null 처리
6. JSON 파싱 실패 시 graceful fallback

### Frontend 테스트

1. Stock Detail에서 focused 종목만 가격 시나리오 섹션 표시
2. focused가 아닌 종목에서는 섹션 숨김 또는 안내 표시
3. 저장 후 새로고침해도 값 유지
4. `npm run build` 통과

## 파일 변경 목록

### Backend

- `backend/main.py` - 엔드포인트 추가
- `config.py` - `PRICE_SCENARIOS_JSON_PATH` 추가
- `.gitignore` - `data/price_scenarios.json` 추가
- `data/price_scenarios.example.json` - 예시 파일 생성

### Frontend

- `frontend/app/api/price-scenarios/route.ts` - 신규
- `frontend/app/api/price-scenarios/[code]/route.ts` - 신규
- `frontend/components/PriceScenarioCard.tsx` - 신규
- `frontend/components/PriceScenarioForm.tsx` - 신규
- `frontend/components/PriceScenarioSummary.tsx` - 신규
- `frontend/app/stocks/[code]/page.tsx` - PriceScenarioCard 추가
- `frontend/lib/backend.ts` - 필요 시 helper 추가

## 다음 단계 (T-1B/T-1C)

1. 차트 구현 (가격선 표시)
2. 이동평균선 계산 및 표시
3. 가격 시나리오 선 표시 (매수 관심가, 목표가, 손절가)
4. 현재가 자동 수집
5. 차트 위 시나리오 오버레이

## 참고

- FO-1 집중 검토 종목 기능 (AGENTS.md)
- B-1 보안 정책 (AGENTS.md)
- Stock Detail 구조 (backend/stock_detail.py)
