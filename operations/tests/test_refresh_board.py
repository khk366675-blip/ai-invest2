"""R-5: refresh_board run_status 저장 및 step 실패 가시성 테스트."""
import json


# ---------------------------------------------------------------------------
# 공통 monkeypatch 헬퍼
# ---------------------------------------------------------------------------

def _patch_all_steps_ok(monkeypatch):
    """모든 step이 성공적으로 완료되도록 monkeypatch."""
    import events.calendar
    import insights.action_queue
    import insights.news_impact
    import insights.news_sources.collector
    import market.snapshot
    import portfolio.update

    def _ok(name):
        def inner(*args, **kwargs):
            return {"summary": {name: 1}, "warnings": []}
        return inner

    monkeypatch.setattr(portfolio.update, "update_portfolio", _ok("portfolio_update"))
    monkeypatch.setattr(market.snapshot, "write_market_snapshot", _ok("market_snapshot"))
    monkeypatch.setattr(events.calendar, "write_upcoming_events", _ok("upcoming_events"))
    monkeypatch.setattr(insights.news_sources.collector, "write_news_source_items", _ok("news_sources"))
    monkeypatch.setattr(insights.news_impact, "write_news_impacts", _ok("news_impacts"))
    monkeypatch.setattr(insights.action_queue, "write_action_queue", _ok("action_queue"))


def _patch_config_path(tmp_path, monkeypatch):
    """REFRESH_BOARD_STATUS_JSON_PATH를 tmp_path로 교체."""
    import config
    status_path = tmp_path / "refresh_board_status.json"
    monkeypatch.setattr(config, "REFRESH_BOARD_STATUS_JSON_PATH", status_path)
    return status_path


# ---------------------------------------------------------------------------
# 기존 테스트 (step 구조 변경에 맞게 수정)
# ---------------------------------------------------------------------------

def test_refresh_board_step_order(tmp_path, monkeypatch):
    import events.calendar
    import insights.action_queue
    import insights.news_impact
    import insights.news_sources.collector
    import market.snapshot
    import portfolio.update
    from operations.refresh_board import refresh_board

    _patch_config_path(tmp_path, monkeypatch)
    calls = []

    def mark(name):
        def inner(*args, **kwargs):
            calls.append(name)
            return {"summary": {name: 1}, "warnings": []}
        return inner

    monkeypatch.setattr(portfolio.update, "update_portfolio", mark("portfolio_update"))
    monkeypatch.setattr(market.snapshot, "write_market_snapshot", mark("market_snapshot"))
    monkeypatch.setattr(events.calendar, "write_upcoming_events", mark("upcoming_events"))
    monkeypatch.setattr(insights.news_sources.collector, "write_news_source_items", mark("news_sources"))
    monkeypatch.setattr(insights.news_impact, "write_news_impacts", mark("news_impacts"))
    monkeypatch.setattr(insights.action_queue, "write_action_queue", mark("action_queue"))

    result = refresh_board(cleanup_first=False)

    assert calls == [
        "portfolio_update",
        "market_snapshot",
        "upcoming_events",
        "news_sources",
        "news_impacts",
        "action_queue",
    ]
    assert set(result["steps"]) == set(calls)


def test_refresh_board_continues_after_step_exception(tmp_path, monkeypatch):
    import events.calendar
    import insights.action_queue
    import insights.news_impact
    import insights.news_sources.collector
    import market.snapshot
    import portfolio.update
    from operations.refresh_board import refresh_board

    _patch_config_path(tmp_path, monkeypatch)
    calls = []

    def broken(*args, **kwargs):
        calls.append("portfolio_update")
        raise RuntimeError("boom")

    def ok(name):
        def inner(*args, **kwargs):
            calls.append(name)
            return {"summary": {}, "warnings": []}
        return inner

    monkeypatch.setattr(portfolio.update, "update_portfolio", broken)
    monkeypatch.setattr(market.snapshot, "write_market_snapshot", ok("market_snapshot"))
    monkeypatch.setattr(events.calendar, "write_upcoming_events", ok("upcoming_events"))
    monkeypatch.setattr(insights.news_sources.collector, "write_news_source_items", ok("news_sources"))
    monkeypatch.setattr(insights.news_impact, "write_news_impacts", ok("news_impacts"))
    monkeypatch.setattr(insights.action_queue, "write_action_queue", ok("action_queue"))

    result = refresh_board()

    assert calls == [
        "portfolio_update", "market_snapshot", "upcoming_events",
        "news_sources", "news_impacts", "action_queue",
    ]
    assert result["steps"]["portfolio_update"]["status"] == "error"
    assert result["steps"]["action_queue"]["status"] == "ok"


def test_cleanup_first_calls_cleanup(tmp_path, monkeypatch):
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    called = {"cleanup": False}

    def fake_cleanup(dry_run=True):
        called["cleanup"] = True
        assert dry_run is False
        return {"existing_count": 1, "deleted": ["x"], "warnings": []}

    monkeypatch.setattr(refresh, "cleanup_generated_artifacts", fake_cleanup)
    monkeypatch.setattr("portfolio.update.update_portfolio", lambda **kwargs: {"summary": {}, "warnings": []})
    monkeypatch.setattr("market.snapshot.write_market_snapshot", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("events.calendar.write_upcoming_events", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.news_sources.collector.write_news_source_items", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.news_impact.write_news_impacts", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.action_queue.write_action_queue", lambda: {"summary": {}, "warnings": []})

    result = refresh.refresh_board(cleanup_first=True)

    assert called["cleanup"] is True
    # cleanup_generated step에 metadata.deleted_count 포함
    assert result["steps"]["cleanup_generated"]["metadata"]["deleted_count"] == 1


def test_refresh_board_return_structure(tmp_path, monkeypatch):
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    monkeypatch.setattr("portfolio.update.update_portfolio", lambda **kwargs: {"candidate_count": 0, "warnings": []})
    monkeypatch.setattr("market.snapshot.write_market_snapshot", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("events.calendar.write_upcoming_events", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.news_sources.collector.write_news_source_items", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.news_impact.write_news_impacts", lambda: {"summary": {}, "warnings": []})
    monkeypatch.setattr("insights.action_queue.write_action_queue", lambda: {"summary": {}, "warnings": []})

    result = refresh.refresh_board(market_regime="auto")

    assert {"generated_at", "cleanup_first", "market_regime", "steps", "warnings", "run_status"} <= set(result)
    assert "portfolio_update" in result["steps"]


def test_cleanup_preserves_protected_files(tmp_path, monkeypatch):
    import operations.cleanup_generated as cleanup

    generated = tmp_path / "candidate_registry.csv"
    protected = tmp_path / "action_queue_state.json"
    generated.write_text("generated", encoding="utf-8")
    protected.write_text("protected", encoding="utf-8")
    monkeypatch.setattr(cleanup, "list_generated_artifacts", lambda: [generated])

    cleanup.cleanup_generated_artifacts(dry_run=False)

    assert not generated.exists()
    assert protected.exists()


# ---------------------------------------------------------------------------
# R-5 신규 테스트
# ---------------------------------------------------------------------------

def test_all_steps_ok_overall_status_is_ok(tmp_path, monkeypatch):
    """모든 step 성공 + warning 없음 → run_status.status="ok"."""
    import operations.refresh_board as refresh

    status_path = _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    result = refresh.refresh_board()

    rs = result["run_status"]
    assert rs["status"] == "ok"
    assert rs["summary"]["error_count"] == 0
    assert rs["summary"]["failed_steps"] == []


def test_step_with_warnings_overall_status_is_warning(tmp_path, monkeypatch):
    """에러 없이 warning만 있으면 → run_status.status="warning"."""
    import insights.action_queue
    import operations.refresh_board as refresh

    status_path = _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    # action_queue 가 warning 포함한 결과를 반환하도록 교체
    monkeypatch.setattr(
        insights.action_queue,
        "write_action_queue",
        lambda: {"summary": {}, "warnings": ["some warning"]},
    )

    result = refresh.refresh_board()

    rs = result["run_status"]
    assert rs["status"] == "warning"
    assert rs["summary"]["error_count"] == 0
    assert rs["summary"]["warning_count"] >= 1


def test_one_error_step_overall_status_is_partial(tmp_path, monkeypatch):
    """일부 step 실패 → run_status.status="partial"."""
    import market.snapshot
    import operations.refresh_board as refresh

    status_path = _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    monkeypatch.setattr(market.snapshot, "write_market_snapshot", lambda: (_ for _ in ()).throw(RuntimeError("snap fail")))

    result = refresh.refresh_board()

    rs = result["run_status"]
    assert rs["status"] == "partial"
    assert rs["summary"]["error_count"] == 1
    assert "market_snapshot" in rs["summary"]["failed_steps"]


def test_all_steps_error_overall_status_is_error(tmp_path, monkeypatch):
    """모든 주요 step 실패 → run_status.status="error"."""
    import events.calendar
    import insights.action_queue
    import insights.news_impact
    import insights.news_sources.collector
    import market.snapshot
    import portfolio.update
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)

    def _fail(*args, **kwargs):
        raise RuntimeError("fail")

    monkeypatch.setattr(portfolio.update, "update_portfolio", _fail)
    monkeypatch.setattr(market.snapshot, "write_market_snapshot", _fail)
    monkeypatch.setattr(events.calendar, "write_upcoming_events", _fail)
    monkeypatch.setattr(insights.news_sources.collector, "write_news_source_items", _fail)
    monkeypatch.setattr(insights.news_impact, "write_news_impacts", _fail)
    monkeypatch.setattr(insights.action_queue, "write_action_queue", _fail)

    result = refresh.refresh_board()

    rs = result["run_status"]
    assert rs["status"] == "error"
    assert rs["summary"]["error_count"] == 6
    assert rs["summary"]["ok_count"] == 0


def test_duration_seconds_recorded(tmp_path, monkeypatch):
    """모든 step에 duration_seconds >= 0 이 기록된다."""
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    result = refresh.refresh_board()

    for name, step in result["steps"].items():
        assert "duration_seconds" in step, f"{name}: duration_seconds 없음"
        assert step["duration_seconds"] >= 0


def test_error_step_has_error_field(tmp_path, monkeypatch):
    """실패한 step에 error 필드가 채워진다."""
    import portfolio.update
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    monkeypatch.setattr(
        portfolio.update,
        "update_portfolio",
        lambda **kwargs: (_ for _ in ()).throw(ValueError("bad input")),
    )

    result = refresh.refresh_board()

    step = result["steps"]["portfolio_update"]
    assert step["status"] == "error"
    assert step["error"] is not None
    assert "bad input" in step["error"]


def test_run_status_json_written_to_path(tmp_path, monkeypatch):
    """refresh_board_status.json이 tmp_path에 생성된다."""
    import operations.refresh_board as refresh

    status_path = _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    refresh.refresh_board()

    assert status_path.exists(), "refresh_board_status.json 미생성"
    data = json.loads(status_path.read_text(encoding="utf-8"))
    assert "generated_at" in data
    assert "status" in data
    assert "summary" in data
    assert "steps" in data


def test_dependency_warning_portfolio_update_failed(tmp_path, monkeypatch):
    """portfolio_update 실패 → dependency_warnings에 news_impacts/action_queue 관련 경고."""
    import portfolio.update
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    monkeypatch.setattr(
        portfolio.update,
        "update_portfolio",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("fail")),
    )

    result = refresh.refresh_board()

    dep_warnings = result["run_status"].get("dependency_warnings", [])
    assert any("portfolio_update" in w for w in dep_warnings)
    assert any("news_impacts" in w or "action_queue" in w for w in dep_warnings)


def test_dependency_warning_market_snapshot_failed(tmp_path, monkeypatch):
    """market_snapshot 실패 → dependency_warnings에 dashboard 관련 경고."""
    import market.snapshot
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    monkeypatch.setattr(
        market.snapshot,
        "write_market_snapshot",
        lambda: (_ for _ in ()).throw(RuntimeError("snap fail")),
    )

    result = refresh.refresh_board()

    dep_warnings = result["run_status"].get("dependency_warnings", [])
    assert any("market_snapshot" in w for w in dep_warnings)


def test_no_dependency_warnings_when_all_ok(tmp_path, monkeypatch):
    """모든 step 성공 → dependency_warnings 없음."""
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    result = refresh.refresh_board()

    assert result["run_status"].get("dependency_warnings", []) == []


def test_step_error_field_none_when_ok(tmp_path, monkeypatch):
    """성공한 step의 error 필드는 None이다."""
    import operations.refresh_board as refresh

    _patch_config_path(tmp_path, monkeypatch)
    _patch_all_steps_ok(monkeypatch)

    result = refresh.refresh_board()

    for name, step in result["steps"].items():
        assert step["error"] is None, f"{name}: 성공했는데 error={step['error']}"
