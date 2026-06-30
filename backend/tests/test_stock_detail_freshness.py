"""F-2 Stock Detail freshness tests.

No external API calls, no LLM calls, no stock_database.db access.
"""
from __future__ import annotations

import json
import os
from datetime import datetime


def _write(path, content="content"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, (dict, list)):
        path.write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    else:
        path.write_text(str(content), encoding="utf-8")
    return path


def _set_mtime(path, value: str):
    ts = datetime.fromisoformat(value).timestamp()
    os.utime(path, (ts, ts))
    return path


def _patch_paths(tmp_path, monkeypatch):
    import backend.stock_detail as sd

    radar = tmp_path / "radar"
    factsheets = tmp_path / "factsheets"
    notes = tmp_path / "notes"
    data = tmp_path / "data"
    radar.mkdir()
    factsheets.mkdir()
    notes.mkdir()
    data.mkdir()

    monkeypatch.setattr(sd, "RADAR_PATH", radar)
    monkeypatch.setattr(sd, "FACTSHEETS_PATH", factsheets)
    monkeypatch.setattr(sd, "PORTFOLIO_NOTES_PATH", notes)
    monkeypatch.setattr(sd, "CANDIDATE_REGISTRY_CSV", data / "candidate_registry.csv")
    monkeypatch.setattr(sd, "NEWS_SOURCE_ITEMS_JSON_PATH", data / "news_source_items.json")
    monkeypatch.setattr(sd, "NEWS_IMPACTS_JSON_PATH", data / "news_impacts.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_JSON_PATH", data / "action_queue.json")
    monkeypatch.setattr(sd, "ACTION_QUEUE_STATE_PATH", data / "action_queue_state.json")
    monkeypatch.setattr(sd, "PORTFOLIO_REPORT_JSON_PATH", data / "portfolio_manager_report.json")
    monkeypatch.setattr(sd, "PORTFOLIO_POSITIONS_PATH", data / "portfolio_positions.csv")
    return sd, factsheets, notes, data


def _write_factsheet(factsheets, mtime: str):
    path = _write(
        factsheets / "SK하이닉스.md",
        "---\n"
        "name: SK하이닉스\n"
        "code: 000660\n"
        "---\n\n"
        "factsheet\n",
    )
    return _set_mtime(path, mtime)


def _write_debate(notes, mtime: str):
    path = _write(
        notes / "SK하이닉스_000660_debate.md",
        "# SK하이닉스 000660 debate\n\n"
        "```json\n"
        '{"action": "watchlist", "conviction": "medium"}\n'
        "```\n",
    )
    return _set_mtime(path, mtime)


def _write_dart_source(data, date: str):
    _write(data / "news_source_items.json", {
        "items": [{
            "id": "d1",
            "source": "dart_filings",
            "source_type": "filing",
            "code": "000660",
            "name": "SK하이닉스",
            "title": "단일판매ㆍ공급계약체결",
            "date": date,
            "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1",
            "metadata": {"importance_hint": "positive_contract", "action_hint": "review"},
        }]
    })


def test_freshness_field_always_exists_and_missing_factsheet_needs_refresh(tmp_path, monkeypatch):
    sd, *_ = _patch_paths(tmp_path, monkeypatch)

    result = sd.build_stock_detail("000660")

    assert "freshness" in result
    assert result["freshness"]["factsheet_status"] == "missing"
    assert result["freshness"]["debate_status"] == "missing"
    assert result["freshness"]["needs_factsheet_refresh"] is True
    assert result["summary"]["pipeline_status"] == "needs_pipeline"


def test_factsheet_stale_when_older_than_latest_dart(tmp_path, monkeypatch):
    sd, factsheets, _, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-07T09:00:00")
    _write_dart_source(data, "2026-05-08")

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["latest_source_type"] == "dart_filing"
    assert result["freshness"]["factsheet_status"] == "stale"
    assert result["freshness"]["needs_factsheet_refresh"] is True
    assert result["summary"]["needs_factsheet_refresh"] is True


def test_factsheet_fresh_when_newer_than_latest_dart(tmp_path, monkeypatch):
    sd, factsheets, _, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-09T09:00:00")
    _write_dart_source(data, "2026-05-08")

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["factsheet_status"] == "fresh"
    assert result["freshness"]["needs_factsheet_refresh"] is False


def test_debate_missing_status(tmp_path, monkeypatch):
    sd, factsheets, _, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-09T09:00:00")
    _write_dart_source(data, "2026-05-08")

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["debate_status"] == "missing"
    assert result["freshness"]["needs_debate_refresh"] is True


def test_debate_stale_when_older_than_news_impact(tmp_path, monkeypatch):
    sd, factsheets, notes, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-09T09:00:00")
    _write_debate(notes, "2026-05-07T09:00:00")
    _write(data / "news_impacts.json", {
        "impacts": [{
            "id": "i1",
            "source_type": "filing",
            "source_title": "공시 검토 힌트",
            "source_date": "2026-05-08",
            "related_candidates": [{"code": "000660", "name": "SK하이닉스"}],
            "action_hints": ["review"],
        }],
        "what_to_watch": [],
    })

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["latest_source_type"] == "news_impact"
    assert result["freshness"]["debate_status"] == "stale"
    assert result["freshness"]["needs_debate_refresh"] is True
    assert result["summary"]["pipeline_status"] == "reviewed"


def test_debate_fresh_when_newer_than_latest_source(tmp_path, monkeypatch):
    sd, factsheets, notes, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-09T09:00:00")
    _write_debate(notes, "2026-05-09T10:00:00")
    _write(data / "news_impacts.json", {
        "impacts": [{
            "id": "i1",
            "source_type": "filing",
            "source_title": "공시 검토 힌트",
            "source_date": "2026-05-08",
            "related_candidates": [{"code": "000660", "name": "SK하이닉스"}],
            "action_hints": ["review"],
        }],
        "what_to_watch": [],
    })

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["debate_status"] == "fresh"
    assert result["freshness"]["needs_debate_refresh"] is False
    assert result["summary"]["pipeline_status"] == "reviewed"


def test_date_parse_failure_is_safe_unknown(tmp_path, monkeypatch):
    sd, factsheets, notes, data = _patch_paths(tmp_path, monkeypatch)
    _write_factsheet(factsheets, "2026-05-09T09:00:00")
    _write_debate(notes, "2026-05-09T10:00:00")
    _write(data / "news_source_items.json", {
        "items": [{
            "id": "d1",
            "source": "dart_filings",
            "source_type": "filing",
            "code": "000660",
            "name": "SK하이닉스",
            "title": "날짜 파싱 불가 공시",
            "date": "not-a-date",
            "metadata": {},
        }]
    })

    result = sd.build_stock_detail("000660")

    assert result["freshness"]["latest_source_at"] is None
    assert result["freshness"]["factsheet_status"] == "unknown"
    assert result["freshness"]["debate_status"] == "unknown"
    assert result["summary"]["pipeline_status"] == "reviewed"
