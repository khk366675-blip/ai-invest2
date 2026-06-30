import json


def _patch_collector_paths(tmp_path, monkeypatch):
    import insights.news_sources.collector as collector

    paths = {
        "items": tmp_path / "news_source_items.json",
        "status": tmp_path / "news_source_status.json",
    }
    monkeypatch.setattr(collector, "NEWS_SOURCE_ITEMS_JSON_PATH", paths["items"])
    monkeypatch.setattr(collector, "NEWS_SOURCE_STATUS_JSON_PATH", paths["status"])
    return collector, paths


def test_collect_news_source_items_returns_required_keys(tmp_path):
    from insights.news_sources.collector import collect_news_source_items

    result = collect_news_source_items(enabled_sources=["local_reports"])

    assert {"generated_at", "sources", "items", "warnings"} <= set(result)


def test_write_news_source_items_creates_json_files(tmp_path, monkeypatch):
    collector, paths = _patch_collector_paths(tmp_path, monkeypatch)
    result = {
        "generated_at": "2026-05-06T00:00:00",
        "sources": {},
        "items": [],
        "warnings": [],
    }

    out = collector.write_news_source_items(result)

    assert out["items"] == []
    assert paths["items"].exists()
    assert paths["status"].exists()


def test_load_news_source_items_reads_existing_file(tmp_path, monkeypatch):
    collector, paths = _patch_collector_paths(tmp_path, monkeypatch)
    paths["items"].write_text(
        json.dumps({"generated_at": "x", "sources": {}, "items": [{"id": "1"}], "warnings": []}),
        encoding="utf-8",
    )

    result = collector.load_news_source_items()

    assert result["items"][0]["id"] == "1"


def test_load_news_source_items_missing_file_does_not_crash(tmp_path, monkeypatch):
    collector, _ = _patch_collector_paths(tmp_path, monkeypatch)
    monkeypatch.setattr(
        collector,
        "fetch_all_news_sources",
        lambda enabled_sources=None, **kwargs: {"generated_at": "x", "sources": {}, "items": [], "warnings": []},
    )

    result = collector.load_news_source_items()

    assert {"generated_at", "sources", "items", "warnings"} <= set(result)


def test_collector_does_not_require_real_data_dir(tmp_path, monkeypatch):
    collector, paths = _patch_collector_paths(tmp_path, monkeypatch)

    collector.write_news_source_items({
        "generated_at": "2026-05-06T00:00:00",
        "sources": {"local_reports": {"status": "empty", "item_count": 0, "warnings": []}},
        "items": [],
        "warnings": [],
    })

    assert paths["items"].parent == tmp_path
