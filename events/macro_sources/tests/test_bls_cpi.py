import json
from datetime import datetime, timedelta

from events.macro_sources import bls_cpi
from events.macro_sources import registry


SAMPLE_HTML = """
<html>
  <body>
    <table>
      <tr>
        <td>Consumer Price Index</td>
        <td>Tuesday, January 13, 2026</td>
        <td>08:30 AM</td>
      </tr>
      <tr>
        <td>CPI</td>
        <td>Jan 14, 2026</td>
        <td>08:30 AM</td>
      </tr>
      <tr>
        <td>Producer Price Index</td>
        <td>January 15, 2026</td>
        <td>08:30 AM</td>
      </tr>
      <tr>
        <td>Consumer Price Index Archived</td>
        <td>January 16, 2026</td>
      </tr>
    </table>
  </body>
</html>
"""


def _patch_cache(tmp_path, monkeypatch):
    path = tmp_path / "bls_cpi.json"
    monkeypatch.setattr(bls_cpi, "BLS_CPI_CACHE_PATH", path)
    return path


def _cache_payload(fetched_at: str):
    event = {
        "id": "macro_cached_bls",
        "date": "2026-01-13",
        "title": "미국 CPI 발표",
        "category": "macro",
        "importance": "high",
        "source": "bls_cpi",
        "region": "US",
        "related_themes": ["물가"],
        "note": "cached",
        "url": bls_cpi.BLS_CPI_URL,
        "raw_id": "cached",
        "verified": True,
    }
    return {
        "fetched_at": fetched_at,
        "source": "bls_cpi",
        "url": bls_cpi.BLS_CPI_URL,
        "events": [event],
        "warnings": [],
    }


def test_sample_html_parses_long_date(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(bls_cpi, "_is_in_window", lambda date_text: True)

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    dates = {event["date"] for event in result["events"]}
    assert result["status"] == "ok"
    assert "2026-01-13" in dates


def test_sample_html_parses_short_month_date(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(bls_cpi, "_is_in_window", lambda date_text: True)

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    assert any(event["date"] == "2026-01-14" for event in result["events"])


def test_non_cpi_release_is_excluded(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(bls_cpi, "_is_in_window", lambda date_text: True)

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    assert all(event["date"] != "2026-01-15" for event in result["events"])
    assert all(event["date"] != "2026-01-16" for event in result["events"])


def test_event_fields_are_official_bls_shape(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: SAMPLE_HTML)
    monkeypatch.setattr(bls_cpi, "_is_in_window", lambda date_text: True)

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)
    event = result["events"][0]

    assert event["source"] == "bls_cpi"
    assert event["region"] == "US"
    assert event["verified"] is True
    assert event["title"] == "미국 CPI 발표"


def test_fresh_cache_returns_without_network(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    path.write_text(
        json.dumps(_cache_payload(datetime.now().isoformat(timespec="seconds")), ensure_ascii=False),
        encoding="utf-8",
    )

    def fail_if_called(url):
        raise AssertionError("network should not be called")

    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", fail_if_called)

    result = bls_cpi.fetch_bls_cpi_events()

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached_bls"


def test_fetch_failure_uses_stale_cache(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    old = (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")
    path.write_text(json.dumps(_cache_payload(old), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached_bls"
    assert any("stale" in warning.lower() for warning in result["warnings"])


def test_fetch_failure_without_cache_returns_error(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    assert result["status"] == "error"
    assert result["events"] == []
    assert result["warnings"]


def test_validation_failure_event_is_excluded(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bls_cpi, "_fetch_bls_page", lambda url: "<html></html>")
    monkeypatch.setattr(
        bls_cpi,
        "_parse_bls_cpi_events",
        lambda html, url: [{"date": "", "title": "", "source": "bls_cpi", "region": "US"}],
    )

    result = bls_cpi.fetch_bls_cpi_events(force_refresh=True)

    assert result["status"] == "empty"
    assert result["events"] == []
    assert any("validation failed" in warning for warning in result["warnings"])


def test_registry_includes_bls_cpi_events(monkeypatch):
    event = {
        "date": "2026-01-13",
        "title": "미국 CPI 발표",
        "category": "macro",
        "importance": "high",
        "source": "bls_cpi",
        "region": "US",
        "related_themes": ["물가"],
        "verified": True,
    }
    monkeypatch.setitem(
        registry.FETCHERS,
        "bls_cpi",
        lambda: {"source": "bls_cpi", "events": [event], "status": "ok", "warnings": []},
    )

    result = registry.fetch_all_macro_sources(["bls_cpi"])

    assert result["sources"]["bls_cpi"]["status"] == "ok"
    assert len(result["events"]) == 1
    assert result["events"][0]["source"] == "bls_cpi"

