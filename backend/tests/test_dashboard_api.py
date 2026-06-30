import json
from datetime import datetime

from fastapi.testclient import TestClient

_NOW = datetime.now().isoformat(timespec="seconds")


def _snapshot(regime="neutral"):
    return {
        "generated_at": _NOW,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "market_regime": regime,
        "risk_meter": 50,
        "risk_label": "Neutral",
        "warnings": [],
    }


def _portfolio():
    return {
        "generated_at": _NOW,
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
    }


def _events():
    return {
        "generated_at": _NOW,
        "window": {"start": "2026-05-06", "end": "2026-06-05", "days_ahead": 30},
        "events": [],
        "summary": {
            "total_events": 0,
            "high_importance_count": 0,
            "candidate_event_count": 0,
            "portfolio_event_count": 0,
            "macro_event_count": 0,
        },
        "warnings": [],
        "source_status": {
            "macro_events": "missing",
            "candidate_registry": "missing",
            "portfolio_positions": "missing",
        },
    }


def _action_queue():
    return {
        "generated_at": _NOW,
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
        "source_status": {
            "candidate_registry": "missing",
            "portfolio_positions": "missing",
            "upcoming_events": "missing",
            "market_snapshot": "missing",
        },
    }


def _news_impacts():
    return {
        "generated_at": _NOW,
        "version": "0.1",
        "mode": "schema_only",
        "summary": {
            "impact_count": 1,
            "what_to_watch_count": 1,
            "portfolio_match_count": 0,
            "candidate_match_count": 0,
            "pipeline_required_count": 0,
            "data_required_count": 0,
            "filing_impact_count": 1,
            "dart_filing_count": 1,
            "high_impact_filing_count": 0,
            "risk_filing_count": 0,
            "risk_impact_count": 0,
            "review_impact_count": 1,
            "recent_impact_count": 1,
            "actionable_impact_count": 1,
        },
        "impacts": [
            {
                "id": "ni_test",
                "source_type": "filing",
                "source_id": "202605060001",
                "source_title": "단일판매ㆍ공급계약체결",
                "source_date": "2026-05-06",
                "category": "filing",
                "impact_score": 65,
                "direction": "bullish",
                "what_it_means": ["공시 확인이 필요합니다."],
                "related_candidates": [{"code": "000660", "name": "SK하이닉스"}],
                "related_portfolio": [],
                "action_hints": ["review"],
                "warnings": [],
            }
        ],
        "what_to_watch": [
            {
                "code": "000660",
                "name": "SK하이닉스",
                "status": "filing_watch",
                "source": "dart_filings",
                "reason": "DART 공시: 단일판매ㆍ공급계약체결",
                "next_action": "review",
                "warnings": [],
            }
        ],
        "warnings": [],
        "source_status": {
            "candidate_registry": "missing",
            "portfolio_positions": "missing",
            "upcoming_events": "missing",
            "radar_outputs": "missing",
            "news_source_items": "ok",
        },
        "top_impacts": [],
        "top_filing_impacts": [],
        "risk_impacts": [],
        "recent_impacts": [],
        "coverage": {
            "db_required": False,
            "note": "News Impact schema does not filter by stock_database.db.",
        },
    }


def test_get_market_snapshot_returns_200(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_market_snapshot", lambda: (_snapshot("risk_on"), []))
    client = TestClient(main.app)

    response = client.get("/market/snapshot")

    assert response.status_code == 200
    assert response.json()["market_regime"] == "risk_on"


def test_post_market_snapshot_update_returns_200(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_update_market_snapshot", lambda: (_snapshot("risk_off"), []))
    client = TestClient(main.app)

    response = client.post("/market/snapshot/update")

    assert response.status_code == 200
    body = response.json()
    assert body["market_regime"] == "risk_off"
    assert "risk_meter" in body


def test_get_dashboard_returns_market_and_portfolio(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_market_snapshot", lambda: (_snapshot("neutral"), []))
    monkeypatch.setattr(main, "_safe_load_portfolio_report", lambda: (_portfolio(), []))
    monkeypatch.setattr(main, "_safe_load_position_summary", lambda: ({}, []))
    monkeypatch.setattr(main, "_safe_load_upcoming_events", lambda: (_events(), []))
    monkeypatch.setattr(main, "_safe_load_action_queue", lambda: (_action_queue(), []))
    monkeypatch.setattr(main, "_safe_load_news_impacts", lambda: (_news_impacts(), []))
    client = TestClient(main.app)

    response = client.get("/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert "market_snapshot" in body
    assert "portfolio" in body
    assert "upcoming_events" in body
    assert "action_queue" in body
    assert "news_impacts" in body
    assert body["news_impacts"]["summary"]["filing_impact_count"] == 1
    assert "top_impacts" in body["news_impacts"]
    assert "top_filing_impacts" in body["news_impacts"]
    assert body["warnings"] == []


def test_get_market_snapshot_fallback_does_not_fail(monkeypatch):
    import backend.main as main

    fallback = main._default_market_snapshot("missing file")
    monkeypatch.setattr(main, "_safe_load_market_snapshot", lambda: (fallback, ["missing file"]))
    client = TestClient(main.app)

    response = client.get("/market/snapshot")

    assert response.status_code == 200
    body = response.json()
    assert body["market_regime"] == "neutral"
    assert body["warnings"]


def test_dashboard_portfolio_report_missing_does_not_fail(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_market_snapshot", lambda: (_snapshot("neutral"), []))
    monkeypatch.setattr(
        main,
        "_safe_load_portfolio_report",
        lambda: (main._default_portfolio_report(), ["portfolio_manager_report.json not found"]),
    )
    monkeypatch.setattr(main, "_safe_load_position_summary", lambda: ({}, []))
    monkeypatch.setattr(main, "_safe_load_upcoming_events", lambda: (_events(), []))
    monkeypatch.setattr(main, "_safe_load_action_queue", lambda: (_action_queue(), []))
    monkeypatch.setattr(main, "_safe_load_news_impacts", lambda: (_news_impacts(), []))
    client = TestClient(main.app)

    response = client.get("/dashboard")

    assert response.status_code == 200
    body = response.json()
    assert body["portfolio"]["summary"]["candidate_count"] == 0
    assert body["warnings"]


def test_get_news_impacts_returns_200(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_news_impacts", lambda: (_news_impacts(), []))
    client = TestClient(main.app)

    response = client.get("/news-impacts")

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["impact_count"] == 1
    assert body["impacts"][0]["source_type"] == "filing"


def test_post_news_impacts_update_returns_200(monkeypatch):
    import backend.main as main

    data = _news_impacts()
    data["summary"]["impact_count"] = 2
    monkeypatch.setattr(main, "_safe_update_news_impacts", lambda: (data, []))
    client = TestClient(main.app)

    response = client.post("/news-impacts/update")

    assert response.status_code == 200
    assert response.json()["summary"]["impact_count"] == 2


def test_get_news_impacts_fallback_does_not_fail(monkeypatch):
    import backend.main as main
    import insights.news_impact as news_impact

    def fail_load():
        raise RuntimeError("news impact file broken")

    monkeypatch.setattr(news_impact, "load_news_impacts", fail_load)
    client = TestClient(main.app)

    response = client.get("/news-impacts")

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "fallback"
    assert body["summary"]["impact_count"] == 0
    assert body["warnings"]


def test_post_news_impacts_update_continues_when_source_update_fails(monkeypatch):
    import backend.main as main
    import insights.news_impact as news_impact
    import insights.news_sources.collector as collector

    def fail_sources():
        raise RuntimeError("source refresh failed")

    monkeypatch.setattr(collector, "write_news_source_items", fail_sources)
    monkeypatch.setattr(news_impact, "write_news_impacts", _news_impacts)
    client = TestClient(main.app)

    response = client.post("/news-impacts/update")

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["impact_count"] == 1
    assert any("source refresh failed" in warning for warning in body["warnings"])


def test_get_upcoming_events_returns_200(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_upcoming_events", lambda: (_events(), []))
    client = TestClient(main.app)

    response = client.get("/events/upcoming")

    assert response.status_code == 200
    body = response.json()
    assert "events" in body
    assert body["summary"]["total_events"] == 0


def test_post_upcoming_events_update_returns_200(monkeypatch):
    import backend.main as main

    data = _events()
    data["events"] = [{"date": "2026-05-14", "title": "Macro", "importance": "high"}]
    data["summary"]["total_events"] = 1
    monkeypatch.setattr(main, "_safe_update_upcoming_events", lambda: (data, []))
    client = TestClient(main.app)

    response = client.post("/events/upcoming/update")

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_events"] == 1


def test_get_upcoming_events_fallback_does_not_fail(monkeypatch):
    import backend.main as main
    import events.calendar as calendar

    def fail_load():
        raise RuntimeError("event file broken")

    monkeypatch.setattr(calendar, "load_upcoming_events", fail_load)
    client = TestClient(main.app)

    response = client.get("/events/upcoming")

    assert response.status_code == 200
    body = response.json()
    assert body["events"] == []
    assert body["summary"]["total_events"] == 0
    assert body["warnings"]


def test_get_action_queue_returns_200(monkeypatch):
    import backend.main as main

    monkeypatch.setattr(main, "_safe_load_action_queue", lambda: (_action_queue(), []))
    client = TestClient(main.app)

    response = client.get("/action-queue")

    assert response.status_code == 200
    body = response.json()
    assert "items" in body
    assert body["summary"]["total_items"] == 0


def test_post_action_queue_update_returns_200(monkeypatch):
    import backend.main as main

    data = _action_queue()
    data["items"] = [{"type": "risk_check", "title": "Risk check", "priority": "high"}]
    data["summary"]["total_items"] = 1
    monkeypatch.setattr(main, "_safe_update_action_queue", lambda: (data, []))
    client = TestClient(main.app)

    response = client.post("/action-queue/update")

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["total_items"] == 1


def test_get_action_queue_fallback_does_not_fail(monkeypatch):
    import backend.main as main
    import insights.action_queue as action_queue

    def fail_load():
        raise RuntimeError("action queue file broken")

    monkeypatch.setattr(action_queue, "load_action_queue", fail_load)
    client = TestClient(main.app)

    response = client.get("/action-queue")

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["summary"]["total_items"] == 0
    assert body["warnings"]


def _patch_action_queue_files(tmp_path, monkeypatch):
    import insights.action_queue as action_queue
    import insights.action_queue_state as action_queue_state

    queue_path = tmp_path / "action_queue.json"
    state_path = tmp_path / "action_queue_state.json"
    queue_path.write_text(
        json.dumps(
            {
                "generated_at": _NOW,
                "items": [
                    {
                        "id": "aq_test",
                        "type": "review",
                        "priority": "medium",
                        "status": "open",
                        "source": "manual",
                        "title": "점검 항목",
                    }
                ],
                "summary": {
                    "total_items": 1,
                    "high_priority_count": 0,
                    "pipeline_required_count": 0,
                    "debate_rerun_count": 0,
                    "risk_check_count": 0,
                    "data_required_count": 0,
                    "review_count": 1,
                },
                "warnings": [],
                "source_status": {},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(action_queue, "ACTION_QUEUE_JSON_PATH", queue_path)
    monkeypatch.setattr(action_queue_state, "ACTION_QUEUE_STATE_PATH", state_path)
    return queue_path, state_path


def test_patch_action_queue_item_returns_200(tmp_path, monkeypatch):
    import backend.main as main

    _patch_action_queue_files(tmp_path, monkeypatch)
    client = TestClient(main.app)

    response = client.patch("/action-queue/items/aq_test", json={"status": "done"})

    assert response.status_code == 200
    assert response.json()["items"][0]["status"] == "done"


def test_patch_action_queue_item_done_reflected_in_get(tmp_path, monkeypatch):
    import backend.main as main

    _patch_action_queue_files(tmp_path, monkeypatch)
    client = TestClient(main.app)

    client.patch("/action-queue/items/aq_test", json={"status": "done"})
    response = client.get("/action-queue")

    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["status"] == "done"
    assert body["summary"]["done_count"] == 1


def test_patch_action_queue_item_user_note_reflected_in_get(tmp_path, monkeypatch):
    import backend.main as main

    _patch_action_queue_files(tmp_path, monkeypatch)
    client = TestClient(main.app)

    client.patch("/action-queue/items/aq_test", json={"user_note": "확인 완료"})
    response = client.get("/action-queue")

    assert response.status_code == 200
    assert response.json()["items"][0]["user_note"] == "확인 완료"


def test_patch_action_queue_bad_item_id_does_not_500(tmp_path, monkeypatch):
    import backend.main as main

    _patch_action_queue_files(tmp_path, monkeypatch)
    client = TestClient(main.app)

    response = client.patch("/action-queue/items/not_found", json={"status": "done"})

    assert response.status_code == 200
    assert response.json()["items"][0]["id"] == "aq_test"


def test_portfolio_update_accepts_auto(monkeypatch):
    import backend.main as main
    import portfolio.update as portfolio_update

    def fake_update_portfolio(market_regime="neutral"):
        assert market_regime == "auto"
        return {
            "ok": True,
            "candidate_count": 1,
            "include_count": 0,
            "watchlist_count": 1,
            "data_required_count": 0,
            "exclude_count": 0,
            "portfolio_report_path": "portfolio_manager_report.md",
            "json_report_path": "portfolio_manager_report.json",
            "requested_market_regime": "auto",
            "effective_market_regime": "risk_on",
            "market_snapshot_used": True,
            "warnings": [],
        }

    monkeypatch.setattr(portfolio_update, "update_portfolio", fake_update_portfolio)
    client = TestClient(main.app)

    response = client.post("/portfolio/update", json={"market_regime": "auto"})

    assert response.status_code == 200
    body = response.json()
    assert body["requested_market_regime"] == "auto"
    assert body["effective_market_regime"] == "risk_on"
    assert body["market_snapshot_used"] is True


def test_portfolio_update_keeps_neutral(monkeypatch):
    import backend.main as main
    import portfolio.update as portfolio_update

    def fake_update_portfolio(market_regime="neutral"):
        assert market_regime == "neutral"
        return {
            "ok": True,
            "candidate_count": 0,
            "include_count": 0,
            "watchlist_count": 0,
            "data_required_count": 0,
            "exclude_count": 0,
            "portfolio_report_path": "portfolio_manager_report.md",
            "json_report_path": "portfolio_manager_report.json",
            "requested_market_regime": "neutral",
            "effective_market_regime": "neutral",
            "market_snapshot_used": False,
            "warnings": [],
        }

    monkeypatch.setattr(portfolio_update, "update_portfolio", fake_update_portfolio)
    client = TestClient(main.app)

    response = client.post("/portfolio/update", json={"market_regime": "neutral"})

    assert response.status_code == 200
    body = response.json()
    assert body["effective_market_regime"] == "neutral"
