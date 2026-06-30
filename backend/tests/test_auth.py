"""B-1 인증 테스트 — BACKEND_API_TOKEN 미들웨어 검증 (실 API 호출 없음)."""
import os

import pytest
from starlette.testclient import TestClient


@pytest.fixture()
def client():
    from backend.main import app
    return TestClient(app, raise_server_exceptions=False)


# ── Token unset → auth disabled ─────────────────────────────────────────────

def test_token_unset_all_requests_pass(client, monkeypatch):
    """BACKEND_API_TOKEN 미설정 시 모든 요청 통과 (로컬 개발 Mode A)."""
    monkeypatch.delenv("BACKEND_API_TOKEN", raising=False)
    res = client.get("/health")
    assert res.status_code == 200


def test_token_unset_dashboard_passes(client, monkeypatch):
    monkeypatch.delenv("BACKEND_API_TOKEN", raising=False)
    res = client.get("/dashboard")
    # 200 또는 다른 비-401 응답 (데이터 없을 때 빈 구조 반환)
    assert res.status_code != 401


# ── Token set + header absent → 401 ────────────────────────────────────────

def test_no_header_returns_401(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.get("/dashboard")
    assert res.status_code == 401


def test_wrong_token_returns_401(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.get("/dashboard", headers={"X-Backend-Token": "wrong-token"})
    assert res.status_code == 401


def test_correct_token_passes(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.get("/dashboard", headers={"X-Backend-Token": "secret-token"})
    assert res.status_code != 401


# ── Public paths always pass ─────────────────────────────────────────────────

def test_health_always_public(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.get("/health")
    assert res.status_code == 200


def test_options_preflight_always_passes(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.options("/dashboard", headers={"Origin": "http://localhost:3000"})
    assert res.status_code != 401


# ── Specific protected endpoints ──────────────────────────────────────────────

def test_portfolio_positions_protected(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.get("/portfolio/positions")
    assert res.status_code == 401


def test_patch_action_queue_item_protected(client, monkeypatch):
    monkeypatch.setenv("BACKEND_API_TOKEN", "secret-token")
    res = client.patch("/action-queue/items/some-id", json={"status": "done"})
    assert res.status_code == 401


# ── CORS allowed-origins parsing ─────────────────────────────────────────────

def test_cors_allowed_origins_parsed_from_env(monkeypatch):
    """BACKEND_ALLOWED_ORIGINS 파싱 결과 검증."""
    monkeypatch.setenv(
        "BACKEND_ALLOWED_ORIGINS",
        "http://localhost:3000, http://example.com , ",
    )
    raw = os.getenv("BACKEND_ALLOWED_ORIGINS", "")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    assert origins == ["http://localhost:3000", "http://example.com"]
