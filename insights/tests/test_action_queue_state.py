import json
from datetime import date, timedelta


# ---------------------------------------------------------------------------
# 헬퍼
# ---------------------------------------------------------------------------

def _patch_state_path(tmp_path, monkeypatch):
    import insights.action_queue_state as state

    path = tmp_path / "action_queue_state.json"
    monkeypatch.setattr(state, "ACTION_QUEUE_STATE_PATH", path)
    return state, path


def _future(days: int) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _past(days: int) -> str:
    return (date.today() - timedelta(days=days)).isoformat()


def _today() -> str:
    return date.today().isoformat()


# ---------------------------------------------------------------------------
# 기존 테스트 (하드코딩 날짜 → 상대 날짜로 교체)
# ---------------------------------------------------------------------------

def test_load_missing_state_returns_default(tmp_path, monkeypatch):
    state, _ = _patch_state_path(tmp_path, monkeypatch)

    result = state.load_action_queue_state()

    assert result == {"updated_at": None, "items": {}}


def test_update_action_item_state_stores_done(tmp_path, monkeypatch):
    state, path = _patch_state_path(tmp_path, monkeypatch)

    result = state.update_action_item_state("aq_1", {"status": "done"})

    assert result["items"]["aq_1"]["status"] == "done"
    assert path.exists()


def test_update_action_item_state_stores_user_note(tmp_path, monkeypatch):
    state, _ = _patch_state_path(tmp_path, monkeypatch)

    result = state.update_action_item_state("aq_1", {"user_note": "확인 완료"})

    assert result["items"]["aq_1"]["user_note"] == "확인 완료"


def test_merge_action_queue_state_adds_item_fields(tmp_path, monkeypatch):
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open", "title": "Task"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "updated_at": "2026-05-06T00:00:00",
        "items": {
            "aq_1": {
                "status": "done",
                "user_note": "checked",
                "snoozed_until": None,
                "updated_at": "2026-05-06T01:00:00",
            }
        },
    }

    result = state.merge_action_queue_state(queue, user_state)

    item = result["items"][0]
    assert item["status"] == "done"
    assert item["user_note"] == "checked"
    assert item["state_updated_at"] == "2026-05-06T01:00:00"


def test_merge_action_queue_state_adds_status_counts(tmp_path, monkeypatch):
    """기존 테스트 — snoozed_until을 미래 날짜(상대)로 사용."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [
            {"id": "aq_1", "status": "open"},
            {"id": "aq_2", "status": "open"},
            {"id": "aq_3", "status": "open"},
        ],
        "summary": {"total_items": 3},
    }
    user_state = {
        "items": {
            "aq_2": {"status": "done"},
            "aq_3": {"status": "snoozed", "snoozed_until": _future(7)},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result["summary"]["open_count"] == 1
    assert result["summary"]["done_count"] == 1
    assert result["summary"]["snoozed_count"] == 1


def test_merge_action_queue_state_preserves_snoozed_until_and_note(tmp_path, monkeypatch):
    """기존 테스트 — snoozed_until을 미래 날짜(상대)로 사용."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open", "title": "Task"}],
        "summary": {"total_items": 1},
    }
    future_date = _future(14)
    user_state = {
        "items": {
            "aq_1": {
                "status": "SNOOZED",
                "user_note": "review next week",
                "snoozed_until": future_date,
                "updated_at": "2026-05-06T01:00:00",
            }
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    item = result["items"][0]
    assert item["status"] == "snoozed"
    assert item["user_note"] == "review next week"
    assert item["snoozed_until"] == future_date
    assert result["summary"]["snoozed_count"] == 1


def test_merge_action_queue_state_does_not_add_orphan_state_items(tmp_path, monkeypatch):
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_keep", "status": "open", "title": "Current Task"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_keep": {"status": "done"},
            "aq_orphan": {"status": "snoozed", "user_note": "old generated task"},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert [item["id"] for item in result["items"]] == ["aq_keep"]
    assert result["items"][0]["status"] == "done"
    assert result["summary"]["done_count"] == 1
    assert result["summary"]["snoozed_count"] == 0


def test_clear_missing_action_state_removes_absent_items(tmp_path, monkeypatch):
    state, path = _patch_state_path(tmp_path, monkeypatch)
    path.write_text(
        json.dumps(
            {
                "updated_at": "2026-05-06T00:00:00",
                "items": {
                    "aq_keep": {"status": "done"},
                    "aq_drop": {"status": "snoozed"},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = state.clear_missing_action_state({"aq_keep"})

    assert set(result["items"]) == {"aq_keep"}


def test_invalid_status_falls_back_to_open(tmp_path, monkeypatch):
    state, path = _patch_state_path(tmp_path, monkeypatch)

    result = state.update_action_item_state("aq_1", {"status": "bad_status"})

    assert result["items"]["aq_1"]["status"] == "open"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["items"]["aq_1"]["status"] == "open"


# ---------------------------------------------------------------------------
# R-3 신규 테스트: snoozed_until 만료 자동 해제
# ---------------------------------------------------------------------------

def test_snooze_expired_yesterday_becomes_open(tmp_path, monkeypatch):
    """snoozed_until이 어제 → open 복귀."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open", "type": "risk_check"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _past(1)},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result["items"][0]["status"] == "open"
    assert result["summary"]["open_count"] == 1
    assert result["summary"]["snoozed_count"] == 0
    assert result["summary"]["expired_snooze_count"] == 1


def test_snooze_expired_today_becomes_open(tmp_path, monkeypatch):
    """snoozed_until이 오늘 → open 복귀 (오늘부터 다시 보여야 함)."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _today()},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result["items"][0]["status"] == "open"
    assert result["summary"]["open_count"] == 1
    assert result["summary"]["snoozed_count"] == 0
    assert result["summary"]["expired_snooze_count"] == 1


def test_snooze_future_remains_snoozed(tmp_path, monkeypatch):
    """snoozed_until이 내일 → snoozed 유지."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _future(1)},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result["items"][0]["status"] == "snoozed"
    assert result["summary"]["snoozed_count"] == 1
    assert result["summary"]["open_count"] == 0
    assert result["summary"]["expired_snooze_count"] == 0


def test_done_with_past_snoozed_until_stays_done(tmp_path, monkeypatch):
    """done + 과거 snoozed_until → done 유지 (done은 건드리지 않음)."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {
                "status": "done",
                "snoozed_until": _past(30),
                "user_note": "완료 처리",
            },
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result["items"][0]["status"] == "done"
    assert result["summary"]["done_count"] == 1
    assert result["summary"]["open_count"] == 0
    assert result["summary"]["expired_snooze_count"] == 0


def test_user_note_preserved_after_snooze_expiry(tmp_path, monkeypatch):
    """snoozed 만료 후 open 복귀 시 user_note는 유지된다."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {
                "status": "snoozed",
                "snoozed_until": _past(3),
                "user_note": "다음 주 재검토",
            },
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    item = result["items"][0]
    assert item["status"] == "open"
    assert item["user_note"] == "다음 주 재검토"


def test_invalid_snoozed_until_does_not_crash(tmp_path, monkeypatch):
    """snoozed_until이 파싱 불가 → crash 없이 snoozed 유지."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": "not-a-date"},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    # 파싱 실패 → safe fallback, snoozed 유지
    assert result["items"][0]["status"] == "snoozed"
    assert result["summary"]["snoozed_count"] == 1
    assert result["summary"]["expired_snooze_count"] == 0


def test_open_count_and_snoozed_count_reflect_expiry(tmp_path, monkeypatch):
    """만료 항목이 open_count로, 미래 항목이 snoozed_count로 집계된다."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [
            {"id": "aq_1", "status": "open"},  # 만료 스누즈
            {"id": "aq_2", "status": "open"},  # 미래 스누즈
            {"id": "aq_3", "status": "open"},  # done
            {"id": "aq_4", "status": "open"},  # 상태 없음 → open
        ],
        "summary": {"total_items": 4},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _past(1)},
            "aq_2": {"status": "snoozed", "snoozed_until": _future(7)},
            "aq_3": {"status": "done"},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)
    summary = result["summary"]

    assert summary["open_count"] == 2      # aq_1(만료 복귀) + aq_4(상태 없음)
    assert summary["snoozed_count"] == 1   # aq_2(미래)
    assert summary["done_count"] == 1      # aq_3
    assert summary["expired_snooze_count"] == 1


def test_expired_snooze_warning_in_response(tmp_path, monkeypatch):
    """만료된 스누즈가 있으면 warnings에 메시지가 포함된다."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _past(5)},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert "warnings" in result
    assert any("expired" in w.lower() for w in result["warnings"])


def test_no_warning_when_no_expired_snooze(tmp_path, monkeypatch):
    """만료 스누즈 없으면 warnings가 추가되지 않는다."""
    state, _ = _patch_state_path(tmp_path, monkeypatch)
    queue = {
        "items": [{"id": "aq_1", "status": "open"}],
        "summary": {"total_items": 1},
    }
    user_state = {
        "items": {
            "aq_1": {"status": "snoozed", "snoozed_until": _future(3)},
        }
    }

    result = state.merge_action_queue_state(queue, user_state)

    assert result.get("warnings", []) == []
