"""R-5: Dashboard에서 refresh_board_status.json 노출 테스트."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

_NOW_ISO = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
_STALE_ISO = (datetime.now(tz=timezone.utc) - timedelta(hours=50)).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Dashboard mock 헬퍼 (test_freshness.py와 동일 패턴)
# ---------------------------------------------------------------------------

def _fresh_dashboard_mocks():
    import backend.main as main

    def _mk_snapshot():
        return ({"generated_at": _NOW_ISO, "market_regime": "neutral", "risk_meter": 50, "risk_label": "Neutral", "warnings": []}, [])

    def _mk_portfolio():
        return ({"generated_at": _NOW_ISO, "market_regime": "neutral", "summary": {"total_weight_pct": 0, "cash_weight_pct": 0, "position_count": 0, "candidate_count": 0, "risk_level": "unknown", "new_buy_allowed": False}, "warnings": [], "recommended_actions": [], "risk_clusters": [], "candidates": [], "scenarios": []}, [])

    def _mk_events():
        return ({"generated_at": _NOW_ISO, "events": [], "summary": {"total_events": 0, "high_importance_count": 0, "candidate_event_count": 0, "portfolio_event_count": 0, "macro_event_count": 0}, "warnings": [], "source_status": {}}, [])

    def _mk_action_queue():
        return ({"generated_at": _NOW_ISO, "items": [], "summary": {"total_items": 0, "high_priority_count": 0, "pipeline_required_count": 0, "debate_rerun_count": 0, "risk_check_count": 0, "data_required_count": 0, "review_count": 0}, "warnings": [], "source_status": {}}, [])

    def _mk_news():
        return ({"generated_at": _NOW_ISO, "mode": "test", "summary": {"impact_count": 0, "what_to_watch_count": 0, "portfolio_match_count": 0, "candidate_match_count": 0, "pipeline_required_count": 0, "data_required_count": 0, "filing_impact_count": 0, "dart_filing_count": 0, "high_impact_filing_count": 0, "risk_filing_count": 0, "risk_impact_count": 0, "review_impact_count": 0, "recent_impact_count": 0, "actionable_impact_count": 0}, "impacts": [], "what_to_watch": [], "warnings": [], "source_status": {}, "coverage": {"db_required": False, "note": "test"}}, [])

    return {
        "_safe_load_market_snapshot": _mk_snapshot,
        "_safe_load_portfolio_report": _mk_portfolio,
        "_safe_load_position_summary": lambda: ({}, []),
        "_safe_load_upcoming_events": _mk_events,
        "_safe_load_action_queue": _mk_action_queue,
        "_safe_load_news_impacts": _mk_news,
    }


def _apply_mocks(monkeypatch, extra=None):
    import backend.main as main
    for attr, fn in _fresh_dashboard_mocks().items():
        monkeypatch.setattr(main, attr, fn)
    if extra:
        for attr, fn in extra.items():
            monkeypatch.setattr(main, attr, fn)


def _fresh_rb_status() -> dict:
    return {
        "generated_at": _NOW_ISO,
        "status": "ok",
        "summary": {"total_steps": 6, "ok_count": 6, "error_count": 0, "warning_count": 0, "duration_seconds": 5.0, "failed_steps": []},
        "dependency_warnings": [],
        "steps": {},
    }


# ---------------------------------------------------------------------------
# 테스트
# ---------------------------------------------------------------------------

def test_dashboard_missing_refresh_board_status(monkeypatch):
    """refresh_board_status.json 없음 → source_status["refresh_board"]="missing"."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: ({}, []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert body["source_status"]["refresh_board"] == "missing"
    assert body["refresh_status"]["status"] == "missing"


def test_dashboard_fresh_refresh_board_status(monkeypatch):
    """신선한 refresh_board_status → source_status["refresh_board"]="fresh"."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (_fresh_rb_status(), []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert body["source_status"]["refresh_board"] == "fresh"
    assert body["refresh_status"]["status"] == "ok"


def test_dashboard_stale_refresh_board_status(monkeypatch):
    """50h 전 generated_at → source_status["refresh_board"]="stale" + warning."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    stale_rb = {
        "generated_at": _STALE_ISO,
        "status": "ok",
        "summary": {"total_steps": 6, "ok_count": 6, "error_count": 0, "warning_count": 0, "duration_seconds": 5.0, "failed_steps": []},
        "dependency_warnings": [],
        "steps": {},
    }
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (stale_rb, []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert body["source_status"]["refresh_board"] == "stale"
    stale_warnings = [w for w in body["warnings"] if "refresh_board" in w and "stale" in w]
    assert len(stale_warnings) >= 1


def test_dashboard_partial_run_adds_warning(monkeypatch):
    """partial run → warnings에 failed_steps 요약 포함."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    partial_rb = {
        "generated_at": _NOW_ISO,
        "status": "partial",
        "summary": {"total_steps": 6, "ok_count": 5, "error_count": 1, "warning_count": 0, "duration_seconds": 3.0, "failed_steps": ["portfolio_update"]},
        "dependency_warnings": ["portfolio_update failed; news_impacts/action_queue may use stale candidate/portfolio inputs"],
        "steps": {},
    }
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (partial_rb, []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert body["refresh_status"]["status"] == "partial"
    # failed_steps 경고
    failed_warnings = [w for w in body["warnings"] if "portfolio_update" in w]
    assert len(failed_warnings) >= 1


def test_dashboard_dependency_warnings_forwarded(monkeypatch):
    """refresh_board dependency_warnings가 dashboard warnings에 포함된다."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    rb_with_dep = {
        "generated_at": _NOW_ISO,
        "status": "partial",
        "summary": {"total_steps": 6, "ok_count": 5, "error_count": 1, "warning_count": 0, "duration_seconds": 3.0, "failed_steps": ["market_snapshot"]},
        "dependency_warnings": ["market_snapshot failed; dashboard market context may be stale/fallback"],
        "steps": {},
    }
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (rb_with_dep, []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    dep_forwarded = [w for w in body["warnings"] if "dashboard market context" in w]
    assert len(dep_forwarded) >= 1


def test_dashboard_refresh_status_field_present(monkeypatch):
    """응답에 refresh_status 필드가 항상 포함된다."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: ({}, []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert "refresh_status" in body


def test_dashboard_refresh_status_summary_present_when_ok(monkeypatch):
    """fresh + ok 상태 → refresh_status에 summary 포함."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (_fresh_rb_status(), []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    rs = body["refresh_status"]
    assert "summary" in rs
    assert rs["summary"]["total_steps"] == 6
    assert rs["summary"]["error_count"] == 0


def test_dashboard_artifact_freshness_includes_refresh_board_when_present(monkeypatch):
    """refresh_board_status가 있으면 artifact_freshness에 포함된다."""
    import backend.main as main

    _apply_mocks(monkeypatch)
    monkeypatch.setattr(main, "_safe_load_refresh_board_status", lambda: (_fresh_rb_status(), []))

    client = TestClient(main.app)
    body = client.get("/dashboard").json()

    assert "refresh_board" in body["artifact_freshness"]
    assert body["artifact_freshness"]["refresh_board"]["status"] in ("fresh", "stale", "unknown")
