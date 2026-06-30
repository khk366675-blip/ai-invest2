from events.macro_sources.merge import dedupe_macro_events, merge_manual_and_auto_events


def test_dedupe_macro_events_removes_same_id():
    events = [
        {"id": "macro_1", "date": "2026-05-13", "title": "CPI"},
        {"id": "macro_1", "date": "2026-05-13", "title": "CPI duplicate"},
    ]

    result = dedupe_macro_events(events)

    assert len(result) == 1
    assert result[0]["title"] == "CPI"


def test_merge_manual_and_auto_events_prefers_manual():
    manual = [{"id": "macro_1", "date": "2026-05-13", "title": "Manual CPI"}]
    auto = [{"id": "macro_1", "date": "2026-05-13", "title": "Auto CPI"}]

    result = merge_manual_and_auto_events(manual, auto)

    assert len(result) == 1
    assert result[0]["title"] == "Manual CPI"


def test_merge_manual_and_auto_events_sorts_by_date():
    manual = [{"id": "macro_2", "date": "2026-06-17", "title": "FOMC"}]
    auto = [{"id": "macro_1", "date": "2026-05-13", "title": "CPI"}]

    result = merge_manual_and_auto_events(manual, auto)

    assert [event["id"] for event in result] == ["macro_1", "macro_2"]


def test_empty_lists_are_valid():
    assert dedupe_macro_events([]) == []
    assert merge_manual_and_auto_events([], []) == []

