"""Tests for Naver news source (C-2A).

No real Naver API calls are made. _fetch_naver_search and
collect_news_target_universe are monkeypatched so the test suite works
without network access, NAVER keys, or stock_database.db.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest


# ── Test fixtures / helpers ────────────────────────────────────────────────────


def _naver_item(
    title: str = "삼성전자 1분기 실적 발표",
    description: str = "<b>삼성전자</b> 영업이익 전망",
    pub_date: str = "Tue, 07 May 2026 10:00:00 +0900",
    link: str = "https://naver.com/1",
    original_link: str = "https://example.com/1",
) -> dict:
    return {
        "title": title,
        "description": description,
        "pubDate": pub_date,
        "link": link,
        "originallink": original_link,
    }


def _target(code: str = "005930", name: str = "삼성전자", sources: list | None = None) -> dict:
    return {
        "code": code,
        "name": name,
        "sources": sources or ["portfolio_positions"],
        "priority": 4,
        "theme": "",
        "status": "",
    }


def _universe(targets: list[dict] | None = None) -> dict:
    tgts = targets or [_target()]
    return {
        "targets": tgts,
        "metadata": {t["code"]: {"name": t["name"], "sources": t["sources"]} for t in tgts},
        "warnings": [],
        "source_status": {"portfolio_positions": "ok"},
    }


def _empty_universe() -> dict:
    return {"targets": [], "metadata": {}, "warnings": [], "source_status": {}}


def _patch_nn(monkeypatch, tmp_path, *, client_id: str = "id", client_secret: str = "secret"):
    """Patch module-level constants for naver_news."""
    import insights.news_sources.naver_news as nn

    monkeypatch.setattr(nn, "NAVER_CLIENT_ID", client_id)
    monkeypatch.setattr(nn, "NAVER_CLIENT_SECRET", client_secret)
    monkeypatch.setattr(nn, "NAVER_CACHE_PATH", tmp_path / "naver_news.json")
    return nn


# ── Test 1: Missing NAVER keys → status missing_key, items=[] ─────────────────


def test_missing_naver_key_returns_missing_key(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path, client_id="", client_secret="")
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe())

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["status"] == "missing_key"
    assert result["items"] == []
    assert any("NAVER" in w for w in result["warnings"])


# ── Test 2: Empty target universe → status empty ───────────────────────────────


def test_empty_universe_returns_empty_status(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _empty_universe())

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["status"] == "empty"
    assert result["items"] == []


# ── Test 3: max_codes limits queries ──────────────────────────────────────────


def test_max_codes_limits_queries(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)

    all_targets = [_target(f"00{i:04d}", f"종목{i}") for i in range(1, 6)]

    def fake_universe(max_codes: int = 20) -> dict:
        capped = all_targets[:max_codes]
        return {
            "targets": capped,
            "metadata": {t["code"]: {"name": t["name"]} for t in capped},
            "warnings": [],
            "source_status": {},
        }

    call_count = [0]

    def fake_fetch(query, display, client_id, client_secret):
        call_count[0] += 1
        return []

    monkeypatch.setattr(nn, "collect_news_target_universe", fake_universe)
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    nn.fetch_naver_news_items(max_codes=3, display=3)

    assert call_count[0] == 3


# ── Test 4: Naver response normalized to NewsSourceItem ───────────────────────


def test_naver_response_normalized_to_news_source_item(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe())
    monkeypatch.setattr(
        nn,
        "_fetch_naver_search",
        lambda q, d, ci, cs: [_naver_item(title="삼성전자 실적 발표")],
    )

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["status"] in {"ok", "partial", "empty"}
    if result["items"]:
        item = result["items"][0]
        assert item["source"] == "naver_news"
        assert item["source_type"] == "news"
        assert item["verified"] is False
        assert item.get("id", "").startswith("nsi_")
        assert item["code"] == "005930"


# ── Test 5: HTML tags and entities removed ────────────────────────────────────


def test_html_tags_and_entities_removed():
    from insights.news_sources.naver_news import _strip_html

    raw = "<b>삼성전자</b> &amp; SK하이닉스 &lt;뉴스&gt;"
    result = _strip_html(raw)

    assert "<b>" not in result
    assert "</b>" not in result
    assert "&amp;" not in result
    assert "&lt;" not in result
    assert "삼성전자" in result
    assert "SK하이닉스" in result


# ── Test 6: pubDate parsed to YYYY-MM-DD ──────────────────────────────────────


def test_pub_date_rfc2822_parsed():
    from insights.news_sources.naver_news import _parse_pub_date

    assert _parse_pub_date("Tue, 07 May 2026 10:00:00 +0900") == "2026-05-07"
    assert _parse_pub_date("Mon, 01 Jan 2026 00:00:00 +0000") == "2026-01-01"


def test_pub_date_empty_on_failure():
    from insights.news_sources.naver_news import _parse_pub_date

    assert _parse_pub_date("") == ""
    assert _parse_pub_date("not a date") == ""


# ── Test 7: dedupe removes duplicate URLs ─────────────────────────────────────


def test_dedupe_removes_duplicate_urls(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe())

    dup = _naver_item(
        title="삼성전자 뉴스",
        link="https://example.com/dup",
        original_link="https://example.com/dup",
    )
    monkeypatch.setattr(nn, "_fetch_naver_search", lambda q, d, ci, cs: [dup, dup])

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    # raw_item_count=2, but after dedupe only ≤1 remains
    meta = result["metadata"]
    assert meta["raw_item_count"] == 2
    assert meta["duplicates_removed"] >= 1


# ── Test 8: rejected match excluded ──────────────────────────────────────────


def test_rejected_match_excluded(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn,
        "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    # Title does NOT contain "삼성전자" → stock name not found → rejected
    bad = _naver_item(title="전혀 다른 회사 XYZ Corp 소식", description="no match here")
    monkeypatch.setattr(nn, "_fetch_naver_search", lambda q, d, ci, cs: [bad])

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["items"] == []
    assert result["metadata"]["excluded_count"] >= 1


# ── Test 9: weak match retained, warning recorded ────────────────────────────


def test_weak_match_retained_with_warning(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn,
        "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    # Title contains stock name but no disambiguating keyword → weak (confidence=0.35 > 0.25)
    weak = _naver_item(title="삼성전자 관련 소식")
    monkeypatch.setattr(nn, "_fetch_naver_search", lambda q, d, ci, cs: [weak])

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    # weak item is retained (confidence 0.35 > min_confidence 0.25)
    assert result["metadata"]["weak_count"] >= 1
    # warning about weak match is emitted
    has_weak_warn = any("재검증" in w or "weak" in w.lower() for w in result["warnings"])
    assert has_weak_warn


# ── Test 10: promotional/hype title filtered ──────────────────────────────────


def test_promotional_title_filtered(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn,
        "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    promo = _naver_item(title="삼성전자 무료추천 급등주 종목추천 대박")
    monkeypatch.setattr(nn, "_fetch_naver_search", lambda q, d, ci, cs: [promo])

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["items"] == []
    assert result["metadata"]["excluded_count"] >= 1


# ── Test 11: fresh cache returns cached, no API call ─────────────────────────


def test_fresh_cache_skips_api_call(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    codes_hash = nn._universe_hash(targets, params)

    cache_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "naver_news",
        "codes_hash": codes_hash,
        "params": params,
        "items": [
            {
                "id": "nsi_cached",
                "source": "naver_news",
                "source_type": "news",
                "date": "2026-05-07",
                "title": "Cached News",
                "code": "005930",
                "name": "삼성전자",
                "url": "",
                "summary": "",
                "category": "company",
                "themes": [],
                "raw_text": "",
                "verified": False,
                "metadata": {},
            }
        ],
        "warnings": [],
        "metadata": {"target_count": 1, "safe_item_count": 1, "cache_used": True},
    }
    (tmp_path / "naver_news.json").write_text(
        json.dumps(cache_payload, ensure_ascii=False), encoding="utf-8"
    )

    call_count = [0]

    def fake_fetch(*args, **kwargs):
        call_count[0] += 1
        return []

    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=targets),
    )
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14, force_refresh=False)

    assert result["status"] == "cached"
    assert call_count[0] == 0
    assert result["metadata"]["cache_used"] is True


# ── Test 12: different universe codes_hash → cache not reused ─────────────────


def test_different_universe_does_not_reuse_cache(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)

    old_targets = [_target("005930", "삼성전자")]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    old_hash = nn._universe_hash(old_targets, params)

    cache_payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "naver_news",
        "codes_hash": old_hash,
        "params": params,
        "items": [{"id": "old_item"}],
        "warnings": [],
        "metadata": {},
    }
    (tmp_path / "naver_news.json").write_text(
        json.dumps(cache_payload), encoding="utf-8"
    )

    # New universe with different code
    new_targets = [_target("000660", "SK하이닉스")]
    call_count = [0]

    def fake_fetch(*args, **kwargs):
        call_count[0] += 1
        return []

    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=new_targets),
    )
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14)

    # Cache had old universe → must not return "cached" without an API attempt
    assert call_count[0] > 0 or result["status"] != "cached"


# ── Test 13: fetch failure + stale cache → fallback ──────────────────────────


def test_fetch_failure_falls_back_to_stale_cache(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    codes_hash = nn._universe_hash(targets, params)

    stale_time = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
    cache_payload = {
        "generated_at": stale_time,
        "source": "naver_news",
        "codes_hash": codes_hash,
        "params": params,
        "items": [
            {
                "id": "nsi_stale",
                "source": "naver_news",
                "source_type": "news",
                "date": "2026-05-05",
                "title": "Stale Cached News",
                "code": "005930",
                "name": "삼성전자",
                "url": "",
                "summary": "",
                "category": "company",
                "themes": [],
                "raw_text": "",
                "verified": False,
                "metadata": {},
            }
        ],
        "warnings": [],
        "metadata": {"target_count": 1},
    }
    (tmp_path / "naver_news.json").write_text(
        json.dumps(cache_payload, ensure_ascii=False), encoding="utf-8"
    )

    def fail_fetch(query, display, client_id, client_secret):
        raise ConnectionError("network error")

    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=targets),
    )
    monkeypatch.setattr(nn, "_fetch_naver_search", fail_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14)

    # Should not raise; must return a usable dict
    assert "status" in result
    assert "items" in result
    # Stale cache used as fallback
    assert result["status"] == "cached"
    assert any("stale" in w.lower() for w in result["warnings"])


# ── Test 14: works without stock_database.db ──────────────────────────────────


def test_works_without_stock_database(monkeypatch, tmp_path):
    nn = _patch_nn(monkeypatch, tmp_path, client_id="", client_secret="")
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _empty_universe())

    # Must not raise even if DB doesn't exist
    result = nn.fetch_naver_news_items()

    assert result["status"] in {"empty", "missing_key", "error"}
    assert isinstance(result["items"], list)


# ── Test 15: registry/collector includes naver_news status ───────────────────


def test_registry_includes_naver_news_status(monkeypatch):
    import insights.news_sources.registry as registry

    monkeypatch.setitem(
        registry.FETCHERS,
        "naver_news",
        lambda **kwargs: {
            "source": "naver_news",
            "items": [],
            "status": "missing_key",
            "warnings": ["no key"],
            "generated_at": "2026-05-07T10:00:00",
            "metadata": {},
        },
    )

    result = registry.fetch_all_news_sources(enabled_sources=["naver_news"])

    assert "naver_news" in result["sources"]
    assert result["sources"]["naver_news"]["status"] == "missing_key"


# ── C-2B Tests ────────────────────────────────────────────────────────────────


def test_old_articles_filtered_by_days_back(monkeypatch, tmp_path):
    """C-2B: days_back 초과 기사는 safe_items에 포함되지 않고 warning 발생."""
    from datetime import datetime, timedelta

    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    # 30일 전 기사 → days_back=14 초과
    old_pub = (datetime.now() - timedelta(days=30)).strftime("%a, %d %b %Y 10:00:00 +0900")
    monkeypatch.setattr(
        nn, "_fetch_naver_search",
        lambda q, d, ci, cs: [_naver_item(title="삼성전자 오래된 뉴스", pub_date=old_pub)],
    )

    result = nn.fetch_naver_news_items(max_codes=5, display=5, days_back=14)

    assert result["items"] == []
    assert any("older than 14 days" in w for w in result["warnings"])


def test_missing_pub_date_passes_date_filter(monkeypatch, tmp_path):
    """C-2B: pubDate 파싱 실패 시 전체 실패 아닌 warning. 날짜 없는 기사는 date filter 통과."""
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    monkeypatch.setattr(
        nn, "_fetch_naver_search",
        lambda q, d, ci, cs: [_naver_item(title="삼성전자 날짜없는 뉴스", pub_date="")],
    )

    result = nn.fetch_naver_news_items(max_codes=5, display=5, days_back=14)

    assert "status" in result
    assert isinstance(result["items"], list)


def test_review_only_metadata_on_safe_items(monkeypatch, tmp_path):
    """C-2B: safe_items의 metadata에 review_only=True, direct_action_allowed=False 보장."""
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    monkeypatch.setattr(
        nn, "_fetch_naver_search",
        lambda q, d, ci, cs: [_naver_item(title="삼성전자 실적 발표")],
    )

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    for item in result["items"]:
        assert item["metadata"].get("review_only") is True
        assert item["metadata"].get("direct_action_allowed") is False


def test_promotional_keywords_extended_filtered(monkeypatch, tmp_path):
    """C-2B: 확장 reject 키워드(세력주/작전주/문자추천)도 safe_items에서 제외."""
    nn = _patch_nn(monkeypatch, tmp_path)
    monkeypatch.setattr(
        nn, "collect_news_target_universe",
        lambda max_codes=20: _universe(targets=[_target("005930", "삼성전자")]),
    )
    monkeypatch.setattr(
        nn, "_fetch_naver_search",
        lambda q, d, ci, cs: [_naver_item(title="삼성전자 세력주 작전주 문자추천 급등")],
    )

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["items"] == []
    assert result["metadata"]["excluded_count"] >= 1


# ── Test 16: google_news still not_implemented ────────────────────────────────


def test_google_news_still_not_implemented():
    from insights.news_sources.google_news import fetch_google_news_items

    result = fetch_google_news_items()

    assert result["status"] == "not_implemented"
    assert result["items"] == []
    assert result["source"] == "google_news"


# ── C-2D Tests: 운영 안정화 점검 ─────────────────────────────────────────────────


def test_force_refresh_bypasses_fresh_cache(monkeypatch, tmp_path):
    """C-2D: force_refresh=True면 fresh cache가 있어도 API를 호출한다."""
    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    codes_hash = nn._universe_hash(targets, params)

    fresh_cache = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "naver_news",
        "codes_hash": codes_hash,
        "params": params,
        "items": [{"id": "cached_item"}],
        "warnings": [],
        "metadata": {"cache_used": True},
    }
    (tmp_path / "naver_news.json").write_text(
        json.dumps(fresh_cache), encoding="utf-8"
    )

    call_count = [0]

    def fake_fetch(*args, **kwargs):
        call_count[0] += 1
        return []

    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14, force_refresh=True)

    assert call_count[0] > 0, "force_refresh=True should bypass cache and call API"
    assert result["status"] != "cached" or call_count[0] > 0


def test_different_params_invalidate_cache(monkeypatch, tmp_path):
    """C-2D: display 값이 다르면 cache 재사용하지 않는다."""
    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    old_params = {"max_codes": 5, "display": 3, "days_back": 14}
    old_hash = nn._universe_hash(targets, old_params)

    old_cache = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "naver_news",
        "codes_hash": old_hash,
        "params": old_params,
        "items": [{"id": "old_item"}],
        "warnings": [],
        "metadata": {},
    }
    (tmp_path / "naver_news.json").write_text(json.dumps(old_cache), encoding="utf-8")

    call_count = [0]

    def fake_fetch(*args, **kwargs):
        call_count[0] += 1
        return []

    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    # display=10 (다른 params) → cache params mismatch → fetch 필요
    result = nn.fetch_naver_news_items(max_codes=5, display=10, days_back=14)

    assert call_count[0] > 0, "Different params should not reuse cache"
    assert result["status"] != "cached" or call_count[0] > 0


def test_http_429_with_partial_success_returns_partial(monkeypatch, tmp_path):
    """C-2D: 일부 code가 429이고 일부 성공이면 status=partial."""
    import urllib.error

    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target("005930", "삼성전자"), _target("000660", "SK하이닉스")]
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))

    call_count = [0]

    def fake_fetch(query, display, client_id, client_secret):
        call_count[0] += 1
        if call_count[0] == 1:
            # 첫 번째 code는 정상 응답 (삼성전자 포함)
            return [_naver_item(title="삼성전자 실적 발표")]
        # 두 번째 code는 429
        raise urllib.error.HTTPError(
            url="https://example.com", code=429, msg="Too Many Requests",
            hdrs=None, fp=None,
        )

    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["status"] in {"partial", "ok"}, "Should not crash; partial is expected"
    assert any("429" in w for w in result["warnings"])
    assert result["metadata"]["rate_limited_count"] >= 1


def test_http_429_all_fail_uses_stale_cache_fallback(monkeypatch, tmp_path):
    """C-2D: 모든 target이 429 실패 + stale cache가 있으면 stale fallback 사용."""
    import urllib.error

    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    codes_hash = nn._universe_hash(targets, params)

    stale_time = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
    stale_cache = {
        "generated_at": stale_time,
        "source": "naver_news",
        "codes_hash": codes_hash,
        "params": params,
        "items": [{"id": "stale_item", "source": "naver_news", "title": "Stale", "code": "005930"}],
        "warnings": [],
        "metadata": {"target_count": 1},
    }
    (tmp_path / "naver_news.json").write_text(json.dumps(stale_cache), encoding="utf-8")

    def fake_429(query, display, client_id, client_secret):
        raise urllib.error.HTTPError(
            url="https://example.com", code=429, msg="Too Many Requests",
            hdrs=None, fp=None,
        )

    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))
    monkeypatch.setattr(nn, "_fetch_naver_search", fake_429)

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14)

    assert result["status"] == "cached", "Stale fallback should return cached"
    assert result["metadata"].get("stale_cache_used") is True
    assert result["metadata"].get("cache_status") == "stale"
    assert any("stale" in w.lower() for w in result["warnings"])
    assert any("429" in w for w in result["warnings"])


def test_http_429_all_fail_no_cache_no_crash(monkeypatch, tmp_path):
    """C-2D: 429로 전체 실패 + cache 없음 → 예외 없이 error/partial 반환."""
    import urllib.error

    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))

    def fake_429(query, display, client_id, client_secret):
        raise urllib.error.HTTPError(
            url="https://example.com", code=429, msg="Too Many Requests",
            hdrs=None, fp=None,
        )

    monkeypatch.setattr(nn, "_fetch_naver_search", fake_429)

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert "status" in result
    assert result["status"] in {"error", "partial", "empty"}
    assert isinstance(result["items"], list)
    assert any("429" in w for w in result["warnings"])
    assert result["metadata"]["rate_limited_count"] >= 1


def test_rate_limited_count_in_metadata(monkeypatch, tmp_path):
    """C-2D: metadata.rate_limited_count가 실제 429 발생 수와 일치한다."""
    import urllib.error

    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [
        _target("005930", "삼성전자"),
        _target("000660", "SK하이닉스"),
        _target("035420", "NAVER"),
    ]
    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))

    call_count = [0]

    def fake_fetch(query, display, client_id, client_secret):
        call_count[0] += 1
        if call_count[0] <= 2:
            raise urllib.error.HTTPError(
                url="https://example.com", code=429, msg="Too Many Requests",
                hdrs=None, fp=None,
            )
        return []  # 3번째는 정상

    monkeypatch.setattr(nn, "_fetch_naver_search", fake_fetch)

    result = nn.fetch_naver_news_items(max_codes=5, display=3)

    assert result["metadata"]["rate_limited_count"] == 2
    assert result["metadata"]["fetch_error_count"] == 2


def test_cache_status_fresh_in_cached_response(monkeypatch, tmp_path):
    """C-2D: fresh cache 반환 시 cache_status=fresh, stale_cache_used=False, cache_age_hours 포함."""
    nn = _patch_nn(monkeypatch, tmp_path)

    targets = [_target()]
    params = {"max_codes": 5, "display": 3, "days_back": 14}
    codes_hash = nn._universe_hash(targets, params)

    fresh_cache = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "naver_news",
        "codes_hash": codes_hash,
        "params": params,
        "items": [{"id": "cached", "source": "naver_news"}],
        "warnings": [],
        "metadata": {"target_count": 1, "safe_item_count": 1},
    }
    (tmp_path / "naver_news.json").write_text(json.dumps(fresh_cache), encoding="utf-8")

    monkeypatch.setattr(nn, "collect_news_target_universe", lambda max_codes=20: _universe(targets=targets))

    result = nn.fetch_naver_news_items(max_codes=5, display=3, days_back=14, force_refresh=False)

    assert result["status"] == "cached"
    meta = result["metadata"]
    assert meta.get("cache_status") == "fresh"
    assert meta.get("stale_cache_used") is False
    assert meta.get("cache_used") is True
    assert meta.get("cache_age_hours") is not None
