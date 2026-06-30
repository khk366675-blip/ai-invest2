import csv
import json
from datetime import date


def _patch_paths(tmp_path, monkeypatch):
    import insights.action_queue as aq
    import insights.action_queue_state as state

    paths = {
        "registry": tmp_path / "candidate_registry.csv",
        "positions": tmp_path / "portfolio_positions.csv",
        "events": tmp_path / "upcoming_events.json",
        "snapshot": tmp_path / "market_snapshot.json",
        "news_impacts": tmp_path / "news_impacts.json",
        "json": tmp_path / "action_queue.json",
        "md": tmp_path / "action_queue.md",
        "state": tmp_path / "action_queue_state.json",
    }
    monkeypatch.setattr(aq, "CANDIDATE_REGISTRY_CSV", paths["registry"])
    monkeypatch.setattr(aq, "PORTFOLIO_POSITIONS_PATH", paths["positions"])
    monkeypatch.setattr(aq, "UPCOMING_EVENTS_JSON_PATH", paths["events"])
    monkeypatch.setattr(aq, "MARKET_SNAPSHOT_JSON_PATH", paths["snapshot"])
    monkeypatch.setattr(aq, "NEWS_IMPACTS_JSON_PATH", paths["news_impacts"])
    monkeypatch.setattr(aq, "ACTION_QUEUE_JSON_PATH", paths["json"])
    monkeypatch.setattr(aq, "ACTION_QUEUE_MD_PATH", paths["md"])
    monkeypatch.setattr(state, "ACTION_QUEUE_STATE_PATH", paths["state"])
    return aq, paths


def _write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _registry_fields():
    return [
        "code",
        "name",
        "action",
        "conviction",
        "quality_score",
        "investment_score",
        "risk_score",
        "key_issues",
        "monitoring_triggers",
        "risk_summary",
        "updated_at",
    ]


def _position_fields():
    return [
        "asset_type",
        "ticker",
        "name",
        "current_weight_pct",
        "target_weight_pct",
        "conviction",
        "risk_level",
        "exit_trigger",
        "updated_at",
    ]


def test_build_action_queue_returns_required_keys(tmp_path, monkeypatch):
    aq, _ = _patch_paths(tmp_path, monkeypatch)

    result = aq.build_action_queue()

    assert {"generated_at", "items", "summary", "warnings", "source_status"} <= set(result)
    assert isinstance(result["items"], list)


def test_missing_sources_do_not_fail(tmp_path, monkeypatch):
    aq, _ = _patch_paths(tmp_path, monkeypatch)

    result = aq.build_action_queue()

    assert result["summary"]["total_items"] == 0
    assert result["source_status"]["candidate_registry"] == "missing"
    assert result["source_status"]["market_snapshot"] == "missing"


def test_debate_rerun_event_does_not_create_action_queue_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["events"].write_text(
        json.dumps(
            {
                "events": [
                    {
                        "category": "candidate",
                        "source": "manual",
                        "importance": "high",
                        "action_hint": "debate_rerun",
                        "title": "Legacy debate refresh",
                        "related_codes": ["000010"],
                        "related_names": ["DebateCo"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    assert not any(item.get("type") == "debate_rerun" for item in result["items"])
    assert result["summary"]["debate_rerun_count"] == 0


def test_candidate_data_required_does_not_create_deprecated_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000001",
            "name": "DataCo",
            "action": "data_required",
            "conviction": "low",
            "quality_score": "",
            "investment_score": "",
            "risk_score": "20",
            "key_issues": "missing segment",
            "monitoring_triggers": "quarterly data",
            "risk_summary": "",
            "updated_at": "2026-05-06",
        }],
    )

    result = aq.build_action_queue()

    assert not any(item["type"] == "data_required" for item in result["items"])
    assert result["summary"]["data_required_count"] == 0


def test_candidate_high_risk_becomes_risk_check(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        _registry_fields(),
        [{
            "code": "000002",
            "name": "RiskCo",
            "action": "watchlist",
            "conviction": "medium",
            "quality_score": "70",
            "investment_score": "55",
            "risk_score": "75",
            "key_issues": "",
            "monitoring_triggers": "",
            "risk_summary": "dilution risk",
            "updated_at": "2026-05-06",
        }],
    )

    result = aq.build_action_queue()

    assert any(item["type"] == "risk_check" and item["code"] == "000002" for item in result["items"])
    assert result["summary"]["risk_check_count"] == 1


def test_portfolio_exit_trigger_becomes_risk_check(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["positions"],
        _position_fields(),
        [{
            "asset_type": "stock",
            "ticker": "000003",
            "name": "HoldCo",
            "current_weight_pct": "12",
            "target_weight_pct": "10",
            "conviction": "medium",
            "risk_level": "high",
            "exit_trigger": "60일선 이탈",
            "updated_at": "2026-05-06",
        }],
    )

    result = aq.build_action_queue()

    assert any(item["type"] == "risk_check" and item["source"] == "portfolio_positions" for item in result["items"])


def test_upcoming_high_importance_becomes_monitoring(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["events"].write_text(
        json.dumps(
            {
                "events": [
                    {
                        "date": "2026-05-14",
                        "title": "미국 CPI 발표",
                        "importance": "high",
                        "action_hint": "review",
                        "note": "macro check",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    assert any(item["type"] == "monitoring" and item["due_date"] == "2026-05-14" for item in result["items"])


def test_market_snapshot_risk_off_becomes_portfolio_update(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["snapshot"].write_text(
        json.dumps({"market_regime": "risk_off", "risk_label": "Risk-Off", "warnings": []}),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    assert any(item["type"] == "portfolio_update" for item in result["items"])


def test_write_action_queue_creates_json_and_markdown(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)

    result = aq.write_action_queue()

    assert paths["json"].exists()
    assert paths["md"].exists()
    assert result["summary"]["total_items"] == 0


def test_markdown_contains_required_sections(tmp_path, monkeypatch):
    aq, _ = _patch_paths(tmp_path, monkeypatch)

    markdown = aq.build_action_queue_markdown(aq.build_action_queue())

    for section in [
        "# Action Queue",
        "## Summary",
        "## High Priority",
        "## Pipeline Required",
        "## Risk Checks",
        "## Reviews",
        "## Warnings",
    ]:
        assert section in markdown


def test_no_stock_database_is_required(tmp_path, monkeypatch):
    aq, _ = _patch_paths(tmp_path, monkeypatch)

    result = aq.build_action_queue()

    assert "stock_database" not in result["source_status"]


def test_health_marks_overdue_open_items_only():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {"id": "past", "status": "open", "priority": "high", "due_date": "2026-05-07"},
            {"id": "today", "status": "open", "priority": "high", "due_date": "2026-05-08"},
            {"id": "future", "status": "open", "priority": "medium", "due_date": "2026-05-09"},
            {"id": "done", "status": "done", "priority": "high", "due_date": "2026-05-07"},
            {"id": "snoozed", "status": "snoozed", "priority": "high", "due_date": "2026-05-07"},
        ],
        "summary": {"expired_snooze_count": 0},
    }

    result = enrich_action_queue_health(queue, today=date(2026, 5, 8))
    by_id = {item["id"]: item for item in result["items"]}

    assert result["health"]["overdue_count"] == 1
    assert "overdue" in by_id["past"]["health_flags"]
    assert "health_flags" not in by_id["today"]
    assert "health_flags" not in by_id["future"]
    assert "health_flags" not in by_id["done"]
    assert "health_flags" not in by_id["snoozed"]


def test_health_marks_stale_open_from_latest_filing_date():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {
                "id": "stale",
                "status": "open",
                "priority": "high",
                "metadata": {"latest_filing_date": "2026-04-21"},
            },
            {
                "id": "fresh",
                "status": "open",
                "priority": "medium",
                "metadata": {"latest_filing_date": "2026-05-01"},
            },
            {
                "id": "invalid",
                "status": "open",
                "priority": "medium",
                "metadata": {"latest_filing_date": "not-a-date"},
            },
            {"id": "missing", "status": "open", "priority": "medium"},
        ],
        "summary": {},
    }

    result = enrich_action_queue_health(queue, today="2026-05-08", stale_days=14)
    by_id = {item["id"]: item for item in result["items"]}

    assert result["health"]["stale_open_count"] == 1
    assert by_id["stale"]["health_flags"] == ["stale_open"]
    assert by_id["stale"]["age_reference_date"] == "2026-04-21"
    assert by_id["stale"]["age_days"] == 17
    assert "health_flags" not in by_id["fresh"]
    assert "health_flags" not in by_id["invalid"]
    assert "health_flags" not in by_id["missing"]


def test_health_counts_grouped_stocks_and_expired_snoozes():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {"id": "a", "status": "open", "priority": "high", "code": "000001"},
            {"id": "b", "status": "open", "priority": "medium", "code": "000001"},
            {"id": "c", "status": "open", "priority": "high", "code": "000002"},
            {"id": "macro", "status": "open", "priority": "high", "code": ""},
            {"id": "done", "status": "done", "priority": "high", "code": "000003"},
        ],
        "summary": {"expired_snooze_count": 2},
    }

    result = enrich_action_queue_health(queue, today="2026-05-08")

    assert result["health"] == {
        "open_count": 4,
        "high_priority_open_count": 3,
        "overdue_count": 0,
        "stale_open_count": 0,
        "grouped_stock_count": 2,
        "expired_snooze_count": 2,
    }
    assert len(result["groups"]["stocks"]) == result["health"]["grouped_stock_count"]


def test_groups_include_open_items_by_code_only():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {"id": "a", "status": "open", "priority": "high", "code": "000001", "name": "Alpha", "type": "pipeline_required"},
            {"id": "b", "status": "done", "priority": "high", "code": "000001", "name": "Alpha", "type": "risk_check"},
            {"id": "c", "status": "snoozed", "priority": "high", "code": "000002", "name": "Beta", "type": "review"},
        ],
        "summary": {},
    }

    result = enrich_action_queue_health(queue, today="2026-05-08")
    stocks = result["groups"]["stocks"]

    assert len(stocks) == 1
    assert stocks[0]["code"] == "000001"
    assert stocks[0]["name"] == "Alpha"
    assert stocks[0]["open_count"] == 1
    assert stocks[0]["high_priority_count"] == 1
    assert stocks[0]["pipeline_required_count"] == 1
    assert stocks[0]["risk_check_count"] == 0
    assert stocks[0]["item_ids"] == ["a"]


def test_groups_count_ungrouped_open_items():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {"id": "macro", "status": "open", "priority": "high", "code": "", "type": "risk_check"},
            {"id": "review", "status": "open", "priority": "medium", "type": "review"},
            {"id": "done", "status": "done", "priority": "high", "type": "risk_check"},
        ],
        "summary": {},
    }

    result = enrich_action_queue_health(queue, today="2026-05-08")
    ungrouped = result["groups"]["ungrouped"]

    assert result["groups"]["stocks"] == []
    assert ungrouped["open_count"] == 2
    assert ungrouped["high_priority_count"] == 1
    assert ungrouped["risk_check_count"] == 1
    assert ungrouped["review_count"] == 1
    assert ungrouped["types"] == ["risk_check", "review"]


def test_groups_reflect_overdue_stale_counts_and_due_date():
    from insights.action_queue import enrich_action_queue_health

    queue = {
        "items": [
            {
                "id": "overdue",
                "status": "open",
                "priority": "high",
                "code": "000001",
                "name": "",
                "type": "risk_check",
                "due_date": "2026-05-07",
            },
            {
                "id": "stale",
                "status": "open",
                "priority": "medium",
                "code": "000001",
                "name": "Alpha",
                "type": "review",
                "metadata": {"latest_filing_date": "2026-04-20"},
            },
            {
                "id": "invalid_due",
                "status": "open",
                "priority": "medium",
                "code": "000001",
                "name": "Alpha",
                "type": "data_required",
                "due_date": "not-a-date",
            },
        ],
        "summary": {},
    }

    result = enrich_action_queue_health(queue, today="2026-05-08")
    group = result["groups"]["stocks"][0]

    assert group["name"] == "Alpha"
    assert group["open_count"] == 3
    assert group["risk_check_count"] == 1
    assert group["review_count"] == 1
    assert group["data_required_count"] == 1
    assert group["overdue_count"] == 1
    assert group["stale_open_count"] == 1
    assert group["latest_due_date"] == "2026-05-07"
    assert group["types"] == ["risk_check", "data_required", "review"]
