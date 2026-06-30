# T-1A: 가격 시나리오 기능

## 개요

집중 검토 종목에 대해 매수 관심가, 목표가, 손절가 등 가격 시나리오를 기록하고 관리하는 기능입니다.

## 문서 구조

- **[DESIGN.md](./DESIGN.md)** - 기술 설계 문서
  - 데이터 구조
  - Backend API 설계
  - Frontend 설계
  - 파일 변경 목록

- **[REQUIREMENTS.md](./REQUIREMENTS.md)** - 요구사항 문서
  - 핵심 요구사항 (R1-R7)
  - 비기능 요구사항
  - 사용자 스토리
  - 검증 기준

- **[tasks.md](./tasks.md)** - 작업 분해 문서
  - 9개 작업 (Task 1-9)
  - 하위 작업 체크리스트
  - 작업 순서 및 의존성
  - 예상 소요 시간

## 핵심 기능

### 입력 필드

1. 분석 기준일
2. 매수 관심가 하단
3. 매수 관심가 상단
4. 목표가
5. 손절가
6. 현재가 메모
7. 기술적 분석 메모
8. 시나리오 메모

### 주요 특징

- ✅ 집중 검토 종목 전용
- ✅ 사용자 수동 입력/수정
- ✅ 파일 기반 저장 (JSON)
- ✅ Stock Detail 페이지 통합
- ❌ 자동매매/주문 기능 없음
- ❌ 차트/이동평균선 (T-1B/T-1C에서 추가)

## 기술 스택

### Backend
- FastAPI
- Python 3.x
- JSON 파일 저장

### Frontend
- Next.js 14+
- React
- TypeScript

## API 엔드포인트

| Method | Path | 설명 |
|--------|------|------|
| GET | `/price-scenarios` | 전체 목록 조회 |
| GET | `/price-scenarios/{code}` | 특정 종목 조회 |
| PUT | `/price-scenarios/{code}` | 저장/수정 |
| DELETE | `/price-scenarios/{code}` | 삭제 |

## 데이터 구조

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

## 작업 순서

1. **Task 1**: Backend 설정 및 데이터 구조
2. **Task 2**: Backend API 엔드포인트 구현
3. **Task 3**: Backend 단위 테스트
4. **Task 4**: Frontend API Route 구현
5. **Task 5**: Frontend 컴포넌트 구현
6. **Task 6**: Stock Detail 페이지 통합
7. **Task 7**: Stock Detail API 응답 확장 (선택)
8. **Task 8**: 통합 테스트 및 검증
9. **Task 9**: 문서 업데이트

## 예상 소요 시간

약 6시간

## 다음 단계 (T-1B/T-1C)

- 차트 구현 (가격선 표시)
- 이동평균선 계산 및 표시
- 가격 시나리오 선 표시
- 현재가 자동 수집
- 차트 위 시나리오 오버레이

## 참고

- FO-1 집중 검토 종목 기능 (AGENTS.md)
- B-1 보안 정책 (AGENTS.md)
- Stock Detail 구조 (backend/stock_detail.py)

## 시작하기

작업을 시작하려면:

```bash
# 1. 문서 검토
cat projects/t1a-price-scenarios/DESIGN.md
cat projects/t1a-price-scenarios/REQUIREMENTS.md
cat projects/t1a-price-scenarios/tasks.md

# 2. Task 1부터 순차 진행
# 각 작업의 하위 작업 체크리스트 참고
```
