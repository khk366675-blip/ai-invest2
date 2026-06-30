def test_list_news_sources_contains_initial_sources():
    from insights.news_sources.registry import list_news_sources

    sources = list_news_sources()

    assert {"local_reports", "dart_filings", "naver_news", "google_news"} <= set(sources)


def test_fetch_all_news_sources_returns_without_external_calls(tmp_path):
    from insights.news_sources.registry import fetch_all_news_sources

    result = fetch_all_news_sources(enabled_sources=["local_reports"], reports_path=tmp_path)

    assert {"generated_at", "sources", "items", "warnings"} <= set(result)
    assert result["sources"]["local_reports"]["status"] == "empty"


def test_dart_source_is_registered_and_google_stays_stub(monkeypatch):
    """naver_news is now a real source; google_news remains not_implemented."""
    import insights.news_sources.registry as registry

    monkeypatch.setitem(
        registry.FETCHERS,
        "dart_filings",
        lambda **kwargs: {"source": "dart_filings", "items": [], "status": "empty", "warnings": [], "generated_at": "x"},
    )
    monkeypatch.setitem(
        registry.FETCHERS,
        "naver_news",
        lambda **kwargs: {"source": "naver_news", "items": [], "status": "missing_key", "warnings": [], "generated_at": "x"},
    )
    result = registry.fetch_all_news_sources(enabled_sources=["dart_filings", "naver_news", "google_news"])

    assert result["sources"]["dart_filings"]["status"] in {"ok", "cached", "partial", "empty", "error"}
    assert result["sources"]["naver_news"]["status"] in {
        "ok", "cached", "partial", "empty", "missing_key", "error"
    }
    assert result["sources"]["google_news"]["status"] == "not_implemented"


def test_unknown_enabled_source_becomes_warning():
    from insights.news_sources.registry import fetch_all_news_sources

    result = fetch_all_news_sources(enabled_sources=["unknown_source"])

    assert any("Unknown news source" in warning for warning in result["warnings"])


def test_one_fetcher_failure_does_not_fail_all(monkeypatch):
    import insights.news_sources.registry as registry

    def broken_fetcher(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setitem(registry.FETCHERS, "local_reports", broken_fetcher)

    monkeypatch.setitem(
        registry.FETCHERS,
        "dart_filings",
        lambda **kwargs: {"source": "dart_filings", "items": [], "status": "empty", "warnings": [], "generated_at": "x"},
    )

    result = registry.fetch_all_news_sources(enabled_sources=["local_reports", "dart_filings"])

    assert result["sources"]["local_reports"]["status"] == "error"
    assert result["sources"]["dart_filings"]["status"] == "empty"
