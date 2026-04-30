import config
from pathlib import Path
from datetime import datetime
import pandas as pd
import json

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
    
    now_str = datetime.now().strftime("%Y-%m-%d")
    
    content = f"""---
종목명: {name}
종목코드: "{code}"
업종: {info.get("sector", "-")}
현재가: {_fmt(curr_price)}
PER: {_fmt(val.get("PER"))}
PBR: {_fmt(val.get("PBR"))}
EV_EBITDA: {_fmt(val.get("EV_EBITDA"))}
배당수익률: {f"{_fmt(val.get('dividend_yield'))}%" if val.get('dividend_yield') else "-"}
ROE: {_fmt(roe_val)}
시가총액: {_fmt(val.get("market_cap"))}
52주고가: {_fmt(high_52)}
52주저가: {_fmt(low_52)}
감성: {overall}
리스크태그: {json.dumps(risk_tags, ensure_ascii=False)}
업데이트: {now_str}
tags: [stockdb, 종목분석]
---

## 밸류에이션
| PER | PBR | EV/EBITDA | 배당수익률 | 시가총액 |
|---|---|---|---|---|
| {_fmt(val.get("PER"))} | {_fmt(val.get("PBR"))} | {_fmt(val.get("EV_EBITDA"))} | {f"{_fmt(val.get('dividend_yield'))}%" if val.get('dividend_yield') else "-"} | {_fmt(val.get("market_cap"))} |

## 주가 현황
| 현재가 | 52주 고가 | 52주 저가 |
|---|---|---|
| {_fmt(curr_price)} | {_fmt(high_52)} | {_fmt(low_52)} |

## 재무 요약
| ROE | 영업이익률 | 부채비율 |
|---|---|---|
| {_fmt(roe_val)}% | {_fmt(op_margin_val)}% | {_fmt(debt_ratio_val)}% |

## AI 공시/뉴스 분석
- **전체 감성**: {overall} (긍정 {pos}, 중립 {sentiments.count('neutral')}, 부정 {neg})
- **리스크 태그**: {", ".join(risk_tags) if risk_tags else "없음"}

**AI 요약**
"""
    for i, a in enumerate(ai_list[:5]):
        content += f"- {a.get('summary', '')}\n"
        
    content += "\n## 최근 공시\n"
    discs = data.get("disclosures", [])
    for d in discs[:5]:
        content += f"- {d.get('rcept_dt')} {d.get('report_nm')}\n"
        
    content += "\n## 최근 뉴스\n"
    news = data.get("news", [])
    for n in news[:5]:
        content += f"- [{n.get('title')}]({n.get('link')}) ({n.get('date')})\n"
        
    content += f"\n## 관련\n"
    content += f"[[Radar/종목후보_{now_str}]]\n"
    sector = info.get("sector")
    if sector:
        content += f"[[{sector}]]\n"
        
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
        risk_tags = list(set(all_risks))
        
        roe_val = naver.get("ROE") or (dart.get("ttm_roe") * 100 if dart.get("ttm_roe") is not None else None)
        
        content += f"| [[{name}]] | {_fmt(val.get('PER'))} | {_fmt(val.get('PBR'))} | {_fmt(roe_val)} | {pos}/{neu}/{neg} | {', '.join(risk_tags)} |\n"
        
    out_path = config.OBSIDIAN_STOCKDB_DIR / "_인덱스.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
        
    return out_path
