import config
from pathlib import Path
from datetime import datetime
import pandas as pd
import json
import logging

logger = logging.getLogger(__name__)

def _fmt(val) -> str:
    if val is None or pd.isna(val):
        return "-"
    if isinstance(val, float):
        return f"{val:.2f}"
    return str(val)

def save_stock_note(data: dict) -> Path:
    info = data.get("info", {})
    name = info.get("name", "Unknown")
    code = info.get("code", "")
    
    dart_fin = data.get("financials", {})
    val = data.get("valuation", {})
    
    ai_list = data.get("ai_summary", [])
    sentiments = [a.get('sentiment', 'neutral') for a in ai_list]
    pos = sentiments.count('positive')
    neg = sentiments.count('negative')
    overall = "positive" if pos > neg else ("negative" if neg > pos else "neutral")
    
    all_risks = []
    for a in ai_list:
        all_risks.extend(a.get('risk_tags', []))
    risk_tags = list(set(all_risks))
    
    # market_data(pykrx OHLCV, KRX 공식)를 1차 소스로 사용
    market_data = data.get("market_data") or {}
    curr_price = market_data.get("현재가") or "-"
    high_52    = market_data.get("52주_고가") or "-"
    low_52     = market_data.get("52주_저가") or "-"

    # market_data에 없는 값만 FDR price_df로 보완
    price_df = data.get("price")
    if isinstance(price_df, pd.DataFrame) and not price_df.empty:
        price_df_250 = price_df.tail(250)
        cols = price_df.columns.tolist()
        close_col = next((c for c in ['close', 'Close', '종가'] if c in cols), None)
        high_col  = next((c for c in ['high',  'High',  '고가'] if c in cols), None)
        low_col   = next((c for c in ['low',   'Low',   '저가'] if c in cols), None)
        if close_col and not price_df_250.empty:
            if curr_price == "-":
                curr_price = price_df_250[close_col].iloc[-1]
            if high_52 == "-" and high_col:
                high_52 = price_df_250[high_col].max()
            if low_52 == "-" and low_col:
                low_series = price_df_250[price_df_250[low_col] > 0][low_col]
                low_52 = low_series.min() if not low_series.empty else "-"
            
    naver_fin = data.get("naver_fin", {})

    # 네이버 재무 데이터가 없을 경우 DART 데이터로 대체 (Fallback)
    roe_val = naver_fin.get("ROE") or (dart_fin.get("ttm_roe") * 100 if dart_fin.get("ttm_roe") is not None else None)
    debt_ratio_val = naver_fin.get("부채비율") or (dart_fin.get("debt_ratio") * 100 if dart_fin.get("debt_ratio") is not None else None)
    
    ttm_op = dart_fin.get("ttm_op")
    ttm_rev = dart_fin.get("ttm_rev")
    op_margin_from_dart = (ttm_op / ttm_rev) * 100 if ttm_rev and ttm_op is not None and ttm_rev > 0 else None
    op_margin_val = naver_fin.get('영업이익률') or op_margin_from_dart
    
    # PER 표시 문자열 정밀화 (적자 여부 반영)
    per_val = val.get("PER")
    per_direct_ttm = val.get("PER_direct_ttm")
    per_display = _fmt(per_val)
    if per_val is None:
        if per_direct_ttm is not None and per_direct_ttm < 0:
            per_display = f"N/A (적자, TTM: {per_direct_ttm:.2f}배)"
        elif dart_fin.get("ttm_ni") is not None and dart_fin.get("ttm_ni") <= 0:
            per_display = "N/A (적자)"

    now_str = datetime.now().strftime("%Y-%m-%d")
    now_iso = datetime.now().isoformat(timespec="seconds")
    
    # ── Frontmatter (flat keys) ──
    metadata = {
        "종목명": name,
        "종목코드": code,
        "업종": info.get("sector", "-"),
        "현재가": _fmt(curr_price),
        "PER": per_display,
        "PBR": _fmt(val.get("PBR")),
        "EV_EBITDA": _fmt(val.get("EV_EBITDA")),
        "배당수익률": f"{_fmt(val.get('dividend_yield'))}%" if val.get('dividend_yield') else "-",
        "ROE": _fmt(roe_val),
        "시가총액": _fmt(val.get("market_cap")),
        "52주고가": _fmt(high_52),
        "52주저가": _fmt(low_52),
        "감성": overall,
        "리스크태그": risk_tags,
        "업데이트": now_str,
        "tags": ["stockdb", "종목분석"],
        "factsheet_type": "enriched",
        "generated_at": now_iso,
    }
    
    from obsidian.writer_basic import _render_frontmatter
    frontmatter_text = _render_frontmatter(metadata)
    
    # ── Body ──
    body_lines = []
    
    # 밸류에이션
    body_lines.append("## 밸류에이션")
    body_lines.append("| PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |")
    body_lines.append("|---|---|---|---|---|")
    dividend_str = f"{_fmt(val.get('dividend_yield'))}%" if val.get('dividend_yield') else '-'
    body_lines.append(f"| {per_display} | {_fmt(val.get('PBR'))} | {_fmt(val.get('EV_EBITDA'))} | {dividend_str} | {_fmt(val.get('market_cap'))} |")
    body_lines.append("")
    body_lines.append("**출처 및 세부 기준 상세:**")
    per_direct_val = f"{val.get('PER_direct_ttm'):.2f}" if val.get('PER_direct_ttm') else '-'
    pbr_direct_val = f"{val.get('PBR_direct_ttm'):.2f}" if val.get('PBR_direct_ttm') else '-'
    # 직접계산값이 TTM인지 연간 폴백인지 라벨 (valuation.py가 income_basis 기반으로 채움)
    _direct_label = val.get("PER_direct_basis") or "직접계산"
    body_lines.append(f"- **PER**: {val.get('PER_source', '미확인')} (기준: {'공식 결산 연간 EPS' if val.get('PER_source') == 'KRX' else f'DART {_direct_label} 직접 계산'}) | 직접 계산값({_direct_label}): {per_direct_val}")
    body_lines.append(f"- **PBR**: {val.get('PBR_source', '미확인')} (기준: {'공식 결산 연간 BPS' if val.get('PBR_source') == 'KRX' else f'DART {_direct_label} 직접 계산'}) | 직접 계산값({_direct_label}): {pbr_direct_val}")
    body_lines.append("- **EV/EBITDA**: DART 직접 계산 (기준: TTM 연결 실적)")
    body_lines.append(f"- **배당수익률**: {val.get('dividend_yield_source', '미확인')} (기준: 결산 배당금)")
    body_lines.append(f"- **시가총액**: {val.get('market_cap_source', '미확인')} (기준: {'발행주식수 × 기준일 종가' if val.get('market_cap_source') == 'KRX' else '현재가 × 상장주식수 단순 계산'})")
    body_lines.append("")

    # 밸류에이션 편차 경고 출력 추가
    _warnings_list = val.get("discrepancy_warnings", [])
    if _warnings_list:
        body_lines.append("**밸류에이션 편차 경고:**")
        for _w in _warnings_list:
            body_lines.append(f"> ⚠️ {_w}")
        body_lines.append("")

    # 주가 현황
    body_lines.append("## 주가 현황")
    body_lines.append("| 현재가 | 52주 고가 | 52주 저가 |")
    body_lines.append("|---|---|---|")
    body_lines.append(f"| {_fmt(curr_price)} | {_fmt(high_52)} | {_fmt(low_52)} |")
    body_lines.append("")

    # 재무 요약
    body_lines.append("## 재무 요약")
    body_lines.append("| ROE | 영업이익률 | 부채비율 |")
    body_lines.append("|---|---|---|")
    body_lines.append(f"| {_fmt(roe_val)}% | {_fmt(op_margin_val)}% | {_fmt(debt_ratio_val)}% |")
    # 정상 분기 부족으로 연간 실적이 쓰였으면 기준을 명시 (naver 값이 아닌 DART 폴백일 때만)
    _income_basis = dart_fin.get("income_basis")
    if _income_basis and _income_basis != "TTM" and not naver_fin.get("ROE"):
        body_lines.append("")
        body_lines.append(f"> ⚠️ ROE·영업이익률은 정상 분기 부족으로 **{_income_basis}** 기준으로 대체 표시됨 (TTM 아님)")
    body_lines.append("")

    # AI 공시/뉴스 분석
    body_lines.append("## AI 공시/뉴스 분석")
    body_lines.append(f"- **전체 감성**: {overall} (긍정 {pos}, 중립 {sentiments.count('neutral')}, 부정 {neg})")
    body_lines.append(f"- **리스크 태그**: {', '.join(risk_tags) if risk_tags else '없음'}")
    body_lines.append("")
    body_lines.append("**AI 요약**")
    for i, a in enumerate(ai_list[:5]):
        body_lines.append(f"- {a.get('summary', '')}")
    body_lines.append("")

    # 최근 공시
    body_lines.append("## 최근 공시")
    discs = data.get("disclosures", [])
    for d in discs[:5]:
        body_lines.append(f"- {d.get('rcept_dt')} {d.get('report_nm')}")
    body_lines.append("")

    # 최근 뉴스
    body_lines.append("## 최근 뉴스")
    news = data.get("news", [])
    for n in news[:5]:
        body_lines.append(f"- [{n.get('title')}]({n.get('link')}) ({n.get('date')})")
    body_lines.append("")

    # 풍부화 섹션 호출 및 병합
    try:
        from stock_db.enrichment import (
            render_quarterly_financials,
            render_valuation_band,
            render_business_segments,
            render_governance,
            # render_peer_comparison,    # 비활성화 (함수는 보존)
            render_industry_analysis,
            render_customer_concentration,
            render_dividend_sustainability,
        )
        enrichment_section = render_quarterly_financials(code)
        enrichment_section += render_valuation_band(code)
        enrichment_section += render_business_segments(code)
        enrichment_section += render_governance(code)
        # enrichment_section += render_peer_comparison(code)  # 비활성화
        enrichment_section += render_industry_analysis(code)
        enrichment_section += render_customer_concentration(code)
        enrichment_section += render_dividend_sustainability(code)
        if enrichment_section:
            body_lines.append(enrichment_section)
    except Exception as e:
        logger.warning(f"풍부화 섹션 생성 중 오류: {e}")

    # 데이터 품질 점검 및 요약 진단 추가
    try:
        from stock_db.quality import analyze_stock_quality, render_quality_section
        temp_content = f"---\n{frontmatter_text}\n---\n\n" + "\n".join(body_lines)
        quality = analyze_stock_quality(temp_content, data)
        quality_section = render_quality_section(quality)
        if quality_section:
            body_lines.append(quality_section)
    except Exception as e:
        logger.warning(f"품질 점검 섹션 생성 중 오류: {e}")

    # 관련 링크
    body_lines.append("## 관련")
    body_lines.append(f"[[Radar/종목후보_{now_str}]]")
    sector = info.get("sector")
    if sector:
        body_lines.append(f"[[{sector}]]")
    body_lines.append("")

    # 최종 내용 조립
    content = f"---\n{frontmatter_text}\n---\n\n" + "\n".join(body_lines)

    out_path = config.OBSIDIAN_STOCKDB_DIR / f"{name}.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
        
    return out_path

def save_index_note(names: list[str], results: list[dict]) -> Path:
    now_str = datetime.now().strftime("%Y-%m-%d")
    
    content = f"""---
업데이트: {now_str}
총종목수: {len(names)}
tags: [stockdb, 인덱스]
---

# 종목 인덱스

| 종목명 | PER | PBR | ROE | 감성(P/N/N) | 리스크 |
|---|---|---|---|---|---|
"""
    
    for res in results:
        info = res.get("info", {})
        name = info.get("name", "Unknown")
        val = res.get("valuation", {})
        naver = res.get("naver_fin", {})
        dart = res.get("financials", {})
        
        ai_list = res.get("ai_summary", [])
        sentiments = [a.get('sentiment', 'neutral') for a in ai_list]
        pos = sentiments.count('positive')
        neg = sentiments.count('negative')
        neu = sentiments.count('neutral')
        
        all_risks = []
        for a in ai_list:
            all_risks.extend(a.get('risk_tags', []))
            
        # ── 리스크 태그 ──
        risk_tags = list(set(all_risks))
        
        roe_val = naver.get("ROE") or (dart.get("ttm_roe") * 100 if dart.get("ttm_roe") is not None else None)
        
        # PER 표시 정밀화
        per_val = val.get("PER")
        per_direct_ttm = val.get("PER_direct_ttm")
        per_display = _fmt(per_val)
        if per_val is None:
            if per_direct_ttm is not None and per_direct_ttm < 0:
                per_display = f"적자 ({per_direct_ttm:.1f}배)"
            elif dart.get("ttm_ni") is not None and dart.get("ttm_ni") <= 0:
                per_display = "적자"

        content += f"| [[{name}]] | {per_display} | {_fmt(val.get('PBR'))} | {_fmt(roe_val)} | {pos}/{neu}/{neg} | {', '.join(risk_tags)} |\n"
        
    out_path = config.OBSIDIAN_STOCKDB_DIR / "_인덱스.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
        
    return out_path
