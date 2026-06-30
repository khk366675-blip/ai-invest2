from events.macro_sources.schema import (
    make_event_id,
    normalize_macro_event,
    validate_macro_event,
)


def _valid_event():
    return {
        "date": "2026-05-13",
        "title": "US CPI Release",
        "category": "macro",
        "importance": "high",
        "source": "bls_cpi",
        "region": "US",
        "related_themes": ["inflation", "rates"],
        "note": "official schedule",
        "url": "https://example.invalid/cpi",
        "raw_id": "cpi-2026-05",
        "verified": True,
    }


def test_valid_macro_event_passes_validation():
    ok, errors = validate_macro_event(_valid_event())

    assert ok is True
    assert errors == []


def test_missing_date_returns_validation_error():
    event = _valid_event()
    event["date"] = ""

    ok, errors = validate_macro_event(event)

    assert ok is False
    assert any("date" in error for error in errors)


def test_unknown_source_returns_validation_error():
    event = _valid_event()
    event["source"] = "unknown_source"

    ok, errors = validate_macro_event(event)

    assert ok is False
    assert any("source" in error for error in errors)


def test_make_event_id_is_stable_for_same_input():
    event = _valid_event()

    assert make_event_id(event) == make_event_id(dict(event))


def test_normalize_macro_event_fills_required_keys():
    result = normalize_macro_event({
        "date": "2026-05-13",
        "title": "US CPI Release",
        "source": "bls_cpi",
        "region": "us",
    })

    assert result["category"] == "macro"
    assert result["importance"] == "medium"
    assert result["region"] == "US"
    assert result["related_themes"] == []
    assert result["verified"] is False
    assert result["id"].startswith("macro_")

