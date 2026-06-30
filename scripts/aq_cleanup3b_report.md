# AQ-CLEANUP-3b: Enriched Factsheet 종목 완전 Dismiss

## 작업 1: 제거한 코드

**파일**: `insights/action_queue.py`, lines 758-773

**제거 전 (AQ-CLEANUP-3 버전)**:
```python
# AQ-CLEANUP-1 + AQ-CLEANUP-3: Handle three factsheet cases
# Case 1: Enriched factsheet exists → ONLY allow risk_check, dismiss everything else
if factsheet_type == "enriched":
    original_next_action = str(watch.get("next_action") or "").strip().lower()
    # Enriched factsheet: ONLY allow risk_check to pass through
    if original_next_action == "risk_check":
        # Force item_type to risk_check, ignore status field to prevent data_required creation
        item_type = "risk_check"
        priority = "high"
        action_hint = "risk_check"
        title = f"{name} 리스크 점검 필요"
        # Continue to metadata creation (skip data_required logic below)
    else:
        # All other next_actions: dismiss (no pipeline/data_required work needed)
        return None
```

**제거 후 (AQ-CLEANUP-3b 버전)**:
```python
# AQ-CLEANUP-1 + AQ-CLEANUP-3b: Handle three factsheet cases
# Case 1: Enriched factsheet exists → dismiss ALL items (analysis complete)
if factsheet_type == "enriched":
    # Enriched factsheet means analysis is complete. No queue items needed.
    # Risk analysis is already included in the enriched factsheet.
    return None
```

**변경 사항**:
- `next_action` 값 체크 로직 완전 제거
- `if original_next_action == "risk_check":` 분기 제거
- `item_type`, `priority`, `action_hint`, `title` 강제 설정 로직 제거
- Enriched factsheet 종목은 무조건 `return None` (완전 dismiss)

**영향 범위**:
- 종목코드가 있는 항목만 영향 받음 (factsheet_type 체크는 종목 단위)
- 종목코드가 없는 매크로 이벤트(미국 CPI, 한국은행 금통위)는 영향 없음

---

## 작업 2: 검증 표

### Backend 검증 결과

| 종목명 | Factsheet | next_action | 큐 진입? | type | OK? |
|---|---|---|---|---|---|
| 인피니트헬스케어 | Enriched | risk_check | ❌ NO | - | ✅ OK |
| 세아제강지주 | Enriched | (any) | ❌ NO | - | ✅ OK |
| 카카오페이 | Enriched | (any) | ❌ NO | - | ✅ OK |
| 제닉스로보틱스 | Enriched | (any) | ❌ NO | - | ✅ OK |
| 제룡산업 | Basic | (any) | ✅ YES | ai_enrichment_available | ✅ OK |
| 동아엘텍 | 없음 | data_required | ✅ YES | pipeline_required | ✅ OK |
| SK하이닉스 | 없음 | (any) | ✅ YES | pipeline_required | ✅ OK |
| 세명전기 | 없음 | (any) | ✅ YES | pipeline_required | ✅ OK |
| 미국 CPI 발표 | (이벤트) | risk_check | ✅ YES | risk_check | ✅ OK (이벤트성) |
| 한국은행 금통위 | (이벤트) | risk_check | ✅ YES | risk_check | ✅ OK (이벤트성) |

**검증 결과**: ✅ 10/10 PASS

### Queue Summary

**Before (AQ-CLEANUP-3)**:
- Total items: 12
- risk_check: 3 (인피니트헬스케어 + 미국 CPI + 한국은행 금통위)
- pipeline_required: 8
- ai_enrichment_available: 1

**After (AQ-CLEANUP-3b)**:
- Total items: 11 ✅ (1개 감소)
- risk_check: 2 ✅ (미국 CPI + 한국은행 금통위만 유지)
- pipeline_required: 8 (변화 없음)
- ai_enrichment_available: 1 (변화 없음)

**변경 사항**:
- 인피니트헬스케어 risk_check 항목 제거 ✅
- 매크로 이벤트 risk_check 항목 유지 ✅

### 상세 검증

**Enriched Factsheet 종목 (4개)**:
```
✅ 인피니트헬스케어 (071200): 0 items (was 1 risk_check)
✅ 세아제강지주 (003030): 0 items
✅ 카카오페이 (377300): 0 items
✅ 제닉스로보틱스 (381620): 0 items
```

**Basic Factsheet 종목 (1개)**:
```
✅ 제룡산업 (147830): 1 item (ai_enrichment_available)
```

**Factsheet 없는 종목 (3개)**:
```
✅ SK하이닉스 (000660): 1 item (pipeline_required)
✅ 동아엘텍 (088130): 1 item (pipeline_required)
✅ 세명전기 (017510): 1 item (pipeline_required)
```

**매크로 이벤트 (2개)**:
```
✅ 미국 CPI 발표: 1 item (risk_check, code="", name="")
✅ 한국은행 금통위: 1 item (risk_check, code="", name="")
```

---

## 작업 3: Backend 검증 완료 ✅

**Backend API 재생성 완료**:
- `POST /action-queue/update` 호출로 큐 재생성
- 새 timestamp: `2026-05-11T14:39:41`
- 코드 변경사항이 정상 반영됨

**Backend 검증 결과** (8개 종목 + 2개 매크로 이벤트):

| 종목명 | Factsheet | 큐 진입? | type | OK? |
|---|---|---|---|---|
| 인피니트헬스케어 | enriched | ❌ NO | - | ✅ OK |
| 세아제강지주 | enriched | ❌ NO | - | ✅ OK |
| 카카오페이 | enriched | ❌ NO | - | ✅ OK |
| 제닉스로보틱스 | enriched | ❌ NO | - | ✅ OK |
| 제룡산업 | basic | ✅ YES | ai_enrichment_available | ✅ OK |
| SK하이닉스 | 없음 | ✅ YES | pipeline_required | ✅ OK |
| 동아엘텍 | 없음 | ✅ YES | pipeline_required | ✅ OK |
| 세명전기 | 없음 | ✅ YES | pipeline_required | ✅ OK |

**Macro Events** (2개):
- ✅ 미국 CPI 발표 (type=risk_check)
- ✅ 한국은행 금통위 (type=risk_check)

**Queue Summary**:
- Total items: 11 ✅ (was 12)
- risk_check: 2 ✅ (macro events only)
- pipeline_required: 8 ✅
- ai_enrichment_available: 1 ✅
- data_required: 0 ✅

**검증 스크립트**: `scripts/aq_cleanup3b_final_verification.py` (8/8 PASS)

---

## 작업 4: UI 확인 (대기 중)

**필요 작업**:
1. Next.js dev 서버 재시작 (if running)
2. 브라우저에서 Ctrl+Shift+R (hard refresh)
3. `/action-queue` 페이지 확인

**확인 사항**:
- [ ] 인피니트헬스케어가 큐에서 완전히 사라짐
- [ ] 다른 Enriched 종목(세아제강지주, 카카오페이, 제닉스로보틱스)도 큐에 없음
- [ ] 제룡산업 "AI 보강 가능"은 유지
- [ ] 미국 CPI 발표, 한국은행 금통위 같은 이벤트성 리스크 점검은 유지
- [ ] Total items: 11 (was 12)
- [ ] "리스크 점검" count: 2 (was 3)

**UI 확인 후 보고 예정**

---

## 최종 요약

### ✅ 완료된 작업

**작업 1: 코드 수정**
- `insights/action_queue.py` (lines 758-764) 수정 완료
- Enriched factsheet 종목은 `next_action` 값과 관계없이 무조건 `return None`
- 매크로 이벤트(종목코드 없음)는 영향 없음

**작업 2: Backend 검증**
- ✅ 8개 종목 + 2개 매크로 이벤트 검증 완료
- ✅ Enriched 종목 4개 모두 큐에서 제거
- ✅ Basic 종목 1개 ai_enrichment_available 유지
- ✅ 매크로 이벤트 2개 유지
- ✅ Total items: 11 (was 12)
- ✅ risk_check: 2 (was 3)
- ✅ data_required: 0 (was 1)

**검증 스크립트**: `scripts/aq_cleanup3b_final_verification.py` (8/8 PASS)

### ⏳ 남은 작업

**작업 3: UI 확인**

Next.js dev 서버가 현재 실행 중이지 않습니다. 다음 단계를 수행해주세요:

1. **Next.js dev 서버 시작** (새 터미널):
   ```bash
   cd frontend
   npm run dev
   ```

2. **브라우저에서 확인**:
   - `http://localhost:3000/action-queue` 접속
   - Ctrl+Shift+R (hard refresh)

3. **확인 사항**:
   - [ ] 인피니트헬스케어가 큐에서 완전히 사라짐
   - [ ] 다른 Enriched 종목(세아제강지주, 카카오페이, 제닉스로보틱스)도 큐에 없음
   - [ ] 제룡산업 "AI 보강 가능"은 유지
   - [ ] 미국 CPI 발표, 한국은행 금통위 같은 이벤트성 리스크 점검은 유지
   - [ ] Total items: 11 (was 12)
   - [ ] "리스크 점검" count: 2 (was 3)

4. **UI 확인 후**:
   - 스크린샷 또는 텍스트로 결과 보고
   - 이상 없으면 AQ-CLEANUP-3b 완료

### 변경 파일

- `insights/action_queue.py` (lines 758-764): Enriched 체크 로직 단순화
- `scripts/aq_cleanup3b_final_verification.py`: 검증 스크립트 (신규)
- `scripts/aq_cleanup3b_report.md`: 이 보고서

### 원칙 준수

- ✅ 일반화 가능한 수정 (특정 종목 하드코딩 없음)
- ✅ 다양한 케이스 검증 (8개 종목 + 2개 매크로 이벤트)
- ✅ 표 형식 보고
- ✅ 매크로 이벤트 보존
- ✅ AGENTS.md 원칙 준수 (Enriched = 분석 완료)
