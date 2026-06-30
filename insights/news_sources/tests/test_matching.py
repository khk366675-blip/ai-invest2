from insights.news_sources.matching import evaluate_news_stock_match


def test_zeus_game_news_is_rejected():
    result = evaluate_news_stock_match(
        "컴투스, 신작 '제우스: 오만의 신' 티저 사이트 오픈",
        "제우스",
        code="079370",
        unrelated_keywords=["컴투스", "게임", "신작", "오만의 신", "티저"],
    )

    assert result["status"] == "rejected"
    assert result["confidence"] <= 0.2
    assert "컴투스" in result["rejected_keywords"]


def test_zeus_semiconductor_equipment_news_is_medium_or_better():
    result = evaluate_news_stock_match(
        "제우스, 반도체 세정장비 공급 확대",
        "제우스",
        code="079370",
        related_keywords=["반도체", "세정", "장비"],
    )

    assert result["status"] in {"medium", "strong"}
    assert result["confidence"] >= 0.55


def test_explicit_code_in_title_is_strong():
    result = evaluate_news_stock_match(
        "제우스(079370), 단일판매 공급계약 체결",
        "제우스",
        code="079370",
    )

    assert result["status"] == "strong"
    assert result["confidence"] >= 0.9


def test_name_only_match_is_weak():
    result = evaluate_news_stock_match("제우스 주가 상승", "제우스", code="079370")

    assert result["status"] == "weak"
    assert 0.25 <= result["confidence"] <= 0.54


def test_missing_stock_name_in_title_is_rejected():
    result = evaluate_news_stock_match("컴투스 신작 티저 사이트 오픈", "제우스", code="079370")

    assert result["status"] == "rejected"


def test_filing_with_explicit_code_is_strong():
    result = evaluate_news_stock_match(
        "단일판매 공급계약 체결",
        "제우스",
        code="079370",
        metadata={"source_type": "filing", "code": "079370"},
    )

    assert result["status"] == "strong"
    assert result["confidence"] >= 0.9


# ── C-2B: 동명이의어 / 짧은 종목명 매칭 테스트 ─────────────────────────────────


def test_short_common_name_only_match_is_weak():
    """C-2B: 짧은/일반명사 종목명만 제목에 있으면 disambiguation keyword 없이 weak."""
    result = evaluate_news_stock_match("한솔 그룹 사옥 이전 소식", "한솔", code="009240")

    assert result["status"] == "weak"
    assert result["confidence"] < 0.5


def test_homonym_without_reject_keywords_is_weak_not_rejected():
    """C-2B: 동명이의어지만 reject 키워드 미등록 시 rejected가 아닌 weak."""
    result = evaluate_news_stock_match("대성 건설 수주 발표", "대성", code="016710")

    assert result["status"] == "weak"
    assert result["confidence"] >= 0.25


def test_stock_name_not_in_title_is_rejected():
    """C-2B: 종목명이 제목에 전혀 없으면 rejected."""
    result = evaluate_news_stock_match("전혀 다른 회사 소식입니다", "동양", code="001520")

    assert result["status"] == "rejected"
    assert result["confidence"] == 0.0


def test_name_with_related_keyword_upgrades_to_medium_or_strong():
    """C-2B: 종목명 + related keyword 있으면 weak보다 높게 평가."""
    result = evaluate_news_stock_match(
        "제우스 반도체 장비 수주 확대",
        "제우스",
        code="079370",
        related_keywords=["반도체", "장비"],
    )

    assert result["status"] in {"medium", "strong"}
    assert result["confidence"] > 0.5
