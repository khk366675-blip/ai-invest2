import json
from datetime import datetime, timedelta

from events.macro_sources import fed_fomc
from events.macro_sources import registry


SAMPLE_HTML = """
<html>
  <body>
    <h3>2026 FOMC Meetings</h3>
    <ul>
      <li>January 27-28</li>
      <li>Minutes: (Released February 18, 2026)</li>
      <li>March 17-18*</li>
    </ul>
    <h3>2027 FOMC Meetings</h3>
    <ul>
      <li>Jan 26-27, 2027</li>
    </ul>
  </body>
</html>
"""


def _patch_cache(tmp_path, monkeypatch):
    path = tmp_path / "fed_fomc.json"
    monkeypatch.setattr(fed_fomc, "FED_FOMC_CACHE_PATH", path)
    return path


def _cache_payload(fetched_at: str):
    event = {
        "id": "macro_cached_fed",
        "date": "2026-06-17",
        "title": "FOMC",
        "category": "macro",
        "importance": "high",
        "source": "fed_fomc",
        "region": "US",
        "related_themes": ["금리"],
        "note": "cached",
        "url": fed_fomc.FED_FOMC_URL,
        "raw_id": "cached",
        "verified": True,
    }
    return {
        "fetched_at": fetched_at,
        "source": "fed_fomc",
        "url": fed_fomc.FED_FOMC_URL,
        "events": [event],
        "warnings": [],
    }


def test_sample_html_parses_date_range_end_day(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(fed_fomc, "_is_in_window", lambda date_text: True)

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    dates = {event["date"] for event in result["events"]}
    assert result["status"] == "ok"
    assert "2026-01-28" in dates


def test_sample_html_uses_year_context(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(fed_fomc, "_is_in_window", lambda date_text: True)

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    assert any(event["date"] == "2026-03-18" for event in result["events"])


def test_released_minutes_dates_are_not_meeting_events(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(fed_fomc, "_is_in_window", lambda date_text: True)

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    assert all(event["date"] != "2026-02-18" for event in result["events"])


def test_event_fields_are_official_fed_shape(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(fed_fomc, "_is_in_window", lambda date_text: True)

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)
    event = result["events"][0]

    assert event["source"] == "fed_fomc"
    assert event["region"] == "US"
    assert event["verified"] is True
    assert event["title"] == "FOMC"


def test_fresh_cache_returns_without_network(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    path.write_text(
        json.dumps(_cache_payload(datetime.now().isoformat(timespec="seconds")), ensure_ascii=False),
        encoding="utf-8",
    )

    def fail_if_called(url):
        raise AssertionError("network should not be called")

    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", fail_if_called)

    result = fed_fomc.fetch_fed_fomc_events()

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached_fed"


def test_fetch_failure_uses_stale_cache(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    old = (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")
    path.write_text(json.dumps(_cache_payload(old), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached_fed"
    assert any("stale" in warning.lower() for warning in result["warnings"])


def test_fetch_failure_without_cache_returns_error(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    assert result["status"] == "error"
    assert result["events"] == []
    assert result["warnings"]


def test_validation_failure_event_is_excluded(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(fed_fomc, "_fetch_fed_page", lambda url: "<html></html>")
    monkeypatch.setattr(
        fed_fomc,
        "_parse_fed_fomc_events",
        lambda html, url: [{"date": "", "title": "", "source": "fed_fomc", "region": "US"}],
    )

    result = fed_fomc.fetch_fed_fomc_events(force_refresh=True)

    assert result["status"] == "empty"
    assert result["events"] == []
    assert any("validation failed" in warning for warning in result["warnings"])


def test_registry_includes_fed_fomc_events(monkeypatch):
    event = {
        "date": "2026-06-17",
        "title": "FOMC",
        "category": "macro",
        "importance": "high",
        "source": "fed_fomc",
        "region": "US",
        "related_themes": ["금리"],
        "verified": True,
    }
    monkeypatch.setitem(
        registry.FETCHERS,
        "fed_fomc",
        lambda: {"source": "fed_fomc", "events": [event], "status": "ok", "warnings": []},
    )

    result = registry.fetch_all_macro_sources(["fed_fomc"])

    assert result["sources"]["fed_fomc"]["status"] == "ok"
    assert len(result["events"]) == 1
    assert result["events"][0]["source"] == "fed_fomc"
