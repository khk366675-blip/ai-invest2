"""R-4: Dashboard artifact freshness 검증 테스트"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

# ---------------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------------

_NOW_ISO = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
_STALE_ISO = (datetime.now(tz=timezone.utc) - timedelta(hours=50)).isoformat(timespec="seconds")
_FUTURE_ISO = (datetime.now(tz=timezone.utc) + timedelta(hours=1)).isoformat(timespec="seconds")


def _fresh_dashboard_mocks():
    """모든 _safe_load_* 가 신선한 데이터를 반환하도록 monkeypatch할 때 사용."""
    import backend.main as main

    def _mk_snapshot():
        return (
            {
                "generated_at": _NOW_ISO,
                "market_regime": "neutral",
                "risk_meter": 50,
                "risk_label": "Neutral",
                "warnings": [],
            },
            [],
        )

    def _mk_portfolio():
        return (
            {
                "generated_at": _NOW_ISO,
                "market_regime": "neutral",
                "summary": {
                    "total_weight_pct": 0,
                    "cash_weight_pct": 0,
                    "position_count": 0,
                    "candidate_count": 0,
                    "risk_level": "unknown",
                    "new_buy_allowed": False,
                },
                "warnings": [],
                "recommended_actions": [],
                "risk_clusters": [],
                "candidates": [],
                "scenarios": [],
            },
            [],
        )

    def _mk_events():
        return (
            {
                "generated_at": _NOW_ISO,
                "events": [],
                "summary": {
                    "total_events": 0,
                    "high_importance_count": 0,
                    "candidate_event_count": 0,
                    "portfolio_event_count": 0,
                    "macro_event_count": 0,
                },
                "warnings": [],
                "source_status": {},
            },
            [],
        )

    def _mk_action_queue():
        return (
            {
                "generated_at": _NOW_ISO,
                "items": [],
                "summary": {
                    "total_items": 0,
                    "high_priority_count": 0,
                    "pipeline_required_count": 0,
                    "debate_rerun_count": 0,
                    "risk_check_count": 0,
                    "data_required_count": 0,
                    "review_count": 0,
                },
                "warnings": [],
                "source_status": {},
            },
            [],
        )

    def _mk_news():
        return (
            {
                "generated_at": _NOW_ISO,
                "mode": "test",
                "summary": {
                    "impact_count": 0,
                    "what_to_watch_count": 0,
                    "portfolio_match_count": 0,
                    "candidate_match_count": 0,
                    "pipeline_required_count": 0,
                    "data_required_count": 0,
                    "filing_impact_count": 0,
                    "dart_filing_count": 0,
                    "high_impact_filing_count": 0,
                    "risk_filing_count": 0,
                    "risk_impact_count": 0,
                    "review_impact_count": 0,
                    "recent_impact_count": 0,
                    "actionable_impact_count": 0,
                },
                "impacts": [],
                "what_to_watch": [],
                "warnings": [],
                "source_status": {},
                "coverage": {"db_required": False, "note": "test"},
            },
            [],
        )

    return {
        "_safe_load_market_snapshot": _mk_snapshot,
        "_safe_load_portfolio_report": _mk_portfolio,
        "_safe_load_position_summary": lambda: ({}, []),
        "_safe_load_upcoming_events": _mk_events,
        "_safe_load_action_queue": _mk_action_queue,
        "_safe_load_news_impacts": _mk_news,
    }


# ---------------------------------------------------------------------------
# _artifact_age_hours 단위 테스트
# ---------------------------------------------------------------------------

def test_artifact_age_hours_fresh_generated_at():
    """최근 generated_at → 매우 작은 age(h)."""
    import backend.main as main
    data = {"generated_at": _NOW_ISO}
    age = main._artifact_age_hours(data, None)
    assert age is not None
    assert age < 1.0


def test_artifact_age_hours_stale_generated_at():
    """50h 전 generated_at → 50h 근처 age."""
    import backend.main as main
    data = {"generated_at": _STALE_ISO}
    age = main._artifact_age_hours(data, None)
    assert age is not None
    assert age >= 49.0


def test_artifact_age_hours_mtime_fallback(tmp_path):
    """generated_at 없으면 파일 mtime으로 fallback."""
    import backend.main as main
    p = tmp_path / "artifact.json"
    p.write_text("{}", encoding="utf-8")
    data = {}  # generated_at 없음
    age = main._artifact_age_hours(data, p)
    assert age is not None
    assert age < 1.0  # 방금 만든 파일


def test_artifact_age_hours_invalid_generated_at_falls_back_to_mtime(tmp_path):
    """파싱 불가 generated_at → mtime fallback."""
    import backend.main as main
    p = tmp_path / "artifact.json"
    p.write_text("{}", encoding="utf-8")
    data = {"generated_at": "not-a-timestamp"}
    age = main._artifact_age_hours(data, p)
    assert age is not None
    assert age < 1.0


def test_artifact_age_hours_none_when_both_missing(tmp_path):
    """generated_at 없음 + 파일 없음 → None."""
    import backend.main as main
    p = tmp_path / "nonexistent.json"
    age = main._artifact_age_hours({}, p)
    assert age is None


# ---------------------------------------------------------------------------
# _check_artifact_freshness 단위 테스트
# ---------------------------------------------------------------------------

def test_check_freshness_fresh_no_warning():
    """최근 generated_at → fresh, warning 없음."""
    import backend.main as main
    warnings: list[str] = []
    status, age = main._check_artifact_freshness(
        "market_snapshot", {"generated_at": _NOW_ISO}, None, warnings
    )
    assert status == "fresh"
    assert age is not None and age < 1.0
    assert warnings == []


def test_check_freshness_stale_adds_warning():
    """오래된 generated_at → stale, warning 추가."""
    import backend.main as main
    warnings: list[str] = []
    status, age = main._check_artifact_freshness(
        "market_snapshot", {"generated_at": _STALE_ISO}, None, warnings
    )
    assert status == "stale"
    assert len(warnings) == 1
    assert "stale" in warnings[0].lower()
    assert "market_snapshot" in warnings[0]


def test_check_freshness_unknown_adds_warning(tmp_path):
    """generated_at 없음 + 파일 없음 → unknown, warning 추가."""
    import backend.main as main
    warnings: list[str] = []
    p = tmp_path / "no_file.json"
    status, age = main._check_artifact_freshness("action_queue", {}, p, warnings)
    assert status == "unknown"
    assert age is None
    assert any("unknown" in w.lower() for w in warnings)


def test_check_freshness_per_artifact_max_hours():
    """upcoming_events(48h 기준): 36h 전 → fresh."""
    import backend.main as main
    slightly_old = (datetime.now(tz=timezone.utc) - timedelta(hours=36)).isoformat(timespec="seconds")
    warnings: list[str] = []
    status, _ = main._check_artifact_freshness(
        "upcoming_events", {"generated_at": slightly_old}, None, warnings
    )
    assert status == "fresh"
    assert warnings == []


def test_check_freshness_per_artifact_exceeds_max():
    """upcoming_events(48h 기준): 50h 전 → stale."""
    import backend.main as main
    warnings: list[str] = []
    status, _ = main._check_artifact_freshness(
        "upcoming_events", {"generated_at": _STALE_ISO}, None, warnings
    )
    assert status == "stale"
    assert warnings


# ---------------------------------------------------------------------------
# Dashboard 통합 테스트
# ---------------------------------------------------------------------------

def test_dashboard_fresh_artifacts_no_freshness_warnings(monkeypatch):
    """모든 artifact가 fresh → warnings 없음, source_status에 stale 없음."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    assert resp.status_code == 200
    body = resp.json()
    assert body["warnings"] == []
    for key, val in body["source_status"].items():
        assert val != "stale", f"source_status[{key!r}] unexpectedly stale"


def test_dashboard_stale_market_snapshot_reflected_in_source_status(monkeypatch):
    """market_snapshot이 stale → source_status["market_snapshot"] == "stale"."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)

    def stale_snapshot():
        return ({"generated_at": _STALE_ISO, "market_regime": "neutral", "risk_meter": 50, "risk_label": "Neutral", "warnings": []}, [])

    monkeypatch.setattr(main, "_safe_load_market_snapshot", stale_snapshot)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    assert body["source_status"]["market_snapshot"] == "stale"


def test_dashboard_stale_artifact_warning_in_response(monkeypatch):
    """stale artifact → warnings에 경고 포함."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)

    def stale_snapshot():
        return ({"generated_at": _STALE_ISO, "market_regime": "neutral", "warnings": []}, [])

    monkeypatch.setattr(main, "_safe_load_market_snapshot", stale_snapshot)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    stale_warnings = [w for w in body["warnings"] if "stale" in w.lower()]
    assert len(stale_warnings) >= 1
    assert "market_snapshot" in stale_warnings[0]


def test_dashboard_partial_stale_only_affected_artifact_flagged(monkeypatch):
    """market_snapshot만 stale → 다른 artifact는 stale 아님."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)

    def stale_snapshot():
        return ({"generated_at": _STALE_ISO, "market_regime": "neutral", "warnings": []}, [])

    monkeypatch.setattr(main, "_safe_load_market_snapshot", stale_snapshot)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    ss = body["source_status"]
    assert ss["market_snapshot"] == "stale"
    # 나머지는 stale 아님
    for key in ("action_queue", "upcoming_events", "news_impacts"):
        assert ss.get(key) != "stale", f"source_status[{key!r}] should not be stale"


def test_dashboard_artifact_freshness_metadata_present(monkeypatch):
    """응답에 artifact_freshness 메타데이터가 포함된다."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    assert "artifact_freshness" in body
    for key in ("market_snapshot", "news_impacts", "action_queue", "upcoming_events"):
        assert key in body["artifact_freshness"]
        assert "status" in body["artifact_freshness"][key]


def test_dashboard_stale_data_still_returned_not_hidden(monkeypatch):
    """stale이어도 데이터는 그대로 반환한다 (숨기지 않음)."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)

    def stale_snapshot():
        return (
            {"generated_at": _STALE_ISO, "market_regime": "risk_off", "risk_meter": 20, "risk_label": "Risk-Off", "warnings": []},
            [],
        )

    monkeypatch.setattr(main, "_safe_load_market_snapshot", stale_snapshot)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    # 데이터는 숨기지 않고 그대로 반환
    assert body["market_snapshot"]["market_regime"] == "risk_off"
    assert body["source_status"]["market_snapshot"] == "stale"


def test_dashboard_fallback_artifact_is_not_stale(monkeypatch):
    """fallback(load 실패) artifact는 stale이 아니라 fallback으로 표시."""
    import backend.main as main
    mocks = _fresh_dashboard_mocks()
    for attr, fn in mocks.items():
        monkeypatch.setattr(main, attr, fn)

    def failed_snapshot():
        return (main._default_market_snapshot("test fail"), ["Market Snapshot load failed: test"])

    monkeypatch.setattr(main, "_safe_load_market_snapshot", failed_snapshot)
    client = TestClient(main.app)
    resp = client.get("/dashboard")
    body = resp.json()
    # load 실패 → fallback (not stale)
    assert body["source_status"]["market_snapshot"] == "fallback"
