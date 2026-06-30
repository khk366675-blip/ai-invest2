# TASK 12A: 범용 종목 적용성 검증 및 하드코딩 제거 확인

**Status**: ✅ COMPLETED

**Date**: 2026-05-14

---

## 검증 목표

005930/삼성전자가 테스트 예시일 뿐이며, **모든 한국 주식 종목코드**에 적용되어야 함을 확인.

---

## 검증 항목

### 1. 하드코딩 검색 결과

**검색 대상**: 005930, 삼성전자, Samsung, 296000, 특정 가격, 특정 기술적 후보

**결과**: ✅ **하드코딩 없음**

- `stock_db/price_scenario_ai_input.py`: 종목코드/가격 하드코딩 없음
- `stock_db/price_scenario_ai.py`: 종목코드/가격 하드코딩 없음
- `backend/main.py`: 종목코드/가격 하드코딩 없음
- `config.py`: 종목코드/가격 하드코딩 없음

**발견된 005930 참조**:
- 모두 문서/주석/테스트 예시/README에서만 발견됨 (허용됨)
- 실제 로직 코드에는 하드코딩 없음

---

### 2. 함수 직접 검증 (5개 종목)

**테스트 종목**:
1. 005930 삼성전자
2. 000660 SK하이닉스
3. 035420 NAVER
4. 051910 LG화학
5. 003030 세아제강지주

**검증 명령**:
```powershell
.venv\Scripts\python.exe -c "from stock_db.price_scenario_ai_input import build_price_scenario_ai_input_pack; import json; codes=[('005930','삼성전자'),('000660','SK하이닉스'),('035420','NAVER'),('051910','LG화학'),('003030','세아제강지주')]; [print(f'\n=== {c} {n} ===\n', json.dumps({'code':p.get('code'),'name':p.get('name'),'current_price':p.get('current_price_context',{}).get('current_price'),'technical_status':p.get('source_status',{}).get('technical_candidates'),'phase':(p.get('technical_candidates') or {}).get('market_phase'),'entry_count':len((p.get('technical_candidates') or {}).get('entry_price_candidates') or []),'target_count':len((p.get('technical_candidates') or {}).get('target_price_candidates') or [])}, ensure_ascii=False, indent=2)) for c,n in codes if (p:=build_price_scenario_ai_input_pack(c,n))]"
```

**결과**: ✅ **모든 종목 정상 동작**

| 종목코드 | 종목명 | 현재가 | 기술적 상태 | 국면 | 진입가 후보 | 목표가 후보 |
|---------|--------|--------|------------|------|------------|------------|
| 005930 | 삼성전자 | 296,000원 | ok | 과열/급등 구간 | 3개 | 2개 |
| 000660 | SK하이닉스 | 1,970,000원 | ok | 과열/급등 구간 | 3개 | 2개 |
| 035420 | NAVER | 213,000원 | ok | 하락 추세 또는 회복 전 | 3개 | 3개 |
| 051910 | LG화학 | 392,500원 | ok | 추세 진행 중 눌림목 | 3개 | 2개 |
| 003030 | 세아제강지주 | 188,100원 | ok | 판단 보류 | 3개 | 2개 |

**관찰**:
- 각 종목의 현재가가 다름 (296,000원 ~ 1,970,000원)
- 각 종목의 국면이 다름 (과열/급등, 하락 추세, 추세 진행 중, 판단 보류)
- 모든 종목에서 진입가/목표가 후보가 정상 생성됨
- 종목별로 다른 기술적 특성을 반영함

---

### 3. Backend Endpoint 검증 (여러 종목)

**테스트 종목**:
1. 000660 SK하이닉스
2. 035420 NAVER

**검증 명령**:
```powershell
# SK하이닉스
$body = @{name='SK하이닉스'; confirm=$false} | ConvertTo-Json
Invoke-RestMethod -Uri 'http://localhost:8000/price-scenarios/000660/ai-suggest' -Method Post -Body $body -ContentType 'application/json'

# NAVER
$body = @{name='NAVER'; confirm=$false} | ConvertTo-Json
Invoke-RestMethod -Uri 'http://localhost:8000/price-scenarios/035420/ai-suggest' -Method Post -Body $body -ContentType 'application/json'
```

**결과**: ✅ **Confirm guard 정상 동작**

- 두 종목 모두 `status: confirm_required` 응답
- 메시지: "비용이 발생할 수 있는 AI 작업입니다. confirm=true로 다시 호출하세요."
- `estimated_cost_usd: 0.08` (Sonnet 기준)
- `saved: false`

---

### 4. Validation 범용성 확인

**검증 대상**: `_validate_ai_scenario()` 함수

**결과**: ✅ **상대 가격 기준 사용 (절대 가격 기준 없음)**

**Validation 로직**:
```python
# Entry prices validation
if price > current_price * 1.5:
    warnings.append(f"entry_prices[{idx}].price ({price}) is >50% above current price ({current_price})")
elif price < current_price * 0.3:
    warnings.append(f"entry_prices[{idx}].price ({price}) is <70% below current price ({current_price})")

# Target prices validation
if price < current_price * 0.8:
    warnings.append(f"target_prices[{idx}].price ({price}) is below current price ({current_price})")
elif price > current_price * 3:
    warnings.append(f"target_prices[{idx}].price ({price}) is >3x current price ({current_price}) - extreme target")

# Stop loss validation
if price >= current_price:
    warnings.append(f"stop_loss.price ({price}) is >= current price ({current_price}) - illogical")
elif price < current_price * 0.3:
    warnings.append(f"stop_loss.price ({price}) is <70% below current price ({current_price}) - extreme stop")
```

**특징**:
- 모든 검증이 `current_price` 대비 비율 기준 (1.5x, 0.3x, 0.8x, 3x)
- 절대 가격 기준 없음 (예: "가격이 100,000원 이상이면..." 같은 로직 없음)
- 종목별 현재가에 따라 자동으로 적절한 범위 검증

---

### 5. AI Prompt 생성 확인

**검증 대상**: `_build_ai_prompt()` 함수

**결과**: ✅ **Input pack 기반 동적 생성**

**Prompt 구조**:
```python
def _build_ai_prompt(input_pack: dict) -> str:
    code = input_pack.get("code", "")
    name = input_pack.get("name", "")
    current_price_ctx = input_pack.get("current_price_context", {})
    technical_candidates = input_pack.get("technical_candidates", {})
    # ... 모든 섹션이 input_pack에서 동적으로 추출됨
```

**특징**:
- 종목코드/종목명은 input_pack에서 추출
- 현재가, MA, Fib, ATR 등 모든 기술적 지표는 input_pack에서 추출
- 하드코딩된 가격/종목 정보 없음
- 각 종목의 실제 데이터를 기반으로 prompt 생성

---

### 6. Config 상수 확인

**검증 대상**: `config.py`

**결과**: ✅ **종목 무관 상수만 존재**

**Price Scenario AI 관련 상수**:
```python
PRICE_SCENARIO_AI_DEFAULT_MODEL = "claude-sonnet-4-20250514"
PRICE_SCENARIO_AI_FALLBACK_MODEL = "claude-haiku-4-5-20251001"
PRICE_SCENARIO_AI_MAX_INPUT_CHARS = 100_000
PRICE_SCENARIO_AI_MAX_OUTPUT_TOKENS = 4_000
PRICE_SCENARIO_AI_ESTIMATED_COST_USD = 0.08  # Sonnet 기준 보수적 추정
PRICE_SCENARIO_AI_REQUIRE_CONFIRM = True
```

**특징**:
- 모델명, 토큰 제한, 비용 추정 등 범용 상수만 존재
- 특정 종목코드/가격 하드코딩 없음

---

## 종합 결론

### ✅ 검증 완료 항목

1. **하드코딩 없음**: 실제 로직 코드에 특정 종목코드/가격 하드코딩 없음
2. **여러 종목 검증**: 5개 종목에서 정상 동작 확인
3. **Backend endpoint 검증**: 여러 종목에서 confirm guard 정상 동작
4. **Validation 범용성**: 상대 가격 기준 사용 (절대 가격 기준 없음)
5. **AI prompt 동적 생성**: input_pack 기반 동적 생성
6. **Config 범용성**: 종목 무관 상수만 존재

### 범용 종목 지원 확인

- ✅ 모든 한국 주식 종목코드에 적용 가능
- ✅ 종목별 현재가/기술적 특성을 자동으로 반영
- ✅ 가격 범위가 다른 종목들 (188,100원 ~ 1,970,000원) 모두 정상 동작
- ✅ 국면이 다른 종목들 (과열/급등, 하락 추세, 추세 진행 중, 판단 보류) 모두 정상 동작

### 금지 항목 준수 확인

- ✅ 함수 기본값에 특정 종목 가격 없음
- ✅ 가격 계산 로직에 하드코딩 없음
- ✅ AI prompt 내부에 고정값 없음
- ✅ Validation 기준에 특정 종목 가격 고정 없음
- ✅ Endpoint 내부 fallback 값에 특정 종목 정보 없음

---

## 다음 단계 (TASK 13)

TASK 12A 검증 완료. 다음 작업:

1. **Frontend API proxy 추가**:
   - `frontend/app/api/price-scenarios/[code]/ai-suggest/route.ts`
   - Backend token server-side 전달

2. **Frontend UI 구현**:
   - Stock Detail에 "AI로 가격 시나리오 제안" 버튼 추가
   - 승인 모달 (비용, 모델, 경고 표시)
   - AI 결과를 form에 반영하는 UI

3. **저장 없음 유지**:
   - AI 결과는 자동 저장하지 않음
   - 사용자가 "이 값으로 저장" 버튼 클릭해야 저장

---

## 변경 파일 (TASK 12)

- `stock_db/price_scenario_ai.py` (신규)
- `config.py` (상수 추가)
- `backend/main.py` (endpoint 추가)

## 검증 파일 (TASK 12A)

- `stock_db/price_scenario_ai_input.py` (하드코딩 없음 확인)
- `stock_db/price_scenario_ai.py` (validation 범용성 확인)
- `backend/main.py` (endpoint 범용성 확인)
- `config.py` (상수 범용성 확인)

---

**검증 완료일**: 2026-05-14
**검증자**: Kiro AI Assistant
**결과**: ✅ PASS - 모든 한국 주식 종목코드에 범용 적용 가능
