_DART_UNIT = 1_000_000  # DART 재무 API 값 단위: 백만원 = 1,000,000원


def calc_valuation(price: float, market_data: dict, dart_fin: dict, shares: int) -> dict:
    """
    market_data(pykrx KRX 공식) + DART 재무 데이터로 밸류에이션 지표 계산.
    시가총액: pykrx get_market_cap_by_date 우선, 없으면 price × shares 폴백.
    PER/PBR: pykrx get_market_fundamental_by_date 우선, 없으면 DART TTM으로 직접 계산.

    단위 주의: DART 재무값은 백만원, market_cap은 원. 계산 시 market_cap을 백만원으로 변환.
    """
    market_data = market_data or {}
    dart_fin = dart_fin or {}

    # 시가총액: KRX 공식값 우선 → price × shares 폴백 (단위: 원)
    mktcap_eok = market_data.get("시가총액_억원")
    if mktcap_eok and mktcap_eok > 0:
        market_cap = int(mktcap_eok) * 100_000_000
    elif price and shares:
        market_cap = price * shares
    else:
        return {}

    # DART 값과 비교 계산 시 시가총액을 백만원 단위로 통일
    market_cap_mmkrw = market_cap / _DART_UNIT

    per = market_data.get("PER")
    pbr = market_data.get("PBR")
    div = market_data.get("배당수익률")

    # pykrx/yfinance 배당수익률 없으면 DART 연간 배당금 지급액으로 역산
    if div is None:
        dividends_paid = dart_fin.get("dividends_paid")  # 백만원
        if dividends_paid and dividends_paid > 0 and market_cap_mmkrw > 0:
            div = round(dividends_paid / market_cap_mmkrw * 100, 2)

    # DART 데이터로 PER/PBR 직접 계산 (market_data에 값이 없는 경우 폴백)
    # DART ttm_ni, latest_equity 단위: 백만원 → market_cap_mmkrw(백만원)로 나눔
    ttm_ni = dart_fin.get("ttm_ni")
    latest_equity = dart_fin.get("latest_equity")

    if per is None and ttm_ni and ttm_ni > 0:
        per = round(market_cap_mmkrw / ttm_ni, 2)

    if pbr is None and latest_equity and latest_equity > 0:
        pbr = round(market_cap_mmkrw / latest_equity, 2)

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
    }
