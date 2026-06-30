# PROJECT STATE AUDIT FOR RISK AND PRICE AI

**생성일**: 2026-05-10  
**목적**: Risk 점수 통합 및 유료 가격 시나리오 AI 옵션 작업 전 현재 상태 파악  
**범위**: 코드 수정 없이 기존 구조 조사 및 보고서 작성만 수행

---

## 1. 프로젝트 구조 요약

### 1.1 Backend/Frontend 연결 구조

**Backend (FastAPI)**:
- 위치: `backend/main.py`
- 실행: `uvicorn backend.main:app --reload --port 8000`
- 역할: Python 기반 데이터 수집/분석 로직 API 제공
- 주요 엔드포인트:
  - `/dashboard` - 통합 Dashboard 데이터
  - `/market/snapshot` - Market Snapshot
  - `/action-queue` - Action Queue
  - `/news-impacts` - News Impact
  - `/stocks/{code}/detail` - Stock Detail
  - `/prices` - 현재가 조회 (FDR → pykrx fallback)
  - `/prices/history` - 가격 히스토리 (차트용)
  - `/factsheets/{code}/ai-enrichment/status` - AI 보강 상태 조회
  - `/factsheets/{code}/ai-enrichment` - AI 보강 실행
  - `/portfolio/positions` - Portfolio 상태 조회
  - `/events/macro-manual` - 매크로 이벤트 CRUD

**Frontend (Next.js)**:
- 위치: `frontend/`
- 실행: `npm run dev` (port 3000)
- 역할: React 기반 UI, Backend API proxy
- API proxy 구조: `frontend/app/api/**/*.ts` → Backend 호출
- 보안: `backendHeaders()` 함수로 `X-Backend-Token` server-side 전달

**API Proxy 패턴**:
```
Browser → Next.js API route (/api/...) → Backend FastAPI (/...)
```
- 브라우저는 Backend URL을 직접 알지 못함
- `BACKEND_API_TOKEN`은 server-side only (브라우저 노출 금지)
- `NEXT_PUBLIC_*` prefix 사용 금지

### 1.2 주요 실행 명령어

**일일 운영 루틴** (Windows PowerShell):
```powershell
# 1. Radar 실행 (A-D 기본, E/F는 --include-high-risk 필요)
.\.venv\Scripts\python.exe run_radar.py --radar all

# 2. Operation Board 갱신
.\.venv\Scripts\python.exe -m operations.refresh_board --cleanup-generated --market-regime auto

# 3. History Snapshot 저장
.\.venv\Scripts\python.exe -m history.snapshot save --overwrite

# 편의 스크립트
.\scripts\daily_run.bat          # 전체 루틴
.\scripts\refresh_only.bat       # refresh_board만
.\scripts\dev_start.bat          # 개발 서버 시작
```

**Backend 테스트**:
```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

**Frontend 빌드**:
```powershell
cd frontend
npm run build
```

---

## 2. 완료 작업 검증

### 2.1 Action Queue Macro Events 제거 (완료)

**파일**: `insights/action_queue.py`  
**변경**: `_upcoming_event_items()` 함수에 `category == "macro"` 필터 추가  
**검증**: Action Queue 관련 17개 테스트 모두 통과  
**영향**: 매크로 이벤트는 "예정 이벤트" 섹션에만 표시, Action Queue에서 제외

### 2.2 Macro Events UI 관리 기능 (완료)

**Backend API**:
- `POST /events/macro-manual` - 이벤트 생성/수정
- `DELETE /events/macro-manual/{event_id}` - 이벤트 삭제

**Frontend**:
- `MacroEventManager.tsx` - CRUD UI 컴포넌트
- `MacroEventsStrip.tsx` - "이벤트 관리" 버튼 통합

**데이터 저장**: `data/macro_events.json` (JSON format 우선, YAML fallback)  
**검증**: `npm run build` 통과 (38 pages generated)

### 2.3 Debate v2 핵심논거 요약 추출 로직 수정 (완료)

**파일**: `frontend/components/DecisionCard.tsx`  
**변경**: Markdown 정제, Header 필터, Heading 우선 추출, Agent별 키워드 전략  
**검증**: `npm run build` 통과 (36 pages generated)  
**영향**: Debate v2 결과 화면에서 핵심논거가 깔끔하게 표시됨

---

## 3. Risk 점수 통합 준비

### 3.1 현재 Market Snapshot 구조

**파일**: `market/snapshot.py`, `market/regime.py`, `market/data.py`

**Market Snapshot 출력 구조** (`data/market_snapshot.json`):
```json
{
  "generated_at": "2026-05-10T14:30:00",
  "date": "2026-05-10",
  "title": "K-Market Risk Meter",
  "market_regime": "neutral",
  "risk_meter": 50,
  "risk_label": "Neutral",
  "summary_bullets": ["..."],
  "key_takeaways": ["..."],
  "components": {
    "kospi_trend": {"score": 50, "reason": "ok"},
    "kosdaq_trend": {"score": 50, "reason": "ok"},
    "breadth": {"score": 50, "reason": "ok"},
    "flows": {"score": 50, "reason": "ok"},
    "fx": {"score": 50, "reason": "ok"},
    "rates": {"score": 50, "reason": "ok"},
    "theme_concentration": {"score": 50, "reason": "ok"}
  },
  "global_assets": {
    "sp500": {"value": 5800, "change_1d_pct": 0.5, ...},
    "nasdaq100": {...},
    "vix": {...},
    "usdkrw": {...},
    "dxy": {...},
    "us10y": {...},
    "gold": {...},
    "silver": {...},
    "wti": {...}
  },
  "korea_market": {
    "kospi": {...},
    "kosdaq": {...},
    "breadth": {...},
    "korea_meter": {...}
  },
  "macro_summary": {
    "global_risk": "확인 필요",
    "korea_health": "우호적",
    "fx_pressure": "부담 요인",
    "commodity_pressure": "확인 필요",
    "one_line": "..."
  },
  "source_status": {
    "market_data_fdr": "ok",
    "market_data_pykrx": "ok",
    "market_data": "ok",
    "market_data_cache": "fresh",
    "market_data_freshness": "live",
    "market_data_fx": "ok",
    "market_data_rates": "ok:bok",
    "market_data_manual": "missing",
    "market_macro_assets_cache": "fresh"
  },
  "warnings": [],
  "inputs": {...}
}
```

**Risk Meter 계산 로직** (`market/regime.py`):
- 7개 component 점수 (0-100) 평균
- `risk_meter < 35` → `risk_off`
- `35 ≤ risk_meter < 60` → `neutral`
- `60 ≤ risk_meter < 80` → `risk_on`
- `risk_meter ≥ 80` → `risk_on` + "Overheated" 경고

### 3.2 Risk 점수 통합 예상 수정 파일

**Backend**:
1. `market/snapshot.py` - Risk 점수 파일 읽기 로직 추가
2. `market/regime.py` - Risk 점수를 component로 추가 (선택)
3. `config.py` - Risk 점수 파일 경로 상수 추가

**Frontend**:
1. `frontend/components/MarketSnapshotCard.tsx` - Risk 점수 표시 UI 추가
2. `frontend/lib/labels.ts` - Risk 점수 라벨 함수 추가 (선택)

### 3.3 Risk 점수 통합 추천 필드명

**Market Snapshot JSON에 추가할 필드**:
```json
{
  "risk_scores": {
    "005930": {
      "code": "005930",
      "name": "삼성전자",
      "risk_score": 75,
      "as_of": "2026-05-09",
      "source": "manual",
      "note": "..."
    }
  },
  "source_status": {
    "risk_scores": "ok" | "missing" | "stale" | "error"
  }
}
```

**또는 별도 엔드포인트**:
- `GET /risk-scores` - 전체 Risk 점수 조회
- `GET /risk-scores/{code}` - 특정 종목 Risk 점수 조회

**Risk 점수 정책** (사용자 요구사항):
- 높을수록 위험
- 수동 생성 (자동 계산 없음)
- stale 경고 없음 (수동 업데이트 기준)
- Macro Board + 가격 시나리오 AI 입력값에만 사용
- 파일 위치: `C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\05_Risk`

---

## 4. 가격 시나리오 AI 옵션 준비

### 4.1 현재 무료 자동 초안 구조

**파일**: `frontend/lib/priceScenarioAutoDraft.ts`

**자동 초안 생성 조건**:
- `focused.is_focused === true`
- `/api/prices/history` 차트 데이터 정상 로딩
- 저장된 `price_scenarios.json` 항목 없음
- 사용자가 현재 폼에 직접 입력 시작하지 않음
- 해당 화면 로드에서 자동 초안 아직 생성 안 됨

**자동 초안 생성 금지**:
- 비집중 검토 종목
- 이미 저장된 가격 시나리오 존재
- 가격 데이터 부족 또는 차트 로딩 실패
- 사용자가 수동 입력 중
- 자동 초안이 이미 생성되었고 사용자가 지운 경우

**사용하는 무료 차트 지표**:
- 현재가/최근 종가
- MA20/MA60/MA120
- 최근 20일/60일 수익률
- 120일 고점/저점 및 고점 대비 낙폭
- 52주권 고점/저점
- 피보나치 0.382/0.5/0.618 후보
- OHLC가 있으면 ATR14
- 최근 거래량 변화 요약

**현재 국면 분류**:
- 장기 박스권
- 추세 초입
- 추세 진행 중 눌림목
- 과열/급등 구간
- 하락 추세 또는 회복 전
- 판단 보류

**가격 반올림 로직**: 가격대별 반올림 단위 (5원 ~ 1,000원)

### 4.2 유료 가격 시나리오 AI 추가 예상 수정 파일

**Backend**:
1. `backend/main.py` - 새 엔드포인트 추가
   - `POST /price-scenarios/{code}/ai-suggest` - AI 가격 시나리오 제안
2. `stock_db/price_scenario_ai.py` (신규) - AI 가격 시나리오 생성 로직
3. `config.py` - AI 모델 설정, 비용 추정 상수 추가

**Frontend**:
1. `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts` (신규) - API proxy
2. `frontend/components/PriceScenarioForm.tsx` - "AI 제안 받기" 버튼 추가
3. `frontend/components/PriceScenarioAIModal.tsx` (신규) - AI 제안 승인 모달

### 4.3 유료 가격 시나리오 AI 정책 (사용자 요구사항)

**핵심 원칙**:
- 가격을 새로 발명하지 않고 기존 기술적 후보를 재정렬/조정
- 결과는 자동 저장 안 함 (사용자가 "이 값으로 저장" 클릭 필요)
- 승인 모달 필수 (비용 추정 표시)
- Risk 점수를 입력값으로 사용

**AI 입력값**:
- 현재 무료 자동 초안의 모든 지표
- Risk 점수 (높을수록 손절가를 더 보수적으로 설정)
- Factsheet 요약 (선택)
- Report 요약 (선택)

**AI 출력값**:
- 분할매수 진입가 3개 (entry_price_1/2/3)
- 목표가 3개 (target_price_1/2/3)
- 손절가 (stop_loss)
- 현재 국면 (market_phase)
- 리스크 관리 메모 (risk_management_note)
- 계산 근거 (auto_draft_basis)

**비용 추정**:
- 모델: `claude-haiku-4-5-20251001` (저렴한 모델)
- 예상 input tokens: 8,000 ~ 12,000
- 예상 output tokens: 1,000 ~ 1,500
- 예상 비용: $0.01 ~ $0.02 per request

---

## 5. Factsheet/Report/Debate 연결 구조

### 5.1 Factsheet 생성 흐름

**Basic Factsheet** (무료):
```
run_pipeline.py --basic-only
→ stock_db/main.py::build_one(basic_only=True)
→ obsidian/writer_basic.py::save_basic_factsheet()
→ data/factsheets/{종목명}.md
```

**Enriched Factsheet** (유료):
```
Stock Detail "AI로 기초자료 보강" 버튼 클릭
→ frontend/app/api/factsheets/[code]/ai-enrichment/route.ts
→ backend/main.py::run_ai_enrichment_endpoint()
→ stock_db/ai_enrichment.py::run_ai_enrichment()
→ stock_db/main.py::build_one(basic_only=False)
→ obsidian/writer.py::save_stock_note()
→ data/factsheets/{종목명}.md (enriched)
```

**Factsheet metadata 구조**:
```yaml
---
종목명: "삼성전자"
종목코드: "005930"
factsheet_type: basic | enriched
generated_at: "2026-05-10T14:30:00"
data_source_hash: "abe2000a7b80f770"
ai_enrichment_used: false | true
ai_enrichment_model: null | "claude-haiku-4-5-20251001"
ai_enrichment_generated_at: null | "2026-05-10T14:30:00"
ai_enrichment_source_hash: null | "abe2000a7b80f770"
ai_enrichment_estimated_cost: null
---
```

### 5.2 Report 생성 흐름

**Report는 사용자가 수동으로 작성**:
- 위치: `C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\02_Reports`
- Factsheet 기반으로 사용자가 Obsidian에서 작성
- Report 저장 기능은 금지 (사용자가 직접 작성)

### 5.3 Debate v2 실행 흐름

**Debate v2 Input Pack 생성**:
```
debate_agent/src/input_pack.py::build_debate_input_pack()
→ Report 우선 (report_primary)
→ Report 없으면 Factsheet fallback (factsheet_fallback)
→ Debate Input Pack 생성 (24,000자 제한)
```

**Debate v2 실행**:
```
backend/main.py::run_debate()
→ debate_agent/src/main.py
→ debate_agent/src/debate_v2.py
→ Bull/Bear/Skeptical 3개 Agent 실행
→ Synthesis 생성
→ debate_agent/decisions/{종목명}_{날짜}.json
→ Finance_AI_Vault/03_Portfolio/notes/{종목명}_debate_v2_{날짜}.md
```

**Debate v2 정책**:
- 선택적 premium deep review 도구
- Dashboard/refresh_board/Action Queue에서 자동 실행 금지
- "Debate 없음" 작업 생성 금지
- 매수/매도/주문/포트폴리오 편입 결정 금지

---

## 6. 영향 범위 주의점

### 6.1 Risk 점수 통합 시 주의사항

**영향받는 모듈**:
1. **Market Snapshot** - Risk 점수 읽기 로직 추가
2. **Dashboard** - Risk 점수 표시 UI 추가
3. **가격 시나리오 AI** - Risk 점수를 입력값으로 사용

**영향받지 않아야 하는 모듈**:
- Action Queue (Risk 점수는 작업 생성 기준이 아님)
- Portfolio (Risk 점수는 편입 결정 기준이 아님)
- Debate (Risk 점수는 Debate 입력값이 아님)
- Radar (Risk 점수는 후보 선정 기준이 아님)

**주의사항**:
- Risk 점수는 "높을수록 위험"
- Risk 점수는 수동 생성 (자동 계산 없음)
- Risk 점수 파일 없음/stale은 경고 없음 (수동 업데이트 기준)
- Risk 점수는 매매 신호가 아님 (참고 지표)

### 6.2 가격 시나리오 AI 추가 시 주의사항

**영향받는 모듈**:
1. **PriceScenarioForm** - "AI 제안 받기" 버튼 추가
2. **Backend API** - 새 엔드포인트 추가
3. **AI Enrichment 패턴 재사용** - 승인 모달, 비용 추정, confirm 가드

**영향받지 않아야 하는 모듈**:
- 무료 자동 초안 로직 (기존 유지)
- 차트 표시 로직 (기존 유지)
- Portfolio (AI 제안은 자동 편입 안 됨)
- Report/Debate (AI 제안은 자동 저장 안 됨)

**주의사항**:
- AI 제안은 자동 저장 안 됨 (사용자가 "이 값으로 저장" 클릭 필요)
- 승인 모달 필수 (비용 추정 표시)
- 가격을 새로 발명하지 않고 기존 기술적 후보를 재정렬/조정
- Risk 점수를 입력값으로 사용 (높을수록 보수적 손절가)

---

## 7. 검증 명령어 정리

### 7.1 Backend 테스트

```powershell
# 전체 테스트
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# 특정 테스트 파일
.\.venv\Scripts\python.exe -m pytest backend\tests\test_ai_enrichment.py -v

# 특정 테스트 함수
.\.venv\Scripts\python.exe -m pytest backend\tests\test_ai_enrichment.py::test_enrichment_status_basic_factsheet -v
```

### 7.2 Frontend 빌드

```powershell
cd frontend
npm run build
```

**성공 기준**: `✓ Compiled successfully` + `X pages generated`

### 7.3 Market Snapshot 갱신

```powershell
.\.venv\Scripts\python.exe -m market.snapshot
```

**출력 파일**:
- `data/market_snapshot.json`
- `data/market_snapshot.md`

### 7.4 Action Queue 갱신

```powershell
.\.venv\Scripts\python.exe -m insights.action_queue
```

**출력 파일**:
- `data/action_queue.json`
- `data/action_queue.md`

---

## 8. 불일치/리스크/추천 작업

### 8.1 발견된 불일치

**없음** - 최근 3개 작업 모두 정상 완료 및 검증됨

### 8.2 잠재적 리스크

1. **Risk 점수 파일 위치**:
   - 예정: `C:\Users\khdkf\OneDrive\문서\Finance_AI_Vault\05_Risk`
   - 리스크: OneDrive 동기화 지연 시 파일 읽기 실패 가능
   - 완화: `source_status` + graceful fallback (파일 없음 = 경고 없음)

2. **가격 시나리오 AI 비용**:
   - 예상: $0.01 ~ $0.02 per request
   - 리스크: 사용자가 반복 클릭 시 비용 누적
   - 완화: 승인 모달 + 비용 추정 표시 + confirm=true 가드

3. **Risk 점수 수동 업데이트**:
   - 리스크: 사용자가 Risk 점수를 업데이트하지 않으면 stale 상태 지속
   - 완화: stale 경고 없음 (수동 업데이트 기준)

### 8.3 추천 작업 순서

**Risk 점수 통합 먼저 완료 후 가격 시나리오 AI 추가 권장**:

1. **Risk 점수 통합** (독립 작업):
   - `market/snapshot.py` - Risk 점수 파일 읽기
   - `frontend/components/MarketSnapshotCard.tsx` - Risk 점수 표시
   - 테스트: Market Snapshot 갱신 + Dashboard 확인

2. **가격 시나리오 AI 추가** (Risk 점수 의존):
   - `stock_db/price_scenario_ai.py` - AI 가격 시나리오 생성
   - `backend/main.py` - 새 엔드포인트
   - `frontend/components/PriceScenarioForm.tsx` - "AI 제안 받기" 버튼
   - `frontend/components/PriceScenarioAIModal.tsx` - 승인 모달
   - 테스트: AI 제안 → 승인 → 폼에 반영 → 저장

**이유**:
- Risk 점수는 가격 시나리오 AI의 입력값
- Risk 점수 통합이 먼저 완료되면 가격 시나리오 AI 테스트 시 실제 Risk 점수 사용 가능
- 독립 작업으로 분리하면 각 작업의 검증이 명확함

---

## 9. 참고 문서

- `AGENTS.md` - 전체 시스템 정책 및 규칙
- `config.py` - 모든 경로 상수 및 설정
- `backend/main.py` - Backend API 엔드포인트 전체 구조
- `market/snapshot.py` - Market Snapshot 생성 로직
- `market/regime.py` - Risk Meter 계산 로직
- `frontend/lib/priceScenarioAutoDraft.ts` - 무료 자동 초안 로직
- `stock_db/ai_enrichment.py` - AI Enrichment 패턴 참고

---

## 10. 요약

**현재 상태**:
- 최근 3개 작업 모두 정상 완료 및 검증됨
- Backend/Frontend 연결 구조 안정적
- Market Snapshot, Action Queue, Factsheet, Debate 모두 정상 작동

**Risk 점수 통합 준비 완료**:
- Market Snapshot 구조 파악 완료
- 예상 수정 파일 목록 작성 완료
- Risk 점수 정책 명확 (높을수록 위험, 수동 생성, stale 경고 없음)

**가격 시나리오 AI 준비 완료**:
- 현재 무료 자동 초안 구조 파악 완료
- 예상 수정 파일 목록 작성 완료
- AI 정책 명확 (가격 재정렬/조정, 자동 저장 안 됨, 승인 모달 필수)

**추천 작업 순서**:
1. Risk 점수 통합 먼저 완료
2. 가격 시나리오 AI 추가 (Risk 점수 의존)

**잠재적 리스크**:
- OneDrive 동기화 지연 (완화: graceful fallback)
- AI 비용 누적 (완화: 승인 모달 + 비용 추정)
- Risk 점수 수동 업데이트 (완화: stale 경고 없음)

---

**보고서 작성 완료**  
**다음 단계**: Risk 점수 통합 또는 가격 시나리오 AI 작업 시작
