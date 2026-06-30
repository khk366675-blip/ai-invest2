# T-1A: 가격 시나리오 기능 구현 작업

## Task 1: Backend 설정 및 데이터 구조 [P0]

### 설명
config.py에 경로 추가, 예시 파일 생성, .gitignore 업데이트

### 하위 작업
- [ ] 1.1: config.py에 `PRICE_SCENARIOS_JSON_PATH` 추가
- [ ] 1.2: data/price_scenarios.example.json 생성
- [ ] 1.3: .gitignore에 data/price_scenarios.json 추가

### 완료 조건
- config.py에 경로 상수 추가됨
- 예시 파일이 git tracked
- 실제 파일이 gitignore 대상

---

## Task 2: Backend API 엔드포인트 구현 [P0]

### 설명
FastAPI 엔드포인트 4개 구현 (GET 전체, GET 개별, PUT, DELETE)

### 하위 작업
- [ ] 2.1: GET /price-scenarios 구현 (전체 목록)
- [ ] 2.2: GET /price-scenarios/{code} 구현 (개별 조회)
- [ ] 2.3: PUT /price-scenarios/{code} 구현 (저장/수정)
- [ ] 2.4: DELETE /price-scenarios/{code} 구현 (삭제)
- [ ] 2.5: 파일 I/O 헬퍼 함수 구현
- [ ] 2.6: code normalize 함수 구현
- [ ] 2.7: validation 로직 구현

### 완료 조건
- 4개 엔드포인트 모두 동작
- 파일 없음/파싱 실패 시 graceful fallback
- code 6자리 normalize 동작
- 잘못된 숫자 값 null 처리
- X-Backend-Token 인증 적용

### 의존성
- Task 1 완료 필요

---

## Task 3: Backend 단위 테스트 [P1]

### 설명
Backend API 엔드포인트 테스트 작성

### 하위 작업
- [ ] 3.1: GET /price-scenarios 테스트
- [ ] 3.2: GET /price-scenarios/{code} 테스트
- [ ] 3.3: PUT /price-scenarios/{code} 테스트
- [ ] 3.4: DELETE /price-scenarios/{code} 테스트
- [ ] 3.5: 파일 없음 시 빈 목록 반환 테스트
- [ ] 3.6: JSON 파싱 실패 시 graceful fallback 테스트
- [ ] 3.7: code normalize 테스트
- [ ] 3.8: 잘못된 숫자 값 null 처리 테스트

### 완료 조건
- 모든 테스트 통과
- pytest 실행 성공

### 의존성
- Task 2 완료 필요

---

## Task 4: Frontend API Route 구현 [P0]

### 설명
Next.js API route 구현 (Backend proxy)

### 하위 작업
- [ ] 4.1: frontend/app/api/price-scenarios/route.ts 구현 (GET)
- [ ] 4.2: frontend/app/api/price-scenarios/[code]/route.ts 구현 (GET, PUT, DELETE)
- [ ] 4.3: backendHeaders() 적용 (X-Backend-Token)
- [ ] 4.4: 오류 처리 구현

### 완료 조건
- API route 동작
- Backend token 헤더 포함
- NEXT_PUBLIC_ prefix 사용 안 함

### 의존성
- Task 2 완료 필요

---

## Task 5: Frontend 컴포넌트 구현 [P0]

### 설명
가격 시나리오 UI 컴포넌트 구현

### 하위 작업
- [ ] 5.1: PriceScenarioCard.tsx 구현 (메인 카드)
- [ ] 5.2: PriceScenarioForm.tsx 구현 (입력 폼)
- [ ] 5.3: PriceScenarioSummary.tsx 구현 (요약 표시)
- [ ] 5.4: 숫자 포맷팅 함수 구현 (천 단위 콤마)
- [ ] 5.5: 저장/삭제 버튼 동작 구현
- [ ] 5.6: 성공/실패 메시지 표시 구현

### 완료 조건
- 3개 컴포넌트 모두 동작
- 입력 폼 8개 필드 표시
- 저장/삭제 버튼 동작
- 요약 표시 동작

### 의존성
- Task 4 완료 필요

---

## Task 6: Stock Detail 페이지 통합 [P0]

### 설명
Stock Detail 페이지에 가격 시나리오 카드 추가

### 하위 작업
- [ ] 6.1: frontend/app/stocks/[code]/page.tsx 수정
- [ ] 6.2: focused 조건 체크 로직 추가
- [ ] 6.3: PriceScenarioCard 컴포넌트 추가
- [ ] 6.4: 비-focused 종목 안내 표시 구현

### 완료 조건
- focused 종목: 가격 시나리오 카드 표시
- 비-focused 종목: 카드 숨김 또는 안내 표시
- 페이지 로드 시 자동 조회

### 의존성
- Task 5 완료 필요

---

## Task 7: Stock Detail API 응답 확장 [P1]

### 설명
Stock Detail API에 price_scenario 필드 추가 (선택 사항)

### 하위 작업
- [ ] 7.1: backend/stock_detail.py 수정
- [ ] 7.2: _load_price_scenario() 함수 추가
- [ ] 7.3: get_stock_detail() 응답에 price_scenario 필드 추가

### 완료 조건
- Stock Detail API 응답에 price_scenario 포함
- 파일 없음 시 null 반환

### 의존성
- Task 2 완료 필요

---

## Task 8: 통합 테스트 및 검증 [P0]

### 설명
전체 기능 통합 테스트 및 검증

### 하위 작업
- [ ] 8.1: Stock Detail에서 focused 종목 가격 시나리오 입력 테스트
- [ ] 8.2: 저장 후 새로고침 시 값 유지 확인
- [ ] 8.3: 비-focused 종목에서 카드 숨김 확인
- [ ] 8.4: 삭제 기능 테스트
- [ ] 8.5: npm run build 통과 확인
- [ ] 8.6: Backend 테스트 통과 확인

### 완료 조건
- 모든 사용자 스토리 동작
- npm run build 통과
- Backend 테스트 통과
- 새로고침 후 값 유지

### 의존성
- Task 6 완료 필요

---

## Task 9: 문서 업데이트 [P1]

### 설명
AGENTS.md 업데이트 및 README 작성

### 하위 작업
- [ ] 9.1: AGENTS.md에 T-1A 섹션 추가
- [ ] 9.2: 가격 시나리오 구조 문서화
- [ ] 9.3: API 엔드포인트 문서화
- [ ] 9.4: 사용 방법 문서화

### 완료 조건
- AGENTS.md 업데이트됨
- 문서가 명확하고 완전함

### 의존성
- Task 8 완료 필요

---

## 작업 순서

```
Task 1 (Backend 설정)
  ↓
Task 2 (Backend API)
  ↓
Task 3 (Backend 테스트) ← 병렬
Task 4 (Frontend API Route)
  ↓
Task 5 (Frontend 컴포넌트)
  ↓
Task 6 (Stock Detail 통합)
  ↓
Task 7 (Stock Detail API 확장) ← 선택 사항
  ↓
Task 8 (통합 테스트)
  ↓
Task 9 (문서 업데이트)
```

## 우선순위 정의

- **P0**: 필수 작업 (핵심 기능)
- **P1**: 중요 작업 (품질 보증)
- **P2**: 선택 작업 (개선 사항)

## 예상 소요 시간

| Task | 예상 시간 |
|------|----------|
| Task 1 | 15분 |
| Task 2 | 1시간 |
| Task 3 | 45분 |
| Task 4 | 30분 |
| Task 5 | 1.5시간 |
| Task 6 | 30분 |
| Task 7 | 30분 |
| Task 8 | 45분 |
| Task 9 | 30분 |
| **총계** | **약 6시간** |
