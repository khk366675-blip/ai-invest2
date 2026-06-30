import pytest
from pathlib import Path
from insights.action_queue import _news_impact_watch_item, _build_factsheet_index


def _make_watch(**kwargs):
    defaults = {
        "code": "000001",
        "name": "TestCo",
        "status": kwargs.get("status", "radar_candidate"),
        "source": kwargs.get("source", "radar_outputs"),
        "next_action": kwargs.get("next_action", "review"),
        "reason": "Radar_A 후보",
        "theme": "test",
    }
    defaults.update(kwargs)
    return defaults


def test_radar_candidate_without_factsheet_becomes_pipeline_required(tmp_path):
    """Radar 후보 중 factsheet가 없는 종목은 pipeline_required로 승격된다."""
    factsheet_index = _build_factsheet_index(tmp_path)  # empty dir = no factsheets
    watch = _make_watch(next_action="review")
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is not None
    assert item["type"] == "pipeline_required"
    assert item["action_hint"] == "pipeline_required"
    assert "분석 자료 생성 필요" in item["title"]


def test_radar_candidate_with_factsheet_becomes_ai_enrichment_available(tmp_path):
    """Radar 후보 중 non-enriched factsheet가 있으면 AI 보강 가능으로 전환된다."""
    fs = tmp_path / "000001_테스트.md"
    fs.write_text("---\n종목코드: 000001\n---\n# TestCo", encoding="utf-8")
    factsheet_index = _build_factsheet_index(tmp_path)
    watch = _make_watch(next_action="review")
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is not None
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"
    assert item["priority"] == "low"


def test_radar_candidate_with_factsheet_and_debate_note_is_excluded(tmp_path):
    """Radar 후보 중 enriched factsheet가 있으면 Action Queue에서 제외된다."""
    fs = tmp_path / "000001_테스트.md"
    fs.write_text("---\n종목코드: 000001\nfactsheet_type: enriched\n---\n# TestCo", encoding="utf-8")
    factsheet_index = _build_factsheet_index(tmp_path)
    watch = _make_watch(next_action="pipeline_required")
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is None


def test_non_radar_pipeline_required_without_factsheet_stays_pipeline_required(tmp_path):
    """Non-radar source + pipeline_required + factsheet 없음 = pipeline_required 유지."""
    factsheet_index = _build_factsheet_index(tmp_path)
    watch = _make_watch(source="news_impacts", next_action="pipeline_required")
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is not None
    assert item["type"] == "pipeline_required"


def test_non_radar_review_low_score_is_excluded(tmp_path):
    """Non-radar review with low max_impact_score is excluded."""
    factsheet_index = _build_factsheet_index(tmp_path)
    watch = _make_watch(source="news_impacts", next_action="review", max_impact_score=30)
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is None


def test_non_radar_review_high_score_is_included(tmp_path):
    """Non-radar review with high max_impact_score is included as review."""
    factsheet_index = _build_factsheet_index(tmp_path)
    watch = _make_watch(source="news_impacts", next_action="review", max_impact_score=70)
    item = _news_impact_watch_item(watch, factsheet_index=factsheet_index)
    assert item is not None
    assert item["type"] == "review"
