from insights.news_sources.schema import (
    make_news_source_item_id,
    normalize_news_source_item,
    validate_news_source_item,
)


def _valid_raw():
    return {
        "source": "local_reports",
        "source_type": "news",
        "date": "2026-05-06",
        "title": "Sample title",
        "code": "000001",
        "name": "SampleCo",
        "category": "company",
    }


def test_valid_item_passes_validation():
    item = normalize_news_source_item(_valid_raw())

    ok, errors = validate_news_source_item(item)

    assert ok is True
    assert errors == []


def test_missing_title_returns_validation_error():
    item = normalize_news_source_item({**_valid_raw(), "title": ""})

    ok, errors = validate_news_source_item(item)

    assert ok is False
    assert any("title" in error for error in errors)


def test_unknown_source_returns_validation_error():
    item = normalize_news_source_item({**_valid_raw(), "source": "unknown"})

    ok, errors = validate_news_source_item(item)

    assert ok is False
    assert any("source" in error for error in errors)


def test_unknown_source_type_returns_validation_error():
    item = normalize_news_source_item({**_valid_raw(), "source_type": "unknown"})

    ok, errors = validate_news_source_item(item)

    assert ok is False
    assert any("source_type" in error for error in errors)


def test_make_news_source_item_id_is_stable():
    raw = _valid_raw()

    assert make_news_source_item_id(raw) == make_news_source_item_id(raw)


def test_normalize_news_source_item_fills_required_keys():
    item = normalize_news_source_item({"source": "manual", "source_type": "manual", "title": "Manual"})

    for key in [
        "id",
        "source",
        "source_type",
        "date",
        "title",
        "code",
        "name",
        "url",
        "summary",
        "category",
        "themes",
        "raw_text",
        "verified",
        "metadata",
    ]:
        assert key in item

