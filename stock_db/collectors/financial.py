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
from pykrx import stock  # 👈 이 줄을 새로 추가하세요!

# account_id 매칭 실패 시 한국어 account_nm으로 폴백
_ACCOUNT_NAMES_KO: dict[str, list[str]] = {
    'ifrs-full_Revenue': ['매출액', '수익(매출액)', '영업수익'],
    'ifrs_Revenue': ['매출액', '수익(매출액)'],
    'ifrs-full_RevenueFromContractsWithCustomers': ['매출액', '수익'],
    'dart_OperatingIncomeLoss': ['영업이익', '영업이익(손실)'],
    'ifrs-full_ProfitLoss': ['당기순이익', '당기순이익(손실)'],
    'ifrs-full_CashFlowsFromUsedInOperatingActivities': ['영업활동으로 인한 현금흐름', '영업활동현금흐름'],
    'ifrs-full_Equity': ['자본총계'],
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

logger = logging.getLogger(__name__)

def get_corp_code(stock_name: str) -> str | None:
    if not config.DART_API_KEY:
        logger.warning("DART_API_KEY is not set. Cannot get corp code.")
        return None
    try:
        dart = OpenDartReader(config.DART_API_KEY)
        # 정확 일치 우선 — find_corp_code는 내부적으로 부분 매칭할 수 있어서 직접 처리
        corps = dart.corp_codes
        exact = corps[corps['corp_name'] == stock_name]
        if not exact.empty:
            return str(exact.iloc[0]['corp_code'])
        # 정확 일치 없을 때만 find_corp_code 위임 (부분 매칭 폴백)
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

    cache_key = f"dart_fin_v3_{corp_code}"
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
    }

    def _get_val_by_id(df: pd.DataFrame, account_ids: list[str], col: str = "thstrm_amount"):
        """DART account_id로 값 조회. 실패 시 한국어 account_nm 폴백. 단위: 백만원."""
        if df is None or df.empty:
            return None

        # 1차: account_id 매칭 (동일 account_id 중복 행 가능 → 첫 번째 비-0 값 반환)
        if 'account_id' in df.columns:
            for acc_id in account_ids:
                mask = df['account_id'].notna() & (df['account_id'] == acc_id)
                rows = df[mask]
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
        "ProfitLoss": ['ifrs-full_ProfitLoss', 'ifrs_ProfitLoss'],
        "OperatingCashFlow": ['ifrs-full_CashFlowsFromUsedInOperatingActivities'],
        "Equity": ['ifrs-full_Equity'],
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
            try:
                with contextlib.redirect_stdout(io.StringIO()): # Suppress pykrx/OpenDartReader stdout
                    fs = dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='CFS')
                    if fs is None or fs.empty:
                        fs = dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='OFS')
                if fs is not None and not fs.empty and 'account_nm' in fs.columns:
                    raw_data[(y, rc)] = fs
                else:
                    logger.debug(f"No financial data found for {corp_code} year {y} report {rc} (CFS/OFS).")
            except Exception as e:
                logger.debug(f"Failed to get DART finstate for {corp_code} year {y} report {rc}: {e}")
                continue

        processed_quarters = []
        # Map for finding the *previous* quarter's report code for subtraction within the same year
        # e.g., for 3Q (11014), previous is 2Q (11012)
        prev_rc_for_subtraction = {'11011': '11014', '11014': '11012', '11012': '11013', '11013': None}

        for y, rc in target_quarters:
            current_fs = raw_data.get((y, rc))
            if current_fs is None:
                continue

            q_label = {'11013': '1Q', '11012': '2Q', '11014': '3Q', '11011': '4Q'}[rc]
            
            # Get previous quarter's cumulative data for subtraction (for income statement/cash flow)
            prev_rc = prev_rc_for_subtraction.get(rc)
            prev_fs = raw_data.get((y, prev_rc)) if prev_rc else None # Previous quarter in the same year

            def _get_quarterly_value(account_ids: list[str]):
                """누적 YTD 값에서 분기 순수치를 역산합니다.
                Q1은 누적 = 분기이므로 그대로 반환.
                Q2/Q3/Q4는 이전 분기 누적을 빼야 하며, 이전 데이터 없으면 None 반환.
                """
                current_cumulative = _get_val_by_id(current_fs, account_ids, col="thstrm_amount")
                if prev_rc is None:
                    # Q1: 누적 기간 시작 = 분기 자체
                    return current_cumulative
                # Q2/Q3/Q4: 이전 분기 누적 데이터가 있어야 분기값 역산 가능
                if prev_fs is not None and not prev_fs.empty:
                    previous_cumulative = _get_val_by_id(prev_fs, account_ids, col="thstrm_amount")
                    if current_cumulative is not None and previous_cumulative is not None:
                        return current_cumulative - previous_cumulative
                # 이전 분기 데이터 없음 → 누적값을 분기값으로 오인하지 않도록 None 반환
                return None

            # Income Statement / Cash Flow items (need quarterly calculation)
            rev = _get_quarterly_value(ACCOUNT_IDS["Revenue"])
            op = _get_quarterly_value(ACCOUNT_IDS["OperatingIncome"])
            ni = _get_quarterly_value(ACCOUNT_IDS["ProfitLoss"])
            ocf = _get_quarterly_value(ACCOUNT_IDS["OperatingCashFlow"])
            dep = _get_quarterly_value(ACCOUNT_IDS["DepreciationAndAmortisation"])
            interest_exp = _get_quarterly_value(ACCOUNT_IDS["FinanceCosts"]) # Finance costs are usually cumulative

            # Balance Sheet items (point-in-time, no subtraction needed)
            equity = _get_val_by_id(current_fs, ACCOUNT_IDS["Equity"])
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
                "equity": equity, "debt": debt, "interest_exp": interest_exp,
                "dep": dep, "cash": cash, "fin_debt": fin_debt,
            })

        # DART 단위 정규화: 일부 회사(주로 KOSDAQ 소형주)는 원 단위, 대부분은 백만원 단위로 보고.
        # 분기 수치 최대값이 10^9(10억)을 초과하면 원 단위로 판단 → 백만원으로 변환.
        # 근거: 최대 KOSPI 대형주(삼성전자)의 분기 영업이익도 백만원 단위로 ~15,000,000 = 1.5×10^7 < 10^9.
        _numeric_fields = ["rev", "op", "ni", "ocf", "dep", "interest_exp", "equity", "debt", "cash", "fin_debt"]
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

        # Calculate TTM (Trailing Twelve Months) from the last 4 *valid* quarters
        if len(valid_quarters) >= 4:
            recent_4 = valid_quarters[-4:]

            def _ttm(key: str):
                vals = [q.get(key) for q in recent_4 if q.get(key) is not None]
                return sum(vals) if vals else None

            result["ttm_rev"] = _ttm("rev")
            result["ttm_op"] = _ttm("op")
            result["ttm_ni"] = _ttm("ni")
            result["ttm_ocf"] = _ttm("ocf")

            # TTM Depreciation
            dep_vals = [q["dep"] for q in recent_4 if q.get("dep") is not None]
            result["ttm_dep"] = sum(dep_vals) if dep_vals else None

            # Debt Ratio and ROE use the latest available balance sheet data
            latest_bs_quarter = next((q for q in reversed(valid_quarters) if q.get("equity") is not None and q.get("debt") is not None), None)
            if latest_bs_quarter and latest_bs_quarter["equity"] is not None and latest_bs_quarter["equity"] > 0:
                result["debt_ratio"] = latest_bs_quarter["debt"] / latest_bs_quarter["equity"]
                if result["ttm_ni"] is not None:
                    result["ttm_roe"] = result["ttm_ni"] / latest_bs_quarter["equity"]

            # TTM Interest Coverage Ratio

            ttm_interest = sum(filter(None, [q["interest_exp"] for q in recent_4]))
            if result["ttm_op"] is not None and ttm_interest is not None and ttm_interest > 0:
                result["ttm_icr"] = result["ttm_op"] / ttm_interest
            elif result["ttm_op"] is not None and (ttm_interest is None or ttm_interest == 0):
                result["ttm_icr"] = float('inf') # Infinite if no interest expense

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