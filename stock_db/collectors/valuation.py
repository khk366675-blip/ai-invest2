import config
import pandas as pd
import logging

logger = logging.getLogger(__name__)

_DART_UNIT = 1_000_000  # DART 재무 API 값 단위: 백만원 = 1,000,000원


def calc_valuation(price: float, market_data: dict, dart_fin: dict, shares: int) -> dict:
    """
    market_data(pykrx KRX 공식) + DART 재무 데이터로 밸류에이션 지표 계산 및 교차 검증.
    시가총액: pykrx get_market_cap_by_date 우선, 없으면 price × shares 폴백.
    PER/PBR: pykrx get_market_fundamental_by_date 우선, 없으면 DART TTM으로 직접 계산.

    단위 주의: DART 재무값은 백만원, market_cap은 원. 계산 시 market_cap을 백만원으로 변환.
    """
    market_data = market_data or {}
    dart_fin = dart_fin or {}
    discrepancy_warnings = []

    # 1. 시가총액 결정 및 소스 기록
    mktcap_eok = market_data.get("시가총액_억원")
    market_cap_source = "KRX"
    if mktcap_eok and mktcap_eok > 0:
        market_cap = int(mktcap_eok) * 100_000_000
    elif price and shares:
        market_cap = price * shares
        market_cap_source = "price_x_shares"
    else:
        return {}

    # DART 값과 비교 계산 시 시가총액을 백만원 단위로 통일
    market_cap_mmkrw = market_cap / _DART_UNIT

    # 2. 시가총액 편차 감사 (공식 시총 vs 단순 계산 시총)
    if mktcap_eok and price and shares:
        simple_mktcap = price * shares
        mktcap_diff_pct = abs(market_cap - simple_mktcap) / market_cap * 100
        if mktcap_diff_pct >= 1.0:
            discrepancy_warnings.append(
                f"시가총액 편차 경고: 공식 시가총액({int(market_cap / 1e8):,}억)과 "
                f"현재가 기준 단순 계산 시가총액({int(simple_mktcap / 1e8):,}억) 간 편차가 "
                f"{mktcap_diff_pct:.1f}% 발생했습니다. (보통주/우선주 합산 주식수 영향 가능성)"
            )

    # 3. 직접 계산 TTM 밸류에이션 값 도출
    ttm_ni = dart_fin.get("ttm_ni")
    latest_equity = dart_fin.get("latest_equity")
    dividends_paid = dart_fin.get("dividends_paid")

    direct_per = round(market_cap_mmkrw / ttm_ni, 2) if ttm_ni and ttm_ni != 0 else None
    direct_pbr = round(market_cap_mmkrw / latest_equity, 2) if latest_equity and latest_equity > 0 else None
    direct_div = round(dividends_paid / market_cap_mmkrw * 100, 2) if dividends_paid and dividends_paid > 0 and market_cap_mmkrw > 0 else None

    # 4. 공식 제공값(pykrx/KRX) 매핑 및 소스 기록
    per = market_data.get("PER")
    pbr = market_data.get("PBR")
    div = market_data.get("배당수익률")

    PER_source = "KRX" if per is not None else ("DART_TTM" if direct_per and direct_per > 0 else None)
    PBR_source = "KRX" if pbr is not None else ("DART_TTM" if direct_pbr else None)
    div_source = "KRX" if div is not None else ("DART_TTM" if direct_div else None)

    # 5. PER/PBR 편차 감사. 직접계산값은 이제 지배주주 기준(financial.py 수정).
    #    income_basis가 "TTM"이면 공식 결산 vs 최근 TTM 차이 = 이익 모멘텀 신호.
    #    "연간(FYxxxx)"이면 직접계산도 결산 기준이라 통상 거의 일치.
    income_basis = dart_fin.get("income_basis")
    if income_basis == "TTM":
        _basis_note = "공식 결산 EPS vs 최근 TTM — 둘 다 지배주주 기준, 차이는 이익 모멘텀"
        _direct_label = "TTM"
    elif income_basis:
        _basis_note = f"공식 결산 vs {income_basis} 직접계산 — 둘 다 지배주주 기준"
        _direct_label = income_basis
    else:
        _basis_note = "기준 상이 가능"
        _direct_label = "직접계산"

    if per is not None and direct_per is not None and direct_per > 0:
        per_diff_pct = abs(per - direct_per) / per * 100
        if per_diff_pct >= 10.0:
            discrepancy_warnings.append(
                f"PER 편차 경고: 공식 PER({per:.2f})와 직접 계산 PER({direct_per:.2f}, {_direct_label}) 간 "
                f"편차가 {per_diff_pct:.1f}% 발생했습니다. ({_basis_note})"
            )

    if pbr is not None and direct_pbr is not None:
        pbr_diff_pct = abs(pbr - direct_pbr) / pbr * 100
        if pbr_diff_pct >= 10.0:
            discrepancy_warnings.append(
                f"PBR 편차 경고: 공식 PBR({pbr:.2f})와 직접 계산 PBR({direct_pbr:.2f}, {_direct_label}) 간 "
                f"편차가 {pbr_diff_pct:.1f}% 발생했습니다. ({_basis_note})"
            )

    # 공식 제공값 부재 시 직접 계산 TTM 값으로 폴백
    if per is None:
        if direct_per and direct_per > 0:
            per = direct_per
    if pbr is None:
        pbr = direct_pbr
    if div is None:
        div = direct_div

    ttm_op = dart_fin.get("ttm_op")
    ttm_dep = dart_fin.get("ttm_dep") or 0
    latest_cash = dart_fin.get("latest_cash") or 0
    latest_fin_debt = dart_fin.get("latest_fin_debt") or 0

    # EV/EBITDA: 모든 값을 백만원 단위로 통일 후 계산
    ev_ebitda = None
    if ttm_op is not None and market_cap:
        ebitda = ttm_op + ttm_dep                               # 백만원
        ev = market_cap_mmkrw + latest_fin_debt - latest_cash   # 백만원
        if ebitda > 0 and ev > 0:
            ev_ebitda = round(ev / ebitda, 2)

    return {
        "PER": round(per, 2) if per else None,
        "PBR": round(pbr, 2) if pbr else None,
        "EV_EBITDA": ev_ebitda,
        "dividend_yield": div,
        "market_cap": f"{int(market_cap / 100_000_000):,}억",  # writer.py 표시용
        "market_cap_eok": int(market_cap / 100_000_000),        # DB 저장용 (정수)
        "현재가": int(price),
        # 세부 기준 출처 데이터 추가
        "PER_source": PER_source,
        "PBR_source": PBR_source,
        "dividend_yield_source": div_source,
        "market_cap_source": market_cap_source,
        "PER_direct_ttm": direct_per,
        "PBR_direct_ttm": direct_pbr,
        # 직접계산값이 어느 기준인지("TTM" | "연간(FYxxxx)") — 표시단 병기 라벨용
        "PER_direct_basis": _direct_label,
        "PBR_direct_basis": _direct_label,
        "income_basis": income_basis,
        "discrepancy_warnings": discrepancy_warnings,
    }
