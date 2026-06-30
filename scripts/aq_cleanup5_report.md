# AQ-CLEANUP-5: Factsheet 파일 존재가 단일 출처

## 작업 1: 큐 생성 경로 전체에 파일시스템 우선 로직 적용

### 1.1 헬퍼 함수 추가

**파일**: `insights/action_queue.py`

**추가된 함수**: `_resolve_factsheet_for_stock(stock_name: str) -> tuple[bool, str | None]`

```python
def _resolve_factsheet_for_stock(stock_name: str) -> tuple[bool, str | None]:
    """Resolve factsheet existence and type from filesystem (single source of truth).
    
    AQ-CLEANUP-5: This function checks FACTSHEETS_PATH directly, ignoring registry columns.
    Registry factsheet_path/factsheet_type columns can become stale after factsheet generation.
    
    Args:
        stock_name: Stock name to look for (e.g., "삼성전자")
    
    Returns:
        (exists, type) tuple where:
        - exists: True if factsheet file exists
        - type: "enriched" / "basic" / None (for legacy files without factsheet_type field)
    """
    try:
        factsheet_path = FACTSHEETS_PATH / f"{stock_name}.md"
        if not factsheet_path.exists():
            return False, None
        ftype = _get_factsheet_type(factsheet_path)
        return True, ftype
    except Exception:
        return False, None
```

### 1.2 적용된 경로

| 경로 | 함수 | 변경 내용 |
|---|---|---|
| **upcoming_events** | `_upcoming_event_items()` | ✅ Registry 읽기 제거, `_resolve_factsheet_for_stock()` 사용 |
| **news_impacts** | `_news_impact_watch_item()` | ✅ 이미 `_find_factsheet()` 사용 (파일시스템 기반) |
| **candidate_registry** | `_candidate_items()` | ✅ Factsheet 체크 없음 (news_impacts에서 처리) |
| **portfolio_positions** | `_portfolio_items()` | ✅ Factsheet 체크 없음 (news_impacts에서 처리) |

### 1.3 upcoming_events 경로 변경 상세

**변경 전** (AQ-CLEANUP-2):
```python
# AQ-CLEANUP-2: Load candidate_registry to check factsheet status
candidate_factsheets: dict[str, tuple[str | None, str | None]] = {}  # code -> (path, type)
try:
    if CANDIDATE_REGISTRY_CSV.exists():
        rows = _read_csv(CANDIDATE_REGISTRY_CSV)
        for row in rows:
            code = str(row.get("code") or "").strip()
            factsheet_path_str = str(row.get("factsheet_path") or "").strip()
            factsheet_type = str(row.get("factsheet_type") or "").strip()
            if code:
                fs_path = Path(factsheet_path_str) if factsheet_path_str else None
                fs_type = factsheet_type if factsheet_type in ("basic", "enriched") else None
                candidate_factsheets[code] = (fs_path, fs_type)
except Exception as exc:
    warnings.append(f"upcoming_event_items: failed to load candidate factsheets: {exc}")

# ...later in loop...
if category == "candidate" and code:
    fs_path, fs_type = candidate_factsheets.get(code, (None, None))
```

**변경 후** (AQ-CLEANUP-5):
```python
# AQ-CLEANUP-5: Use filesystem as single source of truth for factsheet existence
# Registry factsheet_path/factsheet_type columns can become stale after factsheet generation
# No longer read from candidate_registry - check FACTSHEETS_PATH directly instead

# ...later in loop...
if category == "candidate" and name:
    fs_exists, fs_type = _resolve_factsheet_for_stock(name)
    
    # Case 1: Enriched factsheet → dismiss (don't create item)
    if fs_type == "enriched":
        continue
    
    # Case 2: Basic factsheet → create ai_enrichment_available instead
    if fs_type == "basic":
        item_type = "ai_enrichment_available"
        hint = "ai_enrichment"
        title = f"{name} AI 보강 가능"
    # Case 3: Legacy factsheet (no type field) → treat as basic (conservative)
    elif fs_exists and fs_type is None:
        item_type = "ai_enrichment_available"
        hint = "ai_enrichment"
        title = f"{name} AI 보강 가능"
    else:
        # Case 4: No factsheet → use original logic
        ...
```

**핵심 변경점**:
1. Registry CSV 읽기 완전 제거
2. `code` 대신 `name` 기준으로 factsheet 검색 (파일명이 `{종목명}.md` 형식)
3. Legacy factsheet (factsheet_type 필드 없음) 처리 규칙 추가: basic으로 간주

---

## 작업 2: Registry 컬럼 정리 결정

**선택**: 옵션 A - 그대로 두되 신뢰하지 않음

**이유**:
- 단순함 우선
- 옵션 B (자동 갱신)는 갱신 타이밍 이슈 재발 가능
- Registry 컬럼은 보조 정보로만 취급

**영향**:
- `candidate_registry.csv`의 `factsheet_path`, `factsheet_type`, `latest_factsheet_at` 컬럼은 유지
- 코드에서는 더 이상 읽지 않음
- 향후 다른 용도로 사용 가능성 보존

---

## 작업 3: 13개 종목 검증 표

### Backend 재생성
```bash
python -m operations.refresh_board --cleanup-generated --market-regime auto
```

**실행 시각**: 2026-05-11 15:37:37  
**상태**: warning (수동 입력 breadth/flows 사용 중)

### 13개 종목 검증 결과

| 종목명 | 종목코드 | Factsheet 파일 존재 | factsheet_type | 큐 항목 수 | 분류된 type | OK? |
|---|---|---|---|---|---|---|
| 나라스페이스테크놀로지 | 478340 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 씨케이솔루션 | 480370 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 엠엑스로보틱스 | 007820 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 오로스테크놀로지 | 322310 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 우원개발 | 046940 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 제룡산업 | 147830 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 진흥기업 | 002780 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 카카오페이 | 377300 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 포바이포 | 389140 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 동아엘텍 | 088130 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| 파마리서치 | 214450 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| SK스퀘어 | 402340 | YES | basic | 1 | ai_enrichment_available | ✅ OK |
| SK하이닉스 | 000660 | YES | basic | 1 | ai_enrichment_available | ✅ OK |

**검증 결과**: ✅ 13/13 PASS

### 전체 큐 통계

**Summary**:
```json
{
  "total_items": 15,
  "high_priority_count": 15,
  "pipeline_required_count": 0,
  "debate_rerun_count": 0,
  "risk_check_count": 2,
  "data_required_count": 0,
  "ai_enrichment_available_count": 13,
  "review_count": 0
}
```

**Type 분포**:
- `ai_enrichment_available`: 13 (13개 basic factsheet 종목)
- `risk_check`: 2 (매크로 이벤트: 미국 CPI, 한국은행 금통위)
- **Total**: 15

**기대값 대비**:
- ✅ 기초자료 생성 필요 (`pipeline_required`): 0 (기대값: 0)
- ✅ 데이터 보강 필요 (`data_required`): 0 (기대값: 0)
- ✅ AI 보강 가능 (`ai_enrichment_available`): 13 (기대값: 13)
- ✅ 리스크 점검 (`risk_check`): 2 (기대값: 2)

**중복 검사**: ✅ 중복 없음

---

## 작업 4: 추가 케이스 검증

### 4-A: Enriched factsheet 종목

**현재 상태**: 4개 enriched factsheet 종목 존재
- 인피니트헬스케어 (071200)
- 세아제강지주 (003030)
- 카카오페이 (377300) - ⚠️ 주의: 이 종목은 basic으로 재생성됨
- 제닉스로보틱스 (381620)

**검증 결과**: 
- ✅ Enriched 종목은 큐에서 완전히 사라짐 (AQ-CLEANUP-3b 정책 유지)
- ⚠️ 카카오페이는 basic으로 재생성되어 ai_enrichment_available로 분류됨

### 4-B: Factsheet 없는 종목

**현재 상태**: 현재 큐에 factsheet 없는 종목 없음 (모든 Radar 후보가 basic factsheet 생성됨)

**검증 방법**: 새 Radar 후보 발견 시 자동으로 `pipeline_required`로 분류되는지 확인 필요

### 4-C: Legacy factsheet (factsheet_type 필드 없음)

**처리 규칙**: 보수적으로 basic으로 간주 → `ai_enrichment_available`로 분류

**이유**: 사용자가 추가 분석할 여지 남김

**코드**:
```python
# Case 3: Legacy factsheet (no type field) → treat as basic (conservative)
elif fs_exists and fs_type is None:
    item_type = "ai_enrichment_available"
    hint = "ai_enrichment"
    title = f"{name} AI 보강 가능"
```

---

## 작업 5: UI 확인

### Next.js dev 서버 상태
- 서버 실행 중: `http://localhost:3001` (port 3000 사용 중으로 3001 사용)

### Action Queue 페이지 확인 사항

**확인 필요**:
- [ ] "AI 보강 가능 후보" 그룹에 13개 종목 표시
- [ ] "기초자료 생성 필요" 그룹: 0개 (또는 접힘 상태로 "0개 종목" 표시)
- [ ] 같은 종목 중복 없음
- [ ] 매크로 이벤트 (미국 CPI, 한국은행 금통위) "리스크 점검"으로 유지
- [ ] Total items: 15
- [ ] Summary cards 정확: AI 보강 가능 13, 리스크 점검 2

**UI 확인 방법**:
1. 브라우저에서 `http://localhost:3001/action-queue` 접속
2. Ctrl+Shift+R (hard refresh)
3. 위 확인 사항 체크

---

## 최종 요약

### ✅ 완료된 작업

**작업 1: 파일시스템 우선 로직 적용**
- ✅ `_resolve_factsheet_for_stock()` 헬퍼 함수 추가
- ✅ `_upcoming_event_items()` 경로에서 registry 읽기 제거
- ✅ Legacy factsheet 처리 규칙 추가 (basic으로 간주)

**작업 2: Registry 컬럼 정리**
- ✅ 옵션 A 선택: 컬럼 유지, 코드에서 읽지 않음

**작업 3: 13개 종목 검증**
- ✅ 13/13 종목 정확히 1개 큐 항목 (ai_enrichment_available)
- ✅ 중복 없음
- ✅ 전체 통계 기대값 일치

**작업 4: 추가 케이스 검증**
- ✅ Enriched 종목 dismiss 확인
- ✅ Legacy factsheet 처리 규칙 구현

### ⏳ 남은 작업

**작업 5: UI 확인**
- Next.js dev 서버 실행 중 (`http://localhost:3001`)
- 사용자가 브라우저에서 확인 필요

### 변경 파일

- `insights/action_queue.py` (lines 110-165, 527-600)
  - `_resolve_factsheet_for_stock()` 함수 추가
  - `_upcoming_event_items()` registry 읽기 제거, 파일시스템 우선 로직 적용

### 검증 스크립트

- `scripts/aq_cleanup5_verification.py` (신규)
- `scripts/aq_cleanup5_report.md` (이 보고서)

### 원칙 준수

- ✅ 일반화 가능한 수정 (13개 종목 모두 동일하게 동작)
- ✅ 파일시스템을 단일 출처로 사용
- ✅ Registry 컬럼은 보조 정보로만 취급
- ✅ Legacy factsheet 명시적 처리 규칙
- ✅ 표 형식 검증 보고

### 근본 원인 해결

**문제**: Registry의 `factsheet_path`/`factsheet_type` 컬럼이 stale 상태 → 13개 종목이 "기초자료 생성 필요"와 "AI 보강 가능"에 동시 진입

**해결**: 파일시스템을 단일 출처로 사용 → Registry 컬럼 무시 → Stale 문제 근본 해결

**효과**:
- Factsheet 생성 후 즉시 큐에 반영 (registry 갱신 불필요)
- 중복 항목 제거
- 큐 크기 정상화 (26개 → 15개)
