"""R-2: /prices 엔드포인트 — FDR fallback + 실패 노출 테스트"""
import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------------

def _ok_fdr(ticker, *_):
    return 75000, "fdr", None


def _ok_pykrx_fallback(ticker, *_):
    return 75000, "pykrx_fallback", f"FDR fetch failed for {ticker}: JSONDecodeError"


def _both_fail(ticker, *_):
    return (
        None,
        None,
        f"FDR fetch failed for {ticker}: JSONDecodeError; "
        f"pykrx fetch failed for {ticker}: JSONDecodeError",
    )


# ---------------------------------------------------------------------------
# 테스트
# ---------------------------------------------------------------------------

def test_prices_empty_tickers_returns_structured_empty():
    import backend.main as main
    client = TestClient(main.app)
    res = client.get("/prices")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"] == {}
    assert body["source_status"] == {}
    assert body["warnings"] == []


def test_prices_fdr_success_no_warning(monkeypatch):
    """FDR 성공 → price 반환, warnings 없음."""
    import backend.main as main
    monkeypatch.setattr(main, "_fetch_ticker_price", _ok_fdr)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=005930")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"]["005930"] == 75000
    assert body["source_status"]["005930"] == "ok:fdr"
    assert body["warnings"] == []


def test_prices_fdr_fail_pykrx_fallback_warning_included(monkeypatch):
    """FDR 실패 + pykrx fallback 성공 → price 반환, FDR 실패 warning 포함."""
    import backend.main as main
    monkeypatch.setattr(main, "_fetch_ticker_price", _ok_pykrx_fallback)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=005930")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"]["005930"] == 75000
    assert "pykrx_fallback" in body["source_status"]["005930"]
    assert len(body["warnings"]) == 1
    assert "FDR fetch failed" in body["warnings"][0]


def test_prices_both_sources_fail_empty_prices_with_warnings(monkeypatch):
    """FDR + pykrx 모두 실패 → prices 비어있음, warnings에 실패 이유 포함."""
    import backend.main as main
    monkeypatch.setattr(main, "_fetch_ticker_price", _both_fail)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=005930")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"] == {}
    assert body["source_status"]["005930"] == "error"
    assert len(body["warnings"]) == 1
    assert "JSONDecodeError" in body["warnings"][0]


def test_prices_partial_success(monkeypatch):
    """일부 ticker만 성공 → partial 결과 + 실패 ticker warning."""
    import backend.main as main

    def partial(ticker, *_):
        if ticker == "005930":
            return 75000, "fdr", None
        return (
            None,
            None,
            f"FDR fetch failed for {ticker}: MockError; "
            f"pykrx fetch failed for {ticker}: MockError",
        )

    monkeypatch.setattr(main, "_fetch_ticker_price", partial)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=005930,000660")
    assert res.status_code == 200
    body = res.json()
    assert "005930" in body["prices"]
    assert "000660" not in body["prices"]
    assert body["source_status"]["005930"] == "ok:fdr"
    assert body["source_status"]["000660"] == "error"
    assert len(body["warnings"]) == 1


def test_prices_invalid_ticker_does_not_crash(monkeypatch):
    """잘못된 ticker 입력이 500을 유발하지 않음."""
    import backend.main as main
    monkeypatch.setattr(main, "_fetch_ticker_price", _both_fail)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=INVALID_TICKER")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"] == {}
    assert body["warnings"]


def test_prices_multiple_tickers_all_success(monkeypatch):
    """여러 ticker 모두 성공."""
    import backend.main as main

    def multi_ok(ticker, *_):
        prices = {"005930": 75000, "000660": 180000}
        return prices.get(ticker, 0) or None, "fdr" if ticker in prices else None, None

    monkeypatch.setattr(main, "_fetch_ticker_price", multi_ok)
    client = TestClient(main.app)
    res = client.get("/prices?tickers=005930,000660")
    assert res.status_code == 200
    body = res.json()
    assert body["prices"]["005930"] == 75000
    assert body["prices"]["000660"] == 180000
    assert body["warnings"] == []


def test_prices_response_structure_keys_always_present(monkeypatch):
    """응답에 prices/source_status/warnings 키가 항상 존재한다."""
    import backend.main as main
    monkeypatch.setattr(main, "_fetch_ticker_price", _ok_fdr)
    client = TestClient(main.app)
    for tickers_param in ["005930", "005930,000660"]:
        res = client.get(f"/prices?tickers={tickers_param}")
        body = res.json()
        assert "prices" in body
        assert "source_status" in body
        assert "warnings" in body
