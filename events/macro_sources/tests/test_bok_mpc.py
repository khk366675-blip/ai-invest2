import json
from datetime import datetime, timedelta

from events.macro_sources import registry
from events.macro_sources import bok_mpc


SAMPLE_HTML = """
<html>
  <body>
    <h3>2026년</h3>
    <table>
      <tr><td>2026.6.15</td><td>결정문</td></tr>
      <tr><td>2026-07-16</td><td>결정문</td></tr>
      <tr><td>2026년 8월 20일</td><td>결정문</td></tr>
      <tr><td>09월 24일(목)</td><td>결정문</td></tr>
    </table>
  </body>
</html>
"""


def _patch_cache(tmp_path, monkeypatch):
    path = tmp_path / "bok_mpc.json"
    monkeypatch.setattr(bok_mpc, "BOK_MPC_CACHE_PATH", path)
    return path


def _cache_payload(fetched_at: str):
    event = {
        "id": "macro_cached",
        "date": "2026-06-15",
        "title": "한국은행 금통위",
        "category": "macro",
        "importance": "high",
        "source": "bok_mpc",
        "region": "KR",
        "related_themes": ["금리"],
        "note": "cached",
        "url": "https://www.bok.or.kr/",
        "raw_id": "cached",
        "verified": True,
    }
    return {
        "fetched_at": fetched_at,
        "source": "bok_mpc",
        "url": "https://www.bok.or.kr/",
        "events": [event],
        "warnings": [],
    }


def test_sample_html_parses_bok_mpc_events(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", lambda url: SAMPLE_HTML)

    result = bok_mpc.fetch_bok_mpc_events(force_refresh=True)

    dates = {event["date"] for event in result["events"]}
    assert result["status"] == "ok"
    assert {"2026-06-15", "2026-07-16", "2026-08-20", "2026-09-24"} <= dates


def test_event_fields_are_official_bok_shape(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", lambda url: SAMPLE_HTML)

    result = bok_mpc.fetch_bok_mpc_events(force_refresh=True)
    event = result["events"][0]

    assert event["source"] == "bok_mpc"
    assert event["region"] == "KR"
    assert event["verified"] is True
    assert event["title"] == "한국은행 금통위"


def test_fresh_cache_returns_without_network(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    path.write_text(
        json.dumps(_cache_payload(datetime.now().isoformat(timespec="seconds")), ensure_ascii=False),
        encoding="utf-8",
    )

    def fail_if_called(url):
        raise AssertionError("network should not be called")

    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", fail_if_called)

    result = bok_mpc.fetch_bok_mpc_events()

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached"


def test_fetch_failure_uses_stale_cache(tmp_path, monkeypatch):
    path = _patch_cache(tmp_path, monkeypatch)
    old = (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")
    path.write_text(json.dumps(_cache_payload(old), ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = bok_mpc.fetch_bok_mpc_events(force_refresh=True)

    assert result["status"] == "cached"
    assert result["events"][0]["id"] == "macro_cached"
    assert any("stale" in warning.lower() for warning in result["warnings"])


def test_fetch_failure_without_cache_returns_error(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", lambda url: (_ for _ in ()).throw(RuntimeError("blocked")))

    result = bok_mpc.fetch_bok_mpc_events(force_refresh=True)

    assert result["status"] == "error"
    assert result["events"] == []
    assert result["warnings"]


def test_validation_failure_event_is_excluded(tmp_path, monkeypatch):
    _patch_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(bok_mpc, "_fetch_bok_page", lambda url: "<html></html>")
    monkeypatch.setattr(
        bok_mpc,
        "_parse_bok_mpc_events",
        lambda html, url: [{"date": "", "title": "", "source": "bok_mpc", "region": "KR"}],
    )

    result = bok_mpc.fetch_bok_mpc_events(force_refresh=True)

    assert result["status"] == "empty"
    assert result["events"] == []
    assert any("validation failed" in warning for warning in result["warnings"])


def test_registry_includes_bok_mpc_events(monkeypatch):
    event = {
        "date": "2026-06-15",
        "title": "한국은행 금통위",
        "category": "macro",
        "importance": "high",
        "source": "bok_mpc",
        "region": "KR",
        "related_themes": ["금리"],
        "verified": True,
    }
    monkeypatch.setitem(
        registry.FETCHERS,
        "bok_mpc",
        lambda: {"source": "bok_mpc", "events": [event], "status": "ok", "warnings": []},
    )

    result = registry.fetch_all_macro_sources(["bok_mpc"])

    assert result["sources"]["bok_mpc"]["status"] == "ok"
    assert len(result["events"]) == 1
    assert result["events"][0]["source"] == "bok_mpc"

