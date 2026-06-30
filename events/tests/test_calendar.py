import csv
from datetime import date


def _patch_paths(tmp_path, monkeypatch):
    import events.calendar as cal

    paths = {
        "macro": tmp_path / "macro_events.yaml",
        "registry": tmp_path / "candidate_registry.csv",
        "positions": tmp_path / "portfolio_positions.csv",
        "json": tmp_path / "upcoming_events.json",
        "md": tmp_path / "upcoming_events.md",
    }
    monkeypatch.setattr(cal, "MACRO_EVENTS_PATH", paths["macro"])
    monkeypatch.setattr(cal, "CANDIDATE_REGISTRY_CSV", paths["registry"])
    monkeypatch.setattr(cal, "PORTFOLIO_POSITIONS_PATH", paths["positions"])
    monkeypatch.setattr(cal, "UPCOMING_EVENTS_JSON_PATH", paths["json"])
    monkeypatch.setattr(cal, "UPCOMING_EVENTS_MD_PATH", paths["md"])
    monkeypatch.setattr(cal, "_today", lambda: date(2026, 5, 6))
    monkeypatch.setattr(cal, "fetch_all_macro_sources", lambda: _auto_payload([]))
    return cal, paths


def _auto_event(event_date="2026-05-14", title="FOMC", source="fed_fomc", event_id="auto_1"):
    return {
        "id": event_id,
        "date": event_date,
        "title": title,
        "category": "macro",
        "importance": "high",
        "source": source,
        "region": "US" if source in {"fed_fomc", "bls_cpi"} else "KR",
        "related_themes": ["금리"],
        "note": "auto source event",
        "url": "https://example.invalid",
        "raw_id": event_id,
        "verified": True,
    }


def _auto_payload(events, sources=None, warnings=None):
    if sources is None:
        sources = {
            "bok_mpc": {"status": "empty", "event_count": 0, "warnings": []},
            "fed_fomc": {"status": "empty", "event_count": 0, "warnings": []},
            "bls_cpi": {"status": "empty", "event_count": 0, "warnings": []},
        }
    return {
        "generated_at": "2026-05-06T00:00:00",
        "sources": sources,
        "events": events,
        "warnings": warnings or [],
    }


def _write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_build_upcoming_events_returns_required_keys(tmp_path, monkeypatch):
    cal, _ = _patch_paths(tmp_path, monkeypatch)

    result = cal.build_upcoming_events()

    assert {"generated_at", "window", "events", "summary", "warnings", "source_status"} <= set(result)
    assert result["window"]["start"] == "2026-05-06"
    assert result["window"]["days_ahead"] == 30


def test_missing_macro_events_does_not_fail(tmp_path, monkeypatch):
    cal, _ = _patch_paths(tmp_path, monkeypatch)

    result = cal.build_upcoming_events()

    assert result["source_status"]["macro_events"] == "missing"
    assert isinstance(result["events"], list)


def test_macro_events_yaml_included_when_in_window(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text(
        "\n".join(
            [
                "macro_events:",
                '  - date: "2026-05-14"',
                '    title: "미국 CPI 발표"',
                '    category: "macro"',
                '    importance: "high"',
                '    region: "US"',
                '    related_themes: ["금리", "환율"]',
                '    note: "sample"',
            ]
        ),
        encoding="utf-8",
    )

    result = cal.build_upcoming_events()

    assert result["source_status"]["macro_events"] == "ok"
    assert any(event["title"] == "미국 CPI 발표" for event in result["events"])
    assert result["summary"]["macro_event_count"] == 1


def test_candidate_registry_rows_become_events(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["registry"],
        [
            "code",
            "name",
            "action",
            "conviction",
            "key_issues",
            "monitoring_triggers",
            "risk_summary",
            "quality_score",
            "risk_score",
            "theme",
            "source_file",
            "updated_at",
        ],
        [
            {
                "code": "000001",
                "name": "WatchCo",
                "action": "watchlist",
                "conviction": "medium",
                "key_issues": "margin recovery",
                "monitoring_triggers": "YoY revenue recovery",
                "risk_summary": "",
                "quality_score": "80",
                "risk_score": "30",
                "theme": "반도체;AI인프라",
                "source_file": "x.md",
                "updated_at": "2026-05-06",
            },
            {
                "code": "000002",
                "name": "DataCo",
                "action": "data_required",
                "conviction": "low",
                "key_issues": "",
                "monitoring_triggers": "quarterly data needed",
                "risk_summary": "",
                "quality_score": "40",
                "risk_score": "75",
                "theme": "OLED",
                "source_file": "y.md",
                "updated_at": "2026-05-06",
            },
        ],
    )

    result = cal.build_upcoming_events()
    candidate_events = [event for event in result["events"] if event["category"] == "candidate"]

    assert len(candidate_events) == 1
    assert any(event["action_hint"] == "review" for event in candidate_events)
    assert not any("data_required review" in event["title"] for event in candidate_events)
    assert result["summary"]["candidate_event_count"] == 1


def test_portfolio_positions_rows_become_events(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    _write_csv(
        paths["positions"],
        [
            "asset_type",
            "ticker",
            "name",
            "sector",
            "theme",
            "current_weight_pct",
            "target_weight_pct",
            "conviction",
            "risk_level",
            "liquidity",
            "currency",
            "entry_reason",
            "exit_trigger",
            "updated_at",
        ],
        [
            {
                "asset_type": "stock",
                "ticker": "000003",
                "name": "HoldCo",
                "sector": "Tech",
                "theme": "AI",
                "current_weight_pct": "12",
                "target_weight_pct": "10",
                "conviction": "medium",
                "risk_level": "high",
                "liquidity": "high",
                "currency": "KRW",
                "entry_reason": "",
                "exit_trigger": "60일선 이탈",
                "updated_at": "2026-05-06",
            }
        ],
    )

    result = cal.build_upcoming_events()
    portfolio_events = [event for event in result["events"] if event["category"] == "portfolio"]

    assert len(portfolio_events) == 1
    assert portfolio_events[0]["importance"] == "high"
    assert portfolio_events[0]["action_hint"] == "risk_check"


def test_no_stock_database_is_required(tmp_path, monkeypatch):
    cal, _ = _patch_paths(tmp_path, monkeypatch)

    result = cal.build_upcoming_events()

    assert "stock_database" not in result["source_status"]
    assert result["summary"]["total_events"] == 0


def test_write_upcoming_events_creates_json_and_markdown(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)

    result = cal.write_upcoming_events()

    assert paths["json"].exists()
    assert paths["md"].exists()
    assert result["summary"]["total_events"] == 0


def test_markdown_contains_required_sections(tmp_path, monkeypatch):
    cal, _ = _patch_paths(tmp_path, monkeypatch)

    markdown = cal.build_upcoming_events_markdown(cal.build_upcoming_events())

    for section in [
        "# Upcoming Events",
        "## Summary",
        "## High Importance",
        "## Candidate Events",
        "## Portfolio Events",
        "## Macro Events",
        "## Warnings",
        "## Source Status",
    ]:
        assert section in markdown


def test_auto_macro_events_included_when_manual_yaml_empty(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text("macro_events: []\n", encoding="utf-8")
    monkeypatch.setattr(cal, "fetch_all_macro_sources", lambda: _auto_payload([_auto_event()]))

    result = cal.build_upcoming_events(days_ahead=30)

    assert any(event["title"] == "FOMC" and event["source"] == "fed_fomc" for event in result["events"])
    assert result["summary"]["macro_event_count"] == 1


def test_manual_macro_event_takes_priority_over_auto_duplicate(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text(
        "\n".join([
            "macro_events:",
            '  - id: "same"',
            '    date: "2026-05-14"',
            '    title: "FOMC"',
            '    category: "macro"',
            '    importance: "medium"',
            '    action_hint: "review"',
            '    note: "manual wins"',
        ]),
        encoding="utf-8",
    )
    monkeypatch.setattr(cal, "fetch_all_macro_sources", lambda: _auto_payload([
        _auto_event("2026-05-14", "FOMC", "fed_fomc", "same")
    ]))

    result = cal.build_upcoming_events(days_ahead=30)
    macro_events = [event for event in result["events"] if event["title"] == "FOMC"]

    assert len(macro_events) == 1
    assert macro_events[0]["source"] == "macro_events"
    assert macro_events[0]["importance"] == "medium"
    assert macro_events[0]["note"] == "manual wins"


def test_auto_source_error_still_allows_other_auto_events(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text("macro_events: []\n", encoding="utf-8")
    sources = {
        "fed_fomc": {"status": "ok", "event_count": 1, "warnings": []},
        "bls_cpi": {"status": "error", "event_count": 0, "warnings": ["blocked"]},
        "bok_mpc": {"status": "empty", "event_count": 0, "warnings": []},
    }
    monkeypatch.setattr(cal, "fetch_all_macro_sources", lambda: _auto_payload([_auto_event()], sources))

    result = cal.build_upcoming_events(days_ahead=30)

    assert any(event["source"] == "fed_fomc" for event in result["events"])
    assert result["source_status"]["macro_auto"] == "partial"
    assert result["source_status"]["macro_auto_bls_cpi"] == "error"
    assert any("[bls_cpi] blocked" in warning for warning in result["warnings"])


def test_source_status_contains_macro_auto_keys(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text("macro_events: []\n", encoding="utf-8")

    result = cal.build_upcoming_events()

    for key in ["macro_auto", "macro_auto_bok_mpc", "macro_auto_fed_fomc", "macro_auto_bls_cpi"]:
        assert key in result["source_status"]


def test_auto_macro_event_outside_days_ahead_is_excluded(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text("macro_events: []\n", encoding="utf-8")
    monkeypatch.setattr(cal, "fetch_all_macro_sources", lambda: _auto_payload([
        _auto_event("2026-07-20", "FOMC", "fed_fomc", "future")
    ]))

    result = cal.build_upcoming_events(days_ahead=30)

    assert not any(event["title"] == "FOMC" for event in result["events"])


def test_markdown_includes_auto_macro_source(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text("macro_events: []\n", encoding="utf-8")
    data = cal.build_upcoming_events_markdown({
        "generated_at": "2026-05-06T00:00:00",
        "window": {"start": "2026-05-06", "end": "2026-06-05", "days_ahead": 30},
        "events": [
            {
                "date": "2026-05-14",
                "title": "FOMC",
                "category": "macro",
                "importance": "high",
                "source": "fed_fomc",
                "action_hint": "risk_check",
                "related_names": [],
                "note": "auto source event",
            }
        ],
        "summary": {"total_events": 1, "macro_event_count": 1},
        "warnings": [],
        "source_status": {"macro_auto_fed_fomc": "ok"},
    })

    assert "FOMC" in data
    assert "fed_fomc" in data


def test_auto_source_exception_does_not_fail_build(tmp_path, monkeypatch):
    cal, paths = _patch_paths(tmp_path, monkeypatch)
    paths["macro"].write_text(
        "\n".join([
            "macro_events:",
            '  - date: "2026-05-14"',
            '    title: "Manual Macro"',
            '    importance: "high"',
        ]),
        encoding="utf-8",
    )

    def broken_fetch():
        raise RuntimeError("auto boom")

    monkeypatch.setattr(cal, "fetch_all_macro_sources", broken_fetch)

    result = cal.build_upcoming_events(days_ahead=30)

    assert any(event["title"] == "Manual Macro" for event in result["events"])
    assert result["source_status"]["macro_auto"] == "error"
    assert any("auto boom" in warning for warning in result["warnings"])
