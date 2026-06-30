"""
debate_agent Step 3 단위 테스트 — 실 API 호출 0회.
"""
import textwrap
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# 테스트 1 — loader URL 제거
# ─────────────────────────────────────────────────────────────────────────────

def _write_md(tmp_path: Path, content: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    p = tmp_path / "test_stock.md"
    p.write_text(textwrap.dedent(content), encoding="utf-8")
    return p


def test_loader_url_removal(tmp_path):
    """## 최근 뉴스 내 Google News URL 제거 + 제목·날짜 보존."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from debate_agent.src.loader import load_report

    md = _write_md(tmp_path, """\
        ---
        종목명: 테스트
        종목코드: "000001"
        ---

        ## 최근 뉴스
        - [뉴스 제목 A - 매체A](https://news.google.com/rss/articles/CBMiverylong12345) (Mon, 01 Jan 2026 00:00:00 GMT)
        - [뉴스 제목 B - 매체B](https://news.google.com/rss/articles/CBMizanother67890) (Tue, 02 Jan 2026 00:00:00 GMT)
        - [뉴스 제목 C](https://example.com/article/123) (Wed, 03 Jan 2026)
    """)

    report = load_report(md)
    ft = report["full_text"]

    # URL 제거 확인
    assert "https://" not in ft, "full_text에 URL이 잔존해서는 안 됩니다"
    assert "news.google.com" not in ft

    # 뉴스 제목 보존 확인
    assert "뉴스 제목 A - 매체A" in ft
    assert "뉴스 제목 B - 매체B" in ft
    assert "뉴스 제목 C" in ft

    # 날짜 보존 확인
    assert "Mon, 01 Jan 2026" in ft
    assert "Tue, 02 Jan 2026" in ft

    # body 원본에는 URL이 남아 있어야 함 (body는 보존)
    assert "https://news.google.com" in report["body"]

    # 토큰 감소 확인 (단순 글자 수로 대리)
    body_len = len(report["body"])
    ft_body_start = ft.index("## 최근 뉴스")
    ft_news_len = len(ft[ft_body_start:])
    body_news_start = report["body"].index("## 최근 뉴스")
    orig_news_len = len(report["body"][body_news_start:])
    assert ft_news_len < orig_news_len, "URL 제거 후 뉴스 섹션이 짧아져야 합니다"


# ─────────────────────────────────────────────────────────────────────────────
# 테스트 2 — loader enrichment 감지
# ─────────────────────────────────────────────────────────────────────────────

def _make_report_with_sections(tmp_path: Path, sections: list[str]) -> dict:
    from debate_agent.src.loader import load_report

    body_lines = [""]
    for sec in sections:
        body_lines.append(f"\n{sec}\n| col | val |\n|---|---|\n| a | b |\n")
    md = _write_md(tmp_path, "---\n종목명: X\n종목코드: \"999999\"\n---\n" + "\n".join(body_lines))
    return load_report(md)


def test_loader_enrichment_detection(tmp_path):
    """enrichment 섹션 자동 감지: 5개 존재·4개 존재·0개 존재·괄호 포함 헤더."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    # Case 1: 5개 모두 존재
    r = _make_report_with_sections(tmp_path / "all5", [
        "## 재무 시계열 (분기, 최근 8개)",
        "## 밸류에이션 밴드 (KRX 5년)",
        "## 사업부문 매출 구성 (FY2025)",
        "## 지배구조 정보 (DART 자동)",
        "## 피어 비교 (수동 등록)",
    ])
    assert r["enrichment_missing_count"] == 0
    assert r["enrichment_grade"] == "강"
    assert all(r["enrichment_sections"].values())

    # Case 2: 피어 비교 1개 누락 → 중
    (tmp_path / "no_peer").mkdir(exist_ok=True)
    r2 = _make_report_with_sections(tmp_path / "no_peer", [
        "## 재무 시계열",
        "## 밸류에이션 밴드",
        "## 사업부문 매출 구성",
        "## 지배구조 정보",
    ])
    assert r2["enrichment_missing_count"] == 1
    assert r2["enrichment_grade"] == "중"
    assert r2["enrichment_sections"]["피어 비교"] is False

    # Case 3: 0개 존재 → 약
    (tmp_path / "none").mkdir(exist_ok=True)
    r3 = _make_report_with_sections(tmp_path / "none", [])
    assert r3["enrichment_missing_count"] == 5
    assert r3["enrichment_grade"] == "약"
    assert not any(r3["enrichment_sections"].values())

    # Case 4: 괄호 포함 헤더 정상 감지 (접두사 매칭)
    (tmp_path / "paren").mkdir(exist_ok=True)
    r4 = _make_report_with_sections(tmp_path / "paren", [
        "## 재무 시계열 (분기, 최근 8개)",  # 괄호 포함 헤더
    ])
    assert r4["enrichment_sections"]["재무 시계열"] is True


# ─────────────────────────────────────────────────────────────────────────────
# 테스트 3 — judge enrichment_meta 주입
# ─────────────────────────────────────────────────────────────────────────────

def test_judge_enrichment_meta_injection():
    """enrichment_meta 주입 시 user 메시지에 메타 블록 포함, None 시 미포함."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from debate_agent.src.judge import JudgeAgent, _build_enrichment_meta_block

    # _build_enrichment_meta_block 독립 검증
    meta_all = {
        "재무 시계열": True, "밸류에이션 밴드": True,
        "사업부문 매출 구성": True, "지배구조 정보": True, "피어 비교": True,
    }
    block_all = _build_enrichment_meta_block(meta_all)
    assert "누락 0개" in block_all
    assert "[강]" in block_all
    assert "LLM 직접 카운팅 금지" in block_all

    meta_one_missing = {**meta_all, "피어 비교": False}
    block_1 = _build_enrichment_meta_block(meta_one_missing)
    assert "누락 1개" in block_1
    assert "[중]" in block_1

    meta_three_missing = {
        "재무 시계열": True, "밸류에이션 밴드": False,
        "사업부문 매출 구성": False, "지배구조 정보": False, "피어 비교": False,
    }
    block_3 = _build_enrichment_meta_block(meta_three_missing)
    assert "누락 4개" in block_3 or "누락 3개" in block_3  # 실제 False 개수 4개
    assert "[약]" in block_3

    # JudgeAgent.decide() 에서 user message에 메타 블록이 포함되는지 확인
    mock_client = MagicMock()
    captured_messages: list = []

    def fake_call(**kwargs):
        captured_messages.append(kwargs["messages"])
        # 최소한의 유효 응답 반환 (새 Judge 포맷: action 시스템 + 신규 JSON 스키마)
        valid_response = textwrap.dedent("""\
            ## 핵심 쟁점
            - 테스트

            ## 논거 평가
            - AgentA 우세 논거: 없음
            - AgentB 우세 논거: 없음
            - 미해결 쟁점:
              - 없음

            ## 최종 판단
            - Action: include
            - 편입 여부: 편입
            - 실제 편입 비중: 2.0%
            - 관찰 비중: 0.0%
            - 확신도: medium
            - 데이터 품질 점수: 60/100
            - 투자 매력 점수: 65/100
            - 최대 허용 비중: 3.0%

            ## 비중 산정 사유
            - AgentA 제안 비중: 3.0% (Round 1)
            - AgentB 제안 비중: 1.0% (Round 1)
            - 단순 평균: 2.0% (참고값 — 최종 비중으로 채택 금지)
            - Action: include
            - 최종 비중: 2.0%
            - 주요 감점 요인: 없음

            ## 확신도 산정
            - 데이터 충실도: [중] (메타 기준 누락 1개)
            - 양 에이전트 합의도: [강] (편입 일치, 비중차 2.0%p)
            - 미해결 쟁점 심각도: [중] (1개)
            - enrichment 데이터 일관성: [중] (일부 충돌)

            적용된 규칙: 5 → 확신도: medium

            ## 모니터링 지표
            - 다음 분기 실적 확인

            ---
            {"include": true, "action": "include", "weight_pct": 2.0, "watch_weight_pct": 0.0, "conviction": "medium", "quality_score": 60, "investment_score": 65, "risk_score": 40, "max_position_pct": 3.0, "position_rationale": "중간 확신도로 기본 비중 배정", "unresolved_issues": [], "rationale": "테스트", "risks": [], "watchlist": []}
        """)
        return (valid_response, "end_turn")

    mock_client.call.side_effect = fake_call

    judge = JudgeAgent(
        name="Judge",
        model="claude-opus-4-7",
        system_prompt_path=Path(__file__).parent.parent / "prompts" / "judge.md",
        client=mock_client,
        max_tokens=6000,
    )

    # enrichment_meta 제공 케이스
    judge.decide("보고서 텍스트", [], enrichment_meta=meta_one_missing)
    assert captured_messages, "메시지가 캡처되어야 합니다"
    user_content = captured_messages[0][0]["content"]
    second_text = user_content[1]["text"]
    assert "데이터 충실도 자동 감지" in second_text, "메타 블록이 user message에 포함되어야 합니다"
    assert "LLM 직접 카운팅 금지" in second_text

    # enrichment_meta=None 케이스
    captured_messages.clear()
    judge.decide("보고서 텍스트", [], enrichment_meta=None)
    user_content_none = captured_messages[0][0]["content"]
    second_text_none = user_content_none[1]["text"]
    assert "데이터 충실도 자동 감지" not in second_text_none, "None일 때 메타 블록이 없어야 합니다"


# ─────────────────────────────────────────────────────────────────────────────
# 테스트 4 — Round2 자기 입장 고정
# ─────────────────────────────────────────────────────────────────────────────

def test_round2_context_separates_self_and_opponent_positions():
    """AgentB R1 pass/0.0%이면 AgentB R2 context의 자기 R1 비중은 0.0%."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from debate_agent.src.agents import _build_messages

    history = [
        {
            "round": 1,
            "agent": "AgentA",
            "role": "Growth Maximizer (강세론자)",
            "vote": "Y",
            "text": textwrap.dedent("""\
                ## 결론
                - 편입 여부: 편입
                - 제안 비중: 4.5%
                - 한 줄 사유: 성장성 우위

                ## 가장 강한 강세 논거 1개
                - 논거: 실적 성장

                ## 인정하는 가장 큰 리스크 1개
                - 리스크: 밸류에이션 부담
            """),
        },
        {
            "round": 1,
            "agent": "AgentB",
            "role": "Risk Manager (회의론자)",
            "vote": "N",
            "text": textwrap.dedent("""\
                ## 결론
                - 편입 여부: 패스
                - 제안 비중: 0.0%
                - 한 줄 사유: 리스크 미해소

                ## 가장 큰 약세 논거 1개
                - 논거: 이익 지속성 검증 부족

                ## 인정하는 가장 강한 강세 포인트 1개
                - 포인트: 성장성은 일부 인정
            """),
        },
    ]

    messages = _build_messages(
        "보고서 텍스트",
        history,
        round_num=2,
        agent_name="AgentB",
        role="Risk Manager (회의론자)",
    )
    round2_text = messages[0]["content"][1]["text"]

    assert "[YOUR ROUND 1 POSITION]" in round2_text
    assert "- include: pass" in round2_text
    assert "- weight_pct: 0.0%" in round2_text
    assert "[OPPONENT ROUND 1 POSITION]" in round2_text
    assert "- agent_name: AgentA" in round2_text
    assert "- weight_pct: 4.5%" in round2_text


def test_round2_self_position_mismatch_warning_and_judge_block(capsys):
    """Round2가 상대 R1 비중을 자기 변경 전 비중으로 쓰면 warning/flag/Judge block 생성."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from debate_agent.src.agents import _validate_round2_self_position
    from debate_agent.src.judge import _build_round2_mismatch_block

    history = [
        {
            "round": 1,
            "agent": "AgentB",
            "role": "Risk Manager (회의론자)",
            "vote": "N",
            "text": textwrap.dedent("""\
                ## 결론
                - 편입 여부: 패스
                - 제안 비중: 0.0%
            """),
        }
    ]
    r2_text = textwrap.dedent("""\
        ## 변경 전 후 비교
        - 내 Round1 편입 여부: pass
        - 내 Round1 제안 비중: 4.5%
        - 내 Round2 편입 여부: include
        - 내 Round2 제안 비중: 2.0%
    """)

    metadata = _validate_round2_self_position(r2_text, "AgentB", history)
    out = capsys.readouterr().out

    assert metadata["self_position_mismatch"] is True
    assert metadata["expected_round1_weight_pct"] == 0.0
    assert metadata["reported_round1_weight_pct"] == 4.5
    assert "Round2 self-position mismatch" in out

    transcript = [{"round": 2, "agent": "AgentB", **metadata}]
    block = _build_round2_mismatch_block(transcript)
    assert "Round2 self-position mismatch 감지" in block
    assert "weight_pct는 2.0% 이하" in block
    assert "AgentB" in block


# ─────────────────────────────────────────────────────────────────────────────
# 테스트 5 — AgentB 섹션 화이트리스트 경고
# ─────────────────────────────────────────────────────────────────────────────

def test_agent_b_format_enforcement(capsys):
    """화이트리스트 외 섹션 → 경고 출력. 재시도 없음."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))
    from debate_agent.src.agents import _warn_if_extra_sections

    # 정상 R1 응답 → 경고 없음
    valid_r1 = textwrap.dedent("""\
        [데이터 가용성]
        - 재무 건전성 검증 가능 여부: 예
        - 밸류에이션 검증 가능 여부: 예

        ## 결론
        - 편입 여부: 패스

        ## 가장 큰 약세 논거 1개
        - 논거: 신사업 기여도 미공시

        ## 인정하는 가장 강한 강세 포인트 1개
        - 포인트: PER 역사적 저평가

        ## 데이터 격차
        - FCF 미공시
    """)
    _warn_if_extra_sections(valid_r1, "AgentB", 1)
    out = capsys.readouterr().out
    assert "화이트리스트 외" not in out, "정상 응답에서 경고가 발생하면 안 됩니다"

    # 화이트리스트 외 섹션 포함 R1 → 경고 출력
    extra_r1 = valid_r1 + "\n## Risk Manager의 최종 입장\n- 이 섹션은 허용되지 않습니다\n"
    _warn_if_extra_sections(extra_r1, "AgentB", 1)
    out2 = capsys.readouterr().out
    assert "화이트리스트 외" in out2
    assert "Risk Manager의 최종 입장" in out2

    # 정상 R2 응답 → 경고 없음
    valid_r2 = textwrap.dedent("""\
        ## 상대 논거 평가
        - 가장 강한 상대 논거: PER 저평가
        - 평가: 부분 인정

        ## 비중 조정
        - Round 1 제안: 0.0%
        - Round 2 최종: 0.0%
    """)
    _warn_if_extra_sections(valid_r2, "AgentB", 2)
    out3 = capsys.readouterr().out
    assert "화이트리스트 외" not in out3

    # R2에서 R1 섹션이 재등장 → 경고
    repeat_r2 = valid_r2 + "\n## 데이터 격차\n- 불필요한 반복 섹션\n"
    _warn_if_extra_sections(repeat_r2, "AgentB", 2)
    out4 = capsys.readouterr().out
    assert "화이트리스트 외" in out4
    assert "데이터 격차" in out4

    # AgentA R1 화이트리스트 독립 확인
    extra_a_r1 = textwrap.dedent("""\
        ## 결론
        - 편입 여부: 편입

        ## 가장 강한 강세 논거 1개
        - 논거: 저평가

        ## 인정하는 가장 큰 리스크 1개
        - 리스크: 신사업 불확실성

        ## 데이터 격차
        - FCF 부재

        ## 추가 분석 (미허용)
        - AgentA가 자발적으로 추가한 섹션
    """)
    _warn_if_extra_sections(extra_a_r1, "AgentA", 1)
    out5 = capsys.readouterr().out
    assert "화이트리스트 외" in out5
    assert "추가 분석" in out5
