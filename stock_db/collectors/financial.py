import config
from ..cache.manager import get_cache, set_cache
import OpenDartReader
import requests
import pandas as pd
from datetime import datetime, timedelta
import json
import logging
import contextlib
import io
import statistics
from pykrx import stock  # 👈 이 줄을 새로 추가하세요!

# account_id 매칭 실패 시 한국어 account_nm으로 폴백
_ACCOUNT_NAMES_KO: dict[str, list[str]] = {
    'ifrs-full_Revenue': ['매출액', '수익(매출액)', '영업수익'],
    'ifrs_Revenue': ['매출액', '수익(매출액)'],
    'ifrs-full_RevenueFromContractsWithCustomers': ['매출액', '수익'],
    'dart_OperatingIncomeLoss': ['영업이익', '영업이익(손실)'],
    # 지배주주 귀속 순이익 (지주사/소수주주 큰 종목에서 '당기순이익(총계)'과 크게 다름) — 우선 사용
    'ifrs-full_ProfitLossAttributableToOwnersOfParent': [
        '지배기업의 소유주에게 귀속되는 당기순이익(손실)',
        '지배기업의 소유주에게 귀속되는 당기순이익',
        '지배기업 소유주지분 순이익',
        '지배기업의 소유주지분',
    ],
    'ifrs-full_ProfitLoss': ['당기순이익', '당기순이익(손실)'],  # 연결전체(비지배 포함) — 폴백
    'ifrs-full_CashFlowsFromUsedInOperatingActivities': ['영업활동으로 인한 현금흐름', '영업활동현금흐름'],
    # 지배주주 귀속 자본 — 우선 사용
    'ifrs-full_EquityAttributableToOwnersOfParent': [
        '지배기업의 소유주에게 귀속되는 자본',
        '지배기업 소유주지분',
        '지배기업소유주지분',
    ],
    'ifrs-full_Equity': ['자본총계'],  # 자본총계(비지배 포함) — 폴백
    'ifrs-full_Liabilities': ['부채총계'],
    'ifrs-full_FinanceCosts': ['금융비용', '이자비용'],
    'ifrs-full_DepreciationAndAmortisationExpense': ['감가상각비', '유형자산감가상각비'],
    'ifrs-full_DepreciationExpense': ['감가상각비'],
    'ifrs-full_CashAndCashEquivalents': ['현금및현금성자산'],
    'ifrs-full_ShorttermBorrowings': ['단기차입금'],
    'ifrs-full_CurrentPortionOfLongtermBorrowings': ['유동성장기부채', '유동성장기차입금'],
    'ifrs-full_BondsIssued': ['사채'],
    'ifrs-full_Bonds': ['사채'],
    'ifrs-full_LongtermBorrowings': ['장기차입금'],
    'ifrs-full_DividendsPaidClassifiedAsFinancingActivities': ['배당금의 지급'],
    'ifrs-full_DividendsPaid': ['배당금 지급', '현금배당금지급'],
    'ifrs-full_DividendsRecognisedAsDistributions': ['배당금 지급', '배당금'],
}

# 각 계정이 등장해야 할 재무제표 종류(sj_div). 동일 account_id가 여러 표에 중복 등장할 때
# 엉뚱한 행(세그먼트 소계·포괄손익 등)을 집는 것을 막기 위해 사용한다.
# DART finstate_all sj_div: BS=재무상태표, IS=손익계산서, CIS=포괄손익계산서, CF=현금흐름표
_ACCOUNT_SJ: dict[str, set[str]] = {
    'ifrs-full_Revenue': {'IS', 'CIS'},
    'ifrs_Revenue': {'IS', 'CIS'},
    'ifrs-full_RevenueFromContractsWithCustomers': {'IS', 'CIS'},
    'dart_OperatingIncomeLoss': {'IS', 'CIS'},
    'ifrs-full_ProfitLossAttributableToOwnersOfParent': {'IS', 'CIS'},
    'ifrs-full_ProfitLoss': {'IS', 'CIS'},
    'ifrs_ProfitLoss': {'IS', 'CIS'},
    'ifrs-full_FinanceCosts': {'IS', 'CIS'},
    'ifrs-full_EquityAttributableToOwnersOfParent': {'BS'},
    'ifrs-full_Equity': {'BS'},
    'ifrs-full_Liabilities': {'BS'},
    'ifrs-full_CashAndCashEquivalents': {'BS'},
    'ifrs-full_ShorttermBorrowings': {'BS'},
    'ifrs-full_CurrentPortionOfLongtermBorrowings': {'BS'},
    'ifrs-full_BondsIssued': {'BS'},
    'ifrs-full_Bonds': {'BS'},
    'ifrs-full_LongtermBorrowings': {'BS'},
    'ifrs-full_CashFlowsFromUsedInOperatingActivities': {'CF'},
    'ifrs-full_DividendsPaidClassifiedAsFinancingActivities': {'CF'},
    'ifrs-full_DividendsPaid': {'CF'},
    'ifrs-full_DividendsRecognisedAsDistributions': {'CF'},
}

logger = logging.getLogger(__name__)

# 역산(누적-전기누적) 결과 정합성 검증 임계값. 종목 특성에 맞게 조정 가능.
_REV_LOW_RATIO = 0.25   # 매출이 다른 분기 중앙값의 25% 미만이면 역산 오류 의심
_REV_HIGH_RATIO = 2.5   # 매출이 중앙값의 2.5배 초과이면 연간 누적 혼입 의심
_OPM_ABS_MAX = 60.0     # 단일 분기 영업이익률 절댓값이 60%를 넘으면 비현실적


def _flag_quarter_anomalies(quarters: list[dict]) -> None:
    """역산으로 만든 분기값의 정합성을 검사해 각 dict에 period_type/period_warning을 채운다.

    절대 기준만 보던 기존 _is_anomaly의 한계를 보완한다:
    - 다른 분기 매출 중앙값 대비 상대적 이상치 탐지(너무 작음=역산 오류, 너무 큼=연간 누적 혼입)
    - 단일 분기 영업이익률이 비현실적인 경우 탐지
    - 매출 누락/0/음수 탐지
    uncertain으로 표시된 분기는 TTM 합산과 확정 표시에서 제외된다.
    """
    pos_revs = [q["rev"] for q in quarters if q.get("rev") is not None and q["rev"] > 0]
    median_rev = statistics.median(pos_revs) if len(pos_revs) >= 3 else None

    for q in quarters:
        reasons: list[str] = []
        rev = q.get("rev")
        op = q.get("op")

        if rev is None or rev <= 0:
            reasons.append("매출 누락/0/음수 (역산 실패 가능)")
        else:
            if median_rev is not None:
                if rev < median_rev * _REV_LOW_RATIO:
                    reasons.append("매출이 타 분기 중앙값의 25% 미만 — 역산 오류 의심")
                elif rev > median_rev * _REV_HIGH_RATIO:
                    reasons.append("매출이 타 분기 중앙값의 2.5배 초과 — 연간 누적 혼입 의심")
            if op is not None:
                opm = op / rev * 100
                if abs(opm) > _OPM_ABS_MAX:
                    reasons.append(f"분기 영업이익률 {opm:.0f}% 비현실적")

        # 역산 방식 기록 (1Q는 누적=분기, 그 외는 전기누적 차감)
        q["calc_method"] = "as_reported" if q.get("quarter") == "1Q" else "annual_minus_quarters"
        if reasons:
            q["period_type"] = "uncertain"
            q["period_warning"] = "; ".join(reasons)
        else:
            q["period_type"] = "ok"
            q["period_warning"] = ""

def get_corp_code(stock_name: str) -> str | None:
    if not config.DART_API_KEY:
        logger.warning("DART_API_KEY is not set. Cannot get corp code.")
        return None
    try:
        dart = OpenDartReader(config.DART_API_KEY)
        corps = dart.corp_codes

        # 1차: stock_code 기반 매핑 시도
        try:
            from .stock_info import get_stock_code
            info = get_stock_code(stock_name)
            stock_code = info.get("code")
            if stock_code:
                exact = corps[corps['stock_code'] == stock_code]
                if not exact.empty:
                    return str(exact.iloc[0]['corp_code'])
        except Exception as e:
            logger.debug(f"Failed to get stock code or match by stock_code for {stock_name}: {e}")

        # 2차: 정확 일치 우선 — find_corp_code는 내부적으로 부분 매칭할 수 있어서 직접 처리
        exact = corps[corps['corp_name'] == stock_name]
        if not exact.empty:
            return str(exact.iloc[0]['corp_code'])
        # 3차: 정확 일치 없을 때만 find_corp_code 위임 (부분 매칭 폴백)
        return dart.find_corp_code(stock_name)
    except Exception as e:
        logger.warning(f"Failed to get corp code for {stock_name}: {e}")
        return None

def get_dart_financials(corp_code: str) -> dict:
    """
    DART에서 최근 분기 데이터를 가져와 TTM 및 분기별 추이를 계산합니다.
    Radar_A.py의 고급 재무 계산 로직을 메인 파이프라인에 맞게 이식한 버전입니다.
    """

    # FIX: Consolidated warning messages and removed redundant if block
    if not corp_code:
        logger.warning("corp_code is empty. Cannot get DART financials.")
        return {}
    if not config.DART_API_KEY:
        logger.warning("DART_API_KEY is not set. Cannot get DART financials.")
        return {}

    # v8: total_equity 단위 정규화 누락 수정(부채비율 0% 버그) → 캐시 무효화
    cache_key = f"dart_fin_v8_{corp_code}"
    cached = get_cache(cache_key, "financial")
    if cached is not None:
        # 구버전 캐시에 latest_equity가 없으면 quarterly 데이터에서 소급 계산
        if cached.get("latest_equity") is None:
            for q in reversed(cached.get("quarterly", [])):
                if q.get("equity") and q["equity"] > 0:
                    cached["latest_equity"] = q["equity"]
                    set_cache(cache_key, cached)
                    break
        return cached

    dart = OpenDartReader(config.DART_API_KEY)
    base_date = datetime.now()

    result: dict = {
        "quarterly": [], "ttm_rev": None, "ttm_op": None, "ttm_ni": None, "ttm_ocf": None,
        "ttm_roe": None, "debt_ratio": None, "ttm_icr": None, "rcept_dt": None, "error": False,
        "ttm_dep": None, "latest_cash": None, "latest_fin_debt": None, "latest_equity": None,
        "dividends_paid": None,
        # 연간(사업보고서) 누적 — 역산 불필요한 깨끗한 값. TTM 산출 불가 시 폴백·교차검증용.
        "annual_year": None, "annual_rev": None, "annual_op": None, "annual_ni": None,
        # ttm_*/roe가 어느 기준으로 채워졌는지: "TTM" | "연간(FYxxxx)" | None
        "income_basis": None,
    }

    def _get_val_by_id(df: pd.DataFrame, account_ids: list[str], col: str = "thstrm_amount"):
        """DART account_id로 값 조회. 실패 시 한국어 account_nm 폴백. 단위: 백만원."""
        if df is None or df.empty:
            return None

        # 1차: account_id 매칭. 동일 account_id가 여러 표(IS/CIS/세그먼트 등)에 중복 등장할 수
        #      있으므로, 기대 sj_div로 먼저 한정한 뒤 첫 번째 비-0 값을 반환한다(결정적 선택).
        if 'account_id' in df.columns:
            for acc_id in account_ids:
                mask = df['account_id'].notna() & (df['account_id'] == acc_id)
                rows = df[mask]
                # sj_div 제약: 기대 표에 속한 행만 남긴다. 남는 행이 없으면 제약을 풀어 폴백.
                expected_sj = _ACCOUNT_SJ.get(acc_id)
                if expected_sj and 'sj_div' in df.columns and not rows.empty:
                    sj_rows = rows[rows['sj_div'].isin(expected_sj)]
                    if not sj_rows.empty:
                        rows = sj_rows
                for _, r in rows.iterrows():
                    try:
                        val = str(r[col]).replace(",", "").strip()
                        if val.lower() in ["nan", "none", ""]:
                            continue
                        f = float(val)
                        if f != 0.0:
                            return f
                    except Exception as e:
                        logger.debug(f"Error converting value for account_id '{acc_id}' col '{col}': {e}")
                        continue

        # 2차: 한국어 account_nm 폴백
        if 'account_nm' in df.columns:
            for acc_id in account_ids:
                for ko_name in _ACCOUNT_NAMES_KO.get(acc_id, []):
                    mask = df['account_nm'].str.strip() == ko_name
                    row = df[mask]
                    if not row.empty:
                        try:
                            val = str(row.iloc[0][col]).replace(",", "").strip()
                            if val.lower() not in ["nan", "none", ""]:
                                return float(val)
                        except Exception:
                            continue
        return None

    # Define common account IDs for IFRS/K-IFRS
    ACCOUNT_IDS = {
        "Revenue": ['ifrs-full_Revenue', 'ifrs_Revenue', 'ifrs-full_RevenueFromContractsWithCustomers'],
        "OperatingIncome": ['dart_OperatingIncomeLoss'],
        # 지배주주 귀속 우선, 없으면 연결전체로 폴백
        "ProfitLoss": ['ifrs-full_ProfitLossAttributableToOwnersOfParent', 'ifrs-full_ProfitLoss', 'ifrs_ProfitLoss'],
        "OperatingCashFlow": ['ifrs-full_CashFlowsFromUsedInOperatingActivities'],
        "Equity": ['ifrs-full_EquityAttributableToOwnersOfParent', 'ifrs-full_Equity'],
        "Liabilities": ['ifrs-full_Liabilities'],
        "FinanceCosts": ['ifrs-full_FinanceCosts'],
        "DepreciationAndAmortisation": ['ifrs-full_DepreciationAndAmortisationExpense', 'ifrs-full_DepreciationExpense'],
        "CashAndCashEquivalents": ['ifrs-full_CashAndCashEquivalents'],
        "ShorttermBorrowings": ['ifrs-full_ShorttermBorrowings'],
        "CurrentPortionOfLongtermBorrowings": ['ifrs-full_CurrentPortionOfLongtermBorrowings'],
        "Bonds": ['ifrs-full_BondsIssued', 'ifrs-full_Bonds'],
        "LongtermBorrowings": ['ifrs-full_LongtermBorrowings'],
        "DividendsPaid": ['ifrs-full_DividendsPaidClassifiedAsFinancingActivities', 'ifrs-full_DividendsPaid', 'ifrs-full_DividendsRecognisedAsDistributions'],
    }

    try:
        # Determine the starting quarter for fetching data (8 quarters back)
        current_month = base_date.month
        current_year = base_date.year
        
        # DART reprt_code: 11013 (1Q), 11012 (2Q), 11014 (3Q), 11011 (4Q/Annual)
        quarter_codes_sequence = ['11013', '11012', '11014', '11011'] # 1Q, 2Q, 3Q, 4Q
        
        # Determine the most recently available report based on current date
        # This logic assumes a typical release schedule.
        if current_month >= 11: # After 3Q report is typically released (Nov-Dec)
            most_recent_rc = '11014' # Assume 3Q report is available
            most_recent_year = current_year
        elif current_month >= 8: # After 2Q report is typically released (Aug-Oct)
            most_recent_rc = '11012' # Assume 2Q report is available
            most_recent_year = current_year
        elif current_month >= 5: # After 1Q report is typically released (May-Jul)
            most_recent_rc = '11013' # Assume 1Q report is available
            most_recent_year = current_year
        else: # Before 1Q report is typically released (Jan-Apr), use previous year's 4Q
            most_recent_rc = '11011' # Assume previous year's 4Q report is available
            most_recent_year = current_year - 1
            
        # Generate the last 8 quarter report codes, starting from the most recent
        target_quarters_raw = []
        current_rc_idx = quarter_codes_sequence.index(most_recent_rc)
        current_year_iter = most_recent_year

        for _ in range(8): # Fetch data for the last 8 quarters
            target_quarters_raw.append((current_year_iter, quarter_codes_sequence[current_rc_idx]))
            
            current_rc_idx -= 1
            if current_rc_idx < 0:
                current_rc_idx = 3 # Loop back to 4Q
                current_year_iter -= 1
        
        # Reverse to process from oldest to newest for cumulative calculations
        target_quarters = target_quarters_raw[::-1]

        raw_data = {}
        for y, rc in target_quarters:
            fs = None
            try:
                with contextlib.redirect_stdout(io.StringIO()): # Suppress pykrx/OpenDartReader stdout
                    fs = dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='CFS')
            except Exception as cfs_exc:
                logger.debug(f"CFS fetch failed for {corp_code} year {y} report {rc}, trying OFS: {cfs_exc}")

            if fs is None or fs.empty:
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        fs = dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='OFS')
                except Exception as ofs_exc:
                    logger.debug(f"OFS fetch failed for {corp_code} year {y} report {rc}: {ofs_exc}")

            if fs is not None and not fs.empty and 'account_nm' in fs.columns:
                raw_data[(y, rc)] = fs
            else:
                logger.debug(f"No financial data found for {corp_code} year {y} report {rc} (CFS/OFS).")

        processed_quarters = []
        # DART 보고서 구조 (raw 확인 완료):
        #   - 분기보고서(11013/11012/11014): thstrm_amount = 그 분기 '3개월' 단독값 (역산 불필요)
        #     thstrm_add_amount = 해당 시점까지의 누적(YTD)
        #   - 사업보고서(11011): thstrm_amount = 연간 전체, thstrm_add_amount = 비어있음
        #     → 4Q 단독 = 연간(thstrm_amount) − 3Q(11014)의 thstrm_add_amount(9개월 누적)
        q_label_map = {'11013': '1Q', '11012': '2Q', '11014': '3Q', '11011': '4Q'}

        for y, rc in target_quarters:
            current_fs = raw_data.get((y, rc))
            if current_fs is None:
                continue

            q_label = q_label_map[rc]

            def _quarter_value(account_ids: list[str]):
                """분기 단독값 산출 (손익·현금흐름 등 기간 항목)."""
                amt = _get_val_by_id(current_fs, account_ids, col="thstrm_amount")
                if rc != '11011':
                    # 분기보고서: thstrm_amount가 곧 그 분기 3개월 단독값 → 역산 불필요
                    return amt
                # 사업보고서(연간): 4Q 단독 = 연간 전체 − 3Q 누적(9개월)
                q3_fs = raw_data.get((y, '11014'))
                ytd_9m = (_get_val_by_id(q3_fs, account_ids, col="thstrm_add_amount")
                          if q3_fs is not None else None)
                if amt is not None and ytd_9m is not None:
                    return amt - ytd_9m
                return None  # 3Q 누적 부재 → 4Q 역산 불가 (이후 검증에서 uncertain 처리)

            # Income Statement / Cash Flow items
            rev = _quarter_value(ACCOUNT_IDS["Revenue"])
            op = _quarter_value(ACCOUNT_IDS["OperatingIncome"])
            ni = _quarter_value(ACCOUNT_IDS["ProfitLoss"])
            ocf = _quarter_value(ACCOUNT_IDS["OperatingCashFlow"])
            dep = _quarter_value(ACCOUNT_IDS["DepreciationAndAmortisation"])
            interest_exp = _quarter_value(ACCOUNT_IDS["FinanceCosts"])

            # Balance Sheet items (point-in-time, no subtraction needed)
            equity = _get_val_by_id(current_fs, ACCOUNT_IDS["Equity"])            # 지배주주지분 (PBR/ROE용)
            total_equity = _get_val_by_id(current_fs, ['ifrs-full_Equity'])       # 자본총계 (부채비율 분모용)
            debt = _get_val_by_id(current_fs, ACCOUNT_IDS["Liabilities"])
            cash = _get_val_by_id(current_fs, ACCOUNT_IDS["CashAndCashEquivalents"])
            
            # Financial Debt calculation
            fin_debt_parts = [
                _get_val_by_id(current_fs, ACCOUNT_IDS["ShorttermBorrowings"]),
                _get_val_by_id(current_fs, ACCOUNT_IDS["CurrentPortionOfLongtermBorrowings"]),
                _get_val_by_id(current_fs, ACCOUNT_IDS["Bonds"]),
                _get_val_by_id(current_fs, ACCOUNT_IDS["LongtermBorrowings"]),
            ]
            fin_debt = sum(x for x in fin_debt_parts if x is not None) if any(x is not None for x in fin_debt_parts) else None

            processed_quarters.append({
                "year": y, "quarter": q_label,
                "rev": rev, "op": op, "ni": ni, "ocf": ocf,
                "equity": equity, "total_equity": total_equity, "debt": debt,
                "interest_exp": interest_exp,
                "dep": dep, "cash": cash, "fin_debt": fin_debt,
            })

        # DART 단위 정규화: 일부 회사(주로 KOSDAQ 소형주)는 원 단위, 대부분은 백만원 단위로 보고.
        # 분기 수치 최대값이 10^9(10억)을 초과하면 원 단위로 판단 → 백만원으로 변환.
        # 근거: 최대 KOSPI 대형주(삼성전자)의 분기 영업이익도 백만원 단위로 ~15,000,000 = 1.5×10^7 < 10^9.
        _numeric_fields = ["rev", "op", "ni", "ocf", "dep", "interest_exp", "equity", "total_equity", "debt", "cash", "fin_debt"]
        _max_abs_val = max(
            (abs(q[f]) for q in processed_quarters for f in _numeric_fields if q.get(f) is not None),
            default=0
        )
        _unit_divisor = 1_000_000.0 if _max_abs_val > 1_000_000_000 else 1.0
        if _unit_divisor > 1.0:
            logger.info(f"DART 원 단위 감지 ({corp_code}, max={_max_abs_val:.0f}), 백만원으로 정규화")
            for q in processed_quarters:
                for f in _numeric_fields:
                    if q.get(f) is not None:
                        q[f] = q[f] / _unit_divisor

        # 역산 결과 정합성 검증 (단위 정규화 이후에 실행해야 분기 간 비교가 유효)
        _flag_quarter_anomalies(processed_quarters)
        _uncertain_n = sum(1 for q in processed_quarters if q.get("period_type") == "uncertain")
        if _uncertain_n:
            logger.warning(
                f"{corp_code}: 분기 {len(processed_quarters)}개 중 {_uncertain_n}개가 "
                f"역산 정합성 검증에서 uncertain 처리됨 (TTM 합산 및 확정 표시에서 제외)"
            )

        # 연간 배당금 지급액: 가장 최근 4Q 보고서(연간)에서 추출 후 동일 단위로 정규화
        for y, rc in reversed(target_quarters):
            if rc == '11011' and (y, rc) in raw_data:
                div_raw = _get_val_by_id(raw_data[(y, rc)], ACCOUNT_IDS["DividendsPaid"])
                if div_raw is not None and div_raw != 0:
                    result["dividends_paid"] = abs(div_raw) / _unit_divisor  # CF 지출은 음수로 올 수 있음
                break

        # 영업이익이 있는 분기만 유효 처리 (매출액은 account_id 미매칭 가능성 있어서 필수 조건 제외)
        valid_quarters = [q for q in processed_quarters if q.get('op') is not None]
        if not valid_quarters:
            logger.warning(f"No valid quarters with operating income found for {corp_code}.")
        
        # Sort valid_quarters by year and quarter to ensure correct TTM calculation
        quarter_order = {'1Q': 1, '2Q': 2, '3Q': 3, '4Q': 4}
        valid_quarters.sort(key=lambda x: (x['year'], quarter_order[x['quarter']]))

        # 연간(사업보고서, 11011) 누적 실적 추출 — 역산이 필요 없는 깨끗한 값.
        # TTM 산출 불가 시 영업이익률·ROE 폴백으로, 가능 시 교차검증용으로 사용.
        _annual_years = sorted({y for (y, rc) in raw_data if rc == '11011'}, reverse=True)
        if _annual_years:
            _ay = _annual_years[0]
            _afs = raw_data.get((_ay, '11011'))
            if _afs is not None:
                _a_rev = _get_val_by_id(_afs, ACCOUNT_IDS["Revenue"])
                _a_op = _get_val_by_id(_afs, ACCOUNT_IDS["OperatingIncome"])
                _a_ni = _get_val_by_id(_afs, ACCOUNT_IDS["ProfitLoss"])
                result["annual_year"] = _ay
                result["annual_rev"] = _a_rev / _unit_divisor if _a_rev is not None else None
                result["annual_op"] = _a_op / _unit_divisor if _a_op is not None else None
                result["annual_ni"] = _a_ni / _unit_divisor if _a_ni is not None else None

        # TTM 손익 합산은 역산 검증을 통과한(ok) 분기만 사용한다.
        income_quarters = [q for q in valid_quarters if q.get("period_type") == "ok"]

        # 부채비율은 BS 시점값이라 역산/TTM 게이트와 무관 — 항상 최신 BS로 계산.
        latest_bs_quarter = next(
            (q for q in reversed(valid_quarters)
             if q.get("equity") is not None and q.get("debt") is not None), None)
        _latest_equity = None
        if latest_bs_quarter and latest_bs_quarter.get("equity") and latest_bs_quarter["equity"] > 0:
            _latest_equity = latest_bs_quarter["equity"]  # 지배주주지분 (ROE 분모)
            # 부채비율은 표준 정의상 자본총계 기준. total_equity 없으면 지배자본으로 폴백.
            _debt_equity = latest_bs_quarter.get("total_equity") or _latest_equity
            if _debt_equity and _debt_equity > 0:
                result["debt_ratio"] = latest_bs_quarter["debt"] / _debt_equity

        # Calculate TTM (Trailing Twelve Months) from the last 4 *ok* quarters
        if len(income_quarters) >= 4:
            recent_4 = income_quarters[-4:]

            def _ttm(key: str):
                vals = [q.get(key) for q in recent_4 if q.get(key) is not None]
                return sum(vals) if vals else None

            result["ttm_rev"] = _ttm("rev")
            result["ttm_op"] = _ttm("op")
            result["ttm_ni"] = _ttm("ni")
            result["ttm_ocf"] = _ttm("ocf")
            dep_vals = [q["dep"] for q in recent_4 if q.get("dep") is not None]
            result["ttm_dep"] = sum(dep_vals) if dep_vals else None
            result["income_basis"] = "TTM"

            if _latest_equity and result["ttm_ni"] is not None:
                result["ttm_roe"] = result["ttm_ni"] / _latest_equity

            # TTM Interest Coverage Ratio
            ttm_interest = sum(filter(None, [q["interest_exp"] for q in recent_4]))
            if result["ttm_op"] is not None and ttm_interest and ttm_interest > 0:
                result["ttm_icr"] = result["ttm_op"] / ttm_interest
            elif result["ttm_op"] is not None and not ttm_interest:
                result["ttm_icr"] = float('inf')  # 이자비용 없음 → 무한대
        else:
            # 정상 분기 4개 미만 → 깨끗한 연간(사업보고서) 누적으로 폴백.
            # ttm_* 슬롯을 연간값으로 채우되 income_basis로 '연간 기준'임을 명시(표시단에서 라벨링).
            if any(result.get(k) is not None for k in ("annual_rev", "annual_op", "annual_ni")):
                result["ttm_rev"] = result["annual_rev"]
                result["ttm_op"] = result["annual_op"]
                result["ttm_ni"] = result["annual_ni"]
                result["income_basis"] = f"연간(FY{result['annual_year']})"
                if _latest_equity and result["ttm_ni"] is not None:
                    result["ttm_roe"] = result["ttm_ni"] / _latest_equity
                logger.warning(
                    f"{corp_code}: 정상 분기 {len(income_quarters)}개(<4)로 TTM 산출 불가 → "
                    f"FY{result['annual_year']} 연간 실적으로 영업이익률·ROE 폴백 (income_basis 참조)"
                )

        # EV calculation components from the latest available balance sheet
        latest_bs_for_ev = next(
            (q for q in reversed(valid_quarters) if q.get("cash") is not None or q.get("fin_debt") is not None),
            None
        )
        result["latest_cash"] = latest_bs_for_ev["cash"] if latest_bs_for_ev else None
        result["latest_fin_debt"] = latest_bs_for_ev["fin_debt"] if latest_bs_for_ev else None

        # PBR 계산을 위한 최신 자본 총계 저장
        latest_eq_quarter = next(
            (q for q in reversed(valid_quarters) if q.get("equity") is not None and q["equity"] > 0),
            None
        )
        result["latest_equity"] = latest_eq_quarter["equity"] if latest_eq_quarter else None

        result["quarterly"] = processed_quarters # Keep all processed quarters for historical context
        set_cache(cache_key, result)
        return result
    except Exception as e:
        logger.warning(f"Error in get_dart_financials for {corp_code}: {e}", exc_info=True) # Add exc_info for traceback
        result["error"] = True
        return result
    
# ... (위쪽의 get_dart_financials 함수 코드는 그대로 둠) ...

def get_market_data(code: str) -> dict:
    # v5: pykrx KRX 공식 데이터를 1차 소스로, yfinance는 폴백
    cache_key = f"market_data_v6_{code}"
    cached = get_cache(cache_key, "price")
    if cached is not None:
        return cached

    res = {
        "PER": None, "PBR": None, "배당수익률": None,
        "시가총액_억원": None, "현재가": None, "52주_고가": None, "52주_저가": None
    }

    today_str = datetime.now().strftime("%Y%m%d")
    year_ago = (datetime.now() - timedelta(days=365)).strftime("%Y%m%d")

    # ── 1. pykrx OHLCV: 현재가·52주 고저가 (KRX 실거래 데이터) ─────────────
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ohlcv_df = stock.get_market_ohlcv_by_date(year_ago, today_str, code)
        if ohlcv_df is not None and not ohlcv_df.empty:
            res["52주_고가"] = int(ohlcv_df['고가'].max())
            res["52주_저가"] = int(ohlcv_df['저가'].min())
            res["현재가"] = int(ohlcv_df['종가'].iloc[-1])
    except Exception as e:
        logger.warning(f"pykrx OHLCV 수집 실패 ({code}): {e}")

    # ── 2. pykrx 펀더멘털: PER·PBR·DIV (KRX 공식, 최신 거래일 역순 탐색) ───
    for days_back in range(0, 5):
        target = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                fund_df = stock.get_market_fundamental_by_date(target, target, code)
            if fund_df is not None and not fund_df.empty:
                row = fund_df.iloc[-1]
                per = float(row.get("PER", 0))
                pbr = float(row.get("PBR", 0))
                div = float(row.get("DIV", 0))
                if per > 0:
                    res["PER"] = round(per, 2)
                if pbr > 0:
                    res["PBR"] = round(pbr, 2)
                if div > 0:
                    res["배당수익률"] = round(div, 2)  # pykrx는 이미 % 단위
                break
        except Exception as e:
            logger.debug(f"pykrx fundamental 수집 실패 ({code}, days_back={days_back}): {e}")

    # ── 3. pykrx 시가총액: KRX 공식 시가총액 ────────────────────────────────
    for days_back in range(0, 5):
        target = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                cap_df = stock.get_market_cap_by_date(target, target, code)
            if cap_df is not None and not cap_df.empty:
                res["시가총액_억원"] = int(cap_df["시가총액"].iloc[-1] / 100_000_000)
                break
        except Exception as e:
            logger.debug(f"pykrx 시가총액 수집 실패 ({code}, days_back={days_back}): {e}")

    # ── 4. yfinance: pykrx로 못 채운 값 보완 ────────────────────────────────
    if any(res[k] is None for k in ["PER", "PBR", "배당수익률", "시가총액_억원"]):
        try:
            import yfinance as yf
            for suffix in ['.KS', '.KQ']:
                try:
                    info = yf.Ticker(f"{code}{suffix}").info
                    if not info:
                        continue
                    price = info.get('currentPrice') or info.get('regularMarketPrice')
                    if not price:
                        continue
                    if res["현재가"] is None:
                        res["현재가"] = int(price)
                    if res["PER"] is None:
                        per = info.get('trailingPE')
                        if per and float(per) > 0:
                            res["PER"] = round(float(per), 2)
                    if res["PBR"] is None:
                        pbr = info.get('priceToBook')
                        if pbr and float(pbr) > 0:
                            res["PBR"] = round(float(pbr), 2)
                    if res["배당수익률"] is None:
                        # info.dividendYield 우선, 없으면 실제 지급 히스토리 TTM 합산
                        div_yield = info.get('dividendYield')
                        if div_yield and float(div_yield) > 0:
                            val = float(div_yield)
                            res["배당수익률"] = round(val if val > 1 else val * 100, 2)
                        else:
                            try:
                                divs = yf.Ticker(f"{code}{suffix}").dividends
                                if not divs.empty and price:
                                    cutoff = pd.Timestamp.now(tz=divs.index.tz) - pd.DateOffset(years=1)
                                    ttm_dps = float(divs[divs.index >= cutoff].sum())
                                    if ttm_dps > 0:
                                        res["배당수익률"] = round(ttm_dps / float(price) * 100, 2)
                            except Exception:
                                pass
                    if res["시가총액_억원"] is None:
                        mktcap = info.get('marketCap')
                        if mktcap:
                            res["시가총액_억원"] = int(mktcap / 100_000_000)
                    break
                except Exception:
                    continue
        except ImportError:
            pass

    if any(v is not None for v in res.values()):
        set_cache(cache_key, res)
    return res