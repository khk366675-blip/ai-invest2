import json


def _patch_paths(tmp_path, monkeypatch):
    import insights.action_queue as aq
    import insights.action_queue_state as state

    paths = {
        "registry": tmp_path / "candidate_registry.csv",
        "positions": tmp_path / "portfolio_positions.csv",
        "events": tmp_path / "upcoming_events.json",
        "snapshot": tmp_path / "market_snapshot.json",
        "news_impacts": tmp_path / "news_impacts.json",
        "factsheets": tmp_path / "01_Factsheets",
        "notes": tmp_path / "03_Portfolio" / "notes",
        "json": tmp_path / "action_queue.json",
        "md": tmp_path / "action_queue.md",
        "state": tmp_path / "action_queue_state.json",
    }
    monkeypatch.setattr(aq, "CANDIDATE_REGISTRY_CSV", paths["registry"])
    monkeypatch.setattr(aq, "PORTFOLIO_POSITIONS_PATH", paths["positions"])
    monkeypatch.setattr(aq, "UPCOMING_EVENTS_JSON_PATH", paths["events"])
    monkeypatch.setattr(aq, "MARKET_SNAPSHOT_JSON_PATH", paths["snapshot"])
    monkeypatch.setattr(aq, "NEWS_IMPACTS_JSON_PATH", paths["news_impacts"])
    monkeypatch.setattr(aq, "FACTSHEETS_PATH", paths["factsheets"])
    monkeypatch.setattr(aq, "PORTFOLIO_NOTES_PATH", paths["notes"])
    monkeypatch.setattr(aq, "ACTION_QUEUE_JSON_PATH", paths["json"])
    monkeypatch.setattr(aq, "ACTION_QUEUE_MD_PATH", paths["md"])
    monkeypatch.setattr(state, "ACTION_QUEUE_STATE_PATH", paths["state"])
    return aq, paths


def _write_news_impacts(path, watch_items):
    path.write_text(
        json.dumps(
            {
                "generated_at": "2026-05-06T00:00:00",
                "version": "0.1",
                "mode": "schema_only",
                "what_to_watch": watch_items,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _watch_item(**overrides):
    item = {
        "code": "002780",
        "name": "RadarPipeline",
        "status": "pipeline_required",
        "source": "radar_outputs",
        "action": "",
        "conviction": "",
        "quality_score": None,
        "investment_score": None,
        "risk_score": None,
        "current_weight_pct": None,
        "theme": "",
        "reason": "Radar_F 후보 / pipeline 검토 필요",
        "next_action": "pipeline_required",
        "warnings": [],
    }
    item.update(overrides)
    return item


def test_missing_news_impacts_does_not_fail(tmp_path, monkeypatch):
    aq, _ = _patch_paths(tmp_path, monkeypatch)

    result = aq.build_action_queue()

    assert result["source_status"]["news_impacts"] == "missing"
    assert result["summary"]["total_items"] == 0


def test_news_impacts_pipeline_required_becomes_queue_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item()])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "002780")
    assert item["type"] == "pipeline_required"
    assert item["priority"] == "high"
    assert item["action_hint"] == "pipeline_required"
    assert item["source"] == "news_impacts"
    assert result["source_status"]["news_impacts"] == "ok"


def test_missing_factsheets_path_keeps_pipeline_required(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000020", name="MissingPath")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000020")
    assert item["type"] == "pipeline_required"
    assert item["metadata"]["pipeline_status"] == "missing_path"


def test_existing_legacy_factsheet_by_code_converts_pipeline_to_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    factsheet = paths["factsheets"] / "000021_CodeMatched.md"
    factsheet.write_text("# Code matched factsheet\n", encoding="utf-8")
    filing = {
        "title": "Contract filing",
        "date": "2026-05-06",
        "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123",
    }
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000021", name="CodeMatched", related_filings=[filing])],
    )

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000021")
    assert item["type"] == "ai_enrichment_available"
    assert item["priority"] == "low"
    assert item["action_hint"] == "ai_enrichment"
    assert item["metadata"]["factsheet_type"] == "basic"
    assert item["related_filings"] == [filing]
    assert "AI 보강" in item["reason"]


def test_existing_legacy_factsheet_by_name_converts_pipeline_to_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    factsheet = paths["factsheets"] / "NameMatched.md"
    factsheet.write_text("# Name matched factsheet\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000022", name="NameMatched")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000022")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"
    assert item["metadata"]["factsheet_type"] == "basic"


def test_existing_legacy_factsheet_by_content_converts_pipeline_to_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    factsheet = paths["factsheets"] / "unmatched_filename.md"
    factsheet.write_text("---\ncode: '000023'\nname: ContentMatched\n---\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000023", name="ContentMatched")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000023")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"
    assert item["metadata"]["factsheet_type"] == "basic"


def test_factsheet_with_debate_note_by_code_still_surfaces_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    paths["notes"].mkdir(parents=True)
    (paths["factsheets"] / "000025_DebatedByCode.md").write_text("# Factsheet\n", encoding="utf-8")
    (paths["notes"] / "000025_debate_result.md").write_text("# Debate note\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000025", name="DebatedByCode")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000025")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"


def test_factsheet_with_debate_note_by_name_still_surfaces_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    paths["notes"].mkdir(parents=True)
    (paths["factsheets"] / "000026_DebatedByName.md").write_text("# Factsheet\n", encoding="utf-8")
    (paths["notes"] / "DebatedByName.md").write_text("# Debate note\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000026", name="DebatedByName")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000026")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"


def test_factsheet_with_debate_note_by_content_still_surfaces_ai_enrichment(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    paths["notes"].mkdir(parents=True)
    (paths["factsheets"] / "000027_DebatedByContent.md").write_text("# Factsheet\n", encoding="utf-8")
    (paths["notes"] / "unmatched_note.md").write_text("code: 000027\nname: DebatedByContent\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000027", name="DebatedByContent")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000027")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"


def test_missing_notes_path_keeps_factsheet_review_flow(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "000028_MissingNotesPath.md").write_text("# Factsheet\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000028", name="MissingNotesPath")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000028")
    assert item["type"] == "ai_enrichment_available"
    assert item["action_hint"] == "ai_enrichment"


def test_debate_exists_does_not_suppress_risk_check_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    paths["notes"].mkdir(parents=True)
    (paths["factsheets"] / "000029_RiskDebated.md").write_text("# Factsheet\n", encoding="utf-8")
    (paths["notes"] / "000029_debate_result.md").write_text("# Debate note\n", encoding="utf-8")
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000029", name="RiskDebated", status="portfolio_holding", next_action="risk_check")],
    )

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000029")
    assert item["type"] == "risk_check"
    assert item["action_hint"] == "risk_check"


def test_no_matching_factsheet_keeps_pipeline_required(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "999999_Other.md").write_text("# Other factsheet\n", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000024", name="NoFactsheet")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000024")
    assert item["type"] == "pipeline_required"
    assert item["metadata"]["pipeline_status"] == "not_found"


def test_basic_factsheet_creates_ai_enrichment_available(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "000030_BasicFactsheet.md").write_text("""---
종목코드: "000030"
종목명: "BasicFactsheet"
factsheet_type: basic
data_source_hash: basic123
ai_enrichment_used: false
---

# BasicFactsheet
""", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000030", name="BasicFactsheet")])

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000030")
    assert item["type"] == "ai_enrichment_available"
    assert item["priority"] == "low"
    assert item["action_hint"] == "ai_enrichment"
    assert item["metadata"]["factsheet_type"] == "basic"


def test_data_required_watch_with_basic_factsheet_becomes_ai_enrichment_available(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "071200_InfiniteHealthcare.md").write_text("""---
종목코드: "071200"
종목명: "인피니트헬스케어"
factsheet_type: basic
data_source_hash: basic123
---

# 인피니트헬스케어
""", encoding="utf-8")
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="071200", name="인피니트헬스케어", status="data_required", next_action="")],
    )

    result = aq.build_action_queue()

    assert not any(item["type"] == "data_required" for item in result["items"])
    item = next(item for item in result["items"] if item["code"] == "071200")
    assert item["type"] == "ai_enrichment_available"
    assert item["priority"] == "low"
    assert item["action_hint"] == "ai_enrichment"


def test_data_required_watch_without_factsheet_becomes_pipeline_required(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000034", name="NoFactsheetDataRequired", status="data_required", next_action="")],
    )

    result = aq.build_action_queue()

    assert not any(item["type"] == "data_required" for item in result["items"])
    item = next(item for item in result["items"] if item["code"] == "000034")
    assert item["type"] == "pipeline_required"
    assert item["action_hint"] == "pipeline_required"


def test_flat_enriched_factsheet_excludes_ai_enrichment_available(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "000031_EnrichedFactsheet.md").write_text("""---
종목코드: "000031"
종목명: "EnrichedFactsheet"
factsheet_type: enriched
data_source_hash: same123
ai_enrichment_used: true
ai_enrichment_model: claude-haiku-4-5-20251001
ai_enrichment_generated_at: 2026-05-10T09:00:00
ai_enrichment_source_hash: same123
---

# EnrichedFactsheet
""", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000031", name="EnrichedFactsheet")])

    result = aq.build_action_queue()

    assert not any(item.get("code") == "000031" for item in result["items"])


def test_loaded_stale_ai_enrichment_item_is_hidden_when_factsheet_enriched(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "000033_StaleEnriched.md").write_text("""---
종목코드: "000033"
종목명: "StaleEnriched"
factsheet_type: enriched
ai_enrichment_used: true
ai_enrichment_generated_at: 2026-05-10T09:00:00
---

# StaleEnriched
""", encoding="utf-8")
    paths["json"].write_text(json.dumps({
        "generated_at": "2026-05-10T00:00:00",
        "items": [{
            "id": "aq_stale",
            "type": "ai_enrichment_available",
            "priority": "low",
            "status": "open",
            "source": "news_impacts",
            "code": "000033",
            "name": "StaleEnriched",
            "title": "StaleEnriched AI 보강 가능",
            "reason": "",
            "action_hint": "ai_enrichment",
            "related_filings": [],
            "metadata": {"factsheet_type": "basic"},
        }],
        "summary": {"total_items": 1, "ai_enrichment_available_count": 1},
        "warnings": [],
        "source_status": {},
    }, ensure_ascii=False), encoding="utf-8")

    result = aq.load_action_queue()

    assert result["items"] == []
    assert result["summary"]["ai_enrichment_available_count"] == 0


def test_generated_at_metadata_excludes_ai_enrichment_available(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["factsheets"].mkdir()
    (paths["factsheets"] / "000032_GeneratedOnly.md").write_text("""---
종목코드: "000032"
종목명: "GeneratedOnly"
factsheet_type: basic
ai_enrichment_generated_at: 2026-05-10T09:00:00
---

# GeneratedOnly
""", encoding="utf-8")
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000032", name="GeneratedOnly")])

    result = aq.build_action_queue()

    assert not any(item.get("code") == "000032" for item in result["items"])


def test_news_impacts_data_required_becomes_queue_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(status="data_required", next_action="data_required", name="DataNeeded")],
    )

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["name"] == "DataNeeded")
    assert item["type"] == "data_required"
    assert item["priority"] == "high"
    assert item["action_hint"] == "pipeline_required"


def test_news_impacts_risk_check_becomes_queue_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000001", name="RiskWatch", status="portfolio_holding", next_action="risk_check")],
    )

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000001")
    assert item["type"] == "risk_check"
    assert item["priority"] == "high"
    assert item["action_hint"] == "risk_check"


def test_news_impacts_review_without_factsheet_becomes_pipeline_required(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000002", name="ReviewWatch", status="radar_candidate", next_action="review", max_impact_score=65)],
    )

    result = aq.build_action_queue()

    item = next(item for item in result["items"] if item["code"] == "000002")
    assert item["type"] == "pipeline_required"
    assert item["priority"] == "high"
    assert "분석 자료 생성 필요" in item["title"]


def test_news_impacts_low_impact_radar_without_factsheet_is_not_skipped(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [_watch_item(code="000102", name="LowReview", status="radar_candidate", next_action="review", max_impact_score=30)],
    )

    result = aq.build_action_queue()

    # Radar candidates without factsheets must always surface, regardless of impact score.
    item = next(item for item in result["items"] if item["code"] == "000102")
    assert item["type"] == "pipeline_required"


def test_news_impacts_none_next_action_is_skipped(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [
            _watch_item(code="000003", name="SkipNone", status="radar_candidate", next_action="none"),
            _watch_item(code="000004", name="SkipBlank", status="unknown", next_action=""),
        ],
    )

    result = aq.build_action_queue()

    assert result["items"] == []


def test_news_impacts_duplicates_are_removed(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(
        paths["news_impacts"],
        [
            _watch_item(code="000005", name="DupWatch"),
            _watch_item(code="000005", name="DupWatch", reason="second reason"),
        ],
    )

    result = aq.build_action_queue()

    items = [item for item in result["items"] if item["code"] == "000005" and item["type"] == "pipeline_required"]
    assert len(items) == 1
    assert "second reason" in items[0]["reason"]


def test_news_impacts_item_id_is_stable(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000006", name="StableWatch")])

    first = aq.build_action_queue()
    second = aq.build_action_queue()

    assert first["items"][0]["id"] == second["items"][0]["id"]


def test_news_impacts_related_filings_are_copied_to_queue_item(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    filing = {
        "title": "Single sales contract",
        "date": "2026-05-06",
        "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123",
        "impact_score": 65,
        "direction": "bullish",
        "action_hint": "review",
    }
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000009", name="LinkedFiling", related_filings=[filing])])

    result = aq.build_action_queue()
    item = next(item for item in result["items"] if item["code"] == "000009")

    assert item["related_filings"] == [filing]
    assert item["metadata"]["related_filings"] == [filing]


def test_related_filings_do_not_change_item_id(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    base = _watch_item(code="000010", name="StableWithFiling")
    _write_news_impacts(paths["news_impacts"], [base])
    first = aq.build_action_queue()

    with_filing = dict(base)
    with_filing["related_filings"] = [{
        "title": "Updated filing",
        "date": "2026-05-06",
        "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260506000123",
    }]
    _write_news_impacts(paths["news_impacts"], [with_filing])
    second = aq.build_action_queue()

    assert first["items"][0]["id"] == second["items"][0]["id"]


def test_reason_change_does_not_change_item_id(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    base = _watch_item(code="000011", name="StableReason", reason="first reason")
    _write_news_impacts(paths["news_impacts"], [base])
    first = aq.build_action_queue()

    changed = dict(base)
    changed["reason"] = "changed reason with newer filing summary"
    _write_news_impacts(paths["news_impacts"], [changed])
    second = aq.build_action_queue()

    assert first["items"][0]["id"] == second["items"][0]["id"]
    assert second["items"][0]["reason"] == "changed reason with newer filing summary"


def test_news_impacts_item_keeps_done_state(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000007", name="StateWatch")])
    initial = aq.build_action_queue()
    item_id = initial["items"][0]["id"]
    paths["state"].write_text(
        json.dumps(
            {
                "updated_at": "2026-05-06T00:00:00",
                "items": {
                    item_id: {
                        "status": "done",
                        "user_note": "checked",
                        "snoozed_until": None,
                        "updated_at": "2026-05-06T01:00:00",
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    assert result["items"][0]["status"] == "done"
    assert result["items"][0]["user_note"] == "checked"
    assert result["summary"]["done_count"] == 1


def test_news_impacts_item_keeps_snoozed_state_after_rebuild(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000012", name="SnoozedWatch")])
    initial = aq.build_action_queue()
    item_id = initial["items"][0]["id"]
    paths["state"].write_text(
        json.dumps(
            {
                "updated_at": "2026-05-06T00:00:00",
                "items": {
                    item_id: {
                        "status": "snoozed",
                        "user_note": "check after earnings",
                        "snoozed_until": "2026-05-20",
                        "updated_at": "2026-05-06T01:00:00",
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    item = result["items"][0]
    assert item["status"] == "snoozed"
    assert item["snoozed_until"] == "2026-05-20"
    assert item["user_note"] == "check after earnings"
    assert result["summary"]["snoozed_count"] == 1
    assert result["summary"]["open_count"] == 0


def test_related_filings_change_does_not_break_state_merge(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    base = _watch_item(code="000013", name="StateWithFiling")
    _write_news_impacts(paths["news_impacts"], [base])
    initial = aq.build_action_queue()
    item_id = initial["items"][0]["id"]
    paths["state"].write_text(
        json.dumps(
            {
                "items": {
                    item_id: {
                        "status": "done",
                        "user_note": "already reviewed",
                        "snoozed_until": None,
                        "updated_at": "2026-05-06T01:00:00",
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    changed = dict(base)
    changed["related_filings"] = [
        {
            "title": "New filing title",
            "date": "2026-05-07",
            "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260507000123",
        }
    ]
    _write_news_impacts(paths["news_impacts"], [changed])
    result = aq.build_action_queue()

    item = result["items"][0]
    assert item["id"] == item_id
    assert item["status"] == "done"
    assert item["user_note"] == "already reviewed"
    assert item["related_filings"][0]["url"].endswith("20260507000123")


def test_orphan_state_item_is_not_added_to_generated_queue(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    paths["state"].write_text(
        json.dumps(
            {
                "items": {
                    "aq_orphan": {
                        "status": "done",
                        "user_note": "old task",
                        "updated_at": "2026-05-06T01:00:00",
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = aq.build_action_queue()

    assert result["items"] == []
    assert result["summary"]["total_items"] == 0
    assert result["summary"]["done_count"] == 0


def test_news_impacts_does_not_require_stock_database(tmp_path, monkeypatch):
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    _write_news_impacts(paths["news_impacts"], [_watch_item(code="000008", name="NoDbWatch")])

    result = aq.build_action_queue()

    assert "stock_database" not in result["source_status"]
    assert any(item["code"] == "000008" for item in result["items"])


# ── C-2D: Naver weak 뉴스 → Action Queue 비유입 회귀 테스트 ─────────────────────────


def test_naver_news_only_watch_item_does_not_create_action_queue_item(tmp_path, monkeypatch):
    """C-2D: source=naver_news only, status=unknown, max_impact_score<=35 → AQ 항목 미생성.

    Naver 뉴스(medium/strong match)가 news_impacts what_to_watch에 들어오더라도
    source=naver_news only이고 max_impact_score<=35이면 action_queue에 반영되지 않는다.
    """
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    # Naver 뉴스가 통과했을 때 생성되는 watch_item 형태 (source=naver_news, max_impact_score=25)
    naver_watch_item = {
        "code": "000660",
        "name": "SK하이닉스",
        "status": "unknown",
        "source": "naver_news",
        "action": "",
        "conviction": "",
        "quality_score": None,
        "investment_score": None,
        "risk_score": None,
        "current_weight_pct": None,
        "theme": "",
        "reason": "뉴스 원문 확인 필요: SK하이닉스 반도체 관련 뉴스",
        "next_action": "review",
        "max_impact_score": 25,     # NAVER_NEWS_IMPACT_SCORE_CAP(35) 이하
        "warnings": [],
    }
    _write_news_impacts(paths["news_impacts"], [naver_watch_item])

    result = aq.build_action_queue()

    # source=naver_news only + max_impact_score=25 < 65 → _should_create_news_impact_review = False
    naver_items = [item for item in result["items"] if item.get("code") == "000660"]
    assert len(naver_items) == 0, (
        "Naver-only watch item (source=naver_news, max_impact_score<=35) "
        "should not create an action queue item"
    )


def test_weak_naver_news_does_not_add_to_queue_at_all(tmp_path, monkeypatch):
    """C-2D: weak match Naver 뉴스는 news_impacts에 impact를 만들지 않으므로 AQ에도 반영 안 됨.

    weak Naver 항목이 news_impacts.json에 없는 상태를 시뮬레이션 (gate에서 차단됨).
    news_impacts에 naver_news 관련 항목이 0개이면 AQ도 0개.
    """
    aq, paths = _patch_paths(tmp_path, monkeypatch)
    # news_impacts.json에 Naver 항목이 없음 (weak gate 통과 실패 → impact/watch 없음)
    _write_news_impacts(paths["news_impacts"], [])

    result = aq.build_action_queue()

    assert result["summary"]["total_items"] == 0, "No naver items in news_impacts → 0 AQ items"
