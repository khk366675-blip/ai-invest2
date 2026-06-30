from events.macro_sources import registry


def _stub_bok_ok():
    return {
        "source": "bok_mpc",
        "events": [],
        "status": "ok",
        "warnings": [],
    }


def _stub_fed_ok():
    return {
        "source": "fed_fomc",
        "events": [],
        "status": "ok",
        "warnings": [],
    }


def _stub_bls_ok():
    return {
        "source": "bls_cpi",
        "events": [],
        "status": "ok",
        "warnings": [],
    }


def test_list_macro_sources_contains_initial_sources():
    sources = registry.list_macro_sources()

    assert "bls_cpi" in sources
    assert "fed_fomc" in sources
    assert "bok_mpc" in sources


def test_fetch_all_macro_sources_returns_without_external_calls(monkeypatch):
    monkeypatch.setitem(registry.FETCHERS, "bls_cpi", _stub_bls_ok)
    monkeypatch.setitem(registry.FETCHERS, "bok_mpc", _stub_bok_ok)
    monkeypatch.setitem(registry.FETCHERS, "fed_fomc", _stub_fed_ok)

    result = registry.fetch_all_macro_sources()

    assert {"generated_at", "sources", "events", "warnings"} <= set(result)
    assert result["events"] == []


def test_fetch_all_macro_sources_stub_statuses_not_implemented(monkeypatch):
    monkeypatch.setitem(registry.FETCHERS, "bls_cpi", _stub_bls_ok)
    monkeypatch.setitem(registry.FETCHERS, "bok_mpc", _stub_bok_ok)
    monkeypatch.setitem(registry.FETCHERS, "fed_fomc", _stub_fed_ok)

    result = registry.fetch_all_macro_sources()

    assert result["sources"]["bls_cpi"]["status"] in {"ok", "cached", "empty", "error"}
    assert result["sources"]["fed_fomc"]["status"] in {"ok", "cached", "empty", "error"}
    assert result["sources"]["bok_mpc"]["status"] in {"ok", "cached", "empty", "error"}


def test_unknown_enabled_source_becomes_warning():
    result = registry.fetch_all_macro_sources(["bls_cpi", "unknown"])

    assert "bls_cpi" in result["sources"]
    assert "unknown" not in result["sources"]
    assert any("Unknown macro source" in warning for warning in result["warnings"])


def test_one_fetcher_failure_does_not_fail_all(monkeypatch):
    def broken_fetcher():
        raise RuntimeError("boom")

    monkeypatch.setitem(registry.FETCHERS, "bls_cpi", broken_fetcher)
    monkeypatch.setitem(registry.FETCHERS, "fed_fomc", _stub_fed_ok)

    result = registry.fetch_all_macro_sources(["bls_cpi", "fed_fomc"])

    assert result["sources"]["bls_cpi"]["status"] == "error"
    assert result["sources"]["fed_fomc"]["status"] == "ok"
    assert any("boom" in warning for warning in result["warnings"])
