# RADAR-QUALITY-001 — Radar execution freshness and integrity audit

- 작업명: RADAR-QUALITY-001
- 실행일: 2026-05-21
- 작업 성격: 감사/검증 우선, 치명적 silent failure 최소 패치 허용. 전략 변경·튜닝 금지.

---

## 1. 실행한 명령 목록과 결과

| # | 명령 | exit | 소요 | 결과 |
|---|---|---|---|---|
| 1 | `python run_radar.py --radar A` | 0 | 약 3초 | 80 universe → **3 candidates** |
| 2 | `python run_radar.py --radar B` (timeout default 120s) | timeout → **partial silent loss** | 120s | STEP3 완료 후 CSV save 직전 timeout → **CSV 미생성** |
| 3 | `RADAR_TIMEOUT_SEC=600 python run_radar.py --radar B` | 0 | 약 25초 (cache hit) | 939 universe → 73 prefilter → **2 candidates** |
| 4 | `RADAR_TIMEOUT_SEC=600 python run_radar.py --radar C` | 0 | 약 12초 (cache hit) | top 30 → **2 candidates** |
| 5 | `RADAR_TIMEOUT_SEC=600 python run_radar.py --radar D` | 0 (warning 출력) | 약 50초 | 320 universe → 1 STEP2 통과 → **0 candidates** (수급 데이터 부족 1건 explicit 제외) |
| 6 | `RADAR_TIMEOUT_SEC=600 python run_radar.py --radar E` | 0 | 약 6초 | universe 스캔 → **3 candidates** (모두 `needs_pipeline=true`) |
| 7 | `RADAR_TIMEOUT_SEC=600 python run_radar.py --radar F` | 0 | 약 5초 | universe 스캔 → **4 candidates** (모두 `needs_pipeline=true`) |
| 8 | `python run_radar.py --radar all` (패치 후) | 0 | 약 5분 | A=3, B=2, C=2, D=0 모두 fresh CSV 생성 — partial loss 없음 ✓ |

기본 실행(`--radar all`)이 E/F를 제외하는 동작은 `resolve_radars()` 직접 호출 검증:
```
all              → ['A', 'B', 'C', 'D']
all+high-risk    → ['A', 'B', 'C', 'D', 'E', 'F']
```
✅ 설계 의도와 일치.

---

## 2. Radar별 후보 수 및 출력 파일

| Radar | 후보 수 | pipeline 후보 수 | 출력 파일 | 크기 | base_date |
|---|---:|---:|---|---:|---|
| A 시장 주도주/추세 돌파 | 3 | 3 | 오늘의후보_A.csv | 1,586 B | 2026-05-20 |
| B 중소형 가치·품질 | 2 | 2 | 오늘의후보_B.csv | 147 B | 2026-05-20 |
| C 대형 구조 성장 | 2 | 2 | 오늘의후보_C.csv | 145 B | 2026-05-20 |
| D Smart Money 이상 징후 | 0 | 0 | 오늘의후보_D.csv | 70 B (헤더만) | 2026-05-20 |
| E Turnaround Optionality | 3 | 3 | 오늘의후보_E.csv | 2,807 B | 2026-05-20 |
| F Early Growth | 4 | 4 | 오늘의후보_F.csv | 2,062 B | 2026-05-20 |

요약 markdown(`오늘의후보_요약.md`)도 동일 디렉토리에 정상 생성됨.

### 후보 종목 (참고용 — 투자 추천 아님)

**Radar A (시장 주도주 검토 후보)**
- 005930 삼성전자 score=77.49
- 005935 삼성전자우 score=76.08
- 032830 삼성생명 score=75.69

**Radar B (중소형 가치·품질 검토 후보)** — 자체 DART 파서 사용 (stock_db 비참조)
- 088130 동아엘텍
- **100700 세운메디칼** ← FACTSHEET-QUALITY-001 식별 종목 (별도 risk 노트 아래 참조)

**Radar C (대형 구조 성장 검토 후보)** — 자체 DART 파서 사용
- 000660 SK하이닉스
- 402340 SK스퀘어

**Radar D**: 0 candidates. 086960 메디톡스가 STEP2(거래대금 폭발)는 통과했으나 STEP3(수급 데이터)에서 explicit 제외 — 로깅됨.

**Radar E (Turnaround high-risk discovery)**
- 478340 에이치브이엠 score=54.0
- 480370 한일시멘트우 score=50.0
- 220100 퓨릿 score=50.0

**Radar F (Early Growth high-risk discovery)**
- 066980 흥구석유 score=56.0
- 025560 미래산업 score=50.0
- 147830 영창케미칼 score=49.0
- 005500 삼진제약 score=41.5

E/F 모든 후보가 `needs_pipeline=true` ✓, 직접 매수 후보가 아닌 검토 대상으로 표시됨.

---

## 3. 데이터 영역별 출처·신선도

| 데이터 영역 | source | as_of | cache 여부 | stale 가능성 | warning 처리 | 발견 |
|---|---|---|---|---|---|---|
| 가격 OHLCV | FinanceDataReader / pykrx | 2026-05-20 (직전 영업일) | `prices_cache.db` (날짜 키) | 5일 이상 오래되면 자동 재조회 | OK | 정상 |
| 시가총액·거래대금 | FDR `StockListing` | 실행 시점 | 메모리 캐시 | 1회 실행 내 | OK | 정상 |
| 분기 재무 | DART OpenAPI | 직전 분기 | `fundamentals_cache.db` v3 (Radar B/C 자체) | 3-7일 TTL | DART 실패 → `result["error"]=True` 명시 | Radar B 외국인 지분 fetch 실패 시 `0` 반환 (**HIGH severity** — 아래 4-1) |
| Naver PER/ROE prefilter | naver_news 스크래핑 | 실행 시점 | 메모리 | 1회 실행 내 | 실패 시 전체 universe로 fallback (로깅 있음) | OK |
| 외국인 지분율 | pykrx `get_exhaustion_rates_of_foreign_investment` | 실행 시점 | 메모리 | 1회 실행 내 | **실패 시 0 반환** (Radar B) | HIGH — 아래 4-1 |
| 수급 (외국인/기관 순매수) | pykrx `get_market_trading_volume_by_date` | 30일 룩백 | 메모리 | 1회 실행 내 | 빈 DataFrame → STEP3에서 "수급 데이터 부족" 로깅 + 제외 (Radar D) | OK (explicit) |
| 내부자 매수 (DART) | OpenDartReader `major_shareholders_exec` | 90일 룩백 | 즉시 호출 | 즉시 | except Exception → False (Radar D L368) | MEDIUM — 데이터 없음과 이벤트 없음 구분 부재 |
| 희석 이벤트 (CB/BW/유상증자) | OpenDartReader `list` | 365일 룩백 | 즉시 호출 | 즉시 | API 실패 → False | LOW — 희석 없음으로 간주 |
| Universe (E/F) | `market_listing_cache.csv` | 파일 mtime 기반 | 1일 TTL | 휴일 누적 가능 | Radar E/F의 `_load_price_stats`가 `prices_cache.db`에서 보강 | OK |
| Recent events (E/F) | DART `list` + Naver 뉴스 | 90일 룩백 | `radar_e/f_event_cache.sqlite` 1일 캐시 | 1일 | 실패 시 `event_scan_status=failed` 명시 | OK (explicit) |

---

## 4. 발견된 문제 (severity 분류)

### 4-1. [HIGH] Radar B `get_ownership()` 실패 시 0 반환 → Z-score false positive

**위치**: [Radar_B.py:243-250](Radar_B.py#L243-L250)

```python
def get_ownership(self, code: str) -> float:
    if code in self._ownership_cache:
        return self._ownership_cache[code].get("foreign_ratio", 0)
    try:
        df = pykrx_stock.get_exhaustion_rates_of_foreign_investment(...)
        ratio = df["지분율"].iloc[-1] / 100.0 if not df.empty else 0
        self._ownership_cache[code] = {"foreign_ratio": ratio}
        return ratio
    except:
        return 0    # ← SILENT FAILURE
```

**영향**: Z-score 종합 점수에서 외국인 지분은 `-z_df["foreign"]` (낮을수록 우대). 데이터 fetch 실패 → 0 반환 → 외국인 미보유로 간주 → **점수 우대 → false positive 후보 생성 가능**.

**판정**: 실제로 잘못된 후보가 통과할 수 있음. 다만 N=2 (top 2 only)라 영향 범위는 제한적.

**이번 작업 조치**: 보고만 기록. 패치는 후속 작업 (`RADAR_B_OWNERSHIP_GUARD-001`)으로 분리. 이유:
- 0 → None 변경 시 Z-score 정규화(`(x - mean) / std`)가 NaN 전파 → 종목 자동 탈락 가능
- 안전한 패치는 별도 `foreign_ownership_missing=True` 플래그 + Z-score 계산에서 missing 종목 제외 정책 결정 필요
- 작업 규칙: "조건 완화/강화 금지", "후보 수 변동 유발 금지"

### 4-2. [HIGH → 패치 완료] `run_radar.py` 기본 timeout 120s → CSV save 직전 timeout 시 데이터 손실

**위치**: [run_radar.py:32](run_radar.py#L32)

**관찰**: 초기 실행에서 Radar B가 STEP3 "Z-Score 랭킹 계산 완료. 상위 2개 종목 선별됨" 로그 후 CSV save 직전에 120s timeout 발생 → **`오늘의후보_B.csv` 파일이 생성되지 않음** (silent data loss). subprocess는 timeout 시 즉시 종료되므로 CSV write 코드 실행 못함.

**패치 적용** (이번 작업 범위 내):
1. `RADAR_TIMEOUT_SEC` 기본값 **120 → 600** (Radar B/C가 cache cold start 시 ~3분 소요)
2. timeout 발생 시 `config.RADAR_PATH / 오늘의후보_{R}.csv` 존재 여부 + 신선도를 확인하여 **partial success 여부를 warning 메시지에 명시**

```python
except subprocess.TimeoutExpired:
    csv_path = config.RADAR_PATH / f"오늘의후보_{radar}.csv"
    csv_fresh = csv_path.exists() and (now - csv_path.mtime) < timeout + 60
    if csv_fresh:
        message = f"Radar {radar} timed out but CSV exists (possibly partial); inspect {csv_path.name}."
    else:
        message = f"Radar {radar} timed out and no fresh CSV — data may be lost. Re-run with longer RADAR_TIMEOUT_SEC."
```

**검증**: `--radar all` 재실행 후 A/B/C/D 모두 fresh CSV 생성 (3-5분 이내) ✓.

### 4-3. [MEDIUM] Radar B 자체 DART 파서의 Q2/Q3 thstrm_amount 누적/분기 모호성

**배경**: FACTSHEET-QUALITY-001에서 stock_db의 분기 매핑 가드(`period_type`, `uncertain_period_mapping`)를 도입했으나, **Radar B/C는 stock_database.db를 사용하지 않고 각자 `fundamentals_cache.db`를 가지고 자체 DART 파서로 분기값을 계산**한다.

Radar B [Radar_B.py:204-216](Radar_B.py#L204-L216)의 `_get_3m`:
- Q1: `thstrm_amount` 직접
- Q2/Q3: `thstrm_amount` 직접 (회사에 따라 누적값일 수 있음 — financial.py가 가졌던 동일 버그 패턴)
- Q4: `annual − Q3 thstrm_add_amount` (안전한 패턴, OK)

**영향**:
- 100700 세운메디칼이 Radar B에 포함됨. 이 종목은 FACTSHEET-QUALITY-001에서 2024.4Q rev=298억(잘못)으로 식별된 종목.
- Radar B는 자체 캐시 사용 → stock_db의 가드가 protect하지 못함.
- 다만 Radar B의 핵심 필터는 **Q4 OP YoY 성장**(`qs[0].op > qs[4].op`)이며, Q4 산출은 안전한 `annual − 9M cumulative` 방식 사용 → 직접적인 4Q 인플레이션은 없음.
- 위험은 **Z-score 계산에 사용되는 OPM/ROE의 분자/분모 분기값**에서 발생 가능. 단, ROE는 latest_equity(BS)와 ttm_ni(IS)를 나누므로 분기 단일값 오류 영향은 제한적.

**판정**: 직접적 false positive 위험은 낮으나 동일 부류 버그가 남아 있음 → 후속 audit 필요 (`RADAR_B_C_FINANCIAL_PARSER_QUALITY-001`).

**이번 작업 조치**: 보고만. Radar B/C 자체 파서 재설계는 작업 범위 외.

### 4-4. [MEDIUM] Radar D `get_prices_batch`의 `except: pass` (가격 데이터 fetch 실패 silent)

**위치**: [Radar_D.py:245-248](Radar_D.py#L245-L248)
```python
try:
    code, df = f.result(timeout=30)
    result[code] = df
except: pass
```

가격 데이터 fetch 실패 시 silent skip. 후속 STEP2에서 `df.empty` 체크로 자동 탈락하지만, **"가격 데이터 없음으로 탈락"과 "조건 미충족으로 탈락"이 구분되지 않음**. rejection_counts에도 카운트 안 됨.

**이번 작업 조치**: 보고만. silent skip 자체는 데이터 손실이 아니나 audit trail 부족.

### 4-5. [MEDIUM] Radar D `_check_insider_buying` / `_check_dilution_events` 실패 → False 반환

**위치**: [Radar_D.py:368-369, 386](Radar_D.py#L368)

API 호출 실패 시 `return False`. 즉, **"내부자 매수 없음"과 "DART API 실패"가 구분되지 않는다**. 다만:
- `_check_insider_buying` 실패 → 후보 탈락 (false negative, 안전한 방향)
- `_check_dilution_events` 실패 → False (희석 이벤트 없음으로 간주) → **후보 통과 (false positive 위험)**

**이번 작업 조치**: 보고만. Radar D는 0 candidates라 즉각 영향 없음.

### 4-6. [LOW] CLAUDE.md ↔ 코드 불일치

- CLAUDE.md: "RADAR_F_TOP_N = 3" (2026-05-04 메모)
- config.py 현행: `RADAR_F_TOP_N = 4`, `RADAR_F_PIPELINE_CANDIDATE_MAX = 4`
- 실제 출력: Radar F 4 candidates ← config과 일치

CLAUDE.md 메모가 오래된 것으로 보임. 코드/실행 결과는 일관됨. 문서 동기화 권장.

### 4-7. [LOW] Radar A score 컬럼이 `자동 reason` 텍스트로만 표시됨 (한글 깨짐과 무관, csv는 정상)

CSV에는 reason 한글이 정상이나 PowerShell 콘솔 출력 시 cp949 디코딩 오류. 운영 영향 없음.

---

## 5. FACTSHEET-QUALITY-001 영향 (period_uncertain leak 검사)

| Radar | stock_database.db 참조 여부 | 분기 financials 사용 | period_uncertain leak 위험 |
|---|---|---|---|
| A | ❌ (price/volume only) | ❌ | 없음 |
| B | ❌ (자체 fundamentals_cache.db) | ✅ 자체 계산 | **간접 위험 — 4-3 참조** |
| C | ❌ (자체 fundamentals_cache.db) | ✅ 자체 계산 | **간접 위험 — 4-3 참조** |
| D | ❌ (가격·수급·DART filings) | ❌ (분기 매출/영업이익 미사용) | 없음 |
| E | ✅ `stocks` 테이블만 (code, name 메타) | ❌ | 없음 |
| F | ✅ `stocks` 테이블만 (code, name 메타) | ❌ | 없음 |

**결론**: FACTSHEET-QUALITY-001 가드의 직접 leak 없음. 다만 Radar B/C는 자체 DART 파서에 동일 부류 위험이 잔존 (4-3).

**테스트 종목 확인**:
- 100700 세운메디칼: Radar B 통과 (자체 파서 사용, 가드 미적용). FACTSHEET-QUALITY-001은 stock_db 가드라 영향 없음.
- 005930 삼성전자: Radar A 통과. A는 가격/거래대금만 사용 → 4Q inflated 매출 영향 없음. ✓
- 000660 SK하이닉스: Radar C 통과. C는 자체 파서 사용. Q4 = annual − 9M 안전 경로 → 4Q inflated 직접 영향 없음. Q2/Q3 모호성은 별건 (4-3). ✓

---

## 6. 적용한 패치 목록

| 파일 | 변경 | 사유 | severity |
|---|---|---|---|
| [run_radar.py](run_radar.py#L32) | `RADAR_TIMEOUT_SEC` default `120 → 600` | Radar B/C cache cold start 시 120s 부족 → CSV save 직전 timeout으로 데이터 손실 | HIGH (4-2) |
| [run_radar.py:78-99](run_radar.py#L78) | `TimeoutExpired` handler에 CSV 존재·신선도 체크 추가 → partial success vs data loss 메시지 분기 | timeout 발생을 silent loss로 처리하지 않고 가시화 | HIGH (4-2) |

**적용하지 않은 패치 (후속 작업 권장)**:
| 항목 | 후속 작업 명 | 사유 |
|---|---|---|
| Radar B foreign=0 silent failure | RADAR_B_OWNERSHIP_GUARD-001 | Z-score NaN 전파 위험으로 단순 None 변환 불가. 별도 정책 결정 필요. |
| Radar B/C 자체 DART 파서 Q2/Q3 모호성 | RADAR_B_C_FINANCIAL_PARSER_QUALITY-001 | financial.py와 동일 가드 (period_type) 도입 필요. 자체 캐시(v3)도 무효화 필요. |
| Radar D `_check_dilution_events` 실패 → False | RADAR_D_DILUTION_GUARD-001 | 데이터 부족과 이벤트 부재 구분 필요. |
| Radar D `except: pass` 가격 fetch | RADAR_D_PRICE_FETCH_LOG-001 | rejection_counts에 `price_fetch_failed` 추가 필요. |

---

## 7. Radar별 정합성 평가

| Radar | 최신 데이터 | silent failure | 설계 의도 일치 | period_uncertain leak | 종합 |
|---|---|---|---|---|---|
| A | ✓ base_date=2026-05-20 | rejection_counts로 explicit | ✓ 가격·거래대금 기반 top 3 | 없음 | **PASS** |
| B | ✓ | `get_ownership` 실패→0 (4-1) | ✓ Z-score top 2 | 간접 (4-3) | **PASS_WITH_WARNINGS** |
| C | ✓ | `except: pass` 패턴 미관찰 | ✓ TTM/QoQ 검증, OPM ≥ 30% | 간접 (4-3) | **PASS_WITH_WARNINGS** |
| D | ✓ | 가격 fetch silent (4-4), insider/dilution API 실패 silent (4-5) | ✓ flow + insider + dilution exclusion | 없음 | **PASS_WITH_WARNINGS** |
| E | ✓ | exception → return {}/None/[] 패턴 다수 (graceful) | ✓ needs_pipeline=true 명시, exclude_due_to_survival_risk 분류 | 없음 | **PASS** |
| F | ✓ | exception → return {}/None/[] 패턴 다수 (graceful) | ✓ needs_pipeline=true 명시, theme_hype_risk 분류 | 없음 | **PASS** |

---

## 8. Output 파일 정합성 확인 (sample)

### Radar A (`오늘의후보_A.csv`)
```
종목코드, 종목명, 통과엔진_목록, 현재가, 발견일자, radar, radar_type, rank, score,
close, current_price, market_cap, avg_trading_value_20d, trading_value_today,
return_20d, return_60d, ma20, ma60, distance_from_120d_high, distance_from_52w_high,
reason, warnings, needs_pipeline, recommended_next_step
```
- 발견일자: 2026-05-20 ✓
- needs_pipeline: true ✓
- warnings 컬럼 존재 (`pattern_overheat_not_checked`)
- rejection 사유는 stdout 로그로만 노출 (rejection_counts dict) — CSV에는 미포함

### Radar E/F (`오늘의후보_E/F.csv`)
- `needs_pipeline=true` 모든 행 ✓
- `recommended_next_step=pipeline_candidate` 또는 `needs_manual_review` ✓
- `local_db_found`, `local_db_used_for_scoring` 컬럼 명시 (E/F 모두 `local_db_used_for_scoring=false`) ✓
- `event_scan_status` 컬럼 명시 ✓
- `missing_data` 컬럼 ✓

### Radar B/C/D
- 헤더만 있는 minimal CSV (`종목코드,종목명,통과엔진_목록,현재가,발견일자`)
- B는 score, warnings 등 풍부한 컬럼 부재 — `오늘의후보_요약.md`에서 `score=-`로 표시되는 원인
- **LOW severity 개선 여지**: B/C/D도 A 수준의 다중 컬럼(score, reason, warnings) 일관화 권장 (후속 작업)

---

## 9. severity 요약

| Severity | 항목 |
|---|---|
| **Critical** | 없음 |
| **High** | (4-1) Radar B foreign=0 silent ← 후속 작업 / (4-2) timeout 데이터 손실 ← **패치 완료** |
| **Medium** | (4-3) Radar B/C 자체 DART 파서 Q2/Q3 모호성, (4-4) Radar D 가격 fetch silent, (4-5) Radar D dilution check 실패 silent |
| **Low** | (4-6) CLAUDE.md 동기화, (4-7) 콘솔 cp949, B/C/D CSV 컬럼 빈약 |

---

## 10. 최종 결론

**PASS_WITH_WARNINGS**

- 6개 Radar 모두 실행 성공, 최신 데이터(`base_date=2026-05-20`) 사용, 출력 CSV 정합성 OK, `--radar all`이 E/F를 올바르게 제외, E/F는 `needs_pipeline=true`로 검토 대상 표시.
- 치명적 데이터 손실 위험(timeout으로 인한 CSV 미생성)은 이번 작업에서 즉시 패치 완료.
- 남은 위험은 4-1 (Radar B foreign=0)·4-3 (Radar B/C 자체 DART 파서 모호성) 두 가지 HIGH/MEDIUM 항목이며, 작업 규칙상 조건 변경·튜닝 금지로 후속 작업으로 분리.
- FACTSHEET-QUALITY-001의 period_uncertain 가드는 Radar에 직접 leak되지 않음을 확인.
- E/F는 high-risk discovery 본연의 동작 유지, default 실행에서 제외됨 ✓.

### 후속 작업 권장 (우선순위)
1. **HIGH** `RADAR_B_OWNERSHIP_GUARD-001` — foreign ownership missing 처리 정책 수립 + Z-score missing 처리
2. **HIGH** `RADAR_B_C_FINANCIAL_PARSER_QUALITY-001` — Radar B/C 자체 DART 파서에 FACTSHEET-QUALITY-001과 동일한 period_type 가드 도입, fundamentals_cache.db 캐시 키 v3→v4 무효화
3. **MEDIUM** `RADAR_D_GUARD-001` — `_check_dilution_events` 실패와 이벤트 부재 구분, 가격 fetch 실패 rejection_counts에 기록
4. **LOW** CLAUDE.md의 RADAR_F_TOP_N 메모 갱신 (3→4)
5. **LOW** Radar B/C/D CSV 컬럼을 A 수준으로 일관화 (score/reason/warnings)
