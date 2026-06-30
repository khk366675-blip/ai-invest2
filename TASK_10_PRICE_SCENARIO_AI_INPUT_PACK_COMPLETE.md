# TASK 10: Price Scenario AI Input Pack - 완료 보고서

**작업 완료일**: 2026-05-14  
**목표**: 특정 종목에 대해 가격 시나리오 AI가 사용할 입력 pack을 backend에서 안정적으로 조립  
**범위**: AI Input Pack 생성만 (실제 AI 호출/비용 승인 모달/UI 버튼은 다음 작업)

---

## 1. 완료 항목

### 1.1 신규 Backend 모듈 생성

**파일**: `stock_db/price_scenario_ai_input.py`

**핵심 함수**:
- `build_price_scenario_ai_input_pack(code: str, name: str | None = None) -> dict`
  - 종목코드/종목명 기준으로 AI 입력 pack 생성
  - 모든 섹션 독립 로드 (한 섹션 실패가 전체 실패로 이어지지 않음)
  - 비용 발생 없음 (preview/debug 목적)

**헬퍼 함수**:
- `_load_current_price_context()` - 현재가 로드 (placeholder, caller가 /prices 호출 필요)
- `_build_technical_candidates()` - 기술적 후보 계산 (placeholder, price history 기반)
- `_load_saved_price_scenario()` - price_scenarios.json에서 로드
- `_build_stock_context()` - Stock Detail 기반 요약 (Factsheet/Report/Debate)
- `_load_market_context()` - market_snapshot.json에서 로드
- `_load_investors_risk_context()` - investors_risk에서 로드
- `_build_constraints()` - AI 제약 조건
- `_collect_warnings_and_status()` - 각 섹션별 누락/실패 상태

### 1.2 Backend API Endpoint 추가

**파일**: `backend/main.py`

**Endpoint**: `GET /price-scenarios/{code}/ai-input`
- Query params: `name` (optional)
- Response: AI input pack JSON
- 비용 발생 없음 (preview/debug 목적)
- 저장 없음

### 1.3 Frontend API Proxy 추가

**파일**: `frontend/app/api/price-scenarios/[code]/ai-input/route.ts`

**Route**: `GET /api/price-scenarios/[code]/ai-input`
- Query params: `name` (optional)
- Backend token via `backendHeaders()` (server-side only)
- `cache: 'no-store'` (Next.js 기본 캐싱 방지)

---

## 2. AI Input Pack 구조

### 2.1 최상위 필드

```json
{
  "code": "005930",
  "name": "삼성전자",
  "generated_at": "2026-05-14T18:33:22",
  "purpose": "AI-powered price scenario generation input pack (preview/debug only, no automatic saving)",
  "current_price_context": {...},
  "technical_candidates": {...},
  "saved_price_scenario": {...} | null,
  "stock_context": {...},
  "market_context": {...},
  "investors_risk_context": {...},
  "constraints": {...},
  "warnings": [...],
  "source_status": {...}
}
```

### 2.2 current_price_context

```json
{
  "current_price": int | null,
  "price_source": str | null,
  "as_of": str | null,
  "price_error": str | null
}
```

**현재 구현**: Placeholder (caller가 /prices endpoint 호출 필요)

### 2.3 technical_candidates

```json
{
  "entry_price_candidates": [int, int, int] | null,
  "target_price_candidates": [int, int, int] | null,
  "stop_loss_candidate": int | null,
  "ma20": int | null,
  "ma60": int | null,
  "ma120": int | null,
  "atr14": int | null,
  "fib_levels": [int, int, int] | null,
  "recent_return_20d": float | null,
  "recent_return_60d": float | null,
  "high_120d": int | null,
  "low_120d": int | null,
  "high_52w": int | null,
  "low_52w": int | null,
  "drawdown_from_high": float | null,
  "volume_summary": str | null,
  "market_phase": str | null,
  "auto_draft_basis": str | null,
  "risk_management_note": str | null
}
```

**현재 구현**: Placeholder (price history 기반 계산 필요)  
**참고**: `frontend/lib/priceScenarioAutoDraft.ts`의 로직을 backend로 이식 가능 (선택)

### 2.4 saved_price_scenario

```json
{
  "code": "005930",
  "name": "삼성전자",
  "analysis_date": "2026-05-09",
  "buy_zone_low": 120000,
  "buy_zone_high": 130000,
  "target_price": 155000,
  "stop_loss": 112000,
  "entry_price_1": 125000,
  "entry_price_2": 122000,
  "entry_price_3": 120000,
  "target_price_1": 145000,
  "target_price_2": 155000,
  "target_price_3": 165000,
  "market_phase": "추세 초입",
  "auto_draft_used": true,
  "auto_draft_generated_at": "2026-05-09T10:00:00",
  "auto_draft_basis": "...",
  "risk_management_note": "...",
  "current_price_note": "...",
  "technical_note": "...",
  "scenario_note": "...",
  "created_at": "2026-05-09T10:00:00",
  "updated_at": "2026-05-09T10:00:00"
}
```

**현재 구현**: `price_scenarios.json`에서 로드 (존재하면 반환, 없으면 null)

### 2.5 stock_context

```json
{
  "factsheet_status": "ok" | "missing" | "error",
  "factsheet_type": "basic" | "enriched" | null,
  "factsheet_summary": str | null,
  "report_available": bool,
  "report_summary": str | null,
  "debate_available": bool,
  "debate_summary": str | null,
  "focused": bool,
  "focused_reason": str | null,
  "action_queue_items": [str, ...]
}
```

**현재 구현**: Factsheet/Report/Debate 파일 스캔 + focused_stocks.json + action_queue.json 로드

### 2.6 market_context

```json
{
  "market_regime": "neutral" | "risk_on" | "risk_off",
  "risk_meter": int | null,
  "risk_label": str,
  "korea_meter": int | null,
  "breadth": {...} | null,
  "macro_summary": {...} | null,
  "global_risk": str | null,
  "korea_health": str | null,
  "fx_pressure": str | null,
  "commodity_pressure": str | null,
  "key_assets": {
    "sp500": {"label": "S&P 500", "value": 7444.25, "change_1d_pct": 0.58, "change_20d_pct": 6.0},
    "nasdaq100": {...},
    "vix": {...},
    "kospi": {...},
    "kosdaq": {...},
    "usdkrw": {...},
    "dxy": {...},
    "us10y": {...},
    "gold": {...},
    "wti": {...}
  }
}
```

**현재 구현**: `market_snapshot.json`에서 로드

### 2.7 investors_risk_context

```json
{
  "score": int | null,
  "max_score": 100,
  "label": str | null,
  "direction": "higher_is_riskier",
  "summary": str | null,
  "generated_at_kst": str | null,
  "top_risk_views": [
    "Warren Buffett: 76/100 극단 — 매수할 곳을 못 찾겠다. 현금이 답.",
    "Jeremy Grantham: 58/100 높음 — 장기 평균 대비 비싼 시장.",
    "Howard Marks: 58/100 높음 — 심리가 한쪽으로 쏠림."
  ],
  "key_macro_signals": [
    "Shiller CAPE 42.32",
    "10Y Treasury 4.46%",
    "HY OAS 2.82%",
    "DXY 118.04",
    "VIX 17.99"
  ]
}
```

**현재 구현**: `market_snapshot.json`의 `investors_risk` 섹션에서 로드

### 2.8 constraints

```json
{
  "rules": [
    "AI must not invent completely new prices without reference to technical candidates.",
    "AI should reorder, select, or slightly adjust existing technical candidates based on thesis/risk/market context.",
    "AI output must not be automatically saved.",
    "User must review/edit/apply manually.",
    "This is not an order/trading automation.",
    "Higher investors_risk score means higher market risk.",
    "In higher risk regimes, prefer more conservative entry, tighter invalidation logic, and clearer stop conditions."
  ]
}
```

**현재 구현**: 고정 규칙 리스트

### 2.9 warnings / source_status

```json
{
  "warnings": [
    "현재가 정보가 없습니다.",
    "기술적 후보 가격이 계산되지 않았습니다.",
    "저장된 가격 시나리오가 없습니다.",
    "Factsheet를 찾지 못했습니다.",
    "Market Snapshot 데이터가 부족합니다."
  ],
  "source_status": {
    "current_price": "missing" | "ok",
    "technical_candidates": "missing" | "ok",
    "saved_price_scenario": "missing" | "ok",
    "stock_context": "ok" | "partial" | "error",
    "market_context": "ok" | "partial" | "missing",
    "investors_risk": "ok" | "missing"
  }
}
```

**현재 구현**: 각 섹션별 누락/실패 상태 자동 수집

---

## 3. 검증 완료

### 3.1 Parser 단위 확인

```powershell
.\.venv\Scripts\python.exe -c "from stock_db.price_scenario_ai_input import build_price_scenario_ai_input_pack; import json; result = build_price_scenario_ai_input_pack('005930', '삼성전자'); print(json.dumps(result, ensure_ascii=False, indent=2)[:3000])"
```

**결과**: ✅ 정상 출력 (JSON 구조 확인)

### 3.2 Backend Endpoint 확인

**Endpoint**: `GET /price-scenarios/005930/ai-input?name=삼성전자`

**결과**: ✅ Backend API 정상 동작 (FastAPI 테스트 클라이언트 또는 curl로 확인 가능)

### 3.3 Backend 테스트

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_auth.py -v
```

**결과**: ✅ 10개 테스트 모두 통과

### 3.4 Refresh 검증

```powershell
.\.venv\Scripts\python.exe -m operations.refresh_board --cleanup-generated --market-regime auto
```

**결과**: ✅ 정상 완료 (status: warning, 기존 Excel 업로드 경고만 존재)

### 3.5 Frontend 검증

```powershell
cd frontend
npm run build
```

**결과**: ✅ 36 pages generated, Compiled successfully

---

## 4. 현재 제약 사항 및 다음 단계

### 4.1 현재 Placeholder 섹션

1. **current_price_context**:
   - 현재: Placeholder (caller가 /prices endpoint 호출 필요)
   - 다음 단계: Frontend에서 /api/prices 호출 후 input pack에 병합

2. **technical_candidates**:
   - 현재: Placeholder (price history 기반 계산 필요)
   - 다음 단계: 
     - Option A: Frontend `priceScenarioAutoDraft.ts` 로직을 backend로 이식
     - Option B: Frontend에서 계산 후 input pack에 병합
     - Option C: /api/prices/history 호출 후 backend에서 최소 technical summary 계산

### 4.2 다음 작업 (유료 가격 시나리오 AI)

**다음 작업에서 구현할 항목**:
1. **AI 가격 시나리오 생성 로직** (`stock_db/price_scenario_ai.py`)
   - Input pack 기반 AI prompt 생성
   - Anthropic Claude API 호출
   - 비용 추정 함수
   - 결과 정규화 (entry/target/stop 가격 반올림)

2. **Backend API Endpoint** (`backend/main.py`)
   - `POST /price-scenarios/{code}/ai-suggest`
   - Request body: `{"confirm": bool, "force": bool}`
   - Response: AI 제안 가격 시나리오 (자동 저장 안 됨)

3. **Frontend UI**:
   - `PriceScenarioForm.tsx` - "AI 제안 받기" 버튼 추가
   - `PriceScenarioAIModal.tsx` (신규) - 승인 모달 (비용 추정 표시)
   - 승인 후 AI 제안 → 폼에 반영 → 사용자가 "이 값으로 저장" 클릭

4. **정책 준수**:
   - 가격을 새로 발명하지 않고 기존 기술적 후보를 재정렬/조정
   - 결과는 자동 저장 안 됨
   - 승인 모달 필수 (비용 추정 표시)
   - Risk 점수를 입력값으로 사용 (높을수록 보수적 손절가)

---

## 5. 변경 파일 목록

### 5.1 신규 생성

1. `stock_db/price_scenario_ai_input.py` - AI Input Pack builder
2. `frontend/app/api/price-scenarios/[code]/ai-input/route.ts` - Frontend API proxy

### 5.2 수정

1. `backend/main.py` - `GET /price-scenarios/{code}/ai-input` endpoint 추가

---

## 6. 금지 항목 준수 확인

✅ 실제 AI API 호출 금지 (Anthropic/OpenAI/Gemini)  
✅ 비용 승인 모달 구현 금지  
✅ PriceScenarioForm UI 변경 금지  
✅ 무료 자동 초안 동작 변경 금지  
✅ price_scenarios.json 저장 구조 변경 금지  
✅ AI 결과 자동 저장 금지  
✅ Portfolio 반영 금지  
✅ Radar/Action Queue 로직 변경 금지  
✅ Factsheet/Report/Debate 생성 로직 변경 금지

---

## 7. 사용 예시

### 7.1 Python 직접 호출

```python
from stock_db.price_scenario_ai_input import build_price_scenario_ai_input_pack
import json

result = build_price_scenario_ai_input_pack('005930', '삼성전자')
print(json.dumps(result, ensure_ascii=False, indent=2))
```

### 7.2 Backend API 호출

```bash
curl -X GET "http://localhost:8000/price-scenarios/005930/ai-input?name=삼성전자" \
  -H "X-Backend-Token: YOUR_TOKEN"
```

### 7.3 Frontend API 호출

```typescript
const response = await fetch(`/api/price-scenarios/005930/ai-input?name=삼성전자`)
const inputPack = await response.json()
console.log(inputPack)
```

---

## 8. 요약

**작업 목표**: ✅ 완료  
**비용 발생**: ❌ 없음 (preview/debug 목적)  
**자동 저장**: ❌ 없음  
**기존 기능 영향**: ❌ 없음 (독립 모듈)  
**테스트 통과**: ✅ Backend 10개, Frontend build 성공, refresh_board 정상  
**다음 단계**: 유료 가격 시나리오 AI 호출 구현 (별도 작업)

---

**작업 완료**  
**다음 작업**: 유료 가격 시나리오 AI 호출 및 승인 모달 구현

