# AQ-CLEANUP-2 Phase 1: 큐 생성 경로 식별

## 작업 1: 큐 생성 경로 전체 식별

| 경로/함수명 | 위치 (파일:라인) | 생성하는 type | factsheet 체크 적용됨? | dedup 적용됨? | 비고 |
|---|---|---|---|---|---|
| `_candidate_items()` | action_queue.py:360 | data_required, review, monitoring, risk_check | ✗ (AQ-CLEANUP-1에서 data_required 생성 제거됨) | ✓ (최종 단계) | watchlist, quality_score 누락, risk_score≥70, monitoring_triggers 처리 |
| `_portfolio_items()` | action_queue.py:442 | risk_check, review | ✗ | ✓ (최종 단계) | exit_trigger, weight 초과, risk_level=high 처리 |
| `_upcoming_event_items()` | action_queue.py:507 | pipeline_required, debate_rerun, risk_check, monitoring | ✓ (작업 2 완료) | ✓ (최종 단계) | ✅ factsheet 체크 추가, raw enum 제거, Market Snapshot 필터 |
| `_market_snapshot_items()` | action_queue.py:554 | portfolio_update, risk_check, review | ✗ | ✓ (최종 단계) | ✅ "Market Snapshot 경고 확인" 제거 (작업 4.5 완료) |
| `_news_impact_items()` | action_queue.py:604 | pipeline_required, data_required, risk_check, review, monitoring, ai_enrichment_available | ✓ (AQ-CLEANUP-1에서 추가됨) | ✓ (최종 단계) | factsheet 체크 완료, 3가지 케이스 처리 |

## 작업 2: _upcoming_event_items() 수정 (완료)

✅ candidate_registry 로딩 추가
✅ factsheet_path/factsheet_type 체크
✅ 3가지 케이스 처리:
  - enriched → dismiss (큐에 추가 안 함)
  - basic → ai_enrichment_available
  - 없음 → pipeline_required
✅ Raw enum 제거: "data_required review" → "기초자료 생성 필요"
✅ Market Snapshot 항목 필터 아웃

## 작업 3: Raw Enum 검증 (완료)

✅ Backend API 응답 확인 (logs/aq_direct_backend.json)
✅ 모든 title이 한글로 표시됨
✅ "data_required review" 같은 raw enum 없음
✅ Enriched factsheet 종목 4개 큐에서 제거됨
✅ 총 항목 수: 17 → 12개로 감소

## 작업 4: Frontend Summary Cards 검증 (완료)

### Backend 검증 결과 (✅ 모두 정상)
- total_items: 12
- ai_enrichment_available_count: 1
- data_required_count: 1
- pipeline_required_count: 8
- 제룡산업(147830)이 "AI 보강 가능" 타입으로 분류됨
- Enriched factsheet 종목 4개 모두 큐에서 제거됨
- Raw enum 없음

### Frontend 수정 완료
✅ ActionQueueCard.tsx:
  - Summary cards에 "AI 보강 가능" 카드 추가 (6개 → 7개)
  - typeBadge()에 ai_enrichment_available 스타일 추가 (violet)
  - 카드 순서: 열린 작업 / 우선 확인 / 분석 자료 필요 / AI 보강 가능 / 데이터 보강 필요 / 리스크 점검 / 원문/상태 확인

✅ Dashboard TodayWorkSummary:
  - 의도적으로 추가하지 않음
  - DASH-CLEANUP-1 정책: 4개 핵심 메트릭만 표시 (열린 작업, 우선 확인, 기초자료 생성 필요, 리스크 점검)
  - "AI 보강 가능"은 낮은 우선순위 작업이므로 "오늘 할 일 요약"에 포함하지 않음
  - ActionQueueCard preview mode에서는 7개 카드 모두 표시됨

## 작업 4.5: _market_snapshot_items() 수정 (완료)

✅ "Market Snapshot 경고 확인" 항목 생성 제거
✅ actionable 항목만 생성 (risk_off, overheated)
✅ _upcoming_event_items()에서도 market_snapshot source 필터 추가

## 작업 5: Next.js Proxy Cache 설정 확인 (완료)

✅ frontend/app/api/action-queue/route.ts에 `cache: 'no-store'` 이미 적용됨
✅ 추가 수정 불필요

## 작업 6: 최종 통합 테스트 (다음 단계)

### 필요한 작업:
1. Next.js dev 서버 재시작
2. 브라우저 강제 새로고침 (Ctrl+Shift+R)
3. UI 검증:
   - Dashboard Action Queue preview에 "AI 보강 가능" 카드 표시 확인
   - Action Queue 상세 페이지에서 제룡산업이 "AI 보강 가능 후보" 그룹에 표시 확인
   - Enriched factsheet 종목 4개가 큐에서 사라졌는지 확인
   - Raw enum 텍스트가 UI에 노출되지 않는지 확인

### 검증 체크리스트:
- [ ] Dashboard에서 "AI 보강 가능" 카드 보임 (7개 카드 중 하나)
- [ ] Dashboard TodayWorkSummary는 4개 메트릭 유지 (AI 보강 없음)
- [ ] Action Queue 상세 페이지에서 "AI 보강 가능 후보" 접힘 그룹 보임
- [ ] 제룡산업이 해당 그룹에 표시됨
- [ ] 세아제강지주, 인피니트헬스케어, 카카오페이, 제닉스로보틱스가 큐에 없음
- [ ] "data_required review" 같은 raw enum이 UI에 노출되지 않음
- [ ] "Market Snapshot 경고 확인" 항목이 큐에 없음

## 최종 상태

### Backend (✅ 완료)
- insights/action_queue.py 수정 완료
- _upcoming_event_items(): factsheet 체크, raw enum 제거, Market Snapshot 필터
- _market_snapshot_items(): 경고 항목 생성 제거
- API 응답 검증 완료 (logs/aq_direct_backend.json)

### Frontend (✅ 완료)
- frontend/components/ActionQueueCard.tsx: "AI 보강 가능" 카드 추가, typeBadge 업데이트
- frontend/app/page.tsx: TodayWorkSummary는 의도적으로 4개 메트릭 유지
- frontend/app/api/action-queue/route.ts: cache: 'no-store' 이미 적용됨

### 다음 단계
- Next.js dev 서버 재시작 필요
- 브라우저 UI 검증 필요
